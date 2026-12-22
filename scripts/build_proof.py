"""Generate `app/proof.html`: the page that lets a reader check the publication.

One page answers "how do I know this number was not invented": what was
measured, the digest of every published artifact, where the data is, what the
contract on chain carries, which method version produced it, and the exact
commands that re-derive it.

Every value on the page is read from the published artifacts at build time
(`data/derived/summary.json`, `snapshots/published/<label>.json`,
`data/deployments.json`) or computed from them, the snapshot's SHA-256 for
example. Nothing is typed in by hand, so the page cannot drift away from the
publication it describes, and the test suite regenerates it and compares the
bytes.

Usage:
    python scripts/build_proof.py
    python scripts/build_proof.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUMMARY = os.path.join(ROOT, "data", "derived", "summary.json")
DEPLOYMENTS = os.path.join(ROOT, "data", "deployments.json")
OUTPUT = os.path.join(ROOT, "app", "proof.html")

REPOSITORY = "https://github.com/aihbusiness77-pixel/execution-index"

# The pre-registration is a commit and a tag in this repository. It is a
# constant rather than a git call so that the build is deterministic and
# runs without the history.
PREREGISTRATION_COMMIT = "3f2c4ec"
PREREGISTRATION_TAG = "pre-registration"


def read_json(path: str) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def digest(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def row_table(summary: dict) -> dict:
    """The row table's size and digest, if the snapshot carries them."""
    rows = summary.get("rows")
    if isinstance(rows, dict):
        return rows
    return {}


def page() -> str:
    summary = read_json(SUMMARY)
    label = summary["publication_label"]
    snapshot_path = os.path.join(ROOT, "snapshots", "published", label + ".json")
    snapshot_digest = digest(snapshot_path)
    deployments = read_json(DEPLOYMENTS)
    coverage = summary["coverage"]
    dataset = summary["dataset"]
    table = row_table(summary)
    release = f"{REPOSITORY}/releases/tag/data-{label}"

    def number(value) -> str:
        return f"{int(value):,}"

    contract_rows = "".join(
        "<tr><td>{}</td><td><code>{}</code></td><td>{}</td></tr>".format(
            html.escape(entry["name"]),
            html.escape(entry["address"]),
            html.escape(str(entry["publication_id"])),
        )
        for entry in deployments.values()
    )

    table_row = ""
    if table.get("sha256"):
        table_row = (
            "<tr><th>Published row table</th><td><code>{}</code>, {} bytes</td></tr>".format(
                html.escape(str(table["sha256"])),
                number(table.get("bytes", 0)),
            )
        )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="Proof of measurement: what Execution Index published, the digest of every artifact, and how to re-derive it.">
  <title>Execution Index - proof of measurement</title>
  <style>
    :root {{
      color-scheme: dark;
      --page: #090d12;
      --surface: #111820;
      --border: #293643;
      --text: #f1f5f7;
      --muted: #a7b3bf;
      --quiet: #8493a1;
      --accent: #67d9c4;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--page);
      color: var(--text);
      font-family: Inter, ui-sans-serif, "Segoe UI", sans-serif;
      line-height: 1.6;
    }}
    main {{ max-width: 980px; margin: 0 auto; padding: 48px 24px 80px; }}
    .brand {{ display: flex; align-items: center; gap: 14px; margin-bottom: 40px; }}
    .mark {{
      width: 44px; height: 44px; border-radius: 8px; background: var(--accent);
      color: #062721; font-weight: 700; display: grid; place-items: center;
    }}
    .brand p {{ margin: 0; }}
    .brand .name {{ font-weight: 600; }}
    .brand .tag {{ color: var(--muted); font-size: 14px; }}
    h1 {{ font-size: 40px; font-weight: 300; margin: 0 0 8px; }}
    .lede {{ color: var(--muted); max-width: 720px; margin: 0 0 36px; }}
    h2 {{ font-size: 15px; letter-spacing: 0.08em; text-transform: uppercase; color: var(--accent); margin: 36px 0 10px; }}
    table {{ width: 100%; border-collapse: collapse; background: var(--surface); border: 1px solid var(--border); border-radius: 10px; overflow: hidden; }}
    th, td {{ text-align: left; padding: 11px 16px; border-bottom: 1px solid var(--border); vertical-align: top; }}
    tr:last-child th, tr:last-child td {{ border-bottom: none; }}
    th {{ color: var(--muted); font-weight: 500; width: 38%; }}
    code {{ font-family: Consolas, "SFMono-Regular", monospace; font-size: 13.5px; color: var(--text); word-break: break-all; }}
    pre {{ background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 14px 18px; overflow-x: auto; }}
    pre code {{ color: var(--accent); }}
    a {{ color: var(--accent); }}
    .note {{ color: var(--quiet); font-size: 14px; }}
  </style>
</head>
<body>
<main>
  <div class="brand">
    <span class="mark">EI</span>
    <div>
      <p class="name">Execution Index</p>
      <p class="tag">Quoted price vs realized price, measured.</p>
    </div>
  </div>

  <h1>Proof of measurement</h1>
  <p class="lede">Every value on this page is read from the published artifacts, and every one of
  them can be checked without trusting this project: the data is public, the digests are
  published, and the commands at the bottom re-derive the numbers.</p>

  <h2>What was measured</h2>
  <table>
    <tr><th>Publication</th><td><code>{html.escape(label)}</code></td></tr>
    <tr><th>Collection windows</th><td>{number(dataset["archived_windows"])}, pinned by name in the publication</td></tr>
    <tr><th>Blocks</th><td>{number(dataset["covered_blocks"])} covered, {number(dataset["gap_blocks"])} missing</td></tr>
    <tr><th>Swaps</th><td>{number(coverage["swaps_measured"])} measured, {number(coverage["swaps_in_headline"])} at or above the 100 USD floor</td></tr>
    <tr><th>Pools and transactions</th><td>{number(coverage["pools"])} pools, {number(coverage["distinct_transactions"])} distinct transactions</td></tr>
  </table>

  <h2>The digests</h2>
  <table>
    <tr><th>Published snapshot</th><td><code>{snapshot_digest}</code></td></tr>
    {table_row}
    <tr><th>Archive in the repository</th><td>{number(dataset["archive_bytes"])} bytes of compressed raw windows</td></tr>
  </table>
  <p class="note">The snapshot digest is computed from the file on disk; the contract on chain
  carries the same value, so the chain and the repository can be compared directly.</p>

  <h2>Where the data is</h2>
  <table>
    <tr><th>The raw archive</th><td><code>data/archive/*.ndjson.xz</code> in the repository</td></tr>
    <tr><th>The published row table</th><td><a href="{html.escape(release)}">the release data-{html.escape(label)}</a></td></tr>
    <tr><th>The snapshot</th><td><code>snapshots/published/{html.escape(label)}.json</code></td></tr>
  </table>

  <h2>What the contract carries</h2>
  <table>
    <tr><th>Network</th><th>Contract</th><th>Publication id</th></tr>
    {contract_rows}
  </table>
  <p class="note">The address is the same on both networks: the same publisher and nonce.
  The contract stores the publication label, the metrics it was given and the snapshot digest.</p>

  <h2>The method version</h2>
  <table>
    <tr><th>Pre-registration</th><td>commit <code>{PREREGISTRATION_COMMIT}</code>, tag <code>{PREREGISTRATION_TAG}</code></td></tr>
    <tr><th>Changes after it</th><td><a href="{REPOSITORY}/blob/main/METHODOLOGY.md">the change log in METHODOLOGY.md</a>, every row with its reason</td></tr>
  </table>

  <h2>How to verify it yourself</h2>
  <pre><code>git clone {REPOSITORY.replace("https://", "")}
cd execution-index
python scripts/verify_published.py   # the numbers, from the committed archive
bash scripts/reproduce.sh            # every check, one command</code></pre>
  <p class="note">Python 3.11 and nothing else. No packages, no API key, no network access,
  no gas.</p>
</main>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify that the committed page matches the generated one and exit",
    )
    arguments = parser.parse_args()
    generated = page()
    if arguments.check:
        if not os.path.exists(OUTPUT):
            print(f"{OUTPUT} is missing", file=sys.stderr)
            return 1
        with open(OUTPUT, encoding="utf-8") as handle:
            if handle.read() != generated:
                print(f"{OUTPUT} does not match the published artifacts", file=sys.stderr)
                return 1
        print(f"{OUTPUT} matches the published artifacts")
        return 0
    with open(OUTPUT, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(generated)
    print(f"wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
