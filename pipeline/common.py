"""Shared by the pipelines: running Copilot safely, talking to GitHub, and reporting back on the issue."""
from __future__ import annotations

import os
import pathlib
import signal
import subprocess
import tempfile
import threading
import time
from typing import Callable

REPO = os.environ["GITHUB_REPOSITORY"]
ORG = REPO.split("/")[0]
OWNER = os.environ["FACTORY_OWNER"]
ISSUE = os.environ["ISSUE"]
TOKEN = os.environ["GITHUB_TOKEN"]
COPILOT_TOKEN = os.environ["COPILOT_TOKEN"]
SERVER = os.environ["GITHUB_SERVER_URL"]
RUN_URL = f"{SERVER}/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
CREDITS = os.environ.get("MAX_CREDITS", "2000")
TRIES = 3

scratch = pathlib.Path(tempfile.mkdtemp(prefix="factory-", dir=os.environ.get("RUNNER_TEMP")))

# Signs the agent and the app's scripts out of git and gh. On macOS gh can fall back to the keychain, and a token in the
# environment stops that. This prevents accidents; it isn't a wall, because they run as the Mac's own user.
SECRETS = ("GITHUB_TOKEN", "GH_TOKEN", "COPILOT_TOKEN", "COPILOT_GITHUB_TOKEN")
isolated = {k: v for k, v in os.environ.items() if k not in SECRETS}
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
    """Trying again won't help: only the owner can sort this out. Any other error counts as a breakdown, and is retried."""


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
            if "HTTP 401" in str(error):
                raise NeedsYou(f"GitHub didn't accept the login, and trying again won't change that.\n\n```\n{error}\n```")
            print(f"{error}\nTrying again in {wait} seconds.", flush=True)
            time.sleep(wait)
    return action()


def gh_once(*args: str, stdin: str | None = None, check: bool = True) -> str:
    return run("gh", *args, "--repo", REPO, env={**isolated, "GH_TOKEN": TOKEN}, stdin=stdin, check=check)


def gh(*args: str, stdin: str | None = None) -> str:
    return keep_trying(lambda: gh_once(*args, stdin=stdin))


def git(*args: str, check: bool = True) -> str:
    return run("git", *args, check=check)


def watch(command: list[str], minutes: int, env: dict, hide: str | None = None) -> tuple[int, str]:
    """Runs a long command, showing its output as it goes. Stops it, and everything it started, if it takes too long."""
    process = subprocess.Popen(
        command, env=env, text=True, errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        start_new_session=True)
    timed_out = threading.Event()

    def stop() -> None:
        timed_out.set()
        os.killpg(process.pid, signal.SIGKILL)

    timer = threading.Timer(minutes * 60, stop)
    timer.start()
    lines = []
    try:
        for line in process.stdout:
            line = line.replace(hide, "[hidden]") if hide else line
            print(line, end="", flush=True)
            lines.append(line)
        code = process.wait()
    finally:
        timer.cancel()
    if timed_out.is_set():
        raise RuntimeError(f"`{command[0]}` was stopped after {minutes} minutes without finishing.")
    return code, "".join(lines)


def copilot(prompt: str, model: str, *permissions: str) -> str:
    """Runs Copilot, shows its output in the log, and returns it."""
    command = [
        "npx", "--yes", "@github/copilot@latest", "-p", prompt, "--model", model, "--silent", "--no-ask-user",
        "--no-auto-update", "--max-ai-credits", CREDITS, *permissions, "--secret-env-vars", "COPILOT_GITHUB_TOKEN",
    ]
    code, text = watch(command, minutes=90, env={**isolated, "COPILOT_GITHUB_TOKEN": COPILOT_TOKEN}, hide=COPILOT_TOKEN)
    if code:
        raise RuntimeError(f"Copilot stopped with an error: {text.strip()[-1500:]}")
    return text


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
        for number in range(1, TRIES + 1):
            try:
                work()
                return 0
            except Exception as error:
                branch = saved()
                say(f"Stopped on try {number}: {error}")
                if isinstance(error, NeedsYou):
                    reason = str(error)
                elif number == TRIES:
                    reason = f"Something in the factory broke {TRIES} times. The last time:\n\n```\n{error}\n```"
                else:
                    wait = number * 3
                    say(f"Trying again in {wait} minutes")
                    time.sleep(wait * 60)
                    continue
                gh("issue", "edit", ISSUE, "--add-label", "needs-you", "--remove-label", "accepted")
                # The mention is what makes GitHub email the owner or notify their phone.
                gh("issue", "comment", ISSUE, "--body-file", "-", stdin=(
                    f"@{OWNER} I couldn't finish this.\n\n{reason}\n\n{branch}[Full log]({RUN_URL})\n\n"
                    "To try again, comment with anything that would help, then add the `accepted` label."))
                return 1
        return 1
    finally:
        gh_once("issue", "edit", ISSUE, "--remove-label", "building", check=False)
