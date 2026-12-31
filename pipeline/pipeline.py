"""Takes an accepted issue to a merged change.

Runs in the app's checkout, inside one GitHub Actions job, so each app builds one issue at a time:

    build -> check -> second model reviews -> (fix and repeat) -> merge

If it can't finish, it says why on the issue, saves the work to a branch and adds the `needs-you` label. Accepting the
issue again carries on from that branch.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import sys

from common import (
    ISSUE, OWNER, REPO, RUN_URL, SERVER, TOKEN, NeedsYou, attend_to_issue, bullets, copilot, fill, gh, gh_once, git,
    isolated, keep_trying, run, say, watch)

PROMPTS = pathlib.Path(__file__).parent / "prompts"
BUILDER = os.environ["BUILDER_MODEL"]
REVIEWER = os.environ["REVIEWER_MODEL"]
ROUNDS = int(os.environ.get("MAX_ROUNDS", "4"))
BRANCH = f"factory/issue-{ISSUE}"
MAIN = os.environ.get("MAIN_BRANCH", "main")


def git_remote(*args: str) -> str:
    """Git with this job's short-lived token, passed through the environment so it never shows in a process list."""
    helper = '!f() { echo username=x-access-token; echo "password=$GITHUB_TOKEN"; }; f'
    return keep_trying(lambda: run(
        "git", "-c", "credential.helper=", "-c", f"credential.helper={helper}", *args,
        env={**isolated, "GITHUB_TOKEN": TOKEN}))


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
    say("Checking")
    # Long enough to wait for a few other apps' turns in the simulator.
    code, text = watch(["scripts/verify"], minutes=120, env=isolated)
    return None if code == 0 else text[-12000:]


def review(request: str, earlier: list[str]) -> dict:
    say("Second model reviewing")
    git("add", "--all")
    # It occasionally forgets the verdict line, so ask once more before treating that as a breakdown.
    return ask_reviewer(request, earlier) or ask_reviewer(request, earlier) or unreadable()


def unreadable() -> dict:
    raise RuntimeError("The reviewing model didn't give a readable verdict.")


def ask_reviewer(request: str, earlier: list[str]) -> dict | None:
    text = copilot(
        fill(PROMPTS / "review.md", request=request, base=git("merge-base", "HEAD", f"origin/{MAIN}"),
             earlier=bullets(earlier) or "Nothing yet. This is the first round."), REVIEWER,
        "--allow-tool=shell(git:*)", "--allow-tool=read", "--deny-tool=write")
    found = re.findall(r"^VERDICT:\s*(\{.*\})\s*$", text, re.MULTILINE)
    try:
        verdict = json.loads(found[-1])

        def texts(key: str) -> list[str]:
            return [": ".join(map(str, f.values())) if isinstance(f, dict) else str(f) for f in verdict.get(key, [])]

        return {"approve": verdict["approve"] is True, "summary": str(verdict["summary"]),
                "findings": texts("findings"), "notes": texts("notes")}
    except (IndexError, KeyError, ValueError):
        return None


def changed_files() -> list[str]:
    git("add", "--all")
    return git("diff", "--cached", "--name-only", f"origin/{MAIN}").splitlines()


def open_pull_request(title: str, body: str) -> str:
    def once() -> str:
        # GitHub can report an error and still have created it, so look first.
        found = json.loads(gh("pr", "list", "--head", BRANCH, "--state", "open", "--json", "url"))
        return found[0]["url"] if found else gh_once(
            "pr", "create", "--base", MAIN, "--head", BRANCH, "--title", title, "--body-file", "-", stdin=body)

    return keep_trying(once)


def publish(title: str, verdict: dict) -> None:
    say("Merging")
    body = f"{verdict['summary']}\n\nCloses #{ISSUE}\n\n[Checks, screenshots and full log]({RUN_URL})"
    message = f"{title}\n\n{verdict['summary']}\n\nCo-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
    git("commit", "--quiet", "--message", message)

    git_remote("fetch", "--quiet", "origin", MAIN)
    if git("merge-base", "HEAD", f"origin/{MAIN}") != git("rev-parse", f"origin/{MAIN}"):
        say(f"{MAIN} moved on, so rebasing and checking again")
        try:
            git("rebase", f"origin/{MAIN}")
        except RuntimeError:
            git("rebase", "--abort", check=False)
            raise NeedsYou(f"`{MAIN}` changed in a way that conflicts with this work.")
        if verify():
            raise NeedsYou(f"The checks fail after combining this with the latest `{MAIN}`.")

    git_remote("push", "--quiet", "--force", "origin", f"HEAD:refs/heads/{BRANCH}")
    url = open_pull_request(title, body)
    gh("pr", "merge", url, "--squash", "--delete-branch", "--subject", title, "--body", message.split("\n\n", 1)[1])
    comment = f"Built and merged in {url}.\n\n{verdict['summary']}"
    if verdict["notes"]:
        comment += "\n\nThe reviewer also noticed these. They didn't seem worth holding it up for:\n\n" + bullets(verdict["notes"])
    try:
        gh("issue", "comment", ISSUE, "--body-file", "-", stdin=comment)
        if json.loads(gh("issue", "view", ISSUE, "--json", "state"))["state"] != "CLOSED":
            gh("issue", "close", ISSUE)
    except RuntimeError as error:
        # It's merged, so a breakdown here mustn't set off another build.
        print(f"Merged, but couldn't update the issue: {error}", flush=True)


def keep_work() -> str:
    """Saves unfinished work to a branch, so getting stuck doesn't throw it away."""
    try:
        if changed_files():
            git("commit", "--quiet", "--message", f"Unfinished work on #{ISSUE}", check=False)
        if git("rev-parse", "HEAD") == git("rev-parse", f"origin/{MAIN}"):
            return ""
        git_remote("push", "--quiet", "--force", "origin", f"HEAD:refs/heads/{BRANCH}")
        return f"The work so far is on [`{BRANCH}`]({SERVER}/{REPO}/compare/{MAIN}...{BRANCH}).\n\n"
    except Exception as error:
        print(f"Couldn't save the work: {error}", flush=True)
        return ""


def find_saved_work() -> str | None:
    """The commit an earlier try left behind: in this checkout if it was this job, otherwise on GitHub."""
    here = git("rev-parse", "--verify", "--quiet", f"refs/heads/{BRANCH}", check=False)
    if here and here != git("rev-parse", f"origin/{MAIN}"):
        return here
    if not git_remote("ls-remote", "origin", f"refs/heads/{BRANCH}"):
        return None
    git_remote("fetch", "--quiet", "origin", BRANCH)
    return git("rev-parse", "FETCH_HEAD")


def bring_back(work: str | None) -> bool:
    """Puts saved work in the working tree, on top of the latest main. Starts over if it no longer fits."""
    if not work:
        return False
    try:
        git("merge", "--squash", "--quiet", work)
        return bool(changed_files())
    except RuntimeError:
        git("reset", "--hard", "--quiet", f"origin/{MAIN}")
        return False


def build() -> None:
    title, request = read_request()
    work = find_saved_work()
    git_remote("fetch", "--quiet", "origin", f"+refs/heads/{MAIN}:refs/remotes/origin/{MAIN}")
    git("switch", "--quiet", "--discard-changes", "--force-create", BRANCH, f"origin/{MAIN}")

    resumed = bring_back(work)
    say("Carrying on from the earlier try" if resumed else "Building")
    earlier_work = (
        "An earlier try is already in the working tree (`git diff HEAD`). It stopped before it could be merged, and may "
        "already be complete. Check it against the request and finish what's missing.\n") if resumed else ""
    copilot(fill(PROMPTS / "build.md", request=request, earlier_work=earlier_work), BUILDER, "--allow-all-tools")
    if not changed_files():
        raise NeedsYou("Copilot finished without changing anything. The issue may already be done, or need more detail.")

    earlier: list[str] = []
    for round_number in range(1, ROUNDS + 1):
        blocked = [f for f in changed_files() if f.startswith(".github/workflows/")]
        if blocked:
            raise NeedsYou("This needs a change to " + ", ".join(blocked) + ", which only you can push.")

        failure = verify()
        if failure:
            problem = "`scripts/verify` failed. The end of its output:\n\n```\n" + failure + "\n```"
        else:
            verdict = review(request, earlier)
            if verdict["approve"]:
                publish(title, verdict)
                return
            earlier += verdict["findings"]
            problem = "The reviewer found problems:\n\n" + bullets(verdict["findings"])

        if round_number == ROUNDS:
            raise NeedsYou(f"Still not right after {ROUNDS} rounds.\n\n{problem[-3000:]}")
        say(f"Fixing (round {round_number})")
        copilot(fill(PROMPTS / "fix.md", request=request, problem=problem), BUILDER, "--allow-all-tools")


if __name__ == "__main__":
    sys.exit(attend_to_issue("Building this now.", build, saved=keep_work))
