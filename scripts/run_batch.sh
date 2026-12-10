#!/bin/sh
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
"$ROOT/scripts/run_sim.sh"
"$ROOT/scripts/run_duty.sh"
echo "BATCH_PASS"
