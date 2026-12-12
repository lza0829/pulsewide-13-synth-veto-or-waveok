#!/bin/sh
# 交付验收入口：两道独立检查 + 邻路隔离 + 冷启动口径持久化。
# 可选参数透传给 harness.acceptance_check，例如：
#   scripts/acceptance.sh --http http://127.0.0.1:13300
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m harness.acceptance_check "$@"
