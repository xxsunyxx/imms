"""Deterministic assignment evidence: verbatim quotes, auditable rules, no guessing."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from _fixture import make_session_db  # noqa: E402
from imms import db, evidence_seed, scriptrepo  # noqa: E402

CONFIG = ROOT / "config"


class TestEvidenceSeed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn, self.session = make_session_db(Path(self.tmp.name) / "t.db")
        self.addCleanup(self.conn.close)
        self.sid = self.session["script_id"]

    def test_quotes_are_verbatim_and_keys_need_two_sources(self):
        onto = scriptrepo.get(self.conn, self.sid)
        ch = onto["characters"][0]
        # Two distinct clauses supporting C=0.9; one lone N quote must be dropped.
        ch["stance"] = "誓死维护流程公正，查个水落石出"
        ch["goals"] = ["绝不半途而废，一定要追查到底"]
        ch["intro"] = "不动声色地看热闹"  # one lone N quote -> below threshold
        ch.pop("canon_evidence", None)
        entries, report = evidence_seed.propose(onto, CONFIG)
        c_entries = [e for e in entries if e["key"] == "OCEAN.C"]
        self.assertGreaterEqual(len(c_entries), 2)
        for entry in entries:
            field = ch.get(entry["locator"])
            text = "\n".join(field) if isinstance(field, list) else str(field or "")
            self.assertIn(entry["quote"], text)
        self.assertFalse(any(e["key"] == "OCEAN.N" for e in entries))
        self.assertTrue(any(g["reason"] == "insufficient_verbatim_quotes"
                            for g in report["gaps"]))

    def test_existing_evidence_is_not_overwritten(self):
        onto = scriptrepo.get(self.conn, self.sid)
        onto["characters"][0]["canon_evidence"] = [{
            "key": "OCEAN.O", "raw_e": 0.1, "quote": "只谈眼前实务", "locator": "stance",
        }]
        entries, report = evidence_seed.propose(onto, CONFIG)
        self.assertEqual(entries, [])
        self.assertEqual(report["skipped_existing"], 1)

    def test_apply_writes_a_new_version_only_when_validated(self):
        onto = scriptrepo.get(self.conn, self.sid)
        for ch in onto["characters"]:
            ch.pop("canon_evidence", None)
            ch["stance"] = "誓死维护流程公正，查个水落石出"
            ch["goals"] = ["绝不半途而废，一定要追查到底"]
        scriptrepo.put(self.conn, onto)
        before = db.latest_version(self.conn, self.sid)
        res = evidence_seed.apply(self.conn, self.sid, CONFIG)
        self.assertTrue(res["written"])
        self.assertEqual(res["rejected"], [])
        self.assertEqual(res["extraction_version"], before)  # latest_version is the NEXT version
        doc = db.get_persona_l1(self.conn, self.sid)
        values = [a["value"] for p in doc["personas"]
                  for a in p["attributes"] if a["key"] == "OCEAN.C"]
        self.assertTrue(any(v is not None for v in values))


if __name__ == "__main__":
    unittest.main()
