"""Takes an accepted issue to a merged change.

Runs in the app's checkout, inside one GitHub Actions job, so each app builds one issue at a time:

    build -> check -> second model reviews -> (fix and repeat) -> merge

Needing a few rounds is normal, not a failure:

- Only serious problems hold up a merge. Small ones get one round of fixing. Whatever is left goes in the app's `polish`
  issue, for whenever the owner feels like accepting it.
- Every few rounds the two models swap jobs, so work that keeps going wrong gets a fresh pair of eyes.
- Work is saved to a branch after every step, so a breakdown costs minutes. The next job carries on from there.

The owner is only asked when there's a decision to make, or when serious problems remain after every round.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import sys
import time
from dataclasses import asdict, dataclass, field

from common import (
    ISSUE, OWNER, REPO, RUN_URL, SERVER, TOKEN, Later, NeedsYou, attend_to_issue, bullets, copilot, fill, gh, gh_once,
    git, isolated, keep_trying, run, say, status, watch)

PROMPTS = pathlib.Path(__file__).parent / "prompts"
MODELS = (os.environ["BUILDER_MODEL"], os.environ["REVIEWER_MODEL"])
ROUNDS = 12
SWAP_EVERY = 4
HOURS = float(os.environ.get("MAX_HOURS", "18"))
AGAIN = int(os.environ.get("GITHUB_RUN_ATTEMPT", "1")) > 1
BRANCH = f"factory/issue-{ISSUE}"
MAIN = os.environ.get("MAIN_BRANCH", "main")


@dataclass
class Progress:
    """How far this issue has come. Saved with the work, so another job can carry on."""
    drafted: bool = False
    rounds: int = 0
    history: list[str] = field(default_factory=list)  # What each round found.


@dataclass
class Verdict:
    summary: str
    serious: list[str]
    minor: list[str]
    older: list[str]


progress = Progress()


# MARK: The work and where it's kept


def git_remote(*args: str) -> str:
    """Git with this job's short-lived token, passed through the environment so it never shows in a process list."""
    helper = '!f() { echo username=x-access-token; echo "password=$GITHUB_TOKEN"; }; f'
    return keep_trying(lambda: run(
        "git", "-c", "credential.helper=", "-c", f"credential.helper={helper}", *args,
        env={**isolated, "GITHUB_TOKEN": TOKEN}))


def head() -> str:
    return git("rev-parse", "HEAD")


def latest_main() -> str:
    return git("rev-parse", f"origin/{MAIN}")


def base() -> str:
    """The commit on main that the work builds on."""
    return git("merge-base", "HEAD", f"origin/{MAIN}")


def changed_files() -> list[str]:
    git("add", "--all")
    return git("diff", "--cached", "--name-only", base()).splitlines()


def save() -> bool:
    """Commits everything and pushes it to the issue's branch. Returns whether there was anything to save."""
    for file in changed_files():
        if file.startswith(".github/workflows/"):
            # A job isn't allowed to push these, and one of them would block everything else.
            print(f"Undoing the change to {file}", flush=True)
            if git("ls-tree", base(), "--", file):
                git("checkout", "--quiet", base(), "--", file)
            else:
                git("rm", "--quiet", "--force", "--", file)
    if not changed_files():
        return False
    git("commit", "--quiet", "--allow-empty", "--message",
        f"Unfinished work on #{ISSUE}\n\n{json.dumps(asdict(progress))}")
    try:
        git_remote("push", "--quiet", "--force", "origin", f"HEAD:refs/heads/{BRANCH}")
    except RuntimeError as error:
        print(f"Couldn't push the work so far: {error}", flush=True)
    return True


def keep_work() -> str:
    """For when the work stops: saves it, and says where it is."""
    try:
        return f"The work so far is on [`{BRANCH}`]({SERVER}/{REPO}/compare/{MAIN}...{BRANCH}).\n\n" if save() else ""
    except Exception as error:
        print(f"Couldn't save the work: {error}", flush=True)
        return ""


def find_saved_work() -> str | None:
    """The commit an earlier try left behind: in this checkout if it was this job, otherwise on GitHub."""
    here = git("rev-parse", "--verify", "--quiet", f"refs/heads/{BRANCH}", check=False)
    if here and here != latest_main():
        return here
    if not git_remote("ls-remote", "origin", f"refs/heads/{BRANCH}"):
        return None
    git_remote("fetch", "--quiet", "origin", BRANCH)
    return git("rev-parse", "FETCH_HEAD")


def recall(work: str) -> None:
    """Picks up the count and the history. Accepting an issue again starts a new count, but keeps what was learned."""
    if progress.drafted:
        return  # This same job was already working on it.
    try:
        saved = Progress(**json.loads(git("log", "-1", "--format=%b", work)))
    except (TypeError, ValueError):
        return
    progress.history = saved.history
    if AGAIN:
        progress.drafted, progress.rounds = saved.drafted, saved.rounds


def fetch_main() -> None:
    git_remote("fetch", "--quiet", "origin", f"+refs/heads/{MAIN}:refs/remotes/origin/{MAIN}")


def put_on_latest_main(work: str | None) -> list[str]:
    """Starts from the latest main with the saved work on top. Returns the files where the two clash."""
    git("switch", "--quiet", "--discard-changes", "--force-create", BRANCH, f"origin/{MAIN}")
    if not work:
        return []
    try:
        git("merge", "--squash", "--quiet", work)
        return []
    except RuntimeError:
        clashes = git("diff", "--name-only", "--diff-filter=U").splitlines()
        if not clashes:
            raise
        return clashes


def clash_problem(files: list[str]) -> str:
    return (
        f"`{MAIN}` changed while this was being built, and both changed the same places. There are conflict markers in "
        f"{', '.join(files)}. Resolve them so that both changes still do what they were for.")


# MARK: The steps


def read_request() -> tuple[str, str]:
    """The issue, plus comments from the repo owner only."""
    issue = json.loads(gh("issue", "view", ISSUE, "--json", "title,body,comments"))
    comments = [c["body"] for c in issue["comments"] if c["author"]["login"] == OWNER]
    text = f"# {issue['title']}\n\n{issue['body']}"
    if comments:
        text += "\n\n## Later comments from the owner\n\n" + "\n\n".join(comments)
    return issue["title"], text


def verify() -> str | None:
    """Runs the app's checks. Returns what went wrong, or None."""
    text = ""
    for attempt in ("Checking", "Checking once more, in case that was a fluke"):
        say(attempt)
        # Long enough to wait for a few other apps' turns in the simulator.
        code, text = watch(["scripts/verify"], minutes=120, env=isolated)
        if code == 0:
            return None
    return text[-12000:]


def crew(rounds: int) -> tuple[str, str]:
    """Who builds and who reviews. They swap every few rounds."""
    return MODELS if rounds // SWAP_EVERY % 2 == 0 else (MODELS[1], MODELS[0])


def review(request: str, reviewed: str | None, reply: str) -> Verdict:
    """`reviewed` is the commit the last review saw, if it was in this job. `reply` is what the builder said about it."""
    say(f"Review {progress.rounds + 1}")
    history = "\n\n".join(progress.history) or "Nothing."
    if reviewed:
        focus = fill(PROMPTS / "review-again.md", since=reviewed, history=history, reply=reply[-3000:] or "Nothing.")
    else:
        # Every job starts with a thorough one. A lot may have changed since a review in an earlier job.
        focus = fill(PROMPTS / "review-first.md", history=history)
    prompt = fill(
        PROMPTS / "review.md", request=request, base=base(), focus=focus, known=known_leftovers() or "Nothing yet.")
    # It occasionally forgets the verdict line, so ask once more before treating that as a breakdown.
    for _ in range(2):
        text = copilot(
            prompt, crew(progress.rounds)[1], "--allow-tool=shell(git:*)", "--allow-tool=read", "--deny-tool=write")
        verdict = read_verdict(text)
        if verdict:
            return verdict
    raise RuntimeError("The reviewing model didn't give a readable verdict.")


def read_verdict(text: str) -> Verdict | None:
    found = re.findall(r"^VERDICT:\s*(\{.*\})\s*$", text, re.MULTILINE)
    try:
        verdict = json.loads(found[-1])

        def texts(key: str) -> list[str]:
            return [": ".join(map(str, f.values())) if isinstance(f, dict) else str(f) for f in verdict[key]]

        return Verdict(str(verdict["summary"]), texts("serious"), texts("minor"), texts("older"))
    except (IndexError, KeyError, TypeError, ValueError):
        return None


def fix(request: str, problem: str) -> str:
    """Has the builder deal with a problem. Returns what it said about it."""
    builder = crew(progress.rounds)[0]
    say(f"Fixing, round {progress.rounds}, with {builder}")
    takeover = ""
    if progress.rounds and progress.rounds % SWAP_EVERY == 0:
        takeover = fill(PROMPTS / "take-over.md", rounds=str(progress.rounds))
    return copilot(
        fill(PROMPTS / "fix.md", request=request, problem=problem, takeover=takeover, main=MAIN,
             history="\n\n".join(progress.history[:-1]) or "Nothing."),
        builder, "--allow-all-tools")


# MARK: Finishing


def open_pull_request(title: str, body: str) -> str:
    def once() -> str:
        # GitHub can report an error and still have created it, so look first.
        found = json.loads(gh("pr", "list", "--head", BRANCH, "--state", "open", "--json", "url"))
        return found[0]["url"] if found else gh_once(
            "pr", "create", "--base", MAIN, "--head", BRANCH, "--title", title, "--body-file", "-", stdin=body)

    return keep_trying(once)


def update_pictures() -> None:
    """Puts the latest screenshots in the README. Never stops a merge: the README keeps the pictures it had."""
    if not pathlib.Path("scripts/readme-screens").exists():
        return  # An app from before there were any.
    say("Updating the README's pictures")
    try:
        code, _ = watch(["scripts/readme-screens"], minutes=60, env=isolated)
    except RuntimeError as error:
        print(error, flush=True)
        code = 1
    if code:
        print("Couldn't update them, so they stay as they were.", flush=True)
        git("restore", "--", ".")
    else:
        git("add", "--all", "--", "docs")


def publish(title: str, verdict: Verdict) -> None:
    update_pictures()
    say("Merging")
    body = f"{verdict.summary}\n\nCloses #{ISSUE}\n\n[Checks, screenshots and full log]({RUN_URL})"
    message = f"{title}\n\n{verdict.summary}\n\nCo-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
    git("reset", "--quiet", "--soft", f"origin/{MAIN}")
    git("commit", "--quiet", "--message", message)
    git_remote("push", "--quiet", "--force", "origin", f"HEAD:refs/heads/{BRANCH}")
    url = open_pull_request(title, body)
    gh("pr", "merge", url, "--squash", "--delete-branch", "--subject", title, "--body", message.split("\n\n", 1)[1])
    try:
        comment = f"Built and merged in {url}.\n\n{verdict.summary}"
        leftovers = keep_for_later(verdict.minor + verdict.older)
        if leftovers:
            comment += f"\n\nA few small things were left for later, in {leftovers}. There's nothing you need to do."
        gh("issue", "comment", ISSUE, "--body-file", "-", stdin=comment)
        if json.loads(gh("issue", "view", ISSUE, "--json", "state"))["state"] != "CLOSED":
            gh("issue", "close", ISSUE)
    except RuntimeError as error:
        # It's merged, so a breakdown here mustn't set off another build.
        print(f"Merged, but couldn't update the issue: {error}", flush=True)


def polish_issues() -> list[dict]:
    found = json.loads(gh("issue", "list", "--label", "polish", "--state", "open", "--json", "number,url,body,labels"))
    return [issue for issue in found if str(issue["number"]) != ISSUE]


def known_leftovers() -> str:
    lines = [line for issue in polish_issues() for line in issue["body"].splitlines()]
    return "\n".join(line for line in lines if line.startswith("- "))


def keep_for_later(items: list[str]) -> str:
    """Adds small problems to the app's one `polish` issue. Nothing happens to it until the owner accepts it."""
    if not items:
        return ""
    lines = bullets([f"{' '.join(item.split())} (#{ISSUE})" for item in items])
    for issue in polish_issues():
        if not {"accepted", "building"} & {label["name"] for label in issue["labels"]}:
            gh("issue", "edit", str(issue["number"]), "--body-file", "-", stdin=f"{issue['body'].rstrip()}\n{lines}\n")
            return issue["url"]
    gh("label", "create", "polish", "--force", "--color", "8250DF", "--description", "Small things left for later")
    return gh(
        "issue", "create", "--title", "Small things to polish", "--label", "polish", "--body-file", "-",
        stdin=(PROMPTS / "polish-issue.md").read_text() + f"\n{lines}\n")


def nothing_changed(said: str) -> None:
    """The builder left everything as it was, which is fine if it says why."""
    answers = re.findall(r"^\W*(QUESTION|ALREADY DONE):\W*(.+)", said, re.MULTILINE)
    if not answers:
        raise RuntimeError("Copilot finished without changing anything, and didn't say why.")
    kind, text = answers[-1]
    if kind == "QUESTION":
        raise NeedsYou(f"I need a decision from you before I can build this.\n\n{text}")
    gh("issue", "comment", ISSUE, "--body-file", "-",
       stdin=f"The app already does this, so there was nothing to build.\n\n{text}")
    gh("issue", "close", ISSUE)


def ready(verdict: Verdict) -> bool:
    """Serious problems always hold it up. Small ones do once, while there's still a cheap chance to fix them."""
    return not verdict.serious and (not verdict.minor or progress.rounds > 0)


def build() -> None:
    started = time.monotonic()
    title, request = read_request()
    work = find_saved_work()
    if work:
        recall(work)
    fetch_main()
    clashes = put_on_latest_main(work)

    if not progress.drafted:
        say("Carrying on from the earlier try" if work else "Building")
        earlier = ""
        if work:
            earlier = fill(
                PROMPTS / "earlier-work.md", main=MAIN, history="\n\n".join(progress.history) or "Nothing was recorded.")
        if clashes:
            earlier += f"\n{clash_problem(clashes)}\n"
        said = copilot(
            fill(PROMPTS / "build.md", request=request, earlier_work=earlier), MODELS[0], "--allow-all-tools",
            minutes=180)  # The first version of a big app takes a while.
        if not changed_files():
            nothing_changed(said)
            return
        progress.drafted = True
        status.add("The first draft is ready. It gets checked and reviewed next, which usually takes a few rounds.")
    elif clashes:
        fix(request, clash_problem(clashes))
    save()

    reviewed, reply = None, ""
    while True:
        if (time.monotonic() - started) / 3600 > HOURS:
            raise Later("This job has run for as long as it's allowed to.")

        verdict = None
        failure = verify()
        if failure:
            problem = "`scripts/verify` failed. The end of its output:\n\n```\n" + failure + "\n```"
            found = "the checks failed"
        else:
            verdict = review(request, reviewed, reply)
            reviewed = head()
            problem = "\n\n".join(
                f"{name}:\n\n{bullets(items)}"
                for name, items in (("Serious", verdict.serious), ("Small", verdict.minor)) if items)
            found = f"the reviewer found {len(verdict.serious)} serious and {len(verdict.minor)} small problems"

        if verdict and ready(verdict):
            fetch_main()
            if base() == latest_main():
                publish(title, verdict)
                return
            say(f"{MAIN} moved on, so combining the two and checking again")
            clashes = put_on_latest_main(head())
            failure = None if clashes else verify()
            if not clashes and not failure:
                publish(title, verdict)
                return
            problem = clash_problem(clashes) if clashes else (
                f"The checks fail after combining this with the latest `{MAIN}`:\n\n```\n{failure}\n```")
            found = "the app had changed in the meantime, so this has to be fitted in with that"

        progress.rounds += 1
        progress.history.append(f"Round {progress.rounds}:\n{problem[-4000:]}")
        if progress.rounds >= ROUNDS:
            raise NeedsYou(
                f"I've tried this {ROUNDS} times with two models, and it still has a problem I wouldn't want in the app.\n\n"
                f"{problem[-3000:]}\n\nIt might help to ask for something simpler, or to say what matters most.")
        status.add(f"Round {progress.rounds}: {found}. Fixing.")
        reply = fix(request, problem)
        save()


if __name__ == "__main__":
    sys.exit(attend_to_issue("Building this now.", build, saved=keep_work))
