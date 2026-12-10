from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "data" / "fixtures"


def _read_marks(name: str) -> list[str]:
    p = FIX / name / "marks.txt"
    return [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def probe_parallel() -> dict:
    with ThreadPoolExecutor(max_workers=2) as pool:
        fa = pool.submit(_read_marks, "slot_a_line")
        fb = pool.submit(_read_marks, "slot_b_line")
        a, b = fa.result(), fb.result()
    ok = bool(a) and bool(b) and a != b
    return {
        "ok": ok,
        "a": a,
        "b": b,
        "note": "甲乙两路私有标记分开" if ok else "旁路标记未分开或双线程读串了",
    }
