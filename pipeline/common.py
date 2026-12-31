"""Shared by the pipelines: running Copilot safely, talking to GitHub, and reporting back on the issue."""
from __future__ import annotations

import os
import pathlib
import subprocess
import tempfile
import time
from typing import Callable

REPO = os.environ["GITHUB_REPOSITORY"]
OWNER = REPO.split("/")[0]
ISSUE = os.environ["ISSUE"]
TOKEN = os.environ["GITHUB_TOKEN"]
SERVER = os.environ["GITHUB_SERVER_URL"]
RUN_URL = f"{SERVER}/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
CREDITS = os.environ.get("MAX_CREDITS", "2000")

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


def bullets(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items)


def run(*args: str, env: dict | None = None, check: bool = True, stdin: str | None = None) -> str:
    result = subprocess.run(args, env=env or isolated, input=stdin, text=True, capture_output=True)
    if check and result.returncode:
        raise RuntimeError(f"{args[0]} {args[1] if len(args) > 1 else ''} failed: {result.stderr.strip()[-1500:]}")
    return result.stdout.strip()


def keep_trying(action: Callable[[], str]) -> str:
    """GitHub has brief hiccups. They shouldn't throw away half an hour of work."""
    for wait in (5, 20, 60, 180):
        try:
            return action()
        except RuntimeError as error:
            print(f"{error}\nTrying again in {wait} seconds.", flush=True)
            time.sleep(wait)
    return action()


def gh_once(*args: str, stdin: str | None = None, check: bool = True) -> str:
    return run("gh", *args, "--repo", REPO, env={**isolated, "GH_TOKEN": TOKEN}, stdin=stdin, check=check)


def gh(*args: str, stdin: str | None = None) -> str:
    return keep_trying(lambda: gh_once(*args, stdin=stdin))


def git(*args: str, check: bool = True) -> str:
    return run("git", *args, check=check)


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


def fill(template: pathlib.Path, **values: str) -> str:
    text = template.read_text()
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def attend_to_issue(started: str, work: Callable[[], None], saved: Callable[[], str] = lambda: "") -> int:
    """Does the work while keeping the issue's labels and comments up to date."""
    # A Mac left alone would sleep partway through. This stops when the pipeline does.
    subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
    gh("issue", "edit", ISSUE, "--add-label", "building", "--remove-label", "needs-you")
    gh("issue", "comment", ISSUE, "--body", f"{started} [Follow along]({RUN_URL})")
    try:
        work()
        return 0
    except Exception as error:
        reason = str(error) if isinstance(error, NeedsYou) else (
            f"Something broke in the factory itself:\n\n```\n{error}\n```")
        say(reason)
        gh("issue", "edit", ISSUE, "--add-label", "needs-you", "--remove-label", "accepted")
        gh("issue", "comment", ISSUE, "--body-file", "-", stdin=(
            f"I couldn't finish this.\n\n{reason}\n\n{saved()}[Full log]({RUN_URL})\n\n"
            "To try again, comment with anything that would help, then add the `accepted` label."))
        return 1
    finally:
        gh_once("issue", "edit", ISSUE, "--remove-label", "building", check=False)
