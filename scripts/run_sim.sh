#!/bin/sh
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/data/runs"
mkdir -p "$OUT"
cd "$ROOT"
RTL="rtl/period_counter.v rtl/duty_compare.v rtl/deadtime_insert.v rtl/edge_stamp.v rtl/mid_reload.v rtl/dual_channel.v rtl/fault_sticky.v rtl/batch_pack.v rtl/pwm_shaper.v rtl/pwm_top.v"
iverilog -g2012 -I rtl -o "$OUT/sim.vvp" $RTL tb/tb_pwm_basic.v
vvp "$OUT/sim.vvp" | tee "$OUT/sim.log"
grep -q "TB_PASS" "$OUT/sim.log"
echo "SIM_PASS" | tee -a "$OUT/sim.log"
