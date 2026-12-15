"""The heartbeat of the collection chain.

The collector writes the time of its last run into the state file every
cycle, and the state file is committed with the window. The time of the
last collection is therefore the heartbeat of the chain, and the
backstop reads it to decide whether the chain needs restarting.

The test covers the cases that decide: a fresh heartbeat means the chain
is alive, a stale one means it is broken, and a state file that cannot
be read means there is nothing to rely on.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from scripts.chain_heartbeat import age_minutes, parse_time  # noqa: E402


class TestTheHeartbeat(unittest.TestCase):
    def write_state(self, last_run: str | None) -> str:
        handle = tempfile.NamedTemporaryFile(
            "w", suffix=".json", delete=False, encoding="utf-8"
        )
        with handle:
            if last_run is None:
                handle.write("{}")
            else:
                json.dump({"last_run": last_run}, handle)
        return handle.name

    def test_a_fresh_heartbeat_is_alive(self) -> None:
        now = datetime.now(timezone.utc)
        path = self.write_state((now - timedelta(minutes=2)).isoformat())
        age = age_minutes(path, now)
        self.assertIsNotNone(age)
        self.assertLess(age, 25)

    def test_a_stale_heartbeat_is_not(self) -> None:
        now = datetime.now(timezone.utc)
        path = self.write_state((now - timedelta(minutes=40)).isoformat())
        age = age_minutes(path, now)
        self.assertIsNotNone(age)
        self.assertGreater(age, 25)

    def test_a_missing_state_is_no_heartbeat(self) -> None:
        now = datetime.now(timezone.utc)
        self.assertIsNone(age_minutes(os.path.join(ROOT, "no-such-state.json"), now))

    def test_a_state_without_a_time_is_no_heartbeat(self) -> None:
        now = datetime.now(timezone.utc)
        path = self.write_state(None)
        self.assertIsNone(age_minutes(path, now))

    def test_the_time_is_read_in_utc(self) -> None:
        moment = parse_time("2026-12-15T18:31:20.674773+00:00")
        self.assertIsNotNone(moment)
        self.assertEqual(moment.tzinfo.utcoffset(moment), timedelta(0))

    def test_a_time_in_utc_is_read_as_utc(self) -> None:
        moment = parse_time("2026-12-15T18:31:20Z")
        self.assertIsNotNone(moment)
        self.assertEqual(moment.tzinfo.utcoffset(moment), timedelta(0))

    def test_a_time_without_a_zone_is_read_as_utc(self) -> None:
        moment = parse_time("2026-12-15T18:31:20")
        self.assertIsNotNone(moment)
        self.assertEqual(moment.tzinfo.utcoffset(moment), timedelta(0))

    def test_a_time_that_is_not_a_time_is_refused(self) -> None:
        self.assertIsNone(parse_time("not a time"))
        self.assertIsNone(parse_time(""))


if __name__ == "__main__":
    unittest.main()
