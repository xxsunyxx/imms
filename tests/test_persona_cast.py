"""Archetype persona casting: deterministic, versioned, script-role preserving."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from _fixture import make_session_db  # noqa: E402
from imms import db, persona_cast, scriptrepo, scriptstore  # noqa: E402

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

    def test_dry_run_does_not_write(self):
        before = db.latest_version(self.conn, self.sid)
        result = persona_cast.cast(self.conn, self.sid, CONFIG, seed="s", dry_run=True)
        self.assertFalse(result["written"])
        self.assertEqual(result["extraction_version"], None)
        self.assertEqual(db.latest_version(self.conn, self.sid), before)

    def test_cast_writes_new_version_with_script_character_ids(self):
        onto = scriptrepo.get(self.conn, self.sid)
        seats = persona_cast._seat_ids(onto)
        result = persona_cast.cast(self.conn, self.sid, CONFIG, seed="s")
        self.assertTrue(result["written"])
        self.assertGreater(result["extraction_version"], 1)
        self.assertEqual(set(result["cast"]), set(seats))

        doc = db.get_persona_l1(self.conn, self.sid)
        personas = {p["character_id"]: p for p in doc["personas"]}
        for seat in seats:
            self.assertIn(seat, personas)
            attrs = {a["key"]: a for a in personas[seat]["attributes"]}
            self.assertIsNotNone(attrs["OCEAN.C"]["value"])
            self.assertEqual(attrs["OCEAN.C"]["source"], "canon_extract")
            self.assertEqual(attrs["personality"]["source"], "archetype_card")
            self.assertTrue(attrs["speaking_style"]["value"])
        # The borrowed card's name must never replace the script character.
        for name in ("江朝雨", "陆衔舟", "苏疏影", "宋以宁"):
            self.assertNotIn(name, [p.get("name") for p in doc["personas"]])

    def test_envelope_stays_consistent_with_db(self):
        result = persona_cast.cast(self.conn, self.sid, CONFIG, seed="s")
        env = scriptrepo.envelope(self.conn, self.sid)
        path = scriptstore.script_path(scriptrepo.root(self.conn), self.sid)
        self.assertEqual(scriptstore.read_script(path), env)
        versions = {row["extraction_version"] for row in env["persona_l1"]}
        self.assertIn(result["extraction_version"], versions)

    def test_repeated_cast_is_append_only(self):
        first = persona_cast.cast(self.conn, self.sid, CONFIG, seed="s")
        second = persona_cast.cast(self.conn, self.sid, CONFIG, seed="t")
        self.assertGreater(second["extraction_version"], first["extraction_version"])
        rows = self.conn.execute(
            "SELECT DISTINCT extraction_version FROM persona_l1 WHERE script_id=? ORDER BY 1",
            (self.sid,),
        ).fetchall()
        self.assertIn(first["extraction_version"], [r[0] for r in rows])
        self.assertIn(second["extraction_version"], [r[0] for r in rows])


if __name__ == "__main__":
    unittest.main()
