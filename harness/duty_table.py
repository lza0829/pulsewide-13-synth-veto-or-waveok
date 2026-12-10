from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def duty_rows() -> list[list[str]]:
    rows = []
    for line in (ROOT / "data" / "fixtures" / "duty_expect.txt").read_text(
        encoding="utf-8"
    ).splitlines():
        if not line.strip():
            continue
        parts = line.split()
        rows.append(parts if len(parts) >= 2 else [line, "-"])
    return rows or [["period=16", "duty=6"]]


def dead_rows() -> list[list[str]]:
    rows = []
    for line in (ROOT / "data" / "fixtures" / "dead_cases.txt").read_text(
        encoding="utf-8"
    ).splitlines():
        if line.strip():
            rows.append(line.split(maxsplit=1) if " " in line else [line, ""])
    return rows
