from __future__ import annotations
from pathlib import Path

RUNS = Path(__file__).resolve().parents[1] / "data" / "runs"


def latch_hit(log: str) -> bool:
    low = (log or "").lower()
    if "inferred latch" in low or "latches were inferred" in low:
        return True
    for token in ("$_dlatch", "$dlatch", "\\$_dlatch", "\\$dlatch"):
        if token.lower() in low or token in (log or ""):
            return True
    return False


def synth_status() -> dict:
    p = RUNS / "synth.log"
    if not p.exists():
        return {"latch_hit": True, "lines": ["尚未跑综合晒单"]}
    text = p.read_text(encoding="utf-8", errors="replace")
    hit = latch_hit(text) or ("SYNTH_PASS" not in text)
    if hit:
        lines = ["晒单里仍能看到锁存痕迹，或综合未给出通过标记"]
    else:
        lines = ["综合已跑完，晒单上看不到锁存痕迹"]
    return {"latch_hit": hit, "lines": lines}
