"""The collection workflow must have everything the collector reads.

The collection job checks out the repository sparsely, because the archive
is large and the job only adds to it. A sparse checkout that leaves out a
file the collector reads does not fail loudly: the file is simply absent,
and whatever depends on it quietly degrades. That happened once: the
profiles of the trader's output bound were not in the checkout, so the
bounds that the empirical profiles locate were decoded at load time but
not stored with the records, and the stored fields and the decoded fields
disagreed.

The check is here so that it cannot happen again silently.
"""

from __future__ import annotations

import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "collect.yml")

# Every file under data/ that the collector reads while it runs.
REQUIRED = (
    "/data/pools.json",
    "/data/venues.json",
    "/data/prices.json",
    "/data/collector_state.json",
    "/data/calldata_profiles.json",
)


def sparse_checkout_patterns() -> list[str]:
    with open(WORKFLOW, "r", encoding="utf-8") as handle:
        text = handle.read()
    match = re.search(
        r"sparse-checkout:\s*\|\n(?P<body>(?:\s{12}.*\n)+)", text
    )
    if match is None:
        return []
    return [
        line.strip()
        for line in match.group("body").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


class TestCollectionCheckout(unittest.TestCase):
    def test_the_workflow_has_a_sparse_checkout(self) -> None:
        self.assertTrue(
            sparse_checkout_patterns(),
            "the collection workflow does not declare a sparse checkout",
        )

    def test_every_file_the_collector_reads_is_in_the_checkout(self) -> None:
        patterns = sparse_checkout_patterns()
        for path in REQUIRED:
            with self.subTest(path=path):
                self.assertIn(
                    path,
                    patterns,
                    f"{path} is not in the sparse checkout of the collection "
                    "workflow, so the collector would run without it",
                )

    def test_the_checkout_does_not_pull_the_whole_archive(self) -> None:
        # The archive is the largest thing in the repository. The job adds
        # a window to it and never reads it, so the checkout must not
        # carry it.
        patterns = sparse_checkout_patterns()
        self.assertNotIn("/data/archive/", patterns)
        self.assertIn("/data/archive/index.json", patterns)


if __name__ == "__main__":
    unittest.main()
