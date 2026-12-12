from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "data" / "fixtures"

# 每一路旁路私有标记里必须带有的本路签名：灯只由本路自己的标记决定，
# 不读取、也不被另一路或本工作区的终局裁决结果影响。
SLOT_SIGNATURE = {"a": "A_HIGH", "b": "B_HIGH"}
SLOT_LABEL = {"a": "甲路旁路通关灯", "b": "乙路旁路通关灯"}
SLOT_DIR = {"a": "slot_a_line", "b": "slot_b_line"}


def _read_marks(name: str) -> list[str]:
    p = FIX / name / "marks.txt"
    return [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def read_slot_dir(path: str | Path, key: str) -> dict:
    """读取单路私有标记并独立点灯；任何异常只灭本路灯，不波及另一路。"""
    sig = SLOT_SIGNATURE.get(key, "")
    label = SLOT_LABEL.get(key, f"{key}路旁路通关灯")
    p = Path(path)
    try:
        marks = [
            ln.strip()
            for ln in (p / "marks.txt").read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]
    except OSError as exc:
        return {
            "key": key,
            "label": label,
            "dir": str(p),
            "on": False,
            "marks": [],
            "signature": sig,
            "detail": f"本路私有标记读取失败：{exc}",
        }
    on = bool(marks) and sig in marks
    if on:
        detail = f"双线程取样读到 {len(marks)} 条私有标记，含本路签名 {sig}，本路灯独立亮"
    elif not marks:
        detail = f"本路标记为空，缺少签名 {sig}，本路灯灭"
    else:
        detail = f"本路标记 {marks} 不含私有签名 {sig}，本路灯灭"
    return {
        "key": key,
        "label": label,
        "dir": str(p),
        "on": on,
        "marks": marks,
        "signature": sig,
        "detail": detail,
    }


def probe_dirs(a_dir: str | Path, b_dir: str | Path) -> dict:
    """双线程并发取样两路；两个 future 各自独立结算，互不串灭。"""
    with ThreadPoolExecutor(max_workers=2) as pool:
        fa = pool.submit(read_slot_dir, a_dir, "a")
        fb = pool.submit(read_slot_dir, b_dir, "b")
        light_a = fa.result()
        light_b = fb.result()
    marks_a, marks_b = light_a["marks"], light_b["marks"]
    separated = bool(marks_a) and bool(marks_b) and marks_a != marks_b
    ok = light_a["on"] and light_b["on"] and separated
    return {
        "ok": ok,
        "a": marks_a,
        "b": marks_b,
        "lights": [light_a, light_b],
        "note": (
            "甲乙两路私有标记分开，双路旁路通关灯各自独立亮灭"
            if ok
            else "旁路标记未分开或某一路灯未亮（两路独立结算，未被串灭）"
        ),
    }


def slot_snapshot() -> dict:
    """正式邻路槽位（已收妥的干净会话）的双灯快照。只读，不写任何槽位文件。"""
    return probe_dirs(FIX / SLOT_DIR["a"], FIX / SLOT_DIR["b"])


def probe_parallel() -> dict:
    """兼容旧调用：返回 a/b 标记与 ok/note，并附带 lights 独立灯态。"""
    return slot_snapshot()
