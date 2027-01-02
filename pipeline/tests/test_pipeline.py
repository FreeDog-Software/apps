"""Runs the whole loop against a real git repo, with the models and GitHub faked.

Run with: python3 -m unittest discover pipeline/tests
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

os.environ.update(
    GITHUB_REPOSITORY="org/app", FACTORY_OWNER="owner", ISSUE="7", GITHUB_TOKEN="job-token", COPILOT_TOKEN="copilot-token",
    GITHUB_SERVER_URL="https://github.com", GITHUB_RUN_ID="1", BUILDER_MODEL="first", REVIEWER_MODEL="second",
    RUNNER_TEMP=tempfile.mkdtemp())
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import common  # noqa: E402
import pipeline  # noqa: E402

CLEAN = {"summary": "It works.", "serious": [], "minor": [], "older": []}


def found(serious=(), minor=(), older=()):
    return {**CLEAN, "serious": list(serious), "minor": list(minor), "older": list(older)}


class Loop(unittest.TestCase):
    def setUp(self):
        self.folder = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        self.addCleanup(os.chdir, os.getcwd())
        self.git("init", "--quiet", "--bare", "--initial-branch", "main", "remote", at=self.folder)
        self.git("clone", "--quiet", "remote", "app", at=self.folder)
        self.app = self.folder / "app"
        self.write("story.txt", "one\n")
        self.commit_to_main("Start")
        os.chdir(self.app)

        self.reviews = []         # What each review finds, in order. After that, nothing.
        self.checks = []          # Whether each run of the checks passes, in order. After that, yes.
        self.pictures_work = True
        self.build = lambda prompt: self.write("new.txt", "built\n")
        self.calls = []           # (model, "build" or "review", prompt)
        self.issues = []          # Open `polish` issues.
        self.sent = []            # Everything told to GitHub.
        self.merged = None
        pipeline.progress = pipeline.Progress()
        pipeline.AGAIN = False
        for name in ("copilot", "gh", "gh_once", "watch"):
            self.replace(pipeline, name, getattr(self, name))
        self.replace(common, "gh", self.gh)
        self.replace(common, "gh_once", self.gh_once)
        self.replace(common.Status, "add", lambda status, text: self.sent.append(("status", text)))
        self.replace(common.Status, "begin", lambda status, text: None)
        self.replace(common.time, "sleep", lambda seconds: None)
        self.replace(common, "stay_awake", lambda: None)

    # Helpers

    def replace(self, owner, name, value):
        self.addCleanup(setattr, owner, name, getattr(owner, name))
        setattr(owner, name, value)

    def git(self, *args, at=None):
        return subprocess.run(
            ["git", *args], cwd=at or self.app, env=common.isolated, check=True, capture_output=True, text=True).stdout.strip()

    def write(self, name, text):
        (self.app / name).parent.mkdir(parents=True, exist_ok=True)
        (self.app / name).write_text(text)

    def commit_to_main(self, message):
        self.git("add", "--all")
        self.git("commit", "--quiet", "--message", message)
        self.git("push", "--quiet", "origin", "HEAD:main")

    def someone_else_changes(self, name, text):
        other = self.folder / "other"
        if not other.exists():
            self.git("clone", "--quiet", "remote", "other", at=self.folder)
        (other / name).write_text(text)
        self.git("add", "--all", at=other)
        self.git("commit", "--quiet", "--message", "Meanwhile", at=other)
        self.git("push", "--quiet", "origin", "HEAD:main", at=other)

    def copilot(self, prompt, model, *permissions, minutes=90):
        if "--allow-all-tools" in permissions:
            self.calls.append((model, "build", prompt))
            return self.build(prompt) or "Did it."
        self.calls.append((model, "review", prompt))
        return "VERDICT: " + json.dumps(self.reviews.pop(0) if self.reviews else CLEAN)

    def watch(self, command, minutes, env, hide=None):
        if command == ["scripts/readme-screens"]:
            self.write("docs/screens-light.png", "new picture\n")
            return (0, "") if self.pictures_work else (1, "")
        return (0, "") if not self.checks or self.checks.pop(0) else (1, "testSomething failed")

    def gh_once(self, *args, stdin=None, check=True):
        self.sent.append((" ".join(args), stdin))
        command = args[:2]
        if command == ("issue", "view"):
            return json.dumps({"title": "Do it", "body": "Please.", "comments": [], "state": "OPEN"})
        if command == ("issue", "list"):
            return json.dumps(self.issues)
        if command == ("pr", "list"):
            return "[]"
        if command == ("pr", "create"):
            return "https://github.com/org/app/pull/8"
        if command == ("pr", "merge"):
            self.merged = self.git("show", "--stat", "--format=%P %s", "HEAD")
        if command == ("issue", "create"):
            return "https://github.com/org/app/issues/9"
        return ""

    def gh(self, *args, stdin=None):
        return self.gh_once(*args, stdin=stdin)

    def told(self, text):
        return [f"{a} {b}" for a, b in self.sent if text in f"{a} {b}"]

    def go(self):
        return common.attend_to_issue("Building.", pipeline.build, saved=pipeline.keep_work)

    def builders(self):
        return [model for model, job, _ in self.calls if job == "build"]

    # What's ordinary

    def test_a_clean_change_merges_as_one_commit_on_main(self):
        self.assertEqual(self.go(), 0)
        self.assertIn("new.txt", self.merged)
        self.assertEqual(self.merged.split()[0], self.git("rev-parse", "origin/main"))

    def test_small_problems_get_one_round_and_then_wait_in_the_polish_issue(self):
        self.reviews = [found(minor=["a"]), found(minor=["b"], older=["c"])]
        self.assertEqual(self.go(), 0)
        self.assertTrue(self.merged)
        self.assertEqual(len(self.builders()), 2)
        created = self.told("issue create")[0]
        self.assertIn("- b (#7)\n- c (#7)", created)
        self.assertFalse(self.told("needs-you --remove-label accepted"))

    def test_leftovers_join_an_open_polish_issue_unless_its_being_built(self):
        self.reviews = [found(older=["new one"])]
        self.issues = [
            {"number": 3, "url": "u3", "body": "- x", "labels": [{"name": "polish"}, {"name": "accepted"}]},
            {"number": 4, "url": "u4", "body": "- y", "labels": [{"name": "polish"}]}]
        self.go()
        self.assertIn("- y\n- new one (#7)", self.told("issue edit 4")[0])
        self.assertIn("- x\n- y", self.calls[1][2])

    def test_more_than_four_rounds_is_fine_and_the_models_swap(self):
        self.reviews = [found(serious=[f"problem {n}"]) for n in range(1, 7)]
        self.assertEqual(self.go(), 0)
        self.assertTrue(self.merged)
        self.assertEqual(self.builders(), ["first"] * 4 + ["second"] * 3)
        self.assertEqual([m for m, job, _ in self.calls if job == "review"], ["second"] * 4 + ["first"] * 3)
        self.assertIn("taking over", self.calls[8][2])

    def test_later_reviews_look_at_what_changed(self):
        self.reviews = [found(serious=["a"])]
        self.go()
        first, second = [prompt for _, job, prompt in self.calls if job == "review"]
        self.assertIn("Be thorough", first)
        self.assertNotIn("Be thorough", second)
        self.assertIn("Did it.", second)

    def test_the_builder_sees_what_every_round_found(self):
        self.reviews = [found(serious=["lost the word on"]), found(serious=["lost it again"])]
        self.go()
        last = [prompt for _, job, prompt in self.calls if job == "build"][-1]
        self.assertIn("lost the word on", last)
        self.assertIn("lost it again", last)

    def test_a_check_that_fails_once_is_just_run_again(self):
        self.checks = [False, True]
        self.assertEqual(self.go(), 0)
        self.assertEqual(len(self.builders()), 1)

    def test_failing_checks_go_back_to_the_builder(self):
        self.checks = [False, False, True]
        self.assertEqual(self.go(), 0)
        self.assertIn("testSomething failed", self.calls[1][2])

    def test_workflow_changes_are_undone_and_the_rest_goes_ahead(self):
        self.write(".github/workflows/old.yml", "original\n")
        self.commit_to_main("Workflow")

        def build(prompt):
            self.write("new.txt", "built\n")
            self.write(".github/workflows/old.yml", "changed\n")
            self.write(".github/workflows/added.yml", "added\n")
        self.build = build
        self.assertEqual(self.go(), 0)
        self.assertIn("new.txt", self.merged)
        self.assertNotIn("yml", self.merged)

    # The README's pictures

    def test_the_readme_gets_the_latest_pictures(self):
        self.write("scripts/readme-screens", "")
        self.commit_to_main("Script")
        self.assertEqual(self.go(), 0)
        self.assertIn("docs/screens-light.png", self.merged)

    def test_an_app_without_the_script_merges_as_before(self):
        self.assertEqual(self.go(), 0)
        self.assertNotIn("docs/", self.merged)

    def test_pictures_that_fail_dont_stop_the_merge_or_replace_the_old_ones(self):
        self.write("scripts/readme-screens", "")
        self.write("docs/screens-light.png", "old picture\n")
        self.commit_to_main("Script")
        self.pictures_work = False
        self.assertEqual(self.go(), 0)
        self.assertIn("new.txt", self.merged)
        self.assertNotIn("docs/", self.merged)
        self.assertEqual(self.git("show", "HEAD:docs/screens-light.png"), "old picture")

    # When the app changes in the meantime

    def test_a_change_elsewhere_is_combined_without_another_round(self):
        def build(prompt):
            self.write("new.txt", "built\n")
            self.someone_else_changes("other.txt", "theirs\n")
        self.build = build
        self.assertEqual(self.go(), 0)
        self.assertEqual(len(self.builders()), 1)
        self.assertEqual(self.merged.split()[0], self.git("rev-parse", "origin/main"))
        self.assertTrue((self.app / "other.txt").exists())

    def test_a_clash_goes_to_the_builder_with_nothing_lost(self):
        def build(prompt):
            if "conflict markers" in prompt:
                self.assertIn("<<<<<<<", (self.app / "story.txt").read_text())
                self.write("story.txt", "ours and theirs\n")
            else:
                self.write("story.txt", "ours\n")
                self.write("new.txt", "built\n")
                self.someone_else_changes("story.txt", "theirs\n")
        self.build = build
        self.assertEqual(self.go(), 0)
        self.assertEqual((self.app / "story.txt").read_text(), "ours and theirs\n")
        self.assertIn("new.txt", self.merged)

    # Breakdowns

    def test_a_breakdown_carries_on_without_building_again(self):
        original, left = self.copilot, [1]

        def flaky(prompt, model, *permissions, minutes=90):
            if "--allow-all-tools" not in permissions and left:
                left.pop()
                raise RuntimeError("Copilot stopped with an error")
            return original(prompt, model, *permissions)
        pipeline.copilot = flaky
        self.assertEqual(self.go(), 0)
        self.assertEqual(len(self.builders()), 1)

    def test_a_long_breakdown_stays_accepted_and_the_next_job_carries_on(self):
        self.reviews = [found(serious=["first finding"])]
        original = self.copilot

        def broken(prompt, model, *permissions, minutes=90):
            if "first finding" in prompt:
                raise RuntimeError("Copilot is down")
            return original(prompt, model, *permissions)
        pipeline.copilot = broken
        self.assertEqual(self.go(), 1)
        self.assertFalse(self.told("--remove-label accepted"))
        self.assertTrue(self.told("try again later by itself"))

        # A new job: a fresh checkout, and nothing remembered but what was saved.
        shutil.rmtree(self.app)
        self.git("clone", "--quiet", "remote", "app", at=self.folder)
        os.chdir(self.app)
        pipeline.progress, pipeline.AGAIN, pipeline.copilot = pipeline.Progress(), True, original
        self.calls.clear()
        self.assertEqual(self.go(), 0)
        self.assertEqual(self.builders(), [])
        self.assertEqual(pipeline.progress.rounds, 1)
        self.assertIn("first finding", self.calls[0][2])
        self.assertIn("Be thorough", self.calls[0][2])
        self.assertIn("new.txt", self.merged)

    # When the owner is needed

    def test_a_question_stops_and_asks(self):
        self.build = lambda prompt: "Hm.\n\nQUESTION: Should old entries be deleted?"
        self.assertEqual(self.go(), 1)
        self.assertIn("@owner", self.told("Should old entries be deleted?")[0])
        self.assertTrue(self.told("--add-label needs-you --remove-label accepted"))

    def test_something_already_done_is_closed(self):
        self.build = lambda prompt: "**ALREADY DONE:** It's in Settings."
        self.assertEqual(self.go(), 0)
        self.assertTrue(self.told("issue close 7"))

    def test_serious_problems_after_every_round_are_never_merged(self):
        self.reviews = [found(serious=["data loss"])] * 50
        self.assertEqual(self.go(), 1)
        self.assertIsNone(self.merged)
        self.assertEqual(len([1 for _, job, _ in self.calls if job == "review"]), pipeline.ROUNDS)
        self.assertTrue(self.told("factory/issue-7"))

    def test_accepting_it_again_starts_a_new_count_but_keeps_what_was_learned(self):
        self.reviews = [found(serious=["data loss"])] * pipeline.ROUNDS
        self.go()
        pipeline.progress = pipeline.Progress()
        self.calls.clear()
        self.assertEqual(self.go(), 0)
        self.assertIn("data loss", self.calls[0][2])
        self.assertEqual(pipeline.progress.rounds, 0)


if __name__ == "__main__":
    unittest.main()
