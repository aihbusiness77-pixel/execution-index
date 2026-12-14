#!/usr/bin/env bash
# Replay the golden fixtures.
#
# The fixtures are real swaps from real Arbitrum One blocks, captured with
# their raw log, their raw transaction and the values the project expects to
# recover from them. Replaying them is offline and needs no endpoint.
#
# Usage:
#     bash scripts/verify_fixtures.sh

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
command -v "$PYTHON" >/dev/null 2>&1 || PYTHON=python

"$PYTHON" scripts/verify_fixtures.py
