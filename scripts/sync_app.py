"""Write the published numbers into the Check page.

The Check page makes no runtime request, so the values it shows have to be
baked into it. Baking them in by hand is how a page and its data drift
apart, so this script writes them from the published artifacts instead:

* the percentiles, the threshold shares and the coverage come from
  ``data/derived/summary.json``;
* the quoted pool mids come from the last Swap event of each pool in the
  collection windows that the published summary is pinned to.

The script is idempotent. It refuses to run if a value it expects to
replace is not there, so a page that is restructured fails the build
instead of silently keeping a stale number.

Usage:
    python scripts/sync_app.py
    python scripts/sync_app.py --check
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from execution_index import dataset  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
SCRIPT = os.path.join(APP, "app.js")
PAGE = os.path.join(APP, "index.html")
SUMMARY = os.path.join(ROOT, "data", "derived", "summary.json")
PUBLISHED = os.path.join(ROOT, "snapshots", "published")


def read_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def read_text(path: str) -> str:
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def published_label(summary: dict) -> str:
    """The label of the publication the summary belongs to.

    The summary carries the label, and the file it names is the
    publication. The search by content is the fallback for a summary that
    was written before the label existed.
    """
    if not os.path.isdir(PUBLISHED):
        raise SystemExit("snapshots/published is missing")
    carried = str(summary.get("publication_label") or "")
    if carried and os.path.exists(os.path.join(PUBLISHED, carried + ".json")):
        return carried
    names = sorted(
        name[:-5] for name in os.listdir(PUBLISHED) if name.endswith(".json")
    )
    for name in reversed(names):
        candidate = read_json(os.path.join(PUBLISHED, name + ".json"))
        candidate.pop("generated_at", None)
        reference = dict(summary)
        reference.pop("generated_at", None)
        reference.pop("publication_label", None)
        candidate.pop("publication_label", None)
        if json.dumps(candidate, sort_keys=True) == json.dumps(reference, sort_keys=True):
            return name
    raise SystemExit("no published snapshot matches data/derived/summary.json")


def published_date(summary: dict) -> str:
    """The date of the publication, which the commands are dated by."""
    date = summary.get("dataset", {}).get("date")
    if date:
        return str(date)
    return published_label(summary)[:10]


def last_pool_mids(windows: list[str], archive: str) -> dict[str, tuple[int, int]]:
    """The last Swap event of every pool in the pinned windows."""
    latest: dict[str, tuple[int, int, int]] = {}
    for record, _count in dataset.iter_ordered_records(None, archive, windows):
        address = record["pool_address"].lower()
        block = int(record["block_number"])
        log_index = int(record["log_index"])
        current = latest.get(address)
        if current is None or (block, log_index) > (current[0], current[1]):
            latest[address] = (block, log_index, int(record["sqrt_price_x96"]))
    return {
        address: (block, sqrt)
        for address, (block, _log, sqrt) in latest.items()
    }


def quote(decimals0: int, decimals1: int, sqrt_price_x96: int) -> float:
    raw = (sqrt_price_x96 / (2**96)) ** 2
    return raw * (10**decimals0) / (10**decimals1)


def replace_once(text: str, pattern: str, replacement: str, what: str) -> str:
    updated, count = re.subn(pattern, replacement, text, count=1, flags=re.S)
    if count != 1:
        raise SystemExit(f"could not find {what} in the page")
    return updated


def load_usdg(universe: list[dict]) -> dict:
    """The USDG benchmark, keyed by pool address, for the page.

    The benchmark is the measured file, not a copy of it: the page quotes
    the numbers the archive carries. The fee column is the range of fees
    the pool actually charged in the measured swaps, because both pools
    move their fee and a single tier would misstate them.
    """
    path = os.path.join(ROOT, "data", "derived", "usdg_benchmark.json")
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as handle:
        benchmark = json.load(handle)
    protocols = {
        pool["address"].lower(): {
            "uniswap_v3": "Uniswap V3",
            "sushiswap_v3": "SushiSwap V3",
            "camelot_v3": "Camelot V3",
            "ramses_v3": "Ramses V3",
        }.get(pool.get("protocol", ""), pool.get("protocol", ""))
        for pool in universe
    }
    view: dict = {}
    for entry in benchmark.get("pools", []):
        address = entry["address"].lower()
        stats = entry.get("headline", {})
        if not stats.get("n"):
            continue
        fees = stats.get("fee_ppm", {})
        fee_min = int(fees.get("min", 0))
        fee_max = int(fees.get("max", 0))
        view[address] = {
            "name": entry.get("name") or address,
            "protocol": protocols.get(address, ""),
            "fee_min_ppm": fee_min,
            "fee_max_ppm": fee_max,
            "reserve": float(entry.get("reserve_in_usd") or 0.0),
            "swaps": int(stats.get("n", 0)),
            "median": float(stats.get("median_excess_bps", 0.0)),
            "p90": float(stats.get("p90_excess_bps", 0.0)),
            "p99": float(stats.get("p99_excess_bps", 0.0)),
        }
    return view


def load_curves(universe: list[dict], script_text: str) -> dict:
    """The measured size curves the page estimates from.

    The curves come from data/derived/pool_buckets.json, which is measured
    over the committed archive with the method of the index. Only the pools
    that the page offers are copied, so the page stays small; every pool
    the page does not measure falls back to the market curve, and the page
    says so.
    """
    path = os.path.join(ROOT, "data", "derived", "pool_buckets.json")
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as handle:
        curves = json.load(handle)

    offered = {
        address.lower()
        for address in re.findall(r'id: "(0x[0-9a-f]{40})"', script_text)
    }
    view: dict = {"minSamples": int(curves.get("min_samples", 30)), "market": {}, "pools": {}}

    market = curves.get("market", {})
    for name, stats in market.items():
        view["market"][name] = {
            "n": int(stats.get("n", 0)),
            "median": float(stats.get("median_excess_bps", 0.0)),
            "p90": float(stats.get("p90_excess_bps", 0.0)),
            "p99": float(stats.get("p99_excess_bps", 0.0)),
        }
    headline = curves.get("market_headline", {})
    if headline.get("n"):
        view["market"]["headline"] = {
            "n": int(headline["n"]),
            "median": float(headline.get("median_excess_bps", 0.0)),
            "p90": float(headline.get("p90_excess_bps", 0.0)),
            "p99": float(headline.get("p99_excess_bps", 0.0)),
        }

    for address, entry in curves.get("pools", {}).items():
        if address.lower() not in offered:
            continue
        buckets = {}
        for name, stats in entry.get("buckets", {}).items():
            if not stats.get("n"):
                continue
            buckets[name] = {
                "n": int(stats["n"]),
                "median": float(stats.get("median_excess_bps", 0.0)),
                "p90": float(stats.get("p90_excess_bps", 0.0)),
                "p99": float(stats.get("p99_excess_bps", 0.0)),
            }
        fee_ppm = entry.get("fee_ppm") or []
        headline = entry.get("headline") or {}
        view["pools"][address] = {
            "feePpm": [int(fee_ppm[0]), int(fee_ppm[-1])] if fee_ppm else [0, 0],
            "feeBps": float(headline.get("median_fee_bps", 0.0)),
            "feeSwaps": int(headline.get("n", 0)),
            "buckets": buckets,
        }
    return view


def measured_block(curves: dict) -> str:
    """The JavaScript literal of the measured curves.

    The literal is strict JSON, so the test suite can read it back and
    check it against the file it came from without running the page.
    """
    market_lines = []
    for name in sorted(curves["market"]):
        entry = curves["market"][name]
        market_lines.append(
            f'      "{name}": {{ "n": {entry["n"]}, "median": {entry["median"]}, '
            f'"p90": {entry["p90"]}, "p99": {entry["p99"]} }}'
        )

    pool_lines = []
    for address in sorted(curves["pools"]):
        entry = curves["pools"][address]
        bucket_lines = []
        for name in sorted(entry["buckets"]):
            curve = entry["buckets"][name]
            bucket_lines.append(
                f'          "{name}": {{ "n": {curve["n"]}, "median": {curve["median"]}, '
                f'"p90": {curve["p90"]}, "p99": {curve["p99"]} }}'
            )
        pool_lines.append(
            "\n".join(
                [
                    f'      "{address}": {{',
                    f'        "feePpm": [{entry["feePpm"][0]}, {entry["feePpm"][1]}],',
                    f'        "feeBps": {entry["feeBps"]},',
                    '        "buckets": {',
                    ",\n".join(bucket_lines),
                    "        }",
                    "      }",
                ]
            )
        )

    lines = [
        "  const MEASURED = Object.freeze({",
        f'    "minSamples": {int(curves["minSamples"])},',
        '    "market": {',
        ",\n".join(market_lines),
        "    },",
        '    "pools": {',
        ",\n".join(pool_lines),
        "    }",
        "  });",
    ]
    return "\n".join(lines)


def update_script(
    text: str,
    summary: dict,
    label: str,
    date: str,
    mids: dict[str, tuple[int, float]],
    curves: dict | None = None,
) -> str:
    excess = summary["M1"]["excess_beyond_disclosed_fee"]
    generated = summary.get("generated_at", "")

    text = replace_once(
        text,
        r"const SNAPSHOT_DATE = \"[0-9A-Za-z\-]+\";",
        f'const SNAPSHOT_DATE = "{label}";',
        "the snapshot label",
    )
    text = replace_once(
        text,
        r"const HEADLINE_SWAPS = \d+;",
        f"const HEADLINE_SWAPS = {int(summary['M1']['swaps_above_floor'])};",
        "the headline count",
    )
    text = replace_once(
        text,
        r"const PUBLISHED_EXCESS_BPS = Object\.freeze\(\{.*?\}\);",
        "const PUBLISHED_EXCESS_BPS = Object.freeze({\n"
        f"    median: {excess['median']},\n"
        f"    p90: {excess['p90']},\n"
        f"    p99: {excess['p99']},\n"
        "  });",
        "the published excess profile in app.js",
    )
    text = replace_once(
        text,
        r" \*   data/derived/summary\.json\s+\(generated [0-9T:+\-\.Z]+\)",
        f" *   data/derived/summary.json      (generated {generated})",
        "the source note in app.js",
    )
    text = replace_once(
        text,
        r" \*   (data/raw/swaps_[0-9TZ]+\.ndjson|the collection windows pinned in "
        r"data/derived/summary\.json)\n \*                               "
        r"\(last observed pool mid used for each\n \*                               static quote\)",
        " *   the collection windows pinned in data/derived/summary.json\n"
        " *                               (last observed pool mid used for each\n"
        " *                               static quote)",
        "the window note in app.js",
    )

    # The quoted mids are written line by line, because the table is
    # generated by hand and its order is not fixed.
    lines = text.split("\n")
    address = None
    for index, line in enumerate(lines):
        match = re.search(r'id: "(0x[0-9a-f]{40})"', line)
        if match:
            address = match.group(1).lower()
            continue
        if address is None:
            continue
        if "quote1Per0:" in line:
            if address not in mids:
                raise SystemExit(f"no Swap event was observed for {address}")
            block, value = mids[address]
            lines[index] = re.sub(r"quote1Per0: [0-9.]+", f"quote1Per0: {value!r}", line)
        elif "quoteBlock:" in line:
            block, _value = mids[address]
            lines[index] = re.sub(r"quoteBlock: \d+", f"quoteBlock: {block}", line)
    text = "\n".join(lines)

    # The measured curves, written between the markers.
    if curves:
        text = replace_once(
            text,
            r"(   \* BEGIN MEASURED CURVES.*?\*/\n)  const MEASURED = Object\.freeze\(.*?\);\n(  /\*\n   \* END MEASURED CURVES)",
            lambda match: match.group(1) + measured_block(curves) + "\n" + match.group(2),
            "the measured curves in app.js",
        )
    return text


def update_page(
    text: str, summary: dict, label: str, date: str, generated: str, usdg: dict | None = None
) -> str:
    m1 = summary["M1"]
    excess = m1["excess_beyond_disclosed_fee"]
    shares = m1["excess_threshold_shares_pct"]
    headline = int(m1["swaps_above_floor"])
    m3 = summary["M3"]["coverage"]

    text = replace_once(
        text,
        r'<dd><time datetime="[0-9-]+">[0-9-]+</time></dd>',
        f'<dd><time datetime="{date}">{date}</time></dd>',
        "the date in the header",
    )
    text = replace_once(
        text,
        r"<dd>[0-9,]+ headline swaps</dd>",
        f"<dd>{headline:,} headline swaps</dd>",
        "the headline count",
    )
    text = replace_once(
        text,
        r"measured on [0-9,]+ swaps with a USD notional",
        f"measured on {headline:,} swaps with a USD notional",
        "the distribution subtitle",
    )
    text = replace_once(
        text,
        r"<span>[0-9-]+ · Arbitrum One</span>",
        f"<span>{date} · Arbitrum One</span>",
        "the distribution date",
    )

    # The profile options and their hint. The option labels carry no
    # number: the numbers depend on the pool and on the trade size, so
    # they live in the hint, which the page rewrites on every estimate.
    for key, name in (("median", "Median"), ("p90", "p90"), ("p99", "p99")):
        text = replace_once(
            text,
            rf'<option value="{key}">{name}</option>',
            f'<option value="{key}">{name}</option>',
            f"the {key} option",
        )
    text = replace_once(
        text,
        r"Measured excess beyond the disclosed fee, measured across the market, all sizes, [0-9,]+ swaps: median [0-9.]+ bps, p90 [0-9.]+ bps, p99 [0-9.]+ bps\.",
        "Measured excess beyond the disclosed fee, measured across the market, all sizes, "
        f"{headline:,} swaps: "
        f"median {round(float(excess['median']), 3)} bps, "
        f"p90 {round(float(excess['p90']), 3)} bps, "
        f"p99 {round(float(excess['p99']), 3)} bps.",
        "the profile hint",
    )

    # The coverage of the trader's own bound.
    text = replace_once(
        text,
        r"a recoverable order type was available for only [0-9,]+ of [0-9,]+ swaps \([0-9.]+%\)",
        "a recoverable order type was available for only "
        f"{int(m3['swaps_with_recovered_order']):,} of {int(m3['swaps_total']):,} swaps "
        f"({m3['coverage_pct']}%)",
        "the bound coverage",
    )

    # The distribution bar.
    at_or_better = 100.0 - float(shares["worse_than_1bps"])
    one_to_five = float(shares["worse_than_1bps"]) - float(shares["worse_than_5bps"])
    five_to_ten = float(shares["worse_than_5bps"]) - float(shares["worse_than_10bps"])
    over_ten = float(shares["worse_than_10bps"])
    widths = [at_or_better, one_to_five, five_to_ten, over_ten]
    for index, letter in enumerate("abcd"):
        text = replace_once(
            text,
            rf'(dist-segment-{letter}" style="width: )[0-9.]+(%)',
            rf"\g<1>{widths[index]:.3f}\g<2>",
            f"the width of segment {letter}",
        )
    for index, letter in enumerate("abcd"):
        text = replace_once(
            text,
            rf'(legend-swatch dist-segment-{letter}"></i>[^<]*<strong>)[0-9.]+(%)',
            rf"\g<1>{widths[index]:.3f}\g<2>",
            f"the legend value of segment {letter}",
        )
    text = replace_once(
        text,
        r"([0-9.]+) percent at or better than 1 basis point, ([0-9.]+) percent worse than 1 but not worse than 5 basis points, ([0-9.]+) percent worse than 5 but not worse than 10 basis points, and ([0-9.]+) percent worse than 10 basis points\.",
        f"{widths[0]:.3f} percent at or better than 1 basis point, "
        f"{widths[1]:.3f} percent worse than 1 but not worse than 5 basis points, "
        f"{widths[2]:.3f} percent worse than 5 but not worse than 10 basis points, "
        f"and {widths[3]:.3f} percent worse than 10 basis points.",
        "the distribution label",
    )

    # The percentile tiles.
    for key, name in (("median", "Median"), ("p90", "p90"), ("p99", "p99")):
        text = replace_once(
            text,
            rf"(<p>{name}</p>\s*<strong>)[0-9.]+(</strong>)",
            rf"\g<1>{round(float(excess[key]), 3)}\g<2>",
            f"the {key} tile",
        )

    # The threshold table.
    for key, threshold in (
        ("worse_than_1bps", "1 bps"),
        ("worse_than_5bps", "5 bps"),
        ("worse_than_10bps", "10 bps"),
    ):
        text = replace_once(
            text,
            rf'(<th scope="row">{re.escape(threshold)}</th>\s*<td>)[0-9.]+(%)',
            rf"\g<1>{shares[key]}\g<2>",
            f"the {threshold} share",
        )

    text = replace_once(
        text,
        r"generated [0-9T:+\-\.Z]+\. The corresponding narrative snapshot is <code>snapshots/[0-9\-A-Za-z/]+\.md</code>",
        f"generated {generated}. The corresponding narrative snapshot is "
        f"<code>snapshots/published/{label}.md</code>",
        "the source note",
    )

    # The USDG benchmark table and its note. The numbers come from the
    # measured benchmark, so the page cannot quote a USDG number that the
    # archive does not carry.
    if usdg:
        ordered = sorted(usdg.values(), key=lambda entry: -entry["reserve"])
        rows = []
        for entry in ordered:
            fee_min = entry["fee_min_ppm"]
            fee_max = entry["fee_max_ppm"]
            fee_text = (
                f"{fee_min:,} ppm"
                if fee_min == fee_max
                else f"{fee_min:,} to {fee_max:,} ppm"
            )
            rows.append(
                "            <tr>\n"
                f'              <th scope="row">{entry["name"]}, {entry["protocol"]}</th>\n'
                f"              <td>{fee_text} charged in the window</td>\n"
                f'              <td>{entry["swaps"]:,}</td>\n'
                f'              <td>{entry["median"]:.4f} bps</td>\n'
                f'              <td>{entry["p90"]:.4f} bps</td>\n'
                f'              <td>{entry["p99"]:.4f} bps</td>\n'
                "            </tr>"
            )
        text = replace_once(
            text,
            r'(<tbody id="usdg-benchmark">).*?(</tbody>)',
            lambda match: match.group(1) + "\n" + "\n".join(rows) + "\n          " + match.group(2),
            "the USDG benchmark table",
        )
        deep, thin = ordered[0], ordered[1]
        text = replace_once(
            text,
            r"The same stablecoin costs a median of [0-9.]+ basis points in the deep pool and [0-9.]+ basis points in the thin one, against a market median of [0-9.]+\.",
            f"The same stablecoin costs a median of {deep['median']:.4f} basis points in "
            f"the deep pool and {thin['median']:.4f} basis points in the thin one, "
            f"against a market median of {round(float(excess['median']), 4)}.",
            "the USDG note",
        )
    # The reproduction commands carry no date. The check reads the archive
    # and compares it with the publication, and the measurement commands
    # read the chain, so a date in the command would only say which day
    # the reader happened to run it.
    text = replace_once(
        text,
        r"python scripts/verify_published\.py",
        "python scripts/verify_published.py",
        "the check command",
    )
    return text


def update_chain(text: str) -> str:
    """The on-chain attestation, from the deployment record.

    The record is written by ``scripts/deploy.py`` after the contract has
    been read back and checked against the published numbers, so the page
    never names an address that does not carry the publication.
    """
    path = os.path.join(ROOT, "data", "deployments.json")
    rows: list[str] = []
    note = (
        "The contract carries the numbers, the digest of the snapshot they came "
        "from and the method in one line. It computes nothing: it stores what "
        "the collector measured, and only the publisher can write."
    )
    if os.path.exists(path):
        deployments = read_json(path)
        for name in sorted(deployments):
            record = deployments[name]
            address = record.get("address", "")
            explorer = record.get("explorer", "")
            link = (
                f'<a href="{explorer}/address/{address}"><code>{address}</code></a>'
                if address
                else "None"
            )
            rows.append(
                "<tr>"
                f"<td>{record.get('name', name)}</td>"
                f"<td>{link}</td>"
                f"<td>{record.get('publication', '')}</td>"
                "</tr>"
            )
        if rows:
            note = (
                "The contract carries the numbers, the digest of the snapshot "
                "they came from and the method in one line. It computes nothing: "
                "it stores what the collector measured, and only the publisher "
                "can write. Each publication keeps the one before it, so the "
                "history of the index is on chain."
            )
    if not rows:
        rows.append("<tr><td>Not deployed yet</td><td>None</td><td>None</td></tr>")
    body = "\n            ".join(rows)
    text = replace_once(
        text,
        r'<tbody id="chain-deployments">.*?</tbody>',
        f'<tbody id="chain-deployments">\n            {body}\n          </tbody>',
        "the deployment table",
    )
    text = replace_once(
        text,
        r'<p class="source-note" id="chain-note">.*?</p>',
        f'<p class="source-note" id="chain-note">{note}</p>',
        "the chain note",
    )
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", default=SUMMARY)
    parser.add_argument("--archive", default=os.path.join(ROOT, "data", "archive"))
    parser.add_argument("--script", default=SCRIPT)
    parser.add_argument("--page", default=PAGE)
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail if the page is not in sync with the published artifacts",
    )
    args = parser.parse_args()

    summary = read_json(args.summary)
    label = published_label(summary)
    date = published_date(summary)
    windows = summary.get("dataset", {}).get("window_names") or []
    if not windows:
        raise SystemExit("the published summary is not pinned to any window")
    mids_raw = last_pool_mids(windows, args.archive)

    universe = read_json(os.path.join(ROOT, "data", "pools.json"))
    decimals = {
        pool["address"].lower(): (int(pool["decimals0"]), int(pool["decimals1"]))
        for pool in universe["pools"]
    }
    mids = {
        address: (
            block,
            quote(decimals[address][0], decimals[address][1], sqrt_price_x96),
        )
        for address, (block, sqrt_price_x96) in mids_raw.items()
        if address in decimals
    }

    usdg = load_usdg(universe["pools"])
    script_source = read_text(args.script)
    curves = load_curves(universe["pools"], script_source)
    script_text = update_script(script_source, summary, label, date, mids, curves)
    page_text = update_page(
        read_text(args.page),
        summary,
        label,
        date,
        summary.get("generated_at", ""),
        usdg,
    )
    page_text = update_chain(page_text)

    if args.check:
        stale = []
        if script_text != read_text(args.script):
            stale.append(args.script)
        if page_text != read_text(args.page):
            stale.append(args.page)
        if stale:
            print("out of sync: " + ", ".join(stale), file=sys.stderr)
            return 1
        print("the Check page is in sync with the published artifacts")
        return 0

    with open(args.script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_text)
    with open(args.page, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(page_text)
    print(
        json.dumps(
            {"publication": label, "date": date, "windows": windows, "pools_quoted": len(mids)},
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
