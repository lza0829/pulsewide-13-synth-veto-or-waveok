from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"


def sim_banner() -> str:
    p = RUNS / "sim.log"
    if not p.exists():
        return "尚未跑波形巡检"
    text = p.read_text(encoding="utf-8", errors="replace")
    if "TB_PASS" in text:
        return "波形巡检已绿"
    return "波形巡检未过"


def scenario_rows() -> list[list[str]]:
    names = (ROOT / "data" / "fixtures" / "scenario_names.txt").read_text(
        encoding="utf-8"
    ).splitlines()
    ok = "已绿" in sim_banner()
    return [[str(i), n, "可核" if ok else "待跑"] for i, n in enumerate(names[:8], 1)]
