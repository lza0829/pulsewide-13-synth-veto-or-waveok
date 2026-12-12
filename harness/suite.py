from __future__ import annotations

import subprocess
from pathlib import Path

from harness import (
    acceptance_check,
    duty_table,
    dual_slot,
    sample_cases,
    synth_parse,
    verdict_policy,
    wave_parse,
)

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"

_NOISE = (
    "TB_PASS",
    "TB_FAIL",
    "SIM_PASS",
    "SIM_FAIL",
    "SYNTH_PASS",
    "CONJ_PASS",
    "HOOKS_PASS",
    "Yosys",
    "End of script",
    "Time spent",
    "Logfile hash",
    "CPU:",
    "MEM:",
    "$ne",
    "$not",
    "$reduce",
    "$sub",
    "opt_merge",
    "opt_expr",
    "Number of ",
    "Executing ",
    "Printing ",
    "Removed ",
    "Wire ",
    "Module ",
    "Dumping ",
    "Generating ",
)


def _run(script: str) -> tuple[bool, str]:
    path = ROOT / "scripts" / script
    RUNS.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["sh", str(path)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=180,
    )
    text = ((proc.stdout or "") + chr(10) + (proc.stderr or "")).strip()
    return proc.returncode == 0, text


def _clean_lines(log: str, fallback: list[str]) -> list[str]:
    """只留可读短句；丢掉仿真/综合工具原文与结构包痕迹。"""
    out: list[str] = []
    for ln in (log or "").splitlines():
        s = ln.strip()
        if not s:
            continue
        if s[0] in "{[":
            continue
        if s.startswith("     $") or s.startswith("$"):
            continue
        if any(tok in s for tok in _NOISE):
            continue
        if "=" in s and any(k in s for k in ("period", "duty", "expect_")):
            # 设定行留给表格，不进正文行
            continue
        out.append(s)
    return out[-6:] if out else list(fallback)


def catalog_view() -> dict:
    names = (ROOT / "data" / "fixtures" / "scenario_names.txt").read_text(
        encoding="utf-8"
    ).splitlines()
    return {
        "title": "脉册开场",
        "summary": f"已装夹具 {len(names)} 套，覆盖占空、死区、中途改册、双路与合装",
        "lines": [
            "本册主骨是周期占空与死区，不是片选移位，也不是起止位成帧。",
            "夹具只作现象样本；通关要仿真、综合晒单与页面对拍同时站住。",
        ],
        "table": {
            "headers": ["序号", "夹具"],
            "rows": [[str(i), n] for i, n in enumerate(names, 1)],
        },
        "ok": True,
    }


def period_view() -> dict:
    return {
        "title": "周期刻度",
        "summary": "一圈从零数到期末再回绕",
        "lines": [
            "周期长度决定高低轮换的一圈有多长。",
            "改周期听边由策略空桩决定，题面不点名路径。",
        ],
        "table": {
            "headers": ["刻度", "对外观感"],
            "rows": [["回绕", "期末回到起点"], ["使能", "关掉则停在原地"]],
        },
        "ok": True,
    }


def run_duty() -> dict:
    ok, log = _run("run_duty.sh")
    return {
        "title": "占空对照",
        "summary": "占空夹具已跑通" if ok else "占空对照未过",
        "lines": _clean_lines(
            log,
            ["高电平拍数已与设定对上"] if ok else ["占空高拍数未对上设定"],
        ),
        "table": {"headers": ["设定", "说明"], "rows": duty_table.duty_rows()},
        "ok": ok,
    }


def edges_view() -> dict:
    return {
        "title": "高低边沿",
        "summary": "高脚与低脚对外可核，死区时可同低",
        "lines": [
            "上升沿会记一记戳。",
            "死区空隙里高低可以同时安静。",
        ],
        "table": {
            "headers": ["边沿", "观感"],
            "rows": [["升高", "高脚亮起"], ["降低", "高脚落下"], ["空隙", "高低都安静"]],
        },
        "ok": True,
    }


def run_dead() -> dict:
    ok, log = _run("run_dead.sh")
    return {
        "title": "死区空隙",
        "summary": "死区夹具已跑通" if ok else "死区空隙未过",
        "lines": _clean_lines(
            log,
            ["高低同低的空隙拍数已核"] if ok else ["死区空隙拍数未核过"],
        ),
        "table": {"headers": ["设定", "说明"], "rows": duty_table.dead_rows()},
        "ok": ok,
    }


def run_mid() -> dict:
    ok, log = _run("run_mid.sh")
    return {
        "title": "中途改册",
        "summary": "中途改册激励已跑通" if ok else "中途改册未过",
        "lines": _clean_lines(
            log,
            ["中途改动已按激励走完一圈"] if ok else ["中途改册激励未过"],
        ),
        "ok": ok,
    }


def neighbor_view() -> dict:
    ok_n, log = _run("run_neighbor.sh")
    probe = dual_slot.probe_parallel()
    ok = ok_n and probe["ok"]
    return {
        "title": "双路旁听",
        "summary": probe["note"] if ok else "双路旁听未过",
        "lines": [
            f"甲路私有读：{' '.join(probe['a'])}",
            f"乙路私有读：{' '.join(probe['b'])}",
            *_clean_lines(
                log,
                ["双路激励已分开核对"] if ok_n else ["双路激励未过"],
            ),
        ],
        "table": {
            "headers": ["项", "结果"],
            "rows": [["激励", "通过" if ok_n else "失败"], ["私有读", "分开" if probe["ok"] else "串了"]],
        },
        "lights": probe.get("lights", []),
        "ok": ok,
    }


def neighbor_lights_view() -> dict:
    """只做双线程并发取样，返回两盏各自独立的旁路通关灯（不跑仿真、不碰本路裁决）。"""
    probe = dual_slot.slot_snapshot()
    return {
        "title": "双路旁听 · 旁路通关灯",
        "summary": probe["note"],
        "lines": [f"{light['label']}：{'亮' if light['on'] else '灭'}（{light['detail']}）"
                  for light in probe["lights"]],
        "lights": probe["lights"],
        "ok": probe["ok"],
    }


def batch_view() -> dict:
    ok, log = _run("run_batch.sh")
    return {
        "title": "合装名册",
        "summary": "合装基线已跑" if ok else "合装名册未过",
        "lines": _clean_lines(
            log,
            ["合装名册基线已齐"] if ok else ["合装名册基线未过"],
        ),
        "ok": ok,
    }


def wave_view() -> dict:
    ok, log = _run("run_sim.sh")
    return {
        "title": "波形巡检",
        "summary": "基线波形已绿" if ok else "波形巡检未过",
        "lines": _clean_lines(
            log,
            ["基线高低轮换已能对上夹具"] if ok else ["基线波形巡检未过"],
        ),
        "table": {
            "headers": ["序号", "夹具", "状态"],
            "rows": wave_parse.scenario_rows(),
        },
        "ok": ok,
    }


def run_synth() -> dict:
    ok, log = _run("run_synth.sh")
    st = synth_parse.synth_status()
    clean = ok and not st["latch_hit"]
    board = sample_cases.snapshot()
    return {
        "title": "综合晒单",
        "summary": "综合无锁存痕迹" if clean else "综合晒单未过或仍见锁存痕迹",
        "lines": st["lines"]
        or _clean_lines(
            log,
            ["综合晒单已干净"] if clean else ["综合晒单仍见异常"],
        ),
        # 与终局并读共用同一份样本裁决表述，杜绝晒单页与终局页各说各话
        "wording": board["wording"],
        "board_mode": board["policy"]["mode"],
        "ok": clean,
    }


def run_suite() -> dict:
    ok_c, _log_c = _run("run_conj.sh")
    ok_h, _log_h = _run("run_hooks.sh")
    ok = ok_c and ok_h
    board = sample_cases.snapshot()
    return {
        "title": "终局并读",
        "summary": "仿真与综合合取已过，钩子激励已核" if ok else "终局并读未齐",
        "lines": [
            "波形与综合合取已齐" if ok_c else "波形与综合合取未齐",
            "中途与旁路钩子已核" if ok_h else "中途与旁路钩子未核",
            wave_parse.sim_banner(),
            board["wording"].get("verdict_text", ""),
            board["wording"].get("verdict_detail", ""),
        ],
        "table": {
            "headers": ["项", "结果"],
            "rows": [
                ["波形与综合合取", "通过" if ok_c else "失败"],
                ["中途与旁路钩子", "通过" if ok_h else "失败"],
                ["波形条幅", wave_parse.sim_banner()],
                ["当前裁决口径", board["policy"]["label"]],
                ["主风险样本终局", board["wording"].get("verdict_text", "")],
            ],
        },
        # 样本裁决板：六套样本在两种口径下的逐项证据与亮灭
        "board": board,
        "wording": board["wording"],
        "ok": ok,
    }


def verdict_board_view(mode: str | None = None) -> dict:
    """终局裁决样本板（只读；mode 仅用于临时预览，切换请走 set_verdict_policy）。"""
    board = sample_cases.snapshot(mode)
    pol = board["policy"]
    return {
        "title": "终局并读 · 样本裁决板",
        "summary": f"当前口径「{pol['label']}」：{pol['short']}；六套样本的波形、占空、晒单风险与双口径灯如下。",
        "lines": [
            f"口径轴 {pol['axis']}；选择落盘于 {pol['state_file']}，冷启动照旧（{pol['cold_start_rule']}）。",
            board["wording"].get("verdict_text", ""),
            board["wording"].get("verdict_detail", ""),
        ],
        "policy": pol,
        "board": board,
        "ok": True,
    }


def set_verdict_policy_view(mode: str) -> dict:
    """切换裁决口径并原子落盘；返回切换后的完整样本板供页面即时刷新。"""
    state = verdict_policy.set_mode(mode, by="control-plane")
    board = sample_cases.snapshot(state["mode"])
    return {
        "title": "裁决口径已切换",
        "summary": f"终局并读改用「{state['label']}」，带风险样本亮灭已按新口径重裁",
        "lines": [
            state["rule"],
            f"状态已写入 {state['state_file']}（{state['updated_at']}），冷启动后仍按此口径亮灯。",
        ],
        "policy": state,
        "board": board,
        "wording": board["wording"],
        "ok": True,
    }


def verdict_acceptance_view() -> dict:
    """运行交付验收器（两道独立检查 + 邻路 + 冷启动），返回结构化报告。"""
    report = acceptance_check.run_acceptance()
    board = sample_cases.snapshot()
    return {
        "title": "交付验收 · 两道独立检查",
        "summary": report["summary"],
        "lines": [
            f"[{('PASS' if g['passed'] else 'FAIL')}] {g['title']}："
            + "；".join(f"{it['name']}{'✓' if it['passed'] else '✗'}" for it in g["items"])
            for g in report["groups"]
        ],
        "acceptance": report,
        "policy": board["policy"],
        "board": board,
        "ok": report["ok"],
    }


def guide_view() -> dict:
    return {
        "title": "入门导读",
        "summary": "先看脉册夹具，再跑波形与综合，最后看终局并读",
        "lines": [
            "本观测面只给可读摘要和表格，不展示原始结构包。",
            "主骨是脉宽发生：周期、占空、死区；不要做成片选移位或起止位成帧。",
            "题面只写现象与合取终点，不点名空桩目录。",
        ],
        "ok": True,
    }
