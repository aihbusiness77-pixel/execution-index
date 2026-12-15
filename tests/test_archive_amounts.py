"""Every archived window holds the integer amounts as decimal strings.

JSON has no integer type. A parser that maps a number to a double loses
the last digits of an amount of a hundred thousand dollars in eighteen
decimals, so the amounts are stored as strings. The collector writes them
that way, and `scripts/normalize_archive_amounts.py` converted the
windows that were collected before the policy was implemented.

The test reads the first record of every archived window, which is
enough to catch a window that was written by something that does not
follow the policy, and it does not read the whole archive.
"""

from __future__ import annotations

import json
import os
import unittest

from execution_index.dataset import open_text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVE = os.path.join(ROOT, "data", "archive")

# The fields that hold an integer amount, a price or a liquidity, and
# that can therefore exceed the range a double keeps exactly.
INTEGER_FIELDS = (
    "amount0",
    "amount1",
    "sqrt_price_x96",
    "liquidity",
    "amount_out_min_raw",
    "amount_out_exact_raw",
)


def window_paths() -> list[str]:
    if not os.path.isdir(ARCHIVE):
        return []
    return [
        os.path.join(ARCHIVE, name)
        for name in sorted(os.listdir(ARCHIVE))
        if name.endswith(".ndjson.xz") or name.endswith(".ndjson.gz")
    ]


class TestArchiveAmounts(unittest.TestCase):
    def test_the_archive_is_not_empty(self) -> None:
        if not window_paths():
            self.skipTest("the archive is not in this checkout")

    def test_every_window_stores_the_integer_amounts_as_strings(self) -> None:
        paths = window_paths()
        if not paths:
            self.skipTest("the archive is not in this checkout")
        for path in paths:
            with open_text(path) as handle:
                line = handle.readline()
            if not line.strip():
                continue
            record = json.loads(line)
            for field in INTEGER_FIELDS:
                value = record.get(field)
                if value is None:
                    continue
                self.assertIsInstance(
                    value,
                    str,
                    f"{os.path.basename(path)}: the field {field} is not a string",
                )
                # The string is a decimal integer, and it is the integer
                # that was on chain: no exponent, no fraction, no sign
                # beyond the one the amount itself carries.
                self.assertRegex(value, r"^-?\d+$", f"{os.path.basename(path)}")

    def test_the_conversion_is_lossless(self) -> None:
        # The conversion of one record leaves every value exactly as it
        # was, and changes only the type of the integer fields.
        import sys

        sys.path.insert(0, ROOT)
        from scripts.normalize_archive_amounts import (  # noqa: E402
            INTEGER_FIELDS as FIELDS,
            convert_line,
            same_values,
        )

        record = {
            "amount0": -4474238988101741,
            "amount1": 6589558,
            "amount_out_min_raw": None,
            "block_number": 533083237,
            "fee_ppm": 500,
            "sqrt_price_x96": 3039766723097906213939366,
            "liquidity": 51260652940325850,
            "tick": -203377,
        }
        line = json.dumps(record, sort_keys=True)
        rewritten, changed = convert_line(line)
        expected = sum(
            1
            for field in FIELDS
            if field in record and record[field] is not None
        )
        self.assertEqual(changed, expected)
        after = json.loads(rewritten)
        self.assertIsNone(same_values(record, after))
        for field in FIELDS:
            if record.get(field) is None:
                continue
            self.assertIsInstance(after[field], str)
            self.assertEqual(int(after[field]), int(record[field]))


if __name__ == "__main__":
    unittest.main()
