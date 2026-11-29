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

    def test_migrate_keeps_higher_quality_tier(self):
        def _onto(full):
            return {
                "script_id": "rank_case", "title": "rank_case",
                "characters": [{"id": "k", "name": "K"}],
                "clues": [{"id": "c1", "content": "线索"}],
                "facts": [{"id": "f1", "content": "事实"}],
                "evaluation": {
                    "killer_id": "k",
                    "required_fact_ids": ["f1"] if full else [],
                },
                "timeline_true": ["21:00 事件"] if full else [],
            }
        db.save_script(self.conn, _onto(full=True))
        sub = Path(self.tmp.name) / "rank_src"
        sub.mkdir()
        src = db.connect(str(sub / "rank_src.db"))
        self.addCleanup(src.close)
        db.save_script(src, _onto(full=False))

        scriptrepo.migrate_all(self.conn, [src])
        self.assertEqual(
            scriptrepo.get(self.conn, "rank_case")["timeline_true"],
            ["21:00 事件"],
        )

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

    def _seed_l1_row(self):
        self.conn.execute(
            "INSERT INTO persona_l1(script_id,character_id,key,extraction_version,data_json,created_at)"
            " VALUES(?,?,?,?,?,?)",
            (self.sid, "lin_wanqiu", "OCEAN.O", 77, "{}", "t"),
        )
        self.conn.commit()

    def test_load_envelope_fallback_keeps_db_metadata(self):
        self._seed_l1_row()
        scriptstore.script_path(scriptrepo.root(self.conn), self.sid).unlink()
        env = db.load_envelope(self.conn, self.sid)
        versions = [r["extraction_version"] for r in env["persona_l1"]]
        self.assertIn(77, versions)
        self.assertGreater(len(versions), 1)

    def test_backfill_fills_only_empty_rows_and_keeps_yaml_ontology(self):
        self._seed_l1_row()
        path = scriptstore.script_path(scriptrepo.root(self.conn), self.sid)
        env = scriptstore.read_script(path)
        env["ontology"]["title"] = "YAML 权威标题"
        env["persona_l1"] = []
        path.write_text(scriptstore.dump_yaml(env), encoding="utf-8")

        result = scriptrepo.backfill_from_db(self.conn, self.sid)
        self.assertGreater(result["written"][0]["persona_l1_rows"], 1)
        after = scriptstore.read_script(path)
        self.assertEqual(after["ontology"]["title"], "YAML 权威标题")
        self.assertIn(77, [r["extraction_version"] for r in after["persona_l1"]])

        again = scriptrepo.backfill_from_db(self.conn, self.sid)
        self.assertEqual(again["written"], [])
        self.assertEqual(again["unchanged"], 1)

    def test_yaml_round_trip_restores_l1_rows(self):
        self._seed_l1_row()
        scriptrepo.backfill_from_db(self.conn, self.sid)
        rebuilt = db.connect(str(Path(self.tmp.name) / "rebuilt.db"))
        self.addCleanup(rebuilt.close)
        path = scriptstore.script_path(scriptrepo.root(self.conn), self.sid)
        scriptrepo.import_from(rebuilt, path)
        rows = rebuilt.execute(
            "SELECT extraction_version FROM persona_l1 WHERE script_id=?",
            (self.sid,),
        ).fetchall()
        self.assertIn(77, [r["extraction_version"] for r in rows])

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


class TestLatestOnlyExport(unittest.TestCase):
    def test_latest_persona_rows_drops_superseded_values(self):
        rows = [
            {"character_id": "c1", "key": "OCEAN.C", "extraction_version": 2,
             "data_json": '{"value": 0.9, "updated_by": "pipeline:persona_cast"}'},
            {"character_id": "c1", "key": "OCEAN.C", "extraction_version": 4,
             "data_json": '{"value": null}'},
            {"character_id": "c1", "key": "personality", "extraction_version": 1,
             "data_json": '{"value": "old"}'},
        ]
        kept = scriptrepo.latest_persona_rows(rows)
        self.assertEqual(len(kept), 2)
        ocean = next(r for r in kept if r["key"] == "OCEAN.C")
        self.assertEqual(ocean["extraction_version"], 4)
        self.assertNotIn("persona_cast", ocean["data_json"])

    def test_export_latest_only_writes_clean_yaml(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        conn, session = make_session_db(Path(tmp.name) / "e.db")
        self.addCleanup(conn.close)
        sid = session["script_id"]
        env = scriptrepo.envelope(conn, sid)
        env["persona_l1"] = [
            {"character_id": "lin_wanqiu", "key": "OCEAN.C",
             "extraction_version": 1, "data_json": '{"value": 0.9, "updated_by": "pipeline:persona_cast"}'},
            {"character_id": "lin_wanqiu", "key": "OCEAN.C",
             "extraction_version": 2, "data_json": '{"value": null}'},
        ]
        scriptstore.write_script(scriptrepo.root(conn), env)
        out = Path(tmp.name) / "out"
        out.mkdir()
        path = scriptrepo.export_to(conn, sid, out_dir=out, latest_only=True)
        written = scriptstore.read_script(Path(path))
        self.assertEqual(len(written["persona_l1"]), 1)
        self.assertEqual(written["persona_l1"][0]["extraction_version"], 2)
        self.assertNotIn("persona_cast", written["persona_l1"][0]["data_json"])


if __name__ == "__main__":
    unittest.main()
