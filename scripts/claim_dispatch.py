"""Claim the right to dispatch the next collection.

The collector runs in a chain: every run dispatches the next one at the
next ten minute boundary, and a schedule is the backstop that restarts
the chain when it breaks. The chain was forked once: every scheduled run
dispatched a successor, every successor dispatched another one, and four
lines collected the same blocks at every boundary. The series was not
wrong, because a window that is collected twice is de-duplicated by the
archive, but the minutes were spent four times over and the history was
noisy.

Cancelling the extra lines by hand does not work, because the dispatch
of a run happens at the end of a step that waits for the boundary, and a
cancelled run still finishes the step it is in. The fix has to be in the
run itself, and it has to be a rule that exactly one link of the chain
can satisfy.

The rule is this: the dispatch is claimed by a commit, and only one
claim can land. The claim is a counter in `data/dispatch.json`, and the
counter is pushed to the branch. A push is the compare and swap: of two
links that read the same counter and write the same next value, exactly
one push is accepted, because the other one is not a fast forward. The
link whose push is rejected pulls, reads the counter again, sees that
another link has claimed the dispatch, and does not dispatch.

The counter is published with every cycle, so the history of the chain
is in the repository rather than in the Actions tab.

Usage:
    python scripts/claim_dispatch.py
    python scripts/claim_dispatch.py --file data/dispatch.json
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

DEFAULT_FILE = os.path.join("data", "dispatch.json")


def git(args: list[str], check: bool = True) -> subprocess.CompletedProcess:
    """Run a git command and return its result."""
    return subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        check=check,
    )


def ensure_identity() -> None:
    """A name for the commit, if the checkout does not have one.

    The collection job sets the identity before it commits its window.
    The dispatch job did not, and a commit without a name is refused by
    git, which stopped the chain on the first cycle of the claim. The
    identity is only set when it is missing, so a checkout that has one
    keeps it.
    """
    for key, value in (
        ("user.name", "execution-index-bot"),
        ("user.email", "bot@users.noreply.github.com"),
    ):
        existing = git(["config", key], check=False)
        if existing.returncode != 0 or not existing.stdout.strip():
            git(["config", key, value])


def read_record(path: str) -> dict:
    """The claim record, or an empty one when it is not there yet."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            record = json.load(handle)
    except (OSError, ValueError):
        return {}
    if not isinstance(record, dict):
        return {}
    return record


def generation_of(record: dict) -> int:
    """The number of dispatches that have been claimed."""
    try:
        return int(record.get("generation", 0))
    except (TypeError, ValueError):
        return 0


def write_record(path: str, record: dict) -> None:
    """Write the claim record."""
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(record, handle, indent=2, sort_keys=True)
        handle.write("\n")


def claim(
    path: str,
    run_id: str,
    attempts: int = 4,
    branch: str = "main",
) -> tuple[bool, dict]:
    """Claim the dispatch, or report that another link claimed it."""
    base = generation_of(read_record(path))
    ensure_identity()
    for _ in range(max(1, attempts)):
        record = {
            "generation": base + 1,
            "claimed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "run": run_id,
        }
        write_record(path, record)
        git(["add", path])
        git(["commit", "-m", f"chain: claim the dispatch of window {base + 1}"])
        push = git(["push", "origin", f"HEAD:{branch}"], check=False)
        if push.returncode == 0:
            return True, record
        # The push was refused, so another link claimed the dispatch
        # first. Take its version of the counter and read it.
        git(["fetch", "origin", branch], check=False)
        git(["reset", "--hard", f"origin/{branch}"], check=False)
        current = generation_of(read_record(path))
        if current > base:
            return False, read_record(path)
    return False, read_record(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--file",
        default=DEFAULT_FILE,
        help="the file that carries the claim counter",
    )
    parser.add_argument(
        "--run",
        default=os.environ.get("GITHUB_RUN_ID", ""),
        help="the identifier of the run that asks for the claim",
    )
    parser.add_argument("--attempts", type=int, default=4)
    parser.add_argument("--branch", default="main")
    args = parser.parse_args()

    claimed, record = claim(args.file, args.run, args.attempts, args.branch)
    print(f"claimed={'true' if claimed else 'false'}: {json.dumps(record, sort_keys=True)}")
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"claimed={'true' if claimed else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
