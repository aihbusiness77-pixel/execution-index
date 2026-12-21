#!/usr/bin/env bash
# Reproduce the published numbers.
#
# The command needs Python 3.11 and nothing else: no packages, no API keys,
# no paid services and no gas.
#
# By default it rebuilds the published numbers from the committed archive.
# The archive is the database, so this run is deterministic and offline: it
# either reproduces the published numbers or it does not.
#
# With --collect it also reads the chain: it collects a fresh raw window,
# locates the trader's output bound arguments, computes the metrics over
# the whole series and draws the figures. That run is not expected to
# match the published snapshot, because it measures a different, later
# part of the chain.
#
# Usage:
#     bash scripts/reproduce.sh [BLOCKS]
#     bash scripts/reproduce.sh --collect [BLOCKS]

set -euo pipefail

COLLECT=0
if [ "${1:-}" = "--collect" ]; then
  COLLECT=1
  shift
fi

BLOCKS="${1:-20000}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
command -v "$PYTHON" >/dev/null 2>&1 || PYTHON=python

echo "Execution Index, reproduction run"
echo "blocks: $BLOCKS"
echo

if [ "$COLLECT" = "1" ]; then
  echo "1/5 collecting a fresh raw window from the chain"
  "$PYTHON" scripts/collect.py --blocks "$BLOCKS" --out data/raw

  echo "2/5 locating the trader's output bound arguments"
  "$PYTHON" scripts/build_calldata_profiles.py --raw data/raw --archive data/archive --split

  echo "3/5 computing the metrics over the whole series"
  "$PYTHON" scripts/compute.py --raw data/raw --archive data/archive

  echo "4/5 drawing the figures"
  "$PYTHON" scripts/figures.py

  echo "5/5 checking the published numbers against the archive"
  "$PYTHON" scripts/verify_published.py
else
  echo "1/10 rebuilding the published numbers from the committed archive"
  "$PYTHON" scripts/verify_published.py

  echo
  echo "2/10 replaying the golden fixtures"
  "$PYTHON" scripts/verify_fixtures.py

  echo
  echo "3/10 verifying the external reproduction task"
  "$PYTHON" scripts/make_repro_task.py --verify

  echo
  echo "4/10 reproducing the reference price sensitivity"
  "$PYTHON" scripts/verify_reference_sensitivity.py

  echo
  echo "5/10 reproducing the USDG benchmark"
  "$PYTHON" scripts/verify_usdg_benchmark.py

  echo
  echo "6/10 reproducing the measured size curves the Check page estimates from"
  "$PYTHON" scripts/verify_pool_curves.py

  echo
  echo "7/10 auditing the removed constant-product term against the old page"
  "$PYTHON" scripts/old_estimator_audit.py --check

  echo
  echo "8/10 re-deriving every published number with an implementation that shares no code"
  "$PYTHON" validation/independent_audit.py

  echo
  echo "9/10 recounting M3, the trader's own protection, from the row table"
  "$PYTHON" validation/independent_m3.py

  echo
  echo "10/10 reproducing the M4 attribution"
  "$PYTHON" scripts/verify_m4_attribution.py
fi

echo
echo "done. the snapshot is in snapshots/, the machine readable form is in"
echo "snapshots/*.json and data/derived/summary.json"
