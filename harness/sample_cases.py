"""样本柜：六套样本的证据核验与双口径终局快照。

样本目录 ``data/fixtures/cases/<case_id>/`` 每套含三类落盘证据：

- ``wave.trace``  波形巡检逐拍电平迹线（``levels`` 为 0/1 串），
  核验方按 ``period`` 分圈重算每圈高拍数、边沿位置，不只看“通过”标签；
- ``duty.txt``    占空对照窗口电平记录，重算高拍数并对照 ``[band_low, band_high]``
  与 ``expect_high``；
- ``synth.log``   综合晒单摘录，复用 :func:`harness.synth_parse.latch_hit`
  同一把钩判锁存风险，并统计标记种类与命中次数以区分轻/重险。

``case.json`` 只给样本名、类别与解析参数，**不含裁决结论**；
风险与通关结论全部由证据 + :mod:`harness.verdict_policy` 推出。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from harness import synth_parse, verdict_policy

ROOT = Path(__file__).resolve().parents[1]
CASES_DIR = ROOT / "data" / "fixtures" / "cases"

CATEGORY_LABELS = {
    "risk_light": "带风险·轻锁存",
    "risk_heavy": "带风险·重锁存组",
    "green": "全绿对照",
    "negative_duty": "反向负样本·弄坏占空",
    "negative_wave": "反向负样本·弄坏波形",
}


def _parse_kv(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        out[key.strip()] = val.strip()
    return out


def _edges(levels: str) -> tuple[list[int], list[int]]:
    """返回（上升沿位置, 下降沿位置）；窗口首拍为高时记 t=0 处上升。"""
    rises: list[int] = []
    falls: list[int] = []
    prev = "0"
    for i, ch in enumerate(levels):
        if ch == "1" and prev == "0":
            rises.append(i)
        elif ch == "0" and prev == "1":
            falls.append(i)
        prev = ch
    return rises, falls


def verify_wave(cdir: Path) -> dict[str, Any]:
    """独立重算波形迹线，返回可核验的波形交付结论与明细。"""
    path = cdir / "wave.trace"
    if not path.exists():
        return {"ok": False, "kind": "wave", "detail": "缺少 wave.trace 波形迹线", "evidence": {}}
    kv = _parse_kv(path.read_text(encoding="utf-8", errors="replace"))
    levels = kv.get("levels", "")
    try:
        period = int(kv.get("period", "0"))
        expect_high = int(kv.get("expect_high", "-1"))
        cycles_decl = int(kv.get("cycles", "0"))
    except ValueError:
        return {"ok": False, "kind": "wave", "detail": "wave.trace 参数不可解析", "evidence": {}}

    problems: list[str] = []
    if not levels or any(ch not in "01" for ch in levels):
        problems.append("levels 不是纯 0/1 逐拍电平串")
    if period <= 0 or len(levels) % period != 0:
        problems.append(f"迹线长度 {len(levels)} 不能按周期 {period} 整圈划分")
    cycles = len(levels) // period if period > 0 else 0
    if cycles_decl and cycles != cycles_decl:
        problems.append(f"圈数 {cycles} 与声明 {cycles_decl} 不符")

    per_cycle_high: list[int] = []
    if period > 0 and len(levels) % period == 0:
        per_cycle_high = [levels[i * period : (i + 1) * period].count("1") for i in range(cycles)]
        if expect_high >= 0 and any(h != expect_high for h in per_cycle_high):
            bad = [i + 1 for i, h in enumerate(per_cycle_high) if h != expect_high]
            problems.append(
                f"第 {bad} 圈高拍数 {[h for h in per_cycle_high if h != expect_high]} "
                f"与规格 {expect_high} 不符"
            )

    rises, falls = _edges(levels) if levels and all(ch in "01" for ch in levels) else ([], [])
    ok = not problems
    if ok:
        detail = (
            f"逐拍重算 {cycles} 圈×{period} 拍，每圈高拍 {per_cycle_high[0]}（规格 {expect_high}）；"
            f"上升沿@{rises}，下降沿@{falls}"
        )
    else:
        detail = "波形巡检不可交付：" + "；".join(problems)
    return {
        "ok": ok,
        "kind": "wave",
        "detail": detail,
        "evidence": {
            "trace_file": "wave.trace",
            "total_ticks": len(levels),
            "period": period,
            "expect_high": expect_high,
            "cycles": cycles,
            "high_per_cycle": per_cycle_high,
            "rises": rises,
            "falls": falls,
        },
        "problems": problems,
    }


def verify_duty(cdir: Path) -> dict[str, Any]:
    """重算占空窗口高拍数，并对照容许带与期望值。"""
    path = cdir / "duty.txt"
    if not path.exists():
        return {"ok": False, "kind": "duty", "detail": "缺少 duty.txt 占空对照记录", "evidence": {}}
    kv = _parse_kv(path.read_text(encoding="utf-8", errors="replace"))
    levels = kv.get("levels", "")
    try:
        window = int(kv.get("window_ticks", "0"))
        expect_high = int(kv.get("expect_high", "-1"))
        band_low = int(kv.get("band_low", "0"))
        band_high = int(kv.get("band_high", "0"))
        declared_measured = int(kv.get("measured_high", "-1"))
    except ValueError:
        return {"ok": False, "kind": "duty", "detail": "duty.txt 参数不可解析", "evidence": {}}

    problems: list[str] = []
    if not levels or any(ch not in "01" for ch in levels):
        problems.append("levels 不是纯 0/1 窗口电平串")
    measured = levels.count("1") if levels else -1
    if window and len(levels) != window:
        problems.append(f"窗口电平长度 {len(levels)} 与 window_ticks={window} 不符")
    if declared_measured is not None and declared_measured >= 0 and declared_measured != measured:
        problems.append(f"记录自报高拍 {declared_measured} 与逐拍重算 {measured} 不一致（钩失真）")
    if not (band_low <= measured <= band_high):
        problems.append(f"实测高拍 {measured} 落在对照带 [{band_low},{band_high}] 之外")
    if expect_high >= 0 and measured != expect_high:
        problems.append(f"实测高拍 {measured} 与设定期望 {expect_high} 不符")

    ok = not problems
    if ok:
        detail = f"窗口 {len(levels)} 拍逐拍重算高拍 {measured}，等于期望 {expect_high} 且在对照带 [{band_low},{band_high}] 内"
    else:
        detail = "占空对照不可交付：" + "；".join(problems)
    return {
        "ok": ok,
        "kind": "duty",
        "detail": detail,
        "evidence": {
            "record_file": "duty.txt",
            "window_ticks": len(levels),
            "measured_high": measured,
            "expect_high": expect_high,
            "band": [band_low, band_high],
            "declared_measured": declared_measured,
        },
        "problems": problems,
    }


_LATCH_CLASSES = {
    "cell_marker": ("$_dlatch", "$dlatch"),
    "wording": ("inferred latch", "latches were inferred"),
}


def read_report(cdir: Path) -> dict[str, Any]:
    """用生产同款 latch_hit 钩解析晒单摘录，并给出风险等级与证据计数。"""
    path = cdir / "synth.log"
    if not path.exists():
        return {
            "risk": True,
            "severity": "unknown",
            "ok": False,
            "detail": "缺少 synth.log 综合晒单（钩残缺，按风险处置）",
            "marker_hits": {},
            "classes": [],
            "synth_pass_marker": False,
            "hook": "synth_parse.latch_hit",
        }
    text = path.read_text(encoding="utf-8", errors="replace")
    low = text.lower()

    # 与 scripts/run_synth.sh 的两道 grep、synth_parse.latch_hit 同一判据
    hook_hit = synth_parse.latch_hit(text)
    pass_marker = "SYNTH_PASS" in text
    # 残缺态防护：既无通过标记又无任何锁存证据的晒单，不能被当成全绿
    incomplete = (not pass_marker) and (not hook_hit)
    risk = hook_hit or incomplete

    hits: dict[str, int] = {}
    classes: list[str] = []
    total = 0
    for cls, toks in _LATCH_CLASSES.items():
        cnt = 0
        for tok in toks:
            c = low.count(tok.lower())
            hits[tok] = c
            cnt += c
        if cnt > 0:
            classes.append(cls)
        total += cnt

    if not risk:
        severity = "none"
        detail = "综合晒单给出 SYNTH_PASS 且无锁存标记/措辞，晒单全绿"
    elif incomplete:
        severity = "incomplete"
        detail = "综合晒单钩处于残缺态：缺 SYNTH_PASS 也无锁存证据，风险提示不得与实情脱节"
    else:
        explicit = hits.get("$_dlatch", 0) + hits.get("$dlatch", 0)
        wording = hits.get("inferred latch", 0) + hits.get("latches were inferred", 0)
        if explicit >= 2 or (len(classes) >= 2 and total >= 3) or total >= 4:
            severity = "heavy"
            detail = f"晒单挂重锁存风险：单元标记 {explicit} 处、推断措辞 {wording} 处，证据类 {classes}"
        else:
            severity = "light"
            detail = f"晒单挂锁存风险：命中证据 {total} 处（{classes}），按锁存风险提示"
    return {
        "risk": risk,
        "green": not risk,
        "severity": severity,
        "ok": pass_marker or hook_hit,
        "detail": detail,
        "marker_hits": hits,
        "evidence_total": total,
        "classes": classes,
        "synth_pass_marker": pass_marker,
        "hook": "synth_parse.latch_hit",
    }


def load_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    if not CASES_DIR.exists():
        return cases
    for cdir in sorted(p for p in CASES_DIR.iterdir() if p.is_dir()):
        meta_path = cdir / "case.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["dir"] = str(cdir)
        cases.append(meta)
    cases.sort(key=lambda c: (int(c.get("order", 999)), c["id"]))
    return cases


def evaluate_case(meta: dict[str, Any], mode: str | None = None) -> dict[str, Any]:
    cdir = Path(meta["dir"])
    wave = verify_wave(cdir)
    duty = verify_duty(cdir)
    report = read_report(cdir)
    verdict = verdict_policy.adjudicate(
        wave_ok=wave["ok"],
        duty_ok=duty["ok"],
        report_green=report["green"],
        mode=mode,
    )
    all_modes = {
        mkey: verdict_policy.adjudicate(
            wave_ok=wave["ok"],
            duty_ok=duty["ok"],
            report_green=report["green"],
            mode=mkey,
        )
        for mkey in verdict_policy.MODES
    }
    return {
        "id": meta["id"],
        "name": meta.get("name", meta["id"]),
        "category": meta.get("category", ""),
        "category_label": CATEGORY_LABELS.get(meta.get("category", ""), meta.get("category", "")),
        "order": int(meta.get("order", 999)),
        "focus": bool(meta.get("focus")),
        "note": meta.get("note", ""),
        "wave": wave,
        "duty": duty,
        "report": report,
        "verdict": verdict,
        "verdicts": all_modes,
    }


def focus_wording(row: dict[str, Any]) -> dict[str, str]:
    """晒单页与终局并读页共用的同一句式块（同源，保证表述一致）。"""
    v = row["verdict"]
    r = row["report"]
    if r["risk"]:
        risk_text = f"综合晒单风险提示：{r['detail']}"
    else:
        risk_text = "综合晒单风险提示：晒单全绿，未见锁存风险"
    verdict_text = f"终局并读（{v['mode_label']}）：{v['light_label']}"
    detail_text = "；".join(v["reasons"]) or "波形巡检与占空对照均通过，晒单全绿"
    return {
        "focus_id": row["id"],
        "mode": v["mode"],
        "mode_label": v["mode_label"],
        "risk_text": risk_text,
        "verdict_text": verdict_text,
        "verdict_detail": detail_text,
        "light": v["light"],
        "pass": str(v["pass"]).lower(),
    }


def snapshot(mode: str | None = None) -> dict[str, Any]:
    """页面与验收共用的唯一裁决快照。"""
    state = verdict_policy.policy_state(mode)
    rows = [evaluate_case(meta, state["mode"]) for meta in load_cases()]
    focus = next((r for r in rows if r.get("focus")), rows[0] if rows else None)
    wording = focus_wording(focus) if focus else {}
    summary_counts = {
        "total": len(rows),
        "risk_cases": sum(1 for r in rows if r["report"]["risk"]),
        "heavy_risk": sum(1 for r in rows if r["report"]["severity"] == "heavy"),
        "green_cases": sum(1 for r in rows if not r["report"]["risk"]),
        "wave_pass": sum(1 for r in rows if r["wave"]["ok"]),
        "duty_pass": sum(1 for r in rows if r["duty"]["ok"]),
        "current_green": sum(1 for r in rows if r["verdict"]["pass"]),
        "veto_green": sum(1 for r in rows if r["verdicts"][verdict_policy.MODE_VETO]["pass"]),
        "waveonly_green": sum(1 for r in rows if r["verdicts"][verdict_policy.MODE_WAVE]["pass"]),
    }
    return {
        "policy": state,
        "cases": rows,
        "focus_id": focus["id"] if focus else None,
        "wording": wording,
        "counts": summary_counts,
    }
