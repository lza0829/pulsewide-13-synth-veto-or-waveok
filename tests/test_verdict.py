"""裁决口径与样本柜的标准库回归测试（不依赖 fastapi/iverilog/yosys）。

运行：
    cd /workspace && python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness import acceptance_check, sample_cases, verdict_policy  # noqa: E402


class VerdictContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.metas = sample_cases.load_cases()
        cls.by_id = {m["id"]: m for m in cls.metas}

    def test_corpus_at_least_four_and_categories(self) -> None:
        self.assertGreaterEqual(len(self.metas), 4)
        cats = {m["category"] for m in self.metas}
        for required in (
            "risk_light",
            "risk_heavy",
            "green",
            "negative_duty",
            "negative_wave",
        ):
            self.assertIn(required, cats)
        self.assertGreaterEqual(
            sum(1 for m in self.metas if m["category"] == "risk_heavy"), 2
        )

    def test_evidence_checks_match_design(self) -> None:
        snap = sample_cases.snapshot(verdict_policy.MODE_VETO)
        rows = {r["id"]: r for r in snap["cases"]}
        self.assertTrue(rows["risk_latch"]["wave"]["ok"])
        self.assertTrue(rows["risk_latch"]["duty"]["ok"])
        self.assertTrue(rows["risk_latch"]["report"]["risk"])
        self.assertEqual(rows["risk_latch"]["report"]["severity"], "light")
        for cid in ("risk_heavy_a", "risk_heavy_b"):
            r = rows[cid]
            self.assertTrue(r["wave"]["ok"] and r["duty"]["ok"])
            self.assertTrue(r["report"]["risk"])
            self.assertEqual(r["report"]["severity"], "heavy")
        self.assertTrue(rows["green_all"]["wave"]["ok"])
        self.assertTrue(rows["green_all"]["duty"]["ok"])
        self.assertFalse(rows["green_all"]["report"]["risk"])
        self.assertTrue(rows["duty_bad"]["wave"]["ok"])
        self.assertFalse(rows["duty_bad"]["duty"]["ok"])
        self.assertFalse(rows["duty_bad"]["report"]["risk"])
        self.assertFalse(rows["wave_bad"]["wave"]["ok"])
        self.assertTrue(rows["wave_bad"]["duty"]["ok"])
        self.assertFalse(rows["wave_bad"]["report"]["risk"])

    def test_two_calibers_oppose_on_risk_and_agree_on_others(self) -> None:
        for cid, want_veto, want_wave in (
            ("risk_latch", False, True),
            ("risk_heavy_a", False, True),
            ("risk_heavy_b", False, True),
            ("green_all", True, True),
            ("duty_bad", False, False),
            ("wave_bad", False, False),
        ):
            row = sample_cases.evaluate_case(self.by_id[cid])
            self.assertEqual(
                row["verdicts"][verdict_policy.MODE_VETO]["pass"],
                want_veto,
                f"{cid} veto",
            )
            self.assertEqual(
                row["verdicts"][verdict_policy.MODE_WAVE]["pass"],
                want_wave,
                f"{cid} waveok",
            )

    def test_policy_persistence_roundtrip(self) -> None:
        old = verdict_policy.get_mode()
        try:
            st = verdict_policy.set_mode(verdict_policy.MODE_WAVE, by="unittest")
            self.assertEqual(st["mode"], verdict_policy.MODE_WAVE)
            self.assertEqual(verdict_policy.get_mode(), verdict_policy.MODE_WAVE)
            st = verdict_policy.set_mode(verdict_policy.MODE_VETO, by="unittest")
            self.assertEqual(verdict_policy.get_mode(), verdict_policy.MODE_VETO)
            with self.assertRaises(ValueError):
                verdict_policy.set_mode("nonsense")
        finally:
            verdict_policy.set_mode(old, by="unittest-restore")

    def test_incomplete_synth_hook_fails_closed_as_risk(self) -> None:
        # 钩残缺：既无 SYNTH_PASS 又无任何锁存证据的晒单摘录，
        # 必须按风险处置，绝不能被当成全绿（页面风险提示不得与实情脱节）。
        with tempfile.TemporaryDirectory() as tmp:
            cdir = Path(tmp)
            (cdir / "synth.log").write_text(
                "yosys preamble\nEstimating number of cells...\n"
                "warning: some unrelated note\n",
                encoding="utf-8",
            )
            rep = sample_cases.read_report(cdir)
            self.assertTrue(rep["risk"])
            self.assertEqual(rep["severity"], "incomplete")
            self.assertFalse(rep["green"])
            self.assertIn("残缺", rep["detail"])

            # 空文件同样是残缺态
            (cdir / "synth.log").write_text("", encoding="utf-8")
            rep_empty = sample_cases.read_report(cdir)
            self.assertTrue(rep_empty["risk"])
            self.assertEqual(rep_empty["severity"], "incomplete")

            # 连 synth.log 都缺失：按未知风险 fail-closed
            (cdir / "synth.log").unlink()
            rep_missing = sample_cases.read_report(cdir)
            self.assertTrue(rep_missing["risk"])
            self.assertEqual(rep_missing["severity"], "unknown")

    def test_full_acceptance_report_passes(self) -> None:
        report = acceptance_check.run_acceptance()
        failed = "\n".join(report["failed"])
        self.assertTrue(report["ok"], f"验收未过：\n{failed}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
