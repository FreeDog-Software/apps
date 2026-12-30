"""Takes an accepted issue to a merged change.

Runs in the app's checkout, inside one GitHub Actions job, so a Mac works on one issue at a time:

    build -> check -> second model reviews -> (fix and repeat) -> merge

If it can't finish, it says why on the issue and adds the `needs-you` label.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).parent
REPO = os.environ["GITHUB_REPOSITORY"]
ISSUE = os.environ["ISSUE"]
TOKEN = os.environ["GITHUB_TOKEN"]
RUN_URL = f"{os.environ['GITHUB_SERVER_URL']}/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
BUILDER = os.environ["BUILDER_MODEL"]
REVIEWER = os.environ["REVIEWER_MODEL"]
ROUNDS = int(os.environ.get("MAX_ROUNDS", "4"))
CREDITS = os.environ.get("MAX_CREDITS", "2000")
BRANCH = f"factory/issue-{ISSUE}"
MAIN = os.environ.get("MAIN_BRANCH", "main")

scratch = pathlib.Path(tempfile.mkdtemp(prefix="factory-", dir=os.environ.get("RUNNER_TEMP")))

# Signs the agent and the app's scripts out of git and gh. On macOS gh falls back to the keychain, and only a token in
# the environment stops that. This prevents accidents; it isn't a wall, because they run as the Mac's own user.
isolated = {k: v for k, v in os.environ.items() if k not in ("GITHUB_TOKEN", "GH_TOKEN", "COPILOT_GITHUB_TOKEN")}
isolated.update(
    GH_CONFIG_DIR=str(scratch / "gh"),
    GH_TOKEN="signed-out",
    COPILOT_HOME=str(scratch / "copilot"),
    GIT_CONFIG_GLOBAL="/dev/null",
    GIT_CONFIG_NOSYSTEM="1",
    GIT_TERMINAL_PROMPT="0",
    GIT_AUTHOR_NAME="github-actions[bot]",
    GIT_AUTHOR_EMAIL="41898282+github-actions[bot]@users.noreply.github.com",
    GIT_COMMITTER_NAME="github-actions[bot]",
    GIT_COMMITTER_EMAIL="41898282+github-actions[bot]@users.noreply.github.com",
)


class NeedsYou(Exception):
    """The factory can't finish this on its own."""


def say(text: str) -> None:
    print(f"\n=== {text}", flush=True)


def run(*args: str, env: dict | None = None, check: bool = True, stdin: str | None = None) -> str:
    result = subprocess.run(args, env=env or isolated, input=stdin, text=True, capture_output=True)
    if check and result.returncode:
        raise RuntimeError(f"{args[0]} {args[1] if len(args) > 1 else ''} failed: {result.stderr.strip()[-1500:]}")
    return result.stdout.strip()


def gh(*args: str, stdin: str | None = None, check: bool = True) -> str:
    return run("gh", *args, "--repo", REPO, env={**isolated, "GH_TOKEN": TOKEN}, stdin=stdin, check=check)


def git(*args: str, check: bool = True) -> str:
    return run("git", *args, check=check)


def git_remote(*args: str) -> str:
    """Git with this job's short-lived token, passed through the environment so it never shows in a process list."""
    helper = '!f() { echo username=x-access-token; echo "password=$GITHUB_TOKEN"; }; f'
    return run(
        "git", "-c", "credential.helper=", "-c", f"credential.helper={helper}", *args,
        env={**isolated, "GITHUB_TOKEN": TOKEN})


def copilot(prompt: str, model: str, *permissions: str) -> str:
    """Runs Copilot, shows its output in the log, and returns it."""
    command = [
        "npx", "--yes", "@github/copilot@latest", "-p", prompt, "--model", model, "--silent", "--no-ask-user",
        "--no-auto-update", "--max-ai-credits", CREDITS, *permissions, "--secret-env-vars", "COPILOT_GITHUB_TOKEN",
    ]
    process = subprocess.Popen(
        command, env={**isolated, "COPILOT_GITHUB_TOKEN": TOKEN}, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT)
    lines = []
    for line in process.stdout:
        line = line.replace(TOKEN, "[hidden]")
        print(line, end="", flush=True)
        lines.append(line)
    if process.wait():
        raise NeedsYou("Copilot stopped with an error:\n\n```\n" + "".join(lines)[-1500:] + "\n```")
    return "".join(lines)


def prompt(name: str, **values: str) -> str:
    text = (HERE / "prompts" / f"{name}.md").read_text()
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def read_request() -> tuple[str, str]:
    """The issue, plus comments from the repo owner only."""
    issue = json.loads(gh("issue", "view", ISSUE, "--json", "title,body,comments"))
    owner = REPO.split("/")[0]
    comments = [c["body"] for c in issue["comments"] if c["author"]["login"] == owner]
    text = f"# {issue['title']}\n\n{issue['body']}"
    if comments:
        text += "\n\n## Later comments from the owner\n\n" + "\n\n".join(comments)
    return issue["title"], text


def verify() -> str | None:
    """Runs the app's checks. Returns what went wrong, or None."""
    say("Checking")
    log = scratch / "verify.log"
    with log.open("w") as out:
        code = subprocess.run(["scripts/verify"], env=isolated, stdout=out, stderr=subprocess.STDOUT).returncode
    text = log.read_text(errors="replace")
    print(text[-4000:], flush=True)
    return None if code == 0 else text[-12000:]


def bullets(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items)


def review(request: str, earlier: list[str]) -> dict:
    say("Second model reviewing")
    git("add", "--all")
    text = copilot(
        prompt("review", request=request, base=git("merge-base", "HEAD", f"origin/{MAIN}"),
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
        raise NeedsYou("The reviewing model didn't give a readable verdict.")


def changed_files() -> list[str]:
    git("add", "--all")
    return git("diff", "--cached", "--name-only", f"origin/{MAIN}").splitlines()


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
    url = gh("pr", "create", "--base", MAIN, "--head", BRANCH, "--title", title, "--body-file", "-", stdin=body)
    gh("pr", "merge", url, "--squash", "--delete-branch", "--subject", title, "--body", message.split("\n\n", 1)[1])
    comment = f"Built and merged in {url}.\n\n{verdict['summary']}"
    if verdict["notes"]:
        comment += "\n\nThe reviewer also noticed these. They didn't seem worth holding it up for:\n\n" + bullets(verdict["notes"])
    gh("issue", "comment", ISSUE, "--body-file", "-", stdin=comment)
    if json.loads(gh("issue", "view", ISSUE, "--json", "state"))["state"] != "CLOSED":
        gh("issue", "close", ISSUE)


def keep_work() -> str:
    """Saves unfinished work to a branch, so getting stuck doesn't throw it away."""
    try:
        if changed_files():
            git("commit", "--quiet", "--message", f"Unfinished work on #{ISSUE}")
        if git("rev-parse", "HEAD") == git("rev-parse", f"origin/{MAIN}"):
            return ""
        git_remote("push", "--quiet", "--force", "origin", f"HEAD:refs/heads/{BRANCH}")
        server = os.environ["GITHUB_SERVER_URL"]
        return f"The work so far is on [`{BRANCH}`]({server}/{REPO}/compare/{MAIN}...{BRANCH}).\n\n"
    except Exception as error:
        print(f"Couldn't save the work: {error}", flush=True)
        return ""


def build() -> None:
    title, request = read_request()
    git("switch", "--quiet", "--force-create", BRANCH, f"origin/{MAIN}")

    say("Building")
    copilot(prompt("build", request=request), BUILDER, "--allow-all-tools")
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
        copilot(prompt("fix", request=request, problem=problem), BUILDER, "--allow-all-tools")


def main() -> int:
    # A Mac left alone would sleep partway through. This stops when the pipeline does.
    subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
    gh("issue", "edit", ISSUE, "--add-label", "building", "--remove-label", "needs-you")
    gh("issue", "comment", ISSUE, "--body", f"Building this now. [Follow along]({RUN_URL})")
    try:
        build()
        return 0
    except Exception as error:
        reason = str(error) if isinstance(error, NeedsYou) else f"Something broke in the factory itself:\n\n```\n{error}\n```"
        say(reason)
        gh("issue", "edit", ISSUE, "--add-label", "needs-you", "--remove-label", "accepted")
        gh("issue", "comment", ISSUE, "--body-file", "-", stdin=(
            f"I couldn't finish this.\n\n{reason}\n\n{keep_work()}[Full log]({RUN_URL})\n\n"
            "To try again, comment with anything that would help, then add the `accepted` label."))
        return 1
    finally:
        gh("issue", "edit", ISSUE, "--remove-label", "building", check=False)


if __name__ == "__main__":
    sys.exit(main())
