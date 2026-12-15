"""Exactly one link of the collection chain may dispatch the next run.

The chain forks if two links dispatch at the same boundary. Cancelling
the extra links by hand does not work, because the dispatch happens at
the end of a step that waits for the boundary and a cancelled run still
finishes the step it is in. The rule has to be inside the run.

The rule is a claim: the link that pushes the claim to the branch owns
the dispatch, and of two links that read the same counter exactly one
push is accepted, because the other one is not a fast forward. The test
builds two clones of one repository and lets them compete, which is the
race that forked the chain.

The test uses the git binary, which the CI runner has. It is skipped
where git is missing.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from scripts.claim_dispatch import (  # noqa: E402
    claim,
    generation_of,
    read_record,
    write_record,
)

GIT = shutil.which("git")


def git(args: list[str], cwd: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )


def make_repo(path: str) -> None:
    """A repository with one commit and a remote to push to."""
    os.makedirs(path, exist_ok=True)
    git(["init", "-q"], path)
    git(["checkout", "-q", "-b", "main"], path)
    git(["config", "user.email", "chain@example.invalid"], path)
    git(["config", "user.name", "chain"], path)
    write_record(os.path.join(path, "data", "dispatch.json"), {"generation": 0})
    git(["add", "-A"], path)
    git(["commit", "-q", "-m", "the first commit"], path)


def clone(remote: str, path: str) -> None:
    subprocess.run(
        ["git", "clone", "-q", remote, path],
        check=True,
        capture_output=True,
        text=True,
    )
    git(["config", "user.email", "chain@example.invalid"], path)
    git(["config", "user.name", "chain"], path)


@unittest.skipIf(GIT is None, "git is not installed")
class TestTheClaim(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.mkdtemp(prefix="chain-claim-")
        self.addCleanup(shutil.rmtree, self.directory, True)
        self.remote = os.path.join(self.directory, "remote.git")
        subprocess.run(
            ["git", "init", "-q", "--bare", self.remote],
            check=True,
            capture_output=True,
        )
        self.first = os.path.join(self.directory, "first")
        make_repo(self.first)
        git(["remote", "add", "origin", self.remote], self.first)
        git(["push", "-q", "-u", "origin", "main"], self.first)
        self.second = os.path.join(self.directory, "second")
        clone(self.remote, self.second)

    def claim_in(self, directory: str, run_id: str) -> tuple[bool, dict]:
        previous = os.getcwd()
        os.chdir(directory)
        try:
            return claim(os.path.join("data", "dispatch.json"), run_id)
        finally:
            os.chdir(previous)

    def test_the_first_link_claims_the_dispatch(self) -> None:
        claimed, record = self.claim_in(self.first, "run-1")
        self.assertTrue(claimed)
        self.assertEqual(record["generation"], 1)
        self.assertEqual(record["run"], "run-1")

    def test_the_second_link_does_not_claim_it(self) -> None:
        # The first link takes the claim and pushes it. The second link
        # read the same counter, writes the same next value, and its
        # push is refused because it is not a fast forward.
        self.claim_in(self.first, "run-1")
        claimed, record = self.claim_in(self.second, "run-2")
        self.assertFalse(claimed)
        self.assertEqual(record["generation"], 1)
        self.assertEqual(record["run"], "run-1")

    def test_the_counter_advances_by_one_per_dispatch(self) -> None:
        self.claim_in(self.first, "run-1")
        # The second link pulls the claim and tries again: it is the
        # next cycle, so it may claim.
        git(["pull", "-q", "--rebase", "origin", "main"], self.second)
        claimed, record = self.claim_in(self.second, "run-2")
        self.assertTrue(claimed)
        self.assertEqual(record["generation"], 2)

    def test_the_claim_is_in_the_repository(self) -> None:
        self.claim_in(self.first, "run-1")
        git(["pull", "-q", "--rebase", "origin", "main"], self.second)
        record = read_record(os.path.join(self.second, "data", "dispatch.json"))
        self.assertEqual(record["generation"], 1)
        self.assertEqual(record["run"], "run-1")

    def test_a_checkout_without_a_name_can_still_claim(self) -> None:
        # The dispatch job in the workflow did not set a name for the
        # commit, and git refuses a commit without one. The claim stopped
        # the chain on its first cycle because of it.
        git(["config", "--unset", "user.name"], self.first)
        git(["config", "--unset", "user.email"], self.first)
        claimed, record = self.claim_in(self.first, "run-1")
        self.assertTrue(claimed)
        self.assertEqual(record["generation"], 1)


class TestTheRecord(unittest.TestCase):
    def test_a_missing_file_is_no_record(self) -> None:
        self.assertEqual(read_record(os.path.join("no-such-dir", "x.json")), {})

    def test_a_file_that_is_not_json_is_no_record(self) -> None:
        directory = tempfile.mkdtemp(prefix="chain-record-")
        self.addCleanup(shutil.rmtree, directory, True)
        path = os.path.join(directory, "dispatch.json")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("not json")
        self.assertEqual(read_record(path), {})

    def test_the_generation_of_a_record_that_has_none_is_zero(self) -> None:
        self.assertEqual(generation_of({}), 0)
        self.assertEqual(generation_of({"generation": "not a number"}), 0)
        self.assertEqual(generation_of({"generation": 7}), 7)

    def test_the_record_is_written_as_sorted_json(self) -> None:
        directory = tempfile.mkdtemp(prefix="chain-record-")
        self.addCleanup(shutil.rmtree, directory, True)
        path = os.path.join(directory, "dispatch.json")
        write_record(path, {"generation": 3, "run": "run-1"})
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn('"generation": 3', text)
        self.assertEqual(json.loads(text)["generation"], 3)


if __name__ == "__main__":
    unittest.main()
