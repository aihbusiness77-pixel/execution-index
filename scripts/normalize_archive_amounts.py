"""Convert the integer amounts of the archived windows to decimal strings.

The project has said since the beginning that the integer amounts are
stored as decimal strings, because JSON has no integer type and a parser
that maps a number to a double loses the last digits of an amount of a
hundred thousand dollars in eighteen decimals. The policy was right and
the implementation was not: the collector wrote the amounts as JSON
numbers, and the windows collected before December 15, 2026 still hold
them that way.

This script closes the gap. It rewrites the early windows so that every
archived window holds the same fields in the same form.

The conversion is lossless, and it proves it rather than asserting it:

* The value is read as an integer, exactly, with the parser of the
  standard library. The text in the file is a decimal integer, so the
  text and the integer are the same number by construction.
* The rewritten line is parsed again and every field is compared with
  the original. The integer fields must be equal as integers, and every
  other field must be equal as it is.
* The window is written to a temporary file and is only put in place when
  every record in it passed the check. A window that fails is left
  exactly as it was.

The measurement does not move. The values are the same values, and the
reader converts to integers before it computes anything, so every
published number is the same number it was before the conversion. What
changes is the size of the archive, which is measured and published with
every snapshot.

Usage:
    python scripts/normalize_archive_amounts.py --check
    python scripts/normalize_archive_amounts.py
"""

from __future__ import annotations

import argparse
import gzip
import json
import lzma
import os
import re
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The fields that hold an integer amount, a price or a liquidity, and
# that can therefore exceed the range a double keeps exactly.
INTEGER_FIELDS = (
    "amount0",
    "amount1",
    "sqrt_price_x96",
    "liquidity",
    "amount_out_min_raw",
    "amount_out_exact_raw",
    "limit_out_raw",
)

# The fields are matched literally, so a field whose name ends with one
# of them is not touched.
PATTERN = re.compile(
    r'"(' + "|".join(re.escape(name) for name in INTEGER_FIELDS) + r')":\s*(-?\d+)'
)


def open_text(path: str):
    """Open a compressed window for reading as text."""
    if path.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8")
    return lzma.open(path, "rt", encoding="utf-8")


def open_binary(path: str):
    """Open a compressed window for writing as bytes."""
    if path.endswith(".gz"):
        return gzip.open(path, "wb")
    return lzma.open(path, "wb", format=lzma.FORMAT_XZ, preset=6)


def convert_line(line: str) -> tuple[str, int]:
    """The line with its integer fields quoted, and how many changed."""
    changed = 0

    def quote(match: re.Match) -> str:
        nonlocal changed
        changed += 1
        return f'"{match.group(1)}": "{match.group(2)}"'

    return PATTERN.sub(quote, line), changed


def same_values(before: dict, after: dict) -> str | None:
    """Whether the two records hold the same values, and why not."""
    if set(before) != set(after):
        return "the fields are not the same"
    for key, value in before.items():
        other = after[key]
        if key in INTEGER_FIELDS:
            if value is None or other is None:
                if value is not other:
                    return f"the field {key} changed"
                continue
            if int(value) != int(other):
                return f"the field {key} changed"
            continue
        if value != other:
            return f"the field {key} changed"
    return None


def convert_window(path: str, write: bool) -> dict:
    """Convert one window, and report what happened.

    The window is only replaced when every record in it was verified.
    """
    records = 0
    converted = 0
    already = 0
    temp_path = None
    try:
        if write:
            handle = tempfile.NamedTemporaryFile(
                delete=False,
                suffix=".tmp",
                dir=os.path.dirname(path),
            )
            temp_path = handle.name
            handle.close()
            sink = open_binary(temp_path)
        else:
            sink = None
        try:
            with open_text(path) as source:
                for line in source:
                    if not line.strip():
                        if sink is not None:
                            sink.write(line.encode("utf-8"))
                        continue
                    records += 1
                    original = json.loads(line)
                    new_line, changed = convert_line(line)
                    if changed == 0:
                        already += 1
                        if sink is not None:
                            sink.write(line.encode("utf-8"))
                        continue
                    converted += 1
                    rewritten = json.loads(new_line)
                    problem = same_values(original, rewritten)
                    if problem is not None:
                        raise ValueError(
                            f"{os.path.basename(path)}: {problem} in record {records}"
                        )
                    if sink is not None:
                        sink.write(new_line.encode("utf-8"))
        finally:
            if sink is not None:
                sink.close()
        if write and temp_path is not None:
            shutil.move(temp_path, path)
            temp_path = None
    except Exception:
        if temp_path is not None and os.path.exists(temp_path):
            os.remove(temp_path)
        raise
    return {
        "window": os.path.basename(path),
        "records": records,
        "converted": converted,
        "already_strings": already,
        "bytes_before": os.path.getsize(path),
        "bytes_after": os.path.getsize(path),
    }


def windows(archive: str) -> list[str]:
    """Every archived window."""
    names = []
    for name in sorted(os.listdir(archive)):
        if name.endswith(".ndjson.xz") or name.endswith(".ndjson.gz"):
            names.append(os.path.join(archive, name))
    return names


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", default=os.path.join(ROOT, "data", "archive"))
    parser.add_argument(
        "--check",
        action="store_true",
        help="report what would change and verify the values, without "
        "writing anything",
    )
    args = parser.parse_args()

    report = []
    total_records = 0
    total_converted = 0
    for path in windows(args.archive):
        before = os.path.getsize(path)
        result = convert_window(path, write=not args.check)
        after = os.path.getsize(path)
        result["bytes_before"] = before
        result["bytes_after"] = after
        total_records += result["records"]
        total_converted += result["converted"]
        report.append(result)
        print(
            f"{result['window']}: {result['records']} records, "
            f"{result['converted']} converted, {before} -> {after} bytes"
        )

    print()
    print(
        json.dumps(
            {
                "mode": "check" if args.check else "write",
                "windows": len(report),
                "records": total_records,
                "records_converted": total_converted,
                "bytes_before": sum(item["bytes_before"] for item in report),
                "bytes_after": sum(item["bytes_after"] for item in report),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
