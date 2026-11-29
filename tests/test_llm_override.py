"""End-to-end: LLM intent/target proposals are adopted before guards, but only
when they survive the engine whitelists."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from _fixture import ROOT, make_session_db
from imms import db, journal, runtime


class _ProposalProvider:
    name = "http"

    def __init__(self, payload):
        self.payload = payload

    def generate(self, prompt):
        return self.payload

    def bind(self, round_no, seat_id, intent):
        pass


class TestLlmProposalAdoption(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn, self.session = make_session_db(self.tmp.name + "/override.db")
        self.addCleanup(self.conn.close)
        self.sid = self.session["session_id"]
        self.scripted = json.loads(
            (ROOT / "examples" / "scripts" / "user_script.json").read_text(encoding="utf-8")
        )

    def _run(self, payload, guard_capture=None):
        provider = _ProposalProvider(json.dumps(payload, ensure_ascii=False))
        patches = [mock.patch.object(runtime.llm, "build_provider", return_value=provider)]
        if guard_capture is not None:
            original = runtime._guard

            def capture(state, act, public_facts):
                guard_capture.append((act.get("act_type"), act.get("target")))
                return original(state, act, public_facts)

            patches.append(mock.patch.object(runtime, "_guard", side_effect=capture))
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        runtime.run_session(self.conn, self.sid, 1, self.scripted, 42, "http")

    def test_legal_intent_and_display_name_are_adopted(self):
        self._run({
            "utterance": "我认为该听他的。", "emotion_shown": "冷峻",
            "claimed_facts": [], "intent": "defend", "target": "顾承业",
        })
        events = journal.audit_events(self.conn, self.sid, act_type="defend")
        self.assertTrue(events, "LLM-declared intent must reach the event ledger")
        self.assertTrue(
            any(e["payload"].get("target") == "ai:gu_chengye" for e in events),
            "display name must resolve to the internal seat id before persistence",
        )

    def test_illegal_values_fall_back_to_engine(self):
        self._run({
            "utterance": "我没什么要补充的。", "emotion_shown": "平静",
            "claimed_facts": [], "intent": "wizard", "target": "随便某人",
        })
        events = [
            e for e in journal.audit_events(self.conn, self.sid)
            if e["actor"].startswith("ai:")
        ]
        self.assertTrue(events)
        self.assertFalse(any(e["act_type"] == "wizard" for e in events))
        roster = {
            p["id"] for p in db.get_session(self.conn, self.sid)["participants"]
        }
        for event in events:
            target = event["payload"].get("target")
            if target is not None:
                self.assertIn(target, roster)

    def test_adoption_happens_before_output_guards(self):
        seen = []
        self._run({
            "utterance": "我把话说清楚。", "emotion_shown": "平静",
            "claimed_facts": [], "intent": "defend", "target": "顾承业",
        }, guard_capture=seen)
        self.assertTrue(seen)
        self.assertIn(("defend", "ai:gu_chengye"), seen)


if __name__ == "__main__":
    unittest.main()
