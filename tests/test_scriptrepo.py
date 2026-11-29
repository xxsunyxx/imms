"""Unified external YAML script repository: envelope, authority, isolation."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from _fixture import make_session_db  # noqa: E402
from imms import db, scriptrepo, scriptstore, timeline_infer  # noqa: E402


class TestScriptRepo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn, self.session = make_session_db(Path(self.tmp.name) / "t.db")
        self.addCleanup(self.conn.close)
        self.sid = self.session["script_id"]

    def test_envelope_mirrors_db_shape(self):
        env = scriptrepo.envelope(self.conn, self.sid)
        for key in ("envelope_version", "script_id", "title", "created_at",
                    "source_files", "ontology", "persona_l1", "registry",
                    "skeletons", "script_events"):
            self.assertIn(key, env)
        self.assertEqual(env["script_id"], self.sid)
        self.assertEqual(env["envelope_version"], "1.0")
        self.assertTrue(scriptstore.round_trip_ok(env))

    def test_yaml_is_authoritative_over_db_mirror(self):
        path = scriptstore.script_path(scriptrepo.root(self.conn), self.sid)
        env = scriptstore.read_script(path)
        original = env["ontology"].get("title")
        env["ontology"]["title"] = original + " [edited]"
        path.write_text(scriptstore.dump_yaml(env), encoding="utf-8")
        self.assertEqual(scriptrepo.get(self.conn, self.sid)["title"], original + " [edited]")
        mirror = self.conn.execute(
            "SELECT title FROM scripts WHERE script_id=?", (self.sid,)
        ).fetchone()["title"]
        self.assertEqual(mirror, original)

    def test_missing_yaml_falls_back_to_db_mirror(self):
        path = scriptstore.script_path(scriptrepo.root(self.conn), self.sid)
        expected = scriptrepo.get(self.conn, self.sid)["title"]
        path.unlink()
        self.assertEqual(scriptrepo.get(self.conn, self.sid)["title"], expected)

    def test_missing_script_raises_not_found(self):
        with self.assertRaises(ValueError) as ctx:
            scriptrepo.get(self.conn, "no-such-script")
        self.assertIn("ERR_SCRIPT_NOT_FOUND", str(ctx.exception))

    def test_memory_db_has_isolated_scripts_dir(self):
        mem = db.connect(":memory:")
        self.addCleanup(mem.close)
        self.assertNotEqual(scriptrepo.root(mem), scriptrepo.root(self.conn))
        self.assertIn("imms_mem_scripts_", str(scriptrepo.root(mem)))

    def test_migrate_all_merges_two_dbs_without_duplicates(self):
        src = db.connect(str(Path(self.tmp.name) / "src.db"))
        self.addCleanup(src.close)
        foreign = json.loads((ROOT / "examples" / "scripts" / "o09_with_evidence.json").read_text(encoding="utf-8"))
        foreign["script_id"] = "foreign_only"
        db.save_script(src, foreign)
        result = scriptrepo.migrate_all(self.conn, [src])
        ids = {item["script_id"] for item in result["scripts"]}
        self.assertIn("foreign_only", ids)
        self.assertEqual(len(ids), len(result["scripts"]))
        self.assertTrue(scriptstore.script_path(
            scriptrepo.root(self.conn), "foreign_only").exists())

    def test_lift_timeline_marks_provenance_and_preserves_source(self):
        onto = scriptrepo.get(self.conn, self.sid)
        onto["timeline_true"] = []
        onto["truth_graph"] = ["监控在 21:40 到 22:10 之间恰好维护。",
                                "房门整晚紧闭，没有任何人进出。"]
        scriptrepo.put(self.conn, onto)
        result = scriptrepo.lift_timelines(self.conn, self.sid)
        self.assertEqual(len(result["written"]), 1)
        updated = scriptrepo.get(self.conn, self.sid)
        self.assertIn("监控在 21:40 到 22:10 之间恰好维护。", updated["timeline_true"])
        prov = next(p for p in updated["timeline_provenance"]
                    if "21:40" in p["source_quote"])
        self.assertTrue(prov["inferred"])
        self.assertEqual(prov["source_field"], "truth_graph")

    def test_lift_timeline_skips_declared_and_reports_gaps(self):
        onto = scriptrepo.get(self.conn, self.sid)
        onto["timeline_true"] = ["21:50 原始声明"]
        scriptrepo.put(self.conn, onto)
        result = scriptrepo.lift_timelines(self.conn, self.sid)
        self.assertEqual(result["skipped"][0]["reason"], "already_declared")
        self.assertEqual(scriptrepo.get(self.conn, self.sid)["timeline_true"],
                         ["21:50 原始声明"])

        onto["timeline_true"] = []
        onto["truth_graph"] = ["没有时间标记的普通叙述。"]
        onto["facts"] = [{"id": "f_plain", "content": "一段没有任何时刻的陈述。"}]
        scriptrepo.put(self.conn, onto)
        result = scriptrepo.lift_timelines(self.conn, self.sid)
        self.assertTrue(any(g["reason"] == "no_precise_clock_anchor"
                            for g in result["gaps"]))
        self.assertEqual(scriptrepo.get(self.conn, self.sid)["timeline_true"], [])

    def test_stage_labels_are_not_case_timestamps(self):
        self.assertFalse(timeline_infer.has_time_marker("- 第三幕：开场就发现了尸体。"))
        self.assertTrue(timeline_infer.has_time_marker("- 第三幕：22:30 发现尸体。"))

    def test_prose_time_words_are_not_timestamps(self):
        """Relative prose is narrative colour, not an orderable anchor."""
        for text in ("去年摸鱼时把奖品填错了", "今晚值班：全体", "当晚罐头没开",
                     "子时点名", "次日清晨才被发现"):
            self.assertFalse(timeline_infer.has_time_marker(text), text)
        self.assertTrue(timeline_infer.has_time_marker("监控在 21:52 被改过"))

    def test_redo_discards_earlier_prose_inference(self):
        onto = scriptrepo.get(self.conn, self.sid)
        onto["timeline_true"] = ["去年他改过奖品库"]
        onto["timeline_provenance"] = [{
            "line": "去年他改过奖品库", "source_field": "truth_graph",
            "source_quote": "去年他改过奖品库", "inferred": True, "minute": None,
        }]
        scriptrepo.put(self.conn, onto)
        result = scriptrepo.lift_timelines(self.conn, self.sid, redo=True)
        self.assertEqual(result["redone"], [self.sid])
        updated = scriptrepo.get(self.conn, self.sid)
        self.assertNotIn("去年他改过奖品库", updated.get("timeline_true") or [])

    def test_validate_reports_gaps_without_mutation(self):
        report = scriptrepo.validate(self.conn, self.sid)
        self.assertTrue(report["yaml_ok"])
        self.assertEqual(report["envelope_version"], "1.0")
        self.assertIsInstance(report["gaps"], list)

    def test_sync_rehydrates_envelope_rows_into_db(self):
        env = scriptrepo.envelope(self.conn, self.sid)
        env["persona_l1"] = [{
            "character_id": "lin_wanqiu", "key": "OCEAN.O",
            "extraction_version": 99, "data_json": "{}", "created_at": "t",
        }]
        scriptstore.write_script(scriptrepo.root(self.conn), env)
        result = scriptrepo.sync_to_db(self.conn, self.sid)
        self.assertEqual(result["script_id"], self.sid)
        row = self.conn.execute(
            "SELECT extraction_version FROM persona_l1 WHERE key='OCEAN.O' AND extraction_version=99"
        ).fetchone()
        self.assertIsNotNone(row)


if __name__ == "__main__":
    unittest.main()
