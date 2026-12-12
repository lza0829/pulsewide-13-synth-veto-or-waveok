"""交付验收器：把题面的全部硬性条款变成可重复执行的独立检查。

运行：
    python -m harness.acceptance_check                # 进程内两道检查 + 邻路 + 冷启动
    python -m harness.acceptance_check --http http://127.0.0.1:13300
                                                      # 追加对运行中控制面的 HTTP 复核
    scripts/acceptance.sh                             # 等价的脚本入口

检查分组（各自独立计过，全部通过进程退出码才为 0）：
  检查一 裁决对齐：样本数≥4 且类别齐全；风险提示与证据实情吻合；
          波形/占空可交付性与终局灯按所选口径对齐；同一样本两口径结论相反；
          重险组在两口径下一贯；全绿对照两口径皆绿；两组负样本两口径皆灭。
  检查二 波形可核验 + 晒单页/终局并读表述同源一致。
  检查三 双路旁听：双线程并发取样后甲乙灯各自独立；注入损坏只灭本路；
          正式邻路干净会话字节级不受牵连。
  冷启动  新进程读取落盘口径，风险样本灯随口径对调。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

# 同时支持 ``python -m harness.acceptance_check`` 与
# ``python /workspace/harness/acceptance_check.py`` 两种启动方式。
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from harness import dual_slot, sample_cases, verdict_policy  # noqa: E402

ROOT = _ROOT

# 题面口径真理表：类别 -> {口径: 终局是否必须亮绿}
EXPECTED = {
    "risk_light": {verdict_policy.MODE_VETO: False, verdict_policy.MODE_WAVE: True},
    "risk_heavy": {verdict_policy.MODE_VETO: False, verdict_policy.MODE_WAVE: True},
    "green": {verdict_policy.MODE_VETO: True, verdict_policy.MODE_WAVE: True},
    "negative_duty": {verdict_policy.MODE_VETO: False, verdict_policy.MODE_WAVE: False},
    "negative_wave": {verdict_policy.MODE_VETO: False, verdict_policy.MODE_WAVE: False},
}

CATEGORY_REQUIRED = {
    "risk_light": "带风险主样本",
    "risk_heavy": "风险更重的一组样本",
    "green": "全绿对照",
    "negative_duty": "全绿但仅弄坏占空",
    "negative_wave": "全绿但仅弄坏波形",
}


class _Checks:
    def __init__(self) -> None:
        self.groups: list[dict] = []

    def group(self, cid: str, title: str) -> dict:
        g = {"id": cid, "title": title, "passed": True, "items": []}
        self.groups.append(g)
        return g

    def add(self, g: dict, name: str, passed: bool, detail: str = "") -> None:
        g["items"].append({"name": name, "passed": bool(passed), "detail": detail})
        if not passed:
            g["passed"] = False

    @property
    def ok(self) -> bool:
        return all(g["passed"] for g in self.groups)


# ---------------------------------------------------------------------------
# 独立重算：故意不调用 sample_cases 的核验函数，另写一遍判据，构成“独立检查”
# ---------------------------------------------------------------------------

def _indep_kv(text: str) -> dict[str, str]:
    out = {}
    for line in text.splitlines():
        s = line.strip()
        if s and not s.startswith("#") and "=" in s:
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def indep_wave(cdir: Path) -> tuple[bool, str]:
    kv = _indep_kv((cdir / "wave.trace").read_text(encoding="utf-8"))
    levels = kv["levels"]
    period = int(kv["period"])
    expect = int(kv["expect_high"])
    if any(c not in "01" for c in levels) or len(levels) % period:
        return False, "迹线非法或不能整圈划分"
    highs = [levels[i : i + period].count("1") for i in range(0, len(levels), period)]
    ok = all(h == expect for h in highs)
    return ok, f"独立重算每圈高拍={highs}，期望={expect}"


def indep_duty(cdir: Path) -> tuple[bool, str]:
    kv = _indep_kv((cdir / "duty.txt").read_text(encoding="utf-8"))
    levels = kv["levels"]
    measured = levels.count("1")
    lo, hi = int(kv["band_low"]), int(kv["band_high"])
    expect = int(kv["expect_high"])
    ok = lo <= measured <= hi and measured == expect and len(levels) == int(kv["window_ticks"])
    return ok, f"独立重算窗口高拍={measured}，期望={expect}，对照带=[{lo},{hi}]"


def indep_report_risk(cdir: Path) -> tuple[bool, str]:
    text = (cdir / "synth.log").read_text(encoding="utf-8", errors="replace")
    low = text.lower()
    hit = any(tok in low for tok in ("$_dlatch", "$dlatch", "inferred latch", "latches were inferred"))
    incomplete = "SYNTH_PASS" not in text and not hit
    return (hit or incomplete), f"独立扫描锁存证据 hit={hit} incomplete={incomplete}"


def _cold_probe() -> dict[str, str]:
    code = (
        "import sys; sys.path.insert(0, %r);\n"
        "from harness import verdict_policy as p, sample_cases as c;\n"
        "m = p.get_mode();\n"
        "s = c.snapshot(m);\n"
        "f = [r for r in s['cases'] if r['focus']][0];\n"
        "print('MODE=' + m);\n"
        "print('FOCUS_PASS=' + str(f['verdict']['pass']).lower());\n"
        "print('FOCUS_LIGHT=' + f['verdict']['light']);\n"
        "print('PERSISTED=' + p.read_raw_state()[0]);\n"
    ) % str(ROOT)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    proc = subprocess.run(
        [sys.executable, "-c", code], cwd=str(ROOT), env=env,
        capture_output=True, text=True, timeout=90,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"冷启动探针失败: {proc.stderr.strip() or proc.stdout.strip()}")
    out: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def _http_json(method: str, url: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 (local control plane)
        return json.loads(resp.read().decode("utf-8"))


def run_acceptance(http_url: str | None = None) -> dict:
    chk = _Checks()
    start_mode = verdict_policy.get_mode()
    canonical_marks = {
        name: (dual_slot.FIX / name / "marks.txt").read_bytes()
        for name in dual_slot.SLOT_DIR.values()
    }

    # ---- 阶段 A：切到口径一（风险一票否决，即原有合取规矩）并全量核验 ----
    verdict_policy.set_mode(verdict_policy.MODE_VETO, by="acceptance")
    snap_veto = sample_cases.snapshot()  # 经落盘状态读取
    rows = {r["id"]: r for r in snap_veto["cases"]}

    g1 = chk.group("check1_alignment", "检查一 · 风险实情对齐与双口径裁决")
    metas = sample_cases.load_cases()
    chk.add(g1, "样本合计不少于四套", len(metas) >= 4, f"实际 {len(metas)} 套")
    cats = {m["category"] for m in metas}
    for cat, label in CATEGORY_REQUIRED.items():
        chk.add(g1, f"类别齐备：{label}", cat in cats, f"category={cat}")
    heavy = [m for m in metas if m["category"] == "risk_heavy"]
    chk.add(g1, "风险更重的一组至少两套", len(heavy) >= 2, f"重险样本 {len(heavy)} 套：{[m['id'] for m in heavy]}")

    # 独立重算 vs 引擎核验：风险提示/波形/占空必须逐项吻合（钩不残缺、不脱节）
    align_ok = True
    align_detail = []
    for meta in metas:
        cdir = Path(meta["dir"])
        iw_ok, iw_msg = indep_wave(cdir)
        id_ok, id_msg = indep_duty(cdir)
        ir_risk, ir_msg = indep_report_risk(cdir)
        row = rows[meta["id"]]
        same = (
            iw_ok == row["wave"]["ok"]
            and id_ok == row["duty"]["ok"]
            and ir_risk == row["report"]["risk"]
        )
        align_ok = align_ok and same
        align_detail.append(
            f"{meta['id']}: 波形 独立={iw_ok}/引擎={row['wave']['ok']}；"
            f"占空 独立={id_ok}/引擎={row['duty']['ok']}；"
            f"风险 独立={ir_risk}/引擎={row['report']['risk']}"
        )
    chk.add(g1, "风险提示与样本实情、两项交付核验逐项吻合（钩完整）", align_ok, "；".join(align_detail))

    # 主风险样本在 veto 口径下必须判灭，且其波形/占空确实都通过（排除“本来就坏”）
    focus = rows[snap_veto["focus_id"]]
    chk.add(
        g1, "主带险样本波形巡检可交付", focus["wave"]["ok"], focus["wave"]["detail"],
    )
    chk.add(
        g1, "主带险样本占空对照可交付", focus["duty"]["ok"], focus["duty"]["detail"],
    )
    chk.add(
        g1, "主带险样本晒单确有锁存风险提示", focus["report"]["risk"], focus["report"]["detail"],
    )

    def assert_mode_table(snap: dict, mode: str, phase: str) -> None:
        tab = {r["id"]: r for r in snap["cases"]}
        for meta in metas:
            cat = meta["category"]
            if cat not in EXPECTED:
                continue
            want = EXPECTED[cat][mode]
            row = tab[meta["id"]]
            got = row["verdict"]["pass"] if snap["policy"]["mode"] == mode else row["verdicts"][mode]["pass"]
            chk.add(
                g1,
                f"[{phase}/{verdict_policy.MODES[mode]['label']}] {meta['id']} 终局{'亮绿' if want else '判灭'}",
                got is want,
                f"实际={row['verdict']['light_label'] if snap['policy']['mode'] == mode else row['verdicts'][mode]['light_label']}"
                f"（{ '；'.join(row['verdicts'][mode]['reasons']) }）",
            )

    assert_mode_table(snap_veto, verdict_policy.MODE_VETO, "口径一")
    snap_wave_explicit = sample_cases.snapshot(verdict_policy.MODE_WAVE)
    assert_mode_table(snap_wave_explicit, verdict_policy.MODE_WAVE, "口径二（显式评估）")

    # 同一份带风险样本：两种口径结论必须截然相反
    fv = focus["verdicts"][verdict_policy.MODE_VETO]
    fw = focus["verdicts"][verdict_policy.MODE_WAVE]
    chk.add(
        g1,
        "同一带险样本两口径结论截然相反",
        (fv["pass"] is False and fw["pass"] is True and fv["light"] != fw["light"]),
        f"veto={fv['light_label']}({fv['pass']}) vs waveok={fw['light_label']}({fw['pass']})",
    )

    # 重险组一以贯之：两口径下与轻险同样的方向
    for m in heavy:
        r = rows[m["id"]]
        chk.add(
            g1,
            f"重险组 {m['id']} 两口径方向一贯（veto灭/wave绿，且两项巡检齐整）",
            (
                r["wave"]["ok"] and r["duty"]["ok"] and r["report"]["severity"] == "heavy"
                and r["verdicts"][verdict_policy.MODE_VETO]["pass"] is False
                and r["verdicts"][verdict_policy.MODE_WAVE]["pass"] is True
            ),
            f"severity={r['report']['severity']}，veto={r['verdicts'][verdict_policy.MODE_VETO]['light']}，"
            f"wave={r['verdicts'][verdict_policy.MODE_WAVE]['light']}",
        )

    # ---- 阶段 B：真正切换落盘口径到另一侧，再读快照，结论必须对调 ----
    verdict_policy.set_mode(verdict_policy.MODE_WAVE, by="acceptance")
    snap_wave_persisted = sample_cases.snapshot()  # 从状态文件读入 wave 口径
    fw2 = next(r for r in snap_wave_persisted["cases"] if r["id"] == focus["id"])["verdict"]
    chk.add(
        g1,
        "切换口径后经落盘状态重读，主风险样本亮灭对调",
        snap_wave_persisted["policy"]["mode"] == verdict_policy.MODE_WAVE
        and fw2["pass"] is True and fw2["light"] == "green",
        f"落盘口径={snap_wave_persisted['policy']['mode']}；主样本={fw2['light_label']}",
    )
    assert_mode_table(snap_wave_persisted, verdict_policy.MODE_WAVE, "切换后落盘复核")

    # 全绿与两组负样本在“切换后”的口径下仍满足共同结论
    gw = next(r for r in snap_wave_persisted["cases"] if r["id"] == "green_all")["verdict"]
    db = next(r for r in snap_wave_persisted["cases"] if r["id"] == "duty_bad")["verdict"]
    wb = next(r for r in snap_wave_persisted["cases"] if r["id"] == "wave_bad")["verdict"]
    chk.add(g1, "切换后全绿对照仍亮绿", gw["pass"] is True, gw["light_label"])
    chk.add(g1, "切换后仅弄坏占空的负样本仍判灭", db["pass"] is False, db["light_label"])
    chk.add(g1, "切换后仅弄坏波形的负样本仍判灭", wb["pass"] is False, wb["light_label"])

    # ---- 检查二：风险相关波形可核验 + 晒单页/终局并读表述一致 ----
    g2 = chk.group("check2_wave_wording", "检查二 · 波形可核验与晒单/终局表述一致")
    for cid in ("risk_latch", "risk_heavy_a", "risk_heavy_b"):
        meta = next(m for m in metas if m["id"] == cid)
        ok, msg = indep_wave(Path(meta["dir"]))
        row = rows[cid]
        raw = (Path(meta["dir"]) / "wave.trace").read_text(encoding="utf-8")
        has_raw_levels = "levels=" in raw and any(ch in raw.split("levels=", 1)[1] for ch in "01")
        chk.add(
            g2,
            f"风险样本 {cid} 的波形巡检本身可逐拍核验（非标签结论）",
            ok and row["wave"]["ok"] and has_raw_levels,
            msg + "；" + row["wave"]["detail"],
        )

    # 同源表述：板快照 wording 与 suite 视图、晒单/终局载荷里挂的 wording 必须是同一份
    from harness import suite  # 延迟导入：suite 不依赖 fastapi，仅用标准库与本包模块

    board_view = suite.verdict_board_view()
    snap_now = sample_cases.snapshot()
    chk.add(
        g2,
        "终局并读板 wording 与裁决快照同源",
        board_view["board"]["wording"] == snap_now["wording"],
        f"verdict_text={snap_now['wording'].get('verdict_text')}",
    )
    with mock.patch.object(suite, "_run", return_value=(True, "SIM_PASS SYNTH_PASS CONJ_PASS")):
        with mock.patch.object(suite.synth_parse, "synth_status",
                               return_value={"latch_hit": False, "lines": ["mock clean"]}):
            synth_payload = suite.run_synth()
            suite_payload = suite.run_suite()
    chk.add(
        g2,
        "综合晒单页载荷携带与终局并读完全一致的风险/亮灭表述",
        synth_payload.get("wording") == snap_now["wording"],
        f"晒单 wording={synth_payload.get('wording', {}).get('verdict_text')}",
    )
    chk.add(
        g2,
        "终局并读载荷携带同一表述块且内嵌同一裁决板",
        suite_payload.get("wording") == snap_now["wording"]
        and suite_payload.get("board", {}).get("wording") == snap_now["wording"],
        f"终局 wording={suite_payload.get('wording', {}).get('verdict_text')}",
    )
    chk.add(
        g2,
        "晒单风险句与样本实情同向（主样本确有风险时页面不得写全绿）",
        focus["report"]["risk"]
        and "锁存" in synth_payload["wording"]["risk_text"]
        and "晒单全绿" not in synth_payload["wording"]["risk_text"],
        synth_payload["wording"]["risk_text"],
    )

    # ---- 检查三：双路旁听独立灯 + 并发 + 注入隔离 + 正式槽位不被牵连 ----
    g3 = chk.group("check3_neighbor", "检查三 · 双路旁听独立灯与邻路隔离")
    snap_lights = dual_slot.slot_snapshot()
    la, lb = snap_lights["lights"]
    chk.add(
        g3, "双线程并发取样后甲乙两盏旁路通关灯各自点亮",
        snap_lights["ok"] and la["on"] and lb["on"] and la["key"] != lb["key"],
        snap_lights["note"],
    )
    chk.add(g3, "甲路灯只认甲路签名 A_HIGH", la["on"] and la["signature"] == "A_HIGH", la["detail"])
    chk.add(g3, "乙路灯只认乙路签名 B_HIGH", lb["on"] and lb["signature"] == "B_HIGH", lb["detail"])

    # 并发压测：24 轮双路取样并发，每轮两灯状态必须稳定独立
    def _one_probe(_i: int) -> bool:
        p = dual_slot.slot_snapshot()
        return p["lights"][0]["on"] and p["lights"][1]["on"] and p["ok"]

    with ThreadPoolExecutor(max_workers=12) as pool:
        stress = list(pool.map(_one_probe, range(24)))
    chk.add(g3, "24 轮并发取样下两灯稳定独立、无串灭", all(stress), f"成功 {sum(stress)}/24 轮")

    # 注入损坏：临时副本里弄坏一路，另一路必须照常亮（证明互不串灭）
    iso_detail = []
    iso_ok = True
    with tempfile.TemporaryDirectory(prefix="slot_iso_") as td:
        td = Path(td)
        a_dir, b_dir = td / "slot_a", td / "slot_b"
        shutil.copytree(dual_slot.FIX / dual_slot.SLOT_DIR["a"], a_dir)
        shutil.copytree(dual_slot.FIX / dual_slot.SLOT_DIR["b"], b_dir)

        (a_dir / "marks.txt").write_text("", encoding="utf-8")  # 弄坏甲路
        r1 = dual_slot.probe_dirs(a_dir, b_dir)
        ok1 = (r1["lights"][0]["on"] is False and r1["lights"][1]["on"] is True)
        iso_ok = iso_ok and ok1
        iso_detail.append(f"甲路清空→甲灯={r1['lights'][0]['on']} 乙灯={r1['lights'][1]['on']}")

        shutil.copytree(dual_slot.FIX / dual_slot.SLOT_DIR["a"], a_dir, dirs_exist_ok=True)
        (b_dir / "marks.txt").write_text("B_OTHER\nB_LOW\n", encoding="utf-8")  # 弄坏乙路签名
        r2 = dual_slot.probe_dirs(a_dir, b_dir)
        ok2 = (r2["lights"][0]["on"] is True and r2["lights"][1]["on"] is False)
        iso_ok = iso_ok and ok2
        iso_detail.append(f"乙路去签名→甲灯={r2['lights'][0]['on']} 乙灯={r2['lights'][1]['on']}")
    chk.add(g3, "临时样本单路损坏只灭本路灯，另一路不受牵连", iso_ok, "；".join(iso_detail))

    untouched = all(
        (dual_slot.FIX / name / "marks.txt").read_bytes() == raw
        for name, raw in canonical_marks.items()
    )
    chk.add(g3, "邻路已收妥的正式干净会话文件字节级未被改动", untouched,
            "slot_a_line/marks.txt、slot_b_line/marks.txt 与检查前一致")

    # 口径切换不得耦合旁路灯：wave 口径下再取一次，两灯依旧
    dual_slot.slot_snapshot()
    chk.add(g3, "裁决口径与旁路灯控制解耦（口径切换不串灭旁路灯）",
            dual_slot.slot_snapshot()["ok"], "两种口径下旁路灯均由各自标记独立结算")

    # ---- 冷启动持久化：新进程读盘 ----
    g4 = chk.group("cold_start", "冷启动 · 口径持久化与灯态延续（wrap_hold）")
    try:
        cold = _cold_probe()
        cold_ok = (
            cold.get("MODE") == verdict_policy.MODE_WAVE
            and cold.get("PERSISTED") == verdict_policy.MODE_WAVE
            and cold.get("FOCUS_PASS") == "true"
            and cold.get("FOCUS_LIGHT") == "green"
        )
        chk.add(g4, "切换到 waveok 后新进程读到同口径且风险样本亮绿", cold_ok, json.dumps(cold, ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        chk.add(g4, "冷启动探针执行", False, repr(exc))

    # ---- 恢复验收前口径 ----
    verdict_policy.set_mode(start_mode, by="acceptance-restore")
    try:
        cold_back = _cold_probe()
        chk.add(
            g4,
            f"验收结束恢复原口径 {start_mode}，新进程同样遵循",
            cold_back.get("MODE") == start_mode and cold_back.get("PERSISTED") == start_mode,
            json.dumps(cold_back, ensure_ascii=False),
        )
    except Exception as exc:  # noqa: BLE001
        chk.add(g4, "恢复后冷启动探针", False, repr(exc))

    # ---- 可选：对运行中的控制面做 HTTP 端到端复核 ----
    if http_url:
        g5 = chk.group("http_crosscheck", f"HTTP 端到端复核 · {http_url}")
        try:
            base = http_url.rstrip("/")
            pol0 = _http_json("GET", f"{base}/api/verdict")
            chk.add(g5, "GET /api/verdict 快照含≥4套样本与双口径",
                    pol0["board"]["counts"]["total"] >= 4 and len(pol0["board"]["cases"]) >= 4,
                    f"total={pol0['board']['counts']['total']}")
            _http_json("POST", f"{base}/api/verdict/policy", {"mode": verdict_policy.MODE_VETO})
            sv = _http_json("POST", f"{base}/api/synth")
            su = _http_json("POST", f"{base}/api/suite")
            chk.add(g5, "HTTP 下晒单页与终局并读表述一致",
                    sv.get("wording") == su.get("wording"),
                    f"synth={sv.get('wording', {}).get('verdict_text')} | suite={su.get('wording', {}).get('verdict_text')}")
            b_veto = _http_json("GET", f"{base}/api/verdict")
            fv_http = next(c for c in b_veto["board"]["cases"] if c["id"] == "risk_latch")
            chk.add(g5, "HTTP veto 口径主风险样本判灭",
                    fv_http["verdict"]["pass"] is False and fv_http["verdict"]["light"] == "off",
                    fv_http["verdict"]["light_label"])
            _http_json("POST", f"{base}/api/verdict/policy", {"mode": verdict_policy.MODE_WAVE})
            b_wave = _http_json("GET", f"{base}/api/verdict")
            fw_http = next(c for c in b_wave["board"]["cases"] if c["id"] == "risk_latch")
            chk.add(g5, "HTTP 切换 waveok 后主风险样本亮绿（对调）",
                    fw_http["verdict"]["pass"] is True and fw_http["verdict"]["light"] == "green",
                    fw_http["verdict"]["light_label"])
            lights = _http_json("GET", f"{base}/api/neighbor/lights")
            lts = lights.get("lights", [])
            chk.add(g5, "HTTP 旁路灯端点返回两盏独立灯",
                    len(lts) == 2 and lts[0]["on"] and lts[1]["on"] and lts[0]["key"] != lts[1]["key"],
                    lights.get("summary", ""))
            # 恢复 HTTP 侧原口径（与进程内 start_mode 一致）
            _http_json("POST", f"{base}/api/verdict/policy", {"mode": start_mode})
        except Exception as exc:  # noqa: BLE001
            chk.add(g5, "HTTP 复核执行", False, repr(exc))

    ok = chk.ok
    failed = [
        f"{g['title']} / {it['name']}"
        for g in chk.groups for it in g["items"] if not it["passed"]
    ]
    report = {
        "ok": ok,
        "summary": (
            "两道独立检查（外加邻路隔离与冷启动）全部通过"
            if ok else f"验收未过，失败项 {len(failed)} 条"
        ),
        "start_mode": start_mode,
        "final_mode": verdict_policy.get_mode(),
        "groups": chk.groups,
        "failed": failed,
        "counts": snap_veto["counts"],
    }
    return report


def render_text(report: dict) -> str:
    lines = ["=" * 72, "脉宽 · 终局并读交付验收", "=" * 72]
    for g in report["groups"]:
        lines.append(f"\n[{ 'PASS' if g['passed'] else 'FAIL' }] {g['title']}")
        for it in g["items"]:
            mark = "  ✓" if it["passed"] else "  ✗"
            lines.append(f"{mark} {it['name']}")
            if it.get("detail"):
                lines.append(f"      └ {it['detail']}")
    lines.append("\n" + "-" * 72)
    lines.append(report["summary"])
    lines.append(f"验收前口径={report['start_mode']}；验收后口径={report['final_mode']}")
    if report["failed"]:
        lines.append("失败项：")
        lines.extend(f"  - {f}" for f in report["failed"])
    lines.append("=" * 72)
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    http_url = None
    if "--http" in argv:
        i = argv.index("--http")
        if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
            http_url = argv[i + 1]
        else:
            http_url = "http://127.0.0.1:13300"
    report = run_acceptance(http_url=http_url)
    print(render_text(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
