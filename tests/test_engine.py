"""Tests for the agent-facing, role-gated engine facade and its CLI."""

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO

from _fixture import make_session_db
from imms import cli, db, engine, frame, guides, journal


class TestEngineFacade(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db_path = self.tmp.name + "/engine.db"
        self.conn, self.session = make_session_db(self.db_path)
        self.addCleanup(self.conn.close)
        self.sid = self.session["session_id"]
        onto = db.get_script(self.conn, self.session["script_id"])
        self.killer = frame.killer_seat(self.session, onto)
        self.other = next(
            p["id"] for p in self.session["participants"]
            if p.get("script_character_id") and p["id"] != self.killer
        )

    def test_manifest_is_role_filtered(self):
        gm = {v["name"] for v in engine.manifest("gm")["views"]}
        seat = {v["name"] for v in engine.manifest("seat:" + self.killer)["views"]}
        qc = {v["name"] for v in engine.manifest("qc")["views"]}
        self.assertEqual(gm, set(engine.VIEWS))
        self.assertEqual(seat, {"faction", "frame", "scope", "guides", "gaps"})
        self.assertEqual(qc, {"script", "guides", "gaps"})
        self.assertNotIn("situation", seat)
        self.assertNotIn("frame", qc)

    def test_persona_view_is_gm_only(self):
        from imms import runtime
        runtime.init_runtime(self.conn, self.session)
        gm = engine.query(self.conn, "gm", ["persona"], session_id=self.sid)
        self.assertEqual(gm["rejected"], {})
        data = gm["views"]["persona"]["data"]
        self.assertTrue(data["enabled"])
        self.assertEqual(data["base_weight"], 0.7)
        self.assertTrue(data["cast"])
        self.assertTrue(data["seats"])
        seat_name = "seat:" + self.other
        denied = engine.query(self.conn, seat_name, ["persona"], session_id=self.sid)
        self.assertEqual(denied["rejected"], {"persona": "role_not_allowed"})
        self.assertEqual(denied["views"], {})
        seat_manifest = {
            v["name"] for v in engine.manifest(seat_name)["views"]
        }
        self.assertNotIn("persona", seat_manifest)

    def test_role_parsing(self):
        self.assertEqual(engine.parse_role("gm"), ("gm", ""))
        self.assertEqual(engine.parse_role("seat:ai:x"), ("seat", "ai:x"))
        with self.assertRaises(ValueError):
            engine.parse_role("wizard")
        with self.assertRaises(ValueError):
            engine.parse_role("seat")

    def test_batch_query_rejects_unknown_and_gaps_marked(self):
        report = engine.query(
            self.conn, "gm",
            ["situation", "timeline", "script_locks", "gaps", "nope"],
            session_id=self.sid,
        )
        self.assertEqual(len(report["views"]), 4)
        self.assertEqual(report["rejected"], {"nope": "unknown_view"})
        self.assertEqual(report["views"]["timeline"]["gaps"], ["no_timeline_audit"])
        self.assertEqual(report["views"]["script_locks"]["gaps"], ["no_lock_audit"])
        self.assertIn("no_timeline_audit", report["gaps"])

    def test_session_views_require_a_session(self):
        with self.assertRaises(ValueError) as ctx:
            engine.query(self.conn, "gm", ["situation"])
        self.assertIn("ERR_SESSION_REQUIRED", str(ctx.exception))
        with self.assertRaises(ValueError) as ctx:
            engine.query(self.conn, "seat:not-a-seat", ["faction"], session_id=self.sid)
        self.assertIn("ERR_ENGINE_SEAT_NOT_FOUND", str(ctx.exception))

    def test_seat_cannot_read_gm_only_views(self):
        report = engine.query(
            self.conn, "seat:" + self.killer,
            ["situation", "timeline", "scoring", "script", "gaps"],
            session_id=self.sid,
        )
        self.assertEqual(report["rejected"], {
            "situation": "role_not_allowed",
            "timeline": "role_not_allowed",
            "scoring": "role_not_allowed",
            "script": "role_not_allowed",
        })
        self.assertIn("gaps", report["views"])

    def test_seat_cannot_read_another_seat(self):
        report = engine.query(
            self.conn, "seat:" + self.killer, ["scope", "faction"],
            session_id=self.sid, seat=self.other,
        )
        for name in ("scope", "faction"):
            self.assertEqual(report["views"][name]["gaps"], ["seat_scope_violation"])

    def test_frame_is_killer_only_and_hides_scores(self):
        lines = ["候选 1：顾承业。依据：他迟到了。", "措辞由你决定。"]
        db.set_game_state(
            self.conn, self.sid, "runtime",
            {
                self.killer: {"character_id": "zhou_muchen", "frame_guide": lines},
                self.other: {"character_id": "gu_chengye"},
            },
            "test:frame", "test",
        )
        killer_view = engine.query(
            self.conn, "seat:" + self.killer, ["frame"], session_id=self.sid,
        )["views"]["frame"]
        self.assertTrue(killer_view["data"]["eligible"])
        self.assertEqual(killer_view["data"]["guide"], lines)
        self.assertNotIn("score", json.dumps(killer_view, ensure_ascii=False))
        self.assertNotIn("components", json.dumps(killer_view, ensure_ascii=False))
        other_view = engine.query(
            self.conn, "seat:" + self.other, ["frame"], session_id=self.sid,
        )["views"]["frame"]
        self.assertEqual(other_view["gaps"], ["not_killer"])
        self.assertIsNone(other_view["data"])

    def test_scope_view_cleans_fact_ids_for_seats(self):
        seat_view = engine.query(
            self.conn, "seat:" + self.killer, ["scope"], session_id=self.sid,
        )["views"]["scope"]["data"][self.killer]
        gm_view = engine.query(
            self.conn, "gm", ["scope"], session_id=self.sid, seat=self.killer,
        )["views"]["scope"]["data"][self.killer]
        seat_json = json.dumps(seat_view, ensure_ascii=False)
        self.assertNotIn("logLR", seat_json)
        self.assertNotIn("known_fact_ids", seat_json)
        self.assertEqual(seat_view["character_id"], gm_view["character_id"])
        self.assertEqual(seat_view["forbidden_count"], gm_view["forbidden_count"])
        self.assertTrue(all(isinstance(x, str) for x in seat_view["known"]))
        self.assertIn("forbidden", gm_view)
        self.assertNotIn("forbidden", seat_view)

    def test_since_round_skips_stale_views(self):
        db.set_game_state(
            self.conn, self.sid, "timeline", {"round": 1, "matches": {}},
            "test:timeline", "test",
        )
        stale = engine.query(
            self.conn, "gm", ["timeline"], session_id=self.sid, since_round=2,
        )["views"]["timeline"]
        fresh = engine.query(
            self.conn, "gm", ["timeline"], session_id=self.sid, since_round=1,
        )["views"]["timeline"]
        self.assertIsNone(stale["data"])
        self.assertEqual(stale["gaps"], ["unchanged_since"])
        self.assertEqual(fresh["data"]["matches"], {})

    def test_since_round_does_not_hide_static_views(self):
        guides.import_guides(self.conn)
        report = engine.query(
            self.conn, "gm", ["guides", "gaps", "script"],
            session_id=self.sid, script=self.session["script_id"],
            since_round=999,
        )
        for name in ("guides", "gaps", "script"):
            self.assertIsNotNone(report["views"][name]["data"], name)
            self.assertNotIn("unchanged_since", report["views"][name]["gaps"])
        stale = engine.query(
            self.conn, "gm", ["timeline"], session_id=self.sid, since_round=999,
        )
        self.assertEqual(stale["views"]["timeline"]["gaps"], ["unchanged_since"])

    def test_every_query_writes_one_gm_only_audit_event(self):
        engine.query(
            self.conn, "gm", ["situation", "timeline"], session_id=self.sid,
        )
        engine.query(
            self.conn, "seat:" + self.killer, ["scope"], session_id=self.sid,
        )
        events = journal.audit_events(self.conn, self.sid, act_type="engine_query")
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["visibility"], ["gm:host"])
        self.assertEqual(events[0]["payload"]["views"], ["situation", "timeline"])
        self.assertEqual(events[1]["payload"]["witness"], "agent:seat")
        visible = journal.visible_events(self.conn, self.sid, self.killer)
        self.assertFalse(any(e["act_type"] == "engine_query" for e in visible))

    def test_guides_view_is_wording_only_and_filterable(self):
        imported = guides.import_guides(self.conn)
        self.assertTrue(imported["imported"])
        all_view = engine.query(
            self.conn, "seat:" + self.killer, ["guides"],
        )["views"]["guides"]
        self.assertTrue(all_view["data"]["rules"])
        self.assertEqual(all_view["gaps"], [])
        rule = all_view["data"]["rules"][0]
        self.assertEqual(set(rule), {"id", "purpose", "text", "weight", "tags"})
        self.assertNotIn("tags_json", rule)
        self.assertNotIn("source", rule)
        self.assertNotRegex(json.dumps(rule, ensure_ascii=False), r"\b(?:f|clue|ev)_[\w-]+")

        toned = engine.query(
            self.conn, "gm", ["guides"], purpose="tone",
        )["views"]["guides"]["data"]["rules"]
        self.assertTrue(toned)
        self.assertTrue(all(r["purpose"] == "tone" for r in toned))
        tagged = engine.query(
            self.conn, "gm", ["guides"], tag="本格",
        )["views"]["guides"]["data"]["rules"]
        self.assertTrue(tagged)
        self.assertTrue(all("本格" in r["tags"] for r in tagged))

    def test_guides_view_reports_empty_library_as_gap(self):
        view = engine.query(self.conn, "gm", ["guides"])["views"]["guides"]
        self.assertEqual(view["data"]["rules"], [])
        self.assertEqual(view["gaps"], ["no_guides_imported"])
        self.assertIn("no_guides_imported", engine.query(
            self.conn, "gm", ["guides"], session_id=self.sid,
        )["gaps"])

    def test_qc_gap_view_can_target_a_script_without_session(self):
        report = engine.query(
            self.conn, "qc", ["gaps"], script=self.session["script_id"],
        )
        data = report["views"]["gaps"]["data"]
        self.assertEqual(data["script_id"], self.session["script_id"])
        self.assertIn("evidence", data)


class TestEngineCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db_path = self.tmp.name + "/cli.db"
        conn, self.session = make_session_db(self.db_path)
        conn.close()  # cli.main opens its own connection; keep Windows temp cleanup clean
        self.sid = self.session["session_id"]

    def _run(self, argv):
        out = StringIO()
        with redirect_stdout(out):
            code = cli.main(["--db", self.db_path] + argv)
        return code, json.loads(out.getvalue())

    def test_manifest_command(self):
        code, payload = self._run(["engine", "manifest", "--as", "gm"])
        self.assertEqual(code, 0)
        self.assertEqual(len(payload["views"]), len(engine.VIEWS))

    def test_query_command_batches_views(self):
        code, payload = self._run([
            "engine", "query", "--as", "gm",
            "--views", "situation,timeline,gaps", "--session", self.sid,
        ])
        self.assertEqual(code, 0)
        self.assertEqual(set(payload["views"]), {"situation", "timeline", "gaps"})

    def test_query_all_uses_role_manifest(self):
        code, payload = self._run([
            "engine", "query", "--as", "qc", "--all",
        ])
        self.assertEqual(code, 0)
        self.assertEqual(set(payload["views"]), {"script", "guides", "gaps"})
        self.assertEqual(payload["rejected"], {})
        self.assertEqual(payload["views"]["script"]["gaps"], ["script_required"])
        self.assertEqual(payload["views"]["guides"]["gaps"], ["no_guides_imported"])


if __name__ == "__main__":
    unittest.main()
