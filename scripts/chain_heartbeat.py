"""Is the collection chain alive?

The collector runs in a chain: every run dispatches the next one, and a
schedule is the backstop that restarts the chain when it breaks. The
backstop used to dispatch a run of its own every half hour, and every one
of those runs dispatched a successor, so the chain forked: four runs
started at every ten minute boundary, one of them collected the window
and the other three were cancelled by the concurrency group. The series
was unaffected, because a window that is collected twice is de-duplicated
by the archive, but the minutes were spent four times over and the
repository was noisy.

The backstop now asks one question first: did the chain collect anything
recently? The collector writes the time of its last run into
``data/collector_state.json`` every cycle, and that file is committed with
the window, so the time of the last collection is the heartbeat of the
chain. If the heartbeat is fresh the backstop does nothing at all. If it
is stale the chain has stopped, and the backstop collects a window and
dispatches a successor, which restarts it.

The threshold is in minutes and is set above one cycle, so that a slow
cycle is not mistaken for a broken chain.

Usage:
    python scripts/chain_heartbeat.py --max-age-minutes 25
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "data", "collector_state.json")


def parse_time(value: str) -> datetime | None:
    """The time of the last run, as a moment in time."""
    if not value:
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def age_minutes(state_path: str, now: datetime) -> float | None:
    """How long ago the last collection was, in minutes."""
    if not os.path.exists(state_path):
        return None
    try:
        with open(state_path, "r", encoding="utf-8") as handle:
            state = json.load(handle)
    except (OSError, ValueError):
        return None
    moment = parse_time(str(state.get("last_run", "")))
    if moment is None:
        return None
    return (now - moment).total_seconds() / 60.0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--state",
        default=STATE,
        help="the collector state that carries the heartbeat",
    )
    parser.add_argument(
        "--max-age-minutes",
        type=float,
        default=25.0,
        help="how old the heartbeat may be before the chain counts as broken",
    )
    parser.add_argument(
        "--output",
        default=os.environ.get("GITHUB_OUTPUT"),
        help="the file the GitHub Actions output is written to",
    )
    args = parser.parse_args()

    now = datetime.now(timezone.utc)
    age = age_minutes(args.state, now)
    alive = age is not None and age <= args.max_age_minutes

    if age is None:
        reason = "the collector state carries no readable time"
    elif alive:
        reason = f"the last collection was {age:.1f} minutes ago"
    else:
        reason = f"the last collection was {age:.1f} minutes ago"

    print(f"alive={'true' if alive else 'false'}: {reason}")
    if args.output:
        with open(args.output, "a", encoding="utf-8") as handle:
            handle.write(f"alive={'true' if alive else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
