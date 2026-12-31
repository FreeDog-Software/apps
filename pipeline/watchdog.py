"""Catches builds that can't speak for themselves: ones that never started, or died along with the Mac.

Runs on the Mac every five minutes, set up by install-watchdog.sh. It looks at every accepted issue in every app:

- the build broke before it could report back    -> run it again, up to three times in all
- it's stuck in GitHub's queue with a free Mac  -> queue it again
- GitHub never noticed the label                -> add the label again
- this Mac's runner has died                    -> start it again

When that doesn't help, it adds `needs-you` and has GitHub mention the owner, which reaches their email and phone.
What it can't fix right now is also written to status.json, which the menu bar app shows and turns into notifications.
"""
from __future__ import annotations

import json
import pathlib
import plistlib
import re
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

HOME = pathlib.Path.home()
FOLDER = HOME / "Library" / "Application Support" / "ios-factory"
RUNNERS = HOME / "actions-runner"
TRIES = 3
NEVER_NOTICED = 10  # minutes
# Counted in checks, not minutes, so time the Mac spends asleep doesn't count as being stuck.
STUCK_CHECKS = 6
OFFLINE_CHECKS = 2
GAVE_UP_QUEUING = 23 * 60  # GitHub cancels a job that has waited 24 hours.


@dataclass
class Run:
    id: int
    status: str
    conclusion: str
    attempt: int
    lasted: float  # minutes from being queued to its last change


@dataclass
class Runner:
    label: str
    installed: bool  # False for a public app, which uses GitHub's Macs
    paused: bool = False
    alive: bool = True
    online: bool = True
    busy: bool = False


@dataclass
class Problem:
    id: str
    text: str
    url: str


def is_stuck(run: Run | None, runner: Runner) -> bool:
    """Waiting, with nothing in its way that would explain it."""
    return run is not None and run.status not in ("in_progress", "completed") and not runner.busy and not runner.paused


def decide(run: Run | None, runner: Runner, labeled: float, relabeled: int = 0, stuck: int = 0) -> tuple[str, str]:
    """What to do about one accepted issue: an action, and why.

    `labeled` is minutes since it was accepted, `relabeled` how often the label was added again, and `stuck` how many
    checks in a row it has been stuck, including this one.
    """
    if runner.paused:
        return "wait", ""
    if run is None:
        if labeled < NEVER_NOTICED:
            return "wait", ""
        if relabeled < TRIES - 1:
            return "relabel", "GitHub never started a build."
        return "give up", f"GitHub didn't start a build, even after adding the label {TRIES} times."
    if is_stuck(run, runner):
        if not runner.online:
            if stuck == OFFLINE_CHECKS:
                return "restart", "The runner had lost its connection to GitHub."
            if stuck > OFFLINE_CHECKS * 2:
                return "warn", "This Mac's runner can't connect to GitHub, so builds are waiting."
            return "wait", ""
        if stuck < STUCK_CHECKS:
            return "wait", ""
        if run.attempt < TRIES:
            return "requeue", "It was stuck in GitHub's queue."
        return "warn", "GitHub isn't handing out builds. This one will start by itself once GitHub recovers."
    if run.status != "completed" or run.conclusion == "success":
        return "wait", ""
    if run.conclusion == "cancelled" and run.lasted < GAVE_UP_QUEUING:
        return "wait", ""  # Someone cancelled it on purpose.
    if run.attempt < TRIES:
        return "rerun", "The build was cut off."
    return "give up", f"The build was cut off {TRIES} times, before it could say why."


# MARK: Talking to GitHub and the Mac


def command(*args: str) -> str:
    result = subprocess.run(args, capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise RuntimeError(f"{' '.join(args[:3])} failed: {result.stderr.strip()[-300:]}")
    return result.stdout.strip()


def ask(*args: str):
    return json.loads(command("gh", *args) or "[]")


def minutes_since(stamp: str) -> float:
    return (datetime.now(timezone.utc) - datetime.fromisoformat(stamp.replace("Z", "+00:00"))).total_seconds() / 60


def local_runners() -> dict[str, Runner]:
    """The runners on this Mac, by repo. Starts any that have died, but leaves paused ones alone."""
    found = {}
    for settings in RUNNERS.glob("*/.runner"):
        repo = json.loads(settings.read_text(encoding="utf-8-sig"))["gitHubUrl"].split("github.com/")[1].strip("/")
        service = pathlib.Path((settings.parent / ".service").read_text().strip())
        label = plistlib.loads(service.read_bytes())["Label"]
        listed = subprocess.run(["launchctl", "list", label], capture_output=True, text=True)
        runner = Runner(label, installed=True, paused=listed.returncode != 0, alive='"PID"' in listed.stdout)
        if not runner.paused and not runner.alive:
            log(f"{repo}: its runner had died, starting it again")
            restart(runner)
        found[repo] = runner
    return found


def latest_run(number: int, runs: list[dict], labeled: float) -> Run | None:
    """The newest run for this issue since it was last accepted. Older ones belong to an earlier try."""
    for found in runs:
        if re.match(rf"#{number}\b", found["displayTitle"]) and minutes_since(found["createdAt"]) < labeled + 1:
            lasted = minutes_since(found["startedAt"] or found["createdAt"]) - minutes_since(found["updatedAt"])
            return Run(found["databaseId"], found["status"], found["conclusion"], found["attempt"], lasted)
    return None


def minutes_since_accepted(repo: str, number: int) -> float:
    stamps = ask(
        "api", "--paginate", f"repos/{repo}/issues/{number}/events", "--jq",
        '[.[] | select(.event == "labeled" and .label.name == "accepted") | .created_at]')
    return minutes_since(stamps[-1]) if stamps else 0


def alert(repo: str, number: int, text: str) -> None:
    """Goes through a workflow because GitHub doesn't notify people about their own comments."""
    command("gh", "workflow", "run", "alert.yml", "--repo", repo, "-f", f"issue={number}", "-f", f"message={text}")


def log(text: str) -> None:
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {text}", flush=True)


def restart(runner: Runner) -> None:
    command("launchctl", "kickstart", "-k", f"gui/{command('id', '-u')}/{runner.label}")


def act(action: str, why: str, repo: str, runner: Runner, issue: dict, run: Run | None) -> None:
    number = str(issue["number"])
    if action == "rerun":
        command("gh", "run", "rerun", str(run.id), "--repo", repo)
    elif action == "requeue":
        command("gh", "run", "cancel", str(run.id), "--repo", repo)
        for _ in range(12):
            time.sleep(5)
            if ask("run", "view", str(run.id), "--repo", repo, "--json", "status")["status"] == "completed":
                break
        command("gh", "run", "rerun", str(run.id), "--repo", repo)
    elif action == "restart":
        restart(runner)
    elif action == "relabel":
        command("gh", "issue", "edit", number, "--repo", repo, "--remove-label", "accepted")
        command("gh", "issue", "edit", number, "--repo", repo, "--add-label", "accepted")
    elif action == "give up":
        command(
            "gh", "issue", "edit", number, "--repo", repo, "--add-label", "needs-you", "--remove-label",
            "accepted,building")
        alert(repo, issue["number"], f"{why} To try again, add the `accepted` label.")


def check(repo: str, runner: Runner, before: dict, after: dict) -> list[Problem]:
    issues = ask("issue", "list", "--repo", repo, "--label", "accepted", "--state", "open", "--json", "number,title,url")
    if not issues:
        return []
    if runner.installed:
        listed = ask("api", f"repos/{repo}/actions/runners", "--jq", ".runners")
        runner.online = any(r["status"] == "online" for r in listed)
        runner.busy = any(r["busy"] for r in listed)
    runs = ask(
        "run", "list", "--repo", repo, "--event", "issues", "--limit", "50", "--json",
        "databaseId,displayTitle,status,conclusion,attempt,createdAt,startedAt,updatedAt")
    # GitHub skips the run when another label is added. Those say nothing about the build.
    runs = [r for r in runs if r["conclusion"] != "skipped"]

    problems = []
    for issue in issues:
        key = f"{repo}#{issue['number']}"
        labeled = minutes_since_accepted(repo, issue["number"])
        run = latest_run(issue["number"], runs, labeled)
        known = before.get(key, {})
        relabeled = known.get("relabeled", 0) if run is None else 0
        stuck = known.get("stuck", 0) + 1 if is_stuck(run, runner) else 0
        action, why = decide(run, runner, labeled, relabeled, stuck)
        after[key] = {"relabeled": relabeled + (action == "relabel"), "stuck": 0 if action == "requeue" else stuck}
        if action == "warn":
            problems.append(Problem(key, f"{issue['title']}: {why}", issue["url"]))
        elif action != "wait":
            log(f"{key}: {action}. {why}")
            act(action, why, repo, runner, issue, run)
    return problems


def main() -> int:
    FOLDER.mkdir(parents=True, exist_ok=True)
    remembered = FOLDER / "watchdog.json"
    before = json.loads(remembered.read_text()) if remembered.exists() else {}
    after, problems, failed = {}, [], False

    runners = local_runners()
    try:
        owner = command("gh", "api", "user", "--jq", ".login")
        apps = {r["nameWithOwner"] for r in ask(
            "repo", "list", owner, "--topic", "ios-factory", "--no-archived", "--limit", "500", "--json", "nameWithOwner")}
    except (RuntimeError, subprocess.TimeoutExpired) as error:
        log(f"Can't reach GitHub: {error}")
        apps, failed = set(), True
    for repo in sorted(apps | set(runners)) if not failed else []:
        try:
            problems += check(repo, runners.get(repo, Runner("", installed=False)), before, after)
        except (RuntimeError, subprocess.TimeoutExpired, KeyError, ValueError) as error:
            log(f"{repo}: {error}")
            failed = True

    # If GitHub couldn't be reached, nothing was learned, so keep what was known.
    remembered.write_text(json.dumps({**before, **after} if failed else after))
    status = {"checked": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "reachedGitHub": not failed,
              "problems": [asdict(p) for p in problems]}
    (FOLDER / "status.new").write_text(json.dumps(status))
    (FOLDER / "status.new").replace(FOLDER / "status.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
