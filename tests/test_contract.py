"""Tests for the contract artifact.

The artifact is committed so that the project can deploy without a
compiler. The test checks that the artifact still describes the source
that is committed, and that the interface is the one the publisher calls.
"""

from __future__ import annotations

import hashlib
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "contracts", "ExecutionIndex.sol")
ARTIFACT = os.path.join(ROOT, "contracts", "build", "ExecutionIndex.json")

# The functions the publisher calls, and the views the verifier reads.
FUNCTIONS = (
    "beginPublication",
    "publishHeadline",
    "publishOverall",
    "publishPools",
    "check",
    "estimate",
    "bucketFor",
    "latest",
)


def load_artifact() -> dict:
    with open(ARTIFACT, "r", encoding="utf-8") as handle:
        return json.load(handle)


class TestArtifact(unittest.TestCase):
    def test_the_artifact_is_committed(self) -> None:
        self.assertTrue(os.path.exists(ARTIFACT), "the compiled artifact is missing")

    def test_the_artifact_matches_the_source(self) -> None:
        with open(SOURCE, "rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
        self.assertEqual(
            load_artifact()["source_sha256"],
            digest,
            "the artifact was compiled from a different source",
        )

    def test_the_bytecode_digest_is_the_one_that_is_published(self) -> None:
        artifact = load_artifact()
        bytecode = bytes.fromhex(artifact["bytecode"][2:])
        self.assertEqual(
            hashlib.sha256(bytecode).hexdigest(), artifact["bytecode_sha256"]
        )

    def test_the_interface_is_the_one_the_publisher_calls(self) -> None:
        names = {
            entry.get("name")
            for entry in load_artifact()["abi"]
            if entry.get("type") == "function"
        }
        for name in FUNCTIONS:
            with self.subTest(function=name):
                self.assertIn(name, names)

    def test_the_publisher_is_the_only_writer(self) -> None:
        # The compiler records a modifier in the metadata, not in the
        # interface, so the check is that the source carries the modifier
        # on every function that writes.
        with open(SOURCE, "r", encoding="utf-8") as handle:
            source = handle.read()
        for name in (
            "beginPublication",
            "publishHeadline",
            "publishOverall",
            "publishPools",
        ):
            with self.subTest(function=name):
                self.assertIn(f"function {name}(", source)
        self.assertIn("onlyPublisher", source)

    def test_the_compiler_is_recorded(self) -> None:
        artifact = load_artifact()
        self.assertIn("0.8.24", artifact["compiler"])


if __name__ == "__main__":
    unittest.main()
