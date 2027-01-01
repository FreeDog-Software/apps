"""Run with: python3 -m unittest discover pipeline/tests"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from datetime import datetime, timedelta, timezone  # noqa: E402

from watchdog import ORG, Builders, Run, Runner, builders, decide, latest_run  # noqa: E402


def run(status, conclusion="", attempt=1, lasted=5.0, idle=0.0):
    return Run(1, status, conclusion, attempt, lasted, idle)


def action(run, labeled=0.0, relabeled=0, stuck=1, **on):
    return decide(run, Builders(**on), labeled, relabeled, stuck)[0]


class Decide(unittest.TestCase):
    def test_a_build_that_broke_down_is_run_again_after_longer_and_longer_waits(self):
        for conclusion in ("failure", "timed_out", "startup_failure"):
            self.assertEqual(action(run("completed", conclusion, attempt=1)), "wait")
            self.assertEqual(action(run("completed", conclusion, attempt=1, idle=5)), "rerun")
            self.assertEqual(action(run("completed", conclusion, attempt=2, idle=29)), "wait")
            self.assertEqual(action(run("completed", conclusion, attempt=2, idle=30)), "rerun")
            self.assertEqual(action(run("completed", conclusion, attempt=6, idle=479)), "wait")
            self.assertEqual(action(run("completed", conclusion, attempt=6, idle=480)), "rerun")
            self.assertEqual(action(run("completed", conclusion, attempt=7)), "give up")

    def test_cancelling_on_purpose_is_respected(self):
        self.assertEqual(action(run("completed", "cancelled", lasted=40)), "wait")

    def test_a_build_github_dropped_after_a_day_in_the_queue_is_run_again(self):
        self.assertEqual(action(run("completed", "cancelled", lasted=24 * 60, idle=5)), "rerun")

    def test_waiting_behind_another_build_is_normal(self):
        self.assertEqual(action(run("queued"), stuck=99, busy=True), "wait")

    def test_stuck_in_the_queue_while_the_mac_is_free(self):
        self.assertEqual(action(run("queued"), stuck=5), "wait")
        self.assertEqual(action(run("queued"), stuck=6), "requeue")
        self.assertEqual(action(run("queued", attempt=7), stuck=6), "warn")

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


class WhoCanBuild(unittest.TestCase):
    app = f"{ORG}/app"

    def pool(self, *states):
        return [Runner(f"apps-{i}", "x", ORG, **state) for i, state in enumerate(states)]

    def test_one_free_runner_means_nothing_is_in_the_way(self):
        self.assertFalse(builders(self.app, True, self.pool({"busy": True}, {}), building=False).busy)

    def test_all_busy_or_the_app_already_building_is_normal_waiting(self):
        self.assertTrue(builders(self.app, True, self.pool({"busy": True}, {"busy": True}), building=False).busy)
        self.assertTrue(builders(self.app, True, self.pool({}, {}), building=True).busy)

    def test_paused_only_when_every_runner_is(self):
        self.assertFalse(builders(self.app, True, self.pool({"paused": True}, {}), building=False).paused)
        self.assertTrue(builders(self.app, True, self.pool({"paused": True}, {"paused": True}), building=False).paused)

    def test_an_offline_runner_does_not_count_as_free(self):
        on = builders(self.app, True, self.pool({"busy": True}, {"online": False}), building=False)
        self.assertTrue(on.online and on.busy)

    def test_the_factory_repo_only_uses_its_own_runner(self):
        own = Runner("factory", "x", f"{ORG}/factory", busy=True)
        self.assertTrue(builders(f"{ORG}/factory", True, [*self.pool({}), own], building=False).busy)
        self.assertFalse(builders(self.app, True, [*self.pool({}), own], building=False).busy)

    def test_public_apps_do_not_depend_on_this_mac(self):
        self.assertEqual(builders(self.app, False, self.pool({"paused": True}), building=False), Builders())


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
