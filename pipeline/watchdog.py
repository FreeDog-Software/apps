"""Catches builds that can't speak for themselves: ones that never started, or died along with the Mac.

Runs on the Mac every five minutes, set up by install-watchdog.sh. It looks at every accepted issue in the organization:

- the build broke down, or died with the Mac     -> run it again, waiting longer each time, for most of a day
- it's stuck in GitHub's queue with a free Mac  -> queue it again
- GitHub never noticed the label                -> add the label again
- a runner on this Mac has died                -> start it again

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
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

HOME = pathlib.Path.home()
FOLDER = HOME / "Library" / "Application Support" / "ios-factory"
RUNNERS = HOME / "actions-runner"
ORG = "FreeDog-Software"
TRIES = 3
# Minutes to wait before running a broken build again. Outages can last hours, so this covers about 15 of them.
# The first is long enough for GitHub's search to notice that an issue isn't accepted any more.
WAITS = (5, 30, 60, 120, 240, 480)
NEVER_NOTICED = 10  # minutes
# Counted in checks, not minutes, so time the Mac spends asleep doesn't count as being stuck.
STUCK_CHECKS = 6
OFFLINE_CHECKS = 2
RENEW_DAYS = 14
GAVE_UP_QUEUING = 23 * 60  # GitHub cancels a job that has waited 24 hours.


@dataclass
class Run:
    id: int
    status: str
    conclusion: str
    attempt: int
    lasted: float  # minutes from being queued to its last change
    idle: float = 0  # minutes since its last change


@dataclass
class Runner:
    """One runner on this Mac. The ones for apps are shared by the whole organization; the factory repo has its own."""
    name: str
    label: str
    serves: str  # The organization, or a single repo.
    paused: bool = False
    online: bool = True
    busy: bool = False


@dataclass
class Builders:
    """What could take an app's next build: the runners on this Mac, or GitHub's own Macs for a public app."""
    paused: bool = False
    online: bool = True
    busy: bool = False


def builders(repo: str, private: bool, runners: list[Runner], building: bool) -> Builders:
    """`building` is whether this app already has a build running. Each app builds one issue at a time."""
    if not private:
        return Builders(busy=building)
    serving = [r for r in runners if r.serves == repo] or [r for r in runners if r.serves == ORG]
    working = [r for r in serving if not r.paused]
    online = [r for r in working if r.online]
    return Builders(
        paused=not working, online=bool(online), busy=building or bool(online) and all(r.busy for r in online))


@dataclass
class Problem:
    id: str
    text: str
    url: str


def is_stuck(run: Run | None, on: Builders) -> bool:
    """Waiting, with nothing in its way that would explain it."""
    return run is not None and run.status not in ("in_progress", "completed") and not on.busy and not on.paused


def decide(run: Run | None, on: Builders, labeled: float, relabeled: int = 0, stuck: int = 0) -> tuple[str, str]:
    """What to do about one accepted issue: an action, and why.

    `labeled` is minutes since it was accepted, `relabeled` how often the label was added again, and `stuck` how many
    checks in a row it has been stuck, including this one.
    """
    if on.paused:
        return "wait", ""
    if run is None:
        if labeled < NEVER_NOTICED:
            return "wait", ""
        if relabeled < TRIES - 1:
            return "relabel", "GitHub never started a build."
        return "give up", f"GitHub didn't start a build, even after adding the label {TRIES} times."
    if is_stuck(run, on):
        if not on.online:
            if stuck == OFFLINE_CHECKS:
                return "restart", "The runners had lost their connection to GitHub."
            if stuck > OFFLINE_CHECKS * 2:
                return "warn", "This Mac's runners can't connect to GitHub, so builds are waiting."
            return "wait", ""
        if stuck < STUCK_CHECKS:
            return "wait", ""
        if run.attempt <= len(WAITS):
            return "requeue", "It was stuck in GitHub's queue."
        return "warn", "GitHub isn't handing out builds. This one will start by itself once GitHub recovers."
    if run.status != "completed" or run.conclusion == "success":
        return "wait", ""
    if run.conclusion == "cancelled" and run.lasted < GAVE_UP_QUEUING:
        return "wait", ""  # Someone cancelled it on purpose.
    if run.attempt > len(WAITS):
        return "give up", f"The factory broke down {run.attempt} times while building this, over most of a day."
    if run.idle < WAITS[run.attempt - 1]:
        return "wait", ""
    return "rerun", "The build broke down."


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


def local_runners() -> list[Runner]:
    """The runners on this Mac. Starts any that have died, but leaves paused ones alone."""
    found = []
    for settings in sorted(RUNNERS.glob("*/.runner")):
        known = json.loads(settings.read_text(encoding="utf-8-sig"))
        service = pathlib.Path((settings.parent / ".service").read_text().strip())
        label = plistlib.loads(service.read_bytes())["Label"]
        listed = subprocess.run(["launchctl", "list", label], capture_output=True, text=True)
        runner = Runner(
            known["agentName"], label, known["gitHubUrl"].split("github.com/")[1].strip("/"),
            paused=listed.returncode != 0)
        if not runner.paused and '"PID"' not in listed.stdout:
            log(f"{runner.name} had died, starting it again")
            restart(runner)
        found.append(runner)
    return found


def look_up(runners: list[Runner]) -> None:
    """Fills in what GitHub sees: whether each runner is connected, and whether it's building."""
    for serves in {r.serves for r in runners}:
        path = f"repos/{serves}" if "/" in serves else f"orgs/{serves}"
        listed = {r["name"]: r for r in ask("api", f"{path}/actions/runners?per_page=100", "--jq", ".runners")}
        for runner in runners:
            if runner.serves == serves:
                seen = listed.get(runner.name, {"status": "offline", "busy": False})
                runner.online, runner.busy = seen["status"] == "online", seen["busy"]


def latest_run(number: int, runs: list[dict], labeled: float) -> Run | None:
    """The newest run for this issue since it was last accepted. Older ones belong to an earlier try."""
    for found in runs:
        if re.match(rf"#{number}\b", found["displayTitle"]) and minutes_since(found["createdAt"]) < labeled + 1:
            idle = minutes_since(found["updatedAt"])
            lasted = minutes_since(found["startedAt"] or found["createdAt"]) - idle
            return Run(found["databaseId"], found["status"], found["conclusion"], found["attempt"], lasted, idle)
    return None


def minutes_since_accepted(repo: str, number: int) -> float:
    stamps = ask(
        "api", "--paginate", f"repos/{repo}/issues/{number}/events", "--jq",
        '[.[] | select(.event == "labeled" and .label.name == "accepted") | .created_at]')
    return minutes_since(stamps[-1]) if stamps else 0


def alert(repo: str, number: int, text: str) -> None:
    """Goes through a workflow because GitHub doesn't notify people about their own comments."""
    command("gh", "workflow", "run", "alert.yml", "--repo", repo, "-f", f"issue={number}", "-f", f"message={text}")


def expiring_token() -> list[Problem]:
    """Warns before the Copilot token runs out, since every build would fail from then on."""
    try:
        token = command("security", "find-generic-password", "-s", "factory-copilot-token", "-w")
        request = urllib.request.Request("https://api.github.com/user", headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(request, timeout=20) as answer:
            expires = (answer.headers.get("github-authentication-token-expiration") or "")[:10]
        left = (datetime.strptime(expires, "%Y-%m-%d") - datetime.now()).days
    except (RuntimeError, OSError, ValueError):
        return []  # Not saved on this Mac, no connection, or it never expires.
    if left > RENEW_DAYS:
        return []
    return [Problem(
        f"token {expires}", f"The Copilot token expires on {expires}. The factory repo's README says how to renew it.",
        f"https://github.com/{ORG}/factory#copilot")]


def log(text: str) -> None:
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {text}", flush=True)


def restart(runner: Runner) -> None:
    command("launchctl", "kickstart", "-k", f"gui/{command('id', '-u')}/{runner.label}")


def act(action: str, why: str, repo: str, runners: list[Runner], issue: dict, run: Run | None) -> None:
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
        for runner in runners:
            if not runner.paused and not runner.online:
                restart(runner)
    elif action == "relabel":
        command("gh", "issue", "edit", number, "--repo", repo, "--remove-label", "accepted")
        command("gh", "issue", "edit", number, "--repo", repo, "--add-label", "accepted")
    elif action == "give up":
        command(
            "gh", "issue", "edit", number, "--repo", repo, "--add-label", "needs-you", "--remove-label",
            "accepted,building")
        alert(repo, issue["number"], f"{why} To try again, add the `accepted` label.")


def check(repo: str, issues: list[dict], runners: list[Runner], before: dict, after: dict) -> list[Problem]:
    runs = ask(
        "run", "list", "--repo", repo, "--event", "issues", "--limit", "100", "--json",
        "databaseId,displayTitle,status,conclusion,attempt,createdAt,startedAt,updatedAt")
    # GitHub skips the run when another label is added. Those say nothing about the build.
    runs = [r for r in runs if r["conclusion"] != "skipped"]
    private = ask("repo", "view", repo, "--json", "isPrivate")["isPrivate"]
    on = builders(repo, private, runners, building=any(r["status"] == "in_progress" for r in runs))

    problems = []
    for issue in issues:
        key = f"{repo}#{issue['number']}"
        labeled = minutes_since_accepted(repo, issue["number"])
        run = latest_run(issue["number"], runs, labeled)
        known = before.get(key, {})
        relabeled = known.get("relabeled", 0) if run is None else 0
        stuck = known.get("stuck", 0) + 1 if is_stuck(run, on) else 0
        action, why = decide(run, on, labeled, relabeled, stuck)
        after[key] = {"relabeled": relabeled + (action == "relabel"), "stuck": 0 if action == "requeue" else stuck}
        if action == "warn":
            problems.append(Problem(key, f"{issue['title']}: {why}", issue["url"]))
        elif action != "wait":
            log(f"{key}: {action}. {why}")
            act(action, why, repo, runners, issue, run)
    return problems


def main() -> int:
    FOLDER.mkdir(parents=True, exist_ok=True)
    remembered = FOLDER / "watchdog.json"
    before = json.loads(remembered.read_text()) if remembered.exists() else {}
    after, problems, failed = {}, [], False

    runners = local_runners()
    waiting: dict[str, list[dict]] = {}
    try:
        # One search covers every app, however many there are.
        for issue in ask(
                "search", "issues", "--owner", ORG, "--label", "accepted", "--state", "open", "--limit", "200", "--json",
                "number,title,url,repository"):
            waiting.setdefault(issue["repository"]["nameWithOwner"], []).append(issue)
        if waiting:
            look_up(runners)
    except (RuntimeError, subprocess.TimeoutExpired, ValueError) as error:
        log(f"Can't reach GitHub: {error}")
        waiting, failed = {}, True
    for repo, issues in sorted(waiting.items()):
        try:
            problems += check(repo, issues, runners, before, after)
        except (RuntimeError, subprocess.TimeoutExpired, KeyError, ValueError) as error:
            log(f"{repo}: {error}")
            failed = True

    problems += expiring_token()
    # If GitHub couldn't be reached, nothing was learned, so keep what was known.
    remembered.write_text(json.dumps({**before, **after} if failed else after))
    status = {"checked": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "reachedGitHub": not failed,
              "problems": [asdict(p) for p in problems]}
    (FOLDER / "status.new").write_text(json.dumps(status))
    (FOLDER / "status.new").replace(FOLDER / "status.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
