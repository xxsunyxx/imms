"""Evidence-first L1 generation: source verification and versioned writes."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from _fixture import make_session_db  # noqa: E402
from imms import db, l1_extract, scriptrepo, scriptstore  # noqa: E402

CONFIG = ROOT / "config"


class TestL1Extract(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn, self.session = make_session_db(Path(self.tmp.name) / "t.db")
        self.addCleanup(self.conn.close)
        self.sid = self.session["script_id"]

    def _entry(self, **overrides):
        entry = {
            "character_id": "lin_wanqiu",
            "key": "OCEAN.C",
            "raw_e": 0.7,
            "quote": "谨慎克制，忠于沈家，说话留三分。",
            "locator": "personality",
        }
        entry.update(overrides)
        return entry

    def test_validate_accepts_verbatim_quote(self):
        onto = scriptrepo.get(self.conn, self.sid)
        good, bad = l1_extract.validate(onto, [self._entry()], CONFIG)
        self.assertEqual(len(good), 1)
        self.assertEqual(bad, [])
        self.assertEqual(good[0]["raw_e"], 0.7)

    def test_validate_rejects_fabricated_or_internal_evidence(self):
        onto = scriptrepo.get(self.conn, self.sid)
        cases = [
            self._entry(quote="这人非常外向，喜欢社交"),
            self._entry(key="f_secret_01"),
            self._entry(raw_e=0.73),
            self._entry(locator="truth_graph"),
            self._entry(character_id="no_such_char"),
            self._entry(quote="谨慎克制，忠于沈家，说话留三分。 f_secret_01"),
            self._entry(quote="谨慎克制，忠于沈家，说话留三分。 logLR:2.3"),
            self._entry(quote="谨慎克制，忠于沈家，说话留三分。 BPD"),
        ]
        for entry in cases:
            good, bad = l1_extract.validate(onto, [entry], CONFIG)
            self.assertEqual(good, [], entry)
            self.assertEqual(bad[0]["reason"] is not None, True)

    def test_dry_run_does_not_write(self):
        before = db.latest_version(self.conn, self.sid)
        result = l1_extract.apply(
            self.conn, self.sid, [self._entry()], CONFIG, dry_run=True,
        )
        self.assertTrue(result["dry_run"])
        self.assertEqual(result["accepted"], 1)
        self.assertEqual(result["extraction_version"], None)
        self.assertFalse(result["written"])
        self.assertEqual(db.latest_version(self.conn, self.sid), before)

    def test_apply_writes_versioned_l1_and_yaml_evidence(self):
        entries = [
            self._entry(),
            self._entry(quote="配合调查找出真凶", locator="goals"),
        ]
        result = l1_extract.apply(self.conn, self.sid, entries, CONFIG, replace=True)
        self.assertTrue(result["written"])
        self.assertGreater(result["extraction_version"], 1)
        self.assertEqual(result["per_key"], {"OCEAN.C": 2})

        env = scriptrepo.envelope(self.conn, self.sid)
        evidence = [
            ev for ch in env["ontology"]["characters"]
            if ch["id"] == "lin_wanqiu"
            for ev in ch["canon_evidence"]
        ]
        self.assertEqual(len(evidence), 2)
        self.assertEqual([ev["locator"] for ev in evidence], ["personality", "goals"])

        doc = db.get_persona_l1(self.conn, self.sid)
        attrs = next(
            a for p in doc["personas"] if p["character_id"] == "lin_wanqiu"
            for a in p["attributes"] if a["key"] == "OCEAN.C"
        )
        self.assertIsNotNone(attrs["value"])
        self.assertEqual(attrs["source"], "canon_extract")
        self.assertEqual(len(attrs["evidence"]), 2)

        path = scriptstore.script_path(scriptrepo.root(self.conn), self.sid)
        self.assertEqual(scriptstore.read_script(path), env)

    def test_append_keeps_previous_evidence(self):
        first = l1_extract.apply(self.conn, self.sid, [self._entry()], CONFIG, replace=True)
        self.assertTrue(first["written"])
        second = l1_extract.apply(
            self.conn, self.sid,
            [self._entry(quote="配合调查找出真凶", locator="goals")],
            CONFIG, replace=False,
        )
        self.assertTrue(second["written"])
        env = scriptrepo.envelope(self.conn, self.sid)
        evs = [
            ev for ch in env["ontology"]["characters"]
            if ch["id"] == "lin_wanqiu"
            for ev in ch["canon_evidence"]
        ]
        self.assertEqual(len(evs), 2)
        self.assertGreater(second["extraction_version"], first["extraction_version"])


if __name__ == "__main__":
    unittest.main()
