"""Run with: python3 -m unittest discover pipeline/tests"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from datetime import datetime, timedelta, timezone  # noqa: E402

from watchdog import Run, Runner, decide, latest_run  # noqa: E402


def run(status, conclusion="", attempt=1, lasted=5.0):
    return Run(1, status, conclusion, attempt, lasted)


def action(run, labeled=0.0, relabeled=0, stuck=1, **runner):
    return decide(run, Runner("x", installed=True, **runner), labeled, relabeled, stuck)[0]


class Decide(unittest.TestCase):
    def test_a_build_that_died_is_run_again_twice_then_given_up(self):
        for conclusion in ("failure", "timed_out", "startup_failure"):
            self.assertEqual(action(run("completed", conclusion, attempt=1)), "rerun")
            self.assertEqual(action(run("completed", conclusion, attempt=2)), "rerun")
            self.assertEqual(action(run("completed", conclusion, attempt=3)), "give up")

    def test_cancelling_on_purpose_is_respected(self):
        self.assertEqual(action(run("completed", "cancelled", lasted=40)), "wait")

    def test_a_build_github_dropped_after_a_day_in_the_queue_is_run_again(self):
        self.assertEqual(action(run("completed", "cancelled", lasted=24 * 60)), "rerun")

    def test_waiting_behind_another_build_is_normal(self):
        self.assertEqual(action(run("queued"), stuck=99, busy=True), "wait")

    def test_stuck_in_the_queue_while_the_mac_is_free(self):
        self.assertEqual(action(run("queued"), stuck=5), "wait")
        self.assertEqual(action(run("queued"), stuck=6), "requeue")
        self.assertEqual(action(run("queued", attempt=3), stuck=6), "warn")

    def test_a_lost_connection_restarts_the_runner_once_then_warns(self):
        seen = [action(run("queued"), stuck=n, online=False) for n in range(1, 7)]
        self.assertEqual(seen, ["wait", "restart", "wait", "wait", "warn", "warn"])

    def test_nothing_is_retried_while_paused(self):
        for state in (run("queued"), run("completed", "failure"), None):
            self.assertEqual(action(state, labeled=300, stuck=99, paused=True), "wait")

    def test_a_label_github_missed_is_added_again_twice(self):
        self.assertEqual(action(None, labeled=5), "wait")
        self.assertEqual(action(None, labeled=11), "relabel")
        self.assertEqual(action(None, labeled=11, relabeled=1), "relabel")
        self.assertEqual(action(None, labeled=11, relabeled=2), "give up")

    def test_running_and_finished_builds_are_left_alone(self):
        self.assertEqual(action(run("in_progress")), "wait")
        self.assertEqual(action(run("completed", "success")), "wait")


class LatestRun(unittest.TestCase):
    def listed(self, id, title, minutes_ago):
        stamp = (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"databaseId": id, "displayTitle": title, "status": "completed", "conclusion": "failure", "attempt": 1,
                "createdAt": stamp, "startedAt": stamp, "updatedAt": stamp}

    def test_a_failure_from_before_it_was_accepted_again_is_ignored(self):
        runs = [self.listed(1, "#6 All day", minutes_ago=60)]
        self.assertIsNone(latest_run(6, runs, labeled=2))
        self.assertEqual(latest_run(6, runs, labeled=61).id, 1)

    def test_issue_6_is_not_issue_60(self):
        self.assertIsNone(latest_run(6, [self.listed(1, "#60 Other", minutes_ago=1)], labeled=5))


if __name__ == "__main__":
    unittest.main()
