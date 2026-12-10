#!/bin/sh
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
"$ROOT/scripts/run_mid.sh"
"$ROOT/scripts/run_neighbor.sh"
echo "HOOKS_PASS"
