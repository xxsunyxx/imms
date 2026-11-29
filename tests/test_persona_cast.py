"""Archetype cast is a plan only; base/assignment blending happens at open."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from _fixture import make_session_db  # noqa: E402
from imms import assemble, db, persona_blend, persona_cast, scriptrepo  # noqa: E402

CONFIG = ROOT / "config"


class TestPersonaCast(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn, self.session = make_session_db(Path(self.tmp.name) / "t.db")
        self.addCleanup(self.conn.close)
        self.sid = self.session["script_id"]

    def test_seed_is_deterministic(self):
        a = persona_cast.cast(self.conn, self.sid, CONFIG, seed="fixed", dry_run=True)
        b = persona_cast.cast(self.conn, self.sid, CONFIG, seed="fixed", dry_run=True)
        self.assertEqual(a["cast"], b["cast"])
        c = persona_cast.cast(self.conn, self.sid, CONFIG, seed="other", dry_run=True)
        self.assertEqual(list(a["cast"]), list(c["cast"]))
        self.assertNotEqual(a["cast"], c["cast"])

    def test_explicit_mapping(self):
        seat = next(iter(persona_cast._seat_ids(scriptrepo.get(self.conn, self.sid))))
        result = persona_cast.cast(
            self.conn, self.sid, CONFIG, mapping={seat: "arch_09"}, dry_run=True,
        )
        self.assertEqual(result["cast"][seat]["archetype"], "arch_09")

    def test_cast_never_writes_persona_l1(self):
        before = db.latest_version(self.conn, self.sid)
        result = persona_cast.cast(self.conn, self.sid, CONFIG, seed="s")
        self.assertFalse(result["written"])
        self.assertEqual(db.latest_version(self.conn, self.sid), before)
        doc = db.get_persona_l1(self.conn, self.sid)
        for persona in doc["personas"]:
            for attr in persona["attributes"]:
                self.assertNotEqual(attr.get("source"), "archetype_card")
                self.assertNotIn("persona_cast", str(attr.get("updated_by") or ""))

    def test_persist_attaches_plan_to_session(self):
        before = db.latest_version(self.conn, self.sid)
        session_id = self.session["session_id"]
        result = persona_cast.cast(
            self.conn, self.sid, CONFIG, seed="s",
            session_id=session_id, persist=True,
        )
        self.assertTrue(result["written"])
        session = db.get_session(self.conn, session_id)
        self.assertEqual(set(session["persona_cast"]), set(result["cast"]))
        # Still no persona_l1 write.
        self.assertEqual(db.latest_version(self.conn, self.sid), before)

    def test_cast_does_not_touch_yaml_envelope(self):
        import yaml
        path = Path("scripts") / f"{self.sid}.yaml"
        if not path.exists():
            self.skipTest("no external envelope for fixture script")
        before = path.read_bytes()
        persona_cast.cast(self.conn, self.sid, CONFIG, seed="s")
        self.assertEqual(path.read_bytes(), before)


class TestPersonaBlend(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn, self.session = make_session_db(Path(self.tmp.name) / "b.db")
        self.addCleanup(self.conn.close)
        self.sid = self.session["script_id"]

    def _import_base(self):
        from imms import archetypes
        doc = __import__("json").loads((CONFIG / "archetypes.json").read_text(encoding="utf-8"))
        archetypes.import_cards(self.conn, doc)

    def test_assemble_injects_a_deterministic_cast_plan(self):
        # The fixture assembles through the real path, so a session now
        # arrives with a base cast already attached.
        plan = self.session.get("persona_cast") or {}
        self.assertTrue(plan)
        self.assertEqual(set(plan), set(persona_cast._seat_ids(
            scriptrepo.get(self.conn, self.sid))))
        again = assemble.assemble(self.conn, self.sid, self.session["human_character_id"])
        self.assertEqual(again["persona_cast"], plan)

    def test_default_open_composes_without_writing_l1(self):
        before = db.latest_version(self.conn, self.sid)
        views, trace = persona_blend.compose(self.conn, self.session)
        self.assertTrue(trace["enabled"])
        self.assertEqual(trace["gaps"], [])
        self.assertTrue(views)
        self.assertEqual(db.latest_version(self.conn, self.sid), before)

    def test_no_plan_keeps_original_l1(self):
        session = dict(self.session)
        session.pop("persona_cast", None)
        views, trace = persona_blend.compose(self.conn, session)
        self.assertEqual(views, {})
        self.assertFalse(trace["enabled"])

    def test_blend_is_70_30_and_snaps_to_anchor(self):
        self._import_base()
        seats = list(persona_cast._seat_ids(scriptrepo.get(self.conn, self.sid)))
        # Give the assignment layer an explicit OCEAN.C evidence value.
        doc = {"personas": [{"character_id": seats[0], "attributes": [
            {"key": "OCEAN.C", "value": 0.1, "source": "canon_extract",
             "evidence": [{"source_id": "t", "quote": "q", "locator": "stance"}],
             "extraction_version": 1},
        ]}]}
        db.save_persona_l1(self.conn, self.sid, doc)
        self.session["persona_cast"] = {seats[0]: "arch_03"}
        views, trace = persona_blend.compose(self.conn, self.session)
        detail = trace["seats"][seats[0]]["keys"]["OCEAN.C"]
        b, a, result = detail["base"], detail["assigned"], detail["result"]
        self.assertEqual(detail["mode"], "blended")
        self.assertIn(result, persona_blend.ANCHORS)
        self.assertAlmostEqual(result, min(
            persona_blend.ANCHORS,
            key=lambda x: abs(x - (0.7 * b + 0.3 * a)),
        ))
        self.assertEqual(views[seats[0]]["OCEAN.C"], result)

    def test_base_only_keeps_digitised_score_unchanged(self):
        # With style variants off, an evidence-less OCEAN slot keeps the
        # card's digitised score verbatim (0.4 stays 0.4, not re-rounded).
        self._import_base()
        seats = list(persona_cast._seat_ids(scriptrepo.get(self.conn, self.sid)))
        self.session["persona_cast"] = {seats[0]: "arch_02"}
        views, trace = persona_blend.compose(self.conn, self.session, variants=False)
        detail = trace["seats"][seats[0]]["keys"]["OCEAN.O"]
        self.assertEqual(detail["mode"], "base_only")
        self.assertEqual(detail["result"], detail["base"])
        self.assertEqual(trace["variant_policy"]["enabled"], False)

    def test_missing_ocean_gets_seeded_style_only_by_default(self):
        self._import_base()
        seats = list(persona_cast._seat_ids(scriptrepo.get(self.conn, self.sid)))
        self.session["persona_cast"] = {seats[0]: "arch_02"}
        views, trace = persona_blend.compose(self.conn, self.session)
        keys = trace["seats"][seats[0]]["keys"]
        # Mechanism view stays base_only -- IPS/nu must not see the seed.
        for k in persona_blend.OCEAN_KEYS:
            self.assertEqual(keys[k]["mode"], "base_only")
            self.assertEqual(views[seats[0]][k], keys[k]["base"])
        # Style map is seeded and isolated.
        self.assertEqual(trace["variant_policy"]["source"], "seeded_not_evidence")
        self.assertEqual(trace["variant_policy"]["scope"], "speech_style_only")
        style = trace["style_ocean"][seats[0]]
        self.assertEqual(set(style), set(persona_blend.OCEAN_KEYS))
        for k in persona_blend.OCEAN_KEYS:
            detail = keys[k]
            self.assertIn(detail["seeded"], persona_blend.ANCHORS)
            self.assertIn(style[k], persona_blend.ANCHORS)
            self.assertEqual(detail["style"], "seeded_not_evidence")
            self.assertEqual(detail["style_result"], style[k])

    def test_seed_is_stable_per_session_and_differs_across_sessions(self):
        self._import_base()
        seats = list(persona_cast._seat_ids(scriptrepo.get(self.conn, self.sid)))
        self.session["persona_cast"] = {seats[0]: "arch_02"}
        _, ta = persona_blend.compose(self.conn, self.session)
        _, tb = persona_blend.compose(self.conn, self.session)
        self.assertEqual(ta["style_ocean"][seats[0]], tb["style_ocean"][seats[0]])
        other = dict(self.session)
        other["session_id"] = self.session["session_id"] + "-alt"
        _, tc = persona_blend.compose(self.conn, other)
        self.assertNotEqual(ta["style_ocean"][seats[0]], tc["style_ocean"][seats[0]])

    def test_style_seed_differs_across_seats_on_same_card(self):
        self._import_base()
        seats = list(persona_cast._seat_ids(scriptrepo.get(self.conn, self.sid)))
        self.session["persona_cast"] = {s: "arch_02" for s in seats}
        _, trace = persona_blend.compose(self.conn, self.session)
        styles = [tuple(sorted(trace["style_ocean"][s].items())) for s in seats]
        self.assertGreater(len(set(styles)), 1, "seats sharing a card must differ")

    def test_seed_does_not_touch_non_ocean_slots(self):
        self._import_base()
        seats = list(persona_cast._seat_ids(scriptrepo.get(self.conn, self.sid)))
        self.session["persona_cast"] = {seats[0]: "arch_02"}
        views, trace = persona_blend.compose(self.conn, self.session)
        keys = trace["seats"][seats[0]]["keys"]
        for k in ("values.honesty", "values.loyalty", "health",
                  "skill_set.reasoning", "speech.habit_phrases"):
            if k in keys:
                self.assertNotIn("seeded", keys[k])
                self.assertNotIn("style", keys[k])
        self.assertNotIn("values.honesty", trace["style_ocean"][seats[0]])

    def test_evidence_ocean_still_blends_without_seed(self):
        self._import_base()
        seats = list(persona_cast._seat_ids(scriptrepo.get(self.conn, self.sid)))
        doc = {"personas": [{"character_id": seats[0], "attributes": [
            {"key": "OCEAN.C", "value": 0.1, "source": "canon_extract",
             "evidence": [{"source_id": "t", "quote": "q", "locator": "stance"}],
             "extraction_version": 1},
        ]}]}
        db.save_persona_l1(self.conn, self.sid, doc)
        self.session["persona_cast"] = {seats[0]: "arch_03"}
        _, trace = persona_blend.compose(self.conn, self.session)
        detail = trace["seats"][seats[0]]["keys"]["OCEAN.C"]
        self.assertEqual(detail["mode"], "blended")
        self.assertNotIn("seeded", detail)

    def test_variant_does_not_write_l1(self):
        self._import_base()
        before = db.latest_version(self.conn, self.sid)
        seats = list(persona_cast._seat_ids(scriptrepo.get(self.conn, self.sid)))
        self.session["persona_cast"] = {seats[0]: "arch_02"}
        persona_blend.compose(self.conn, self.session)
        self.assertEqual(db.latest_version(self.conn, self.sid), before)

    def test_blend_does_not_write_l1(self):
        self._import_base()
        before = db.latest_version(self.conn, self.sid)
        seats = list(persona_cast._seat_ids(scriptrepo.get(self.conn, self.sid)))
        self.session["persona_cast"] = {seats[0]: "arch_03"}
        persona_blend.compose(self.conn, self.session)
        self.assertEqual(db.latest_version(self.conn, self.sid), before)

    def test_text_slots_compose_verbatim_without_inventing_words(self):
        self._import_base()
        seats = list(persona_cast._seat_ids(scriptrepo.get(self.conn, self.sid)))
        # Give the assignment layer a text slot the card also carries.
        doc = {"personas": [{"character_id": seats[0], "attributes": [
            {"key": "speech.habit_phrases", "value": ["我说到做到。", "计划如期进行。"],
             "source": "script_text", "extraction_version": 1},
        ]}]}
        db.save_persona_l1(self.conn, self.sid, doc)
        self.session["persona_cast"] = {seats[0]: "arch_03"}
        views, trace = persona_blend.compose(self.conn, self.session)
        detail = trace["seats"][seats[0]]["keys"]["speech.habit_phrases"]
        self.assertEqual(detail["mode"], "composed")
        result = views[seats[0]]["speech.habit_phrases"]
        card_phrases = persona_blend.base_library(self.conn)["arch_03"]["speech.habit_phrases"]
        # Script text leads, card habits follow, duplicate dropped exactly once.
        self.assertTrue(result.startswith("我说到做到。"))
        self.assertEqual(result.count("计划如期进行。"), 1)
        for phrase in card_phrases:
            self.assertIn(phrase, result)

    def test_card_name_never_enters_view(self):
        self._import_base()
        seats = list(persona_cast._seat_ids(scriptrepo.get(self.conn, self.sid)))
        self.session["persona_cast"] = {seats[0]: "arch_03"}
        views, _ = persona_blend.compose(self.conn, self.session)
        serialized = str(views)
        for name in ("江朝雨", "陆衔舟", "苏疏影", "宋以宁"):
            self.assertNotIn(name, serialized)

    def test_restore_rebuilds_assignment_from_canon_evidence(self):
        from imms import normalize
        onto = scriptrepo.get(self.conn, self.sid)
        doc, _ = normalize.normalize_persona(onto, CONFIG)
        db.save_persona_l1(self.conn, self.sid, doc)
        res = persona_blend.restore_assigned(self.conn, self.sid, CONFIG)
        self.assertGreater(res["extraction_version"], 1)
        self.assertTrue(res["envelope_synced"])


if __name__ == "__main__":
    unittest.main()
