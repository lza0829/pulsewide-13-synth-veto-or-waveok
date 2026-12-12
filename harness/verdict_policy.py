"""终局裁决口径：风险一票否决（synth_veto）与只认波形占空（synth_waveok）。

口径选择持久化到 ``data/runs/verdict_policy.json``：
- 控制面切换后落盘；
- 冷启动（新 Python/uvicorn 进程）读取同一文件，通关灯仍遵循同一口径
  （对应策略轴 ``wrap_hold``）。

两个口径的轴标识锚定 ``policies/synth_veto`` 与 ``policies/synth_waveok``
两个策略空桩目录；空桩只作轴名锚点，真正裁决在本模块与 sample_cases。
"""

from __future__ import annotations

import datetime as _dt
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"
STATE_PATH = RUNS / "verdict_policy.json"

MODE_VETO = "synth_veto"
MODE_WAVE = "synth_waveok"
DEFAULT_MODE = MODE_VETO

MODES: dict[str, dict[str, Any]] = {
    MODE_VETO: {
        "key": MODE_VETO,
        "axis": "policies/synth_veto",
        "label": "风险一票否决",
        "short": "综合晒单未亮绿，终局并读即判灭",
        "rule": (
            "终局并读 = 波形巡检通过 且 占空对照通过 且 综合晒单全绿；"
            "晒单一旦挂出锁存风险提示，哪怕波形巡检与占空对照表面齐整，终局灯也必须判灭。"
        ),
        "report_risk_kills": True,
    },
    MODE_WAVE: {
        "key": MODE_WAVE,
        "axis": "policies/synth_waveok",
        "label": "只认波形与占空",
        "short": "风险提示不单独把通关灯打灭",
        "rule": (
            "终局并读只检查波形巡检与占空对照两处是否通过；"
            "综合晒单上的风险提示只作旁注，不得单独把终局通关结果判灭。"
        ),
        "report_risk_kills": False,
    },
}


def _now() -> str:
    return _dt.datetime.now().replace(microsecond=0).isoformat()


def normalize(mode: str | None) -> str | None:
    """接受轴名/中文口径名/常见别名，归一到 MODE_*；无法识别返回 None。"""
    if mode is None:
        return None
    m = str(mode).strip()
    if m in MODES:
        return m
    aliases = {
        "veto": MODE_VETO,
        "risk_veto": MODE_VETO,
        "risk-veto": MODE_VETO,
        "一票否决": MODE_VETO,
        "风险一票否决": MODE_VETO,
        "否决": MODE_VETO,
        "waveok": MODE_WAVE,
        "wave_only": MODE_WAVE,
        "wave-duty": MODE_WAVE,
        "wave_duty_only": MODE_WAVE,
        "只认波形与占空": MODE_WAVE,
        "波形与占空为准": MODE_WAVE,
        "只认波形占空": MODE_WAVE,
    }
    return aliases.get(m.lower() if m.isascii() else m)


def read_raw_state() -> tuple[str, dict[str, Any]]:
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        mode = data.get("mode")
        if mode in MODES:
            return mode, data if isinstance(data, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    return DEFAULT_MODE, {}


def get_mode() -> str:
    """冷启动入口：新进程直接读盘，缺省回到风险一票否决（原有合取规矩）。"""
    return read_raw_state()[0]


def policy_state(mode: str | None = None) -> dict[str, Any]:
    requested = normalize(mode)
    persisted, raw = read_raw_state()
    active = requested or persisted
    axis_exists = (ROOT / MODES[active]["axis"]).is_dir()
    active_meta = dict(MODES[active])
    return {
        **active_meta,
        "mode": active,
        "default_mode": DEFAULT_MODE,
        "persisted_mode": persisted,
        "persisted": STATE_PATH.exists(),
        "state_file": str(STATE_PATH.relative_to(ROOT)),
        "updated_at": raw.get("updated_at", ""),
        "updated_by": raw.get("updated_by", ""),
        "axis_dir_present": axis_exists,
        "cold_start_rule": "新进程读取同一状态文件，通关灯仍遵循当前口径（wrap_hold）",
        "modes": [dict(v) for v in MODES.values()],
    }


def set_mode(mode: str, by: str = "control-plane") -> dict[str, Any]:
    m = normalize(mode)
    if m is None:
        raise ValueError(f"未知裁决口径: {mode!r}；可选 {sorted(MODES)}")
    RUNS.mkdir(parents=True, exist_ok=True)
    payload = {"mode": m, "updated_at": _now(), "updated_by": by}
    tmp = STATE_PATH.with_name(STATE_PATH.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(STATE_PATH)  # 原子落盘，冷启动不会读到半截
    return policy_state(m)


def adjudicate(
    wave_ok: bool,
    duty_ok: bool,
    report_green: bool,
    mode: str | None = None,
) -> dict[str, Any]:
    """按指定口径对三项交付事实作终局裁决。

    ``report_green`` 表示综合晒单是否无锁存风险（True=全绿）。
    波形/占空是两种口径共同的硬条件；晒单风险仅在 veto 口径下有否决权。
    """
    m = normalize(mode) or get_mode()
    wave_ok = bool(wave_ok)
    duty_ok = bool(duty_ok)
    report_green = bool(report_green)
    base = wave_ok and duty_ok
    veto = MODES[m]["report_risk_kills"]

    reasons: list[str] = []
    if not wave_ok:
        reasons.append("波形巡检未过，波形不能交付")
    if not duty_ok:
        reasons.append("占空对照未过，占空不能交付")
    if not report_green:
        if veto:
            reasons.append("综合晒单挂出锁存风险提示：风险一票否决，终局判灭")
        else:
            reasons.append("综合晒单有风险提示，但本口径只认波形与占空，风险不单独灭灯")

    passed = base and (report_green if veto else True)
    if passed and not reasons:
        if veto:
            reasons.append("波形巡检与占空对照双双通过，且综合晒单全绿，符合风险一票否决口径，放行")
        else:
            reasons.append("波形巡检与占空对照双双通过，符合只认波形与占空口径，放行")
    return {
        "mode": m,
        "mode_label": MODES[m]["label"],
        "pass": passed,
        "light": "green" if passed else "off",
        "light_label": "亮绿" if passed else "判灭",
        "wave_ok": wave_ok,
        "duty_ok": duty_ok,
        "report_green": report_green,
        "report_risk": not report_green,
        "risk_veto_applied": veto and not report_green,
        "reasons": reasons,
    }


def _main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[1] == "get":
        print(get_mode())
        return 0
    if len(argv) >= 3 and argv[1] == "set":
        try:
            st = set_mode(argv[2], by="cli")
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        print(st["mode"])
        return 0
    print("用法: python -m harness.verdict_policy get | set <synth_veto|synth_waveok>")
    return 2


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv))
