"""Tests for the audit of the removed constant-product term.

The `Check` page used to add a constant-product impact term to a measured
excess percentile. The term was removed on December 16, 2026, and the
documents say how wrong it was. These tests keep that claim pinned to the
evidence:

* the audit rebuilds from the old page in the repository history and from
  the committed curves, and matches the committed audit file;
* the pinned numbers are the audited numbers;
* the old page really did not list a USDG pool, so the documents have to
  say the USDG figure is a reconstruction rather than something a reader
  of the page could have seen;
* the documents quote the audited numbers, so a claim cannot drift away
  from the audit without a test failing.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "old_estimator_audit.py")
COMMITTED = os.path.join(ROOT, "data", "derived", "old_estimator_audit.json")
FINDINGS = os.path.join(ROOT, "docs", "planning", "FINDINGS.md")
DECISIONS = os.path.join(ROOT, "DECISIONS.md")
LIMITATIONS = os.path.join(ROOT, "docs", "limitations.md")
METHODOLOGY = os.path.join(ROOT, "METHODOLOGY.md")
CURVES_SCRIPT = os.path.join(ROOT, "scripts", "pool_buckets.py")
CURVES_TEST = os.path.join(ROOT, "tests", "test_pool_curves.py")


def read(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class OldEstimatorAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with open(COMMITTED, encoding="utf-8") as handle:
            cls.document = json.load(handle)

    def test_the_audit_rebuilds_from_the_old_page_and_the_curves(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = os.path.join(directory, "audit.json")
            proc = subprocess.run(
                [sys.executable, SCRIPT, "--output", output],
                cwd=ROOT,
                capture_output=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(read(output), read(COMMITTED))

    def test_the_audit_reads_the_old_page_out_of_the_history(self) -> None:
        self.assertEqual(self.document["old_page_commit"], "92451dc")
        self.assertEqual(self.document["old_page_path"], "app/app.js")
        self.assertEqual(self.document["old_page_copy"], "data/audit/old_page_app.js")
        self.assertIn("input.tradeSize", self.document["formula"])
        self.assertEqual(self.document["trade_usd"], 10_000.0)

    def test_the_frozen_copy_matches_the_history_when_it_is_there(self) -> None:
        """The frozen copy is what a shallow clone can read, so it has to be the real file."""
        proc = subprocess.run(
            ["git", "show", "92451dc:app/app.js"],
            capture_output=True,
            cwd=ROOT,
        )
        if proc.returncode != 0:
            self.skipTest("the checkout does not carry the history")
        with open(os.path.join(ROOT, "data", "audit", "old_page_app.js"), "rb") as handle:
            frozen = handle.read()
        self.assertEqual(frozen, proc.stdout)

    def test_the_pinned_numbers_are_the_audited_numbers(self) -> None:
        usdg = self.document["usdg_usdc_reconstruction"]
        self.assertAlmostEqual(usdg["impact_bps"], 193.3726, places=4)
        self.assertAlmostEqual(usdg["fee_bps"], 0.09, places=4)
        self.assertAlmostEqual(usdg["modelled_estimate_bps"], 193.4626, places=4)
        self.assertAlmostEqual(
            usdg["page_number_with_the_median_profile_bps"], 193.926, places=3
        )
        self.assertAlmostEqual(
            usdg["page_number_with_the_p99_profile_bps"], 200.4697, places=3
        )
        self.assertEqual(usdg["measured"]["n"], 144)
        self.assertAlmostEqual(usdg["measured"]["median_gross_bps"], 0.1051, places=4)
        self.assertAlmostEqual(usdg["measured"]["median_excess_bps"], 0.0151, places=4)
        self.assertAlmostEqual(
            usdg["factor_against_measured_median_gross"], 1840.7, places=1
        )
        self.assertAlmostEqual(
            usdg["factor_against_measured_median_excess"], 12812.1, places=1
        )
        self.assertAlmostEqual(
            usdg["impact_alone_against_measured_median_excess"], 12806.1, places=1
        )

    def test_the_old_page_did_not_list_a_usdg_pool(self) -> None:
        self.assertFalse(self.document["old_page_listed_usdg"])
        self.assertEqual(len(self.document["old_page_pools"]), 10)
        for pool in self.document["old_page_pools"]:
            self.assertNotIn("USDG", pool["pair"].upper())

    def test_the_defect_was_live_on_the_pools_the_page_did_list(self) -> None:
        pools = {
            pool["address"]: pool for pool in self.document["old_page_pools"]
        }
        usdc_usdt = pools["0xbe3ad6a5669dc0b8b12febc03608860c31e2eef6"]
        self.assertAlmostEqual(usdc_usdt["modelled_estimate_bps"], 241.747, places=3)
        self.assertEqual(usdc_usdt["measured"]["n"], 38)
        self.assertAlmostEqual(
            usdc_usdt["measured"]["median_excess_bps"], 0.0653, places=4
        )
        self.assertAlmostEqual(
            usdc_usdt["factor_against_measured_median_excess"], 3702.1, places=1
        )
        self.assertAlmostEqual(
            usdc_usdt["factor_against_measured_median_gross"], 226.9, places=1
        )

    def test_the_documents_quote_the_audited_numbers(self) -> None:
        findings = read(FINDINGS)
        for needle in (
            "193.4626",
            "193.3726",
            "0.1051",
            "0.0151",
            "1,841",
            "12,812",
            "12,806",
            "241.747",
            "3,702",
        ):
            self.assertIn(needle, findings, f"FINDINGS.md lost {needle}")
        self.assertIn("1,841", read(DECISIONS))
        self.assertIn("1,841", read(LIMITATIONS))
        self.assertIn("1,841", read(METHODOLOGY))
        self.assertIn("1,841", read(CURVES_SCRIPT))
        self.assertIn("1,841", read(CURVES_TEST))

    def test_the_documents_say_the_usdg_figure_is_a_reconstruction(self) -> None:
        findings = read(FINDINGS)
        self.assertIn("did not list the USDG", findings)
        self.assertIn("reconstruction", findings)

    def test_no_document_keeps_the_looser_wording(self) -> None:
        """The old wording claimed a factor against a number that does not divide into it."""
        for path in (FINDINGS, DECISIONS, LIMITATIONS, METHODOLOGY, CURVES_SCRIPT, CURVES_TEST):
            text = read(path)
            self.assertNotIn("about 1,840", text, f"{path} kept the loose figure")
            self.assertNotIn("193.47 basis points against 0.11", text, f"{path} kept the loose comparison")


if __name__ == "__main__":
    unittest.main()
