"""Tests for evidence attribution, clue dramaturgy and anti-repetition guides."""

import json
import tempfile
import unittest
from pathlib import Path

import yaml

from imms import assemble, db, evidence_chain, gm_direction, gm_narrator, normalize, replay

ROOT = Path(__file__).resolve().parents[1]


def _h01():
    return yaml.safe_load((ROOT / "scripts" / "H01.yaml").read_text(encoding="utf-8"))["ontology"]


class TestEvidenceChain(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.conn = db.connect(str(Path(self.tmp.name) / "t.db"))
        self.onto = _h01()
        db.save_script(self.conn, self.onto)
        doc, _ = normalize.normalize_persona(self.onto, ROOT / "config")
        db.save_persona_l1(self.conn, "H01", doc)
        self.session = assemble.assemble(self.conn, "H01", "h01_r02")
        self.sid = self.session["session_id"]

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_h01_has_true_timeline_and_attribution(self):
        self.assertTrue(self.onto["timeline_true"])
        self.assertIn("桂姨", "".join(self.onto["timeline_true"]))
        self.assertIn("先后", "".join(self.onto["timeline_true"]))
        for cid in ("h01_c01", "h01_c02", "h01_c03", "h01_c04"):
            attr = evidence_chain.attribution(self.onto, cid)
            self.assertTrue(attr.get("found_by"), cid)
            self.assertTrue(attr.get("proves"), cid)
            self.assertTrue(attr.get("not_proves"), cid)
            joined = "".join(attr.values())
            self.assertNotIn("logLR", joined)
            self.assertNotIn("f_h01_", joined)

    def test_boxed_revealed_ids_normalise(self):
        self.assertEqual(
            gm_direction.revealed_ids(["h01_c03 桂姨木匣里的旧帖|logLR:h01_r01=2.0"]),
            {"h01_c03"})
        self.assertEqual(
            gm_direction.revealed_ids(["c_report 急救初步判断记录|logLR:x=1"]),
            {"c_report"})
        self.assertEqual(gm_direction.revealed_ids(["h01_r01 谁来了"]), set())

    def test_dramaturgy_reads_only_released_clue(self):
        pool = self.onto["clue_pool"]
        c3 = next(s for s in pool if s.startswith("h01_c03"))
        db.set_game_state(self.conn, self.sid, "revealed_clues", [c3])
        db.append_game_event(self.conn, self.sid, 2, "gm:host", "clue_release",
                             {"clue": c3, "facts_now_public": []}, ["public"])
        lines = evidence_chain.dramaturgy_lines(self.conn, self.sid, self.onto, 2)
        joined = "\n".join(lines)
        self.assertIn("发现动作", joined)
        self.assertIn("能证明", joined)
        self.assertIn("不能证明", joined)
        self.assertIn("系统播报", joined)
        self.assertNotIn("工钱簿", joined)
        self.assertEqual(evidence_chain.dramaturgy_lines(self.conn, self.sid, self.onto, 3), [])
        self.assertTrue(evidence_chain.clue_reaction_guide(self.conn, self.sid, self.onto, 3))

    def test_tie_weight_lines_order_direct_first_and_no_verdict(self):
        pool = self.onto["clue_pool"]
        db.set_game_state(self.conn, self.sid, "revealed_clues", list(pool))
        lines = evidence_chain.tie_weight_lines(self.conn, self.sid, self.onto)
        joined = "\n".join(lines)
        self.assertLess(joined.index("亡女的姓名被刮去"), joined.index("胭脂领用日期"))
        self.assertIn("谁也压不倒谁", joined)
        self.assertNotIn("logLR", joined)
        self.assertNotIn("h01_c", joined)

    def test_speech_continuity_guide_guards_repetition(self):
        db.append_game_event(self.conn, self.sid, 1, "ai:h01_r01", "deflect",
                             {"utterance": "阿禾姑娘，你先说完，我听着……"}, ["public"])
        db.append_game_event(self.conn, self.sid, 1, "human:h01_r02", "deflect",
                             {"utterance": "我先不往这个方向说，等桌上的东西摆齐了再说。"}, ["public"])
        lines = evidence_chain.speech_continuity_guide(
            self.conn, self.sid, "ai:h01_r01", 2,
            {"ai:h01_r01": "冥婚·桂姨", "human:h01_r02": "冥婚·阿禾"})
        joined = "\n".join(lines)
        self.assertIn("别重复自己上轮", joined)
        self.assertIn("阿禾", joined)
        self.assertTrue(all(len(line) < 190 for line in lines))
        self.assertEqual(evidence_chain.speech_continuity_guide(
            self.conn, self.sid, "ai:h01_r01", 1), [])

    def test_imagery_guide_flags_overused_motifs(self):
        for rnd in (1, 2, 3):
            db.append_game_event(
                self.conn, self.sid, rnd, "gm:host", "gm_narration",
                {"narration": "雨敲瓦檐，红白两事的灯笼在风里一起晃，半枚胭脂指印还压着。"},
                ["public"])
        lines = evidence_chain.imagery_guide(self.conn, self.sid, 4)
        joined = "\n".join(lines)
        self.assertIn("雨敲瓦檐", joined)
        self.assertIn("最多", joined)

    def test_gm_prompts_carry_dramaturgy_and_weight(self):
        pool = self.onto["clue_pool"]
        c3 = next(s for s in pool if s.startswith("h01_c03"))
        db.set_game_state(self.conn, self.sid, "revealed_clues", [c3])
        db.append_game_event(self.conn, self.sid, 3, "gm:host", "clue_release",
                             {"clue": c3, "facts_now_public": []}, ["public"])
        narration = gm_narrator.build_narration_prompt(self.conn, self.sid, 4)
        self.assertIn("上轮刚摆上桌的线索", narration)
        self.assertIn("系统播报", narration)
        self.assertIn("核心意象", narration)
        tie = gm_narrator.build_vote_prompt(self.conn, self.sid, "tie")
        self.assertIn("证据分量对照", tie)
        reveal = gm_narrator.build_vote_prompt(self.conn, self.sid, "reveal")
        self.assertNotIn("证据分量对照", reveal)

    def test_replay_explains_tie_weight_and_true_timeline(self):
        pool = self.onto["clue_pool"]
        db.set_game_state(self.conn, self.sid, "revealed_clues", list(pool))
        db.append_game_event(self.conn, self.sid, 1, "ai:h01_r01", "assert",
                             {"utterance": "先对帖。"}, ["public"])
        db.append_game_event(self.conn, self.sid, 1, "human:h01_r02", "defend",
                             {"utterance": "我没见过帖。"}, ["public"])
        db.append_game_event(self.conn, self.sid, 1, "gm:host", "vote_cast",
                             {"ballots": [{"voter": "ai:h01_r01", "choice": "human:h01_r02"},
                                          {"voter": "human:h01_r02", "choice": "ai:h01_r01"}]},
                             ["public"])
        result = {"winner": "ai:h01_r01", "tally": {"ai:h01_r01": 1, "human:h01_r02": 1},
                  "tie": True, "solved": True, "tie_resolved_by": "evidence"}
        db.set_game_state(self.conn, self.sid, "result", result)
        doc = replay.build_replay(self.conn, self.sid)
        self.assertNotIn("剧本未提供真实时间线", doc)
        self.assertIn("平票证据权重", doc)
        self.assertIn("亡女的姓名被刮去", doc)


if __name__ == "__main__":
    unittest.main()
