#!/usr/bin/env bash
# Reproduce the published numbers from the public chain.
#
# The command needs Python 3.11 and nothing else: no packages, no API keys,
# no paid services and no gas. It reads a public Arbitrum One endpoint,
# collects a raw window, locates the trader's output bound arguments,
# decodes them, computes the metrics and writes a dated snapshot.
#
# Usage:
#     bash scripts/reproduce.sh [BLOCKS]
#
# BLOCKS defaults to 20000, which is roughly eighty minutes of Arbitrum
# blocks. The published snapshots used the same setting.

set -euo pipefail

BLOCKS="${1:-20000}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
command -v "$PYTHON" >/dev/null 2>&1 || PYTHON=python

echo "Execution Index, reproduction run"
echo "blocks: $BLOCKS"
echo

echo "1/4 collecting the raw window"
"$PYTHON" scripts/collect.py --blocks "$BLOCKS" --out data/raw

echo "2/4 locating the trader's output bound arguments"
"$PYTHON" scripts/build_calldata_profiles.py --raw data/raw --split

echo "3/4 re-decoding the bound fields"
"$PYTHON" scripts/redecode.py --raw data/raw

echo "4/4 computing the metrics"
"$PYTHON" scripts/compute.py --raw data/raw

echo
echo "done. the snapshot is in snapshots/, the machine readable form is in"
echo "snapshots/*.json and data/derived/summary.json"
