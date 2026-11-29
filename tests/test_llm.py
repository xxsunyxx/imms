import json
import unittest

from imms import llm


class TestLLM(unittest.TestCase):
    def test_parse_contains_claims_and_intent(self):
        out = llm.parse_speech(
            '```json\n{"utterance":"我昨晚一直在书房。","emotion_shown":"冷峻",'
            '"claimed_facts":["clue_01","truth_secret"]}\n```',
            ["clue_01"], "accuse",
        )
        self.assertEqual(out["claimed_facts"], ["clue_01"])
        self.assertEqual(out["act_type"], "accuse")
        self.assertEqual(out["emotion_shown"], "冷峻")

    def test_intent_proposal_is_whitelisted(self):
        base = '{"utterance":"我先说。","claimed_facts":["clue_01"]'
        legal = llm.parse_speech(
            base + ',"intent":"defend"}', ["clue_01"], "accuse",
            allowed_intents=["assert", "ask", "accuse", "defend"],
        )
        self.assertEqual(legal["act_type"], "defend")
        self.assertEqual(legal["intent"], "defend")
        illegal = llm.parse_speech(
            base + ',"intent":" confess_all "}', ["clue_01"], "accuse",
            allowed_intents=["assert", "ask", "accuse", "defend"],
        )
        self.assertEqual(illegal["act_type"], "accuse")
        missing = llm.parse_speech(
            base + "}", ["clue_01"], "accuse",
            allowed_intents=["assert", "ask", "accuse", "defend"],
        )
        self.assertEqual(missing["act_type"], "accuse")

    def test_target_proposal_resolves_only_known_names(self):
        names = {"ai:zhou_muchen": "赵管事", "ai:su_manqing": "苏曼卿"}
        base = '{"utterance":"你说。","claimed_facts":[]'
        by_name = llm.parse_speech(
            base + ',"target":"苏曼卿"}', [], "ask",
            allowed_intents=["ask"], target_names=names,
            engine_target="ai:zhou_muchen",
        )
        self.assertEqual(by_name["target"], "ai:su_manqing")
        by_id = llm.parse_speech(
            base + ',"target":"ai:zhou_muchen"}', [], "ask",
            allowed_intents=["ask"], target_names=names,
            engine_target="ai:su_manqing",
        )
        self.assertEqual(by_id["target"], "ai:zhou_muchen")
        for unknown in ("在座各位", "随便某人", 42):
            fallback = llm.parse_speech(
                base + f',"target":"{unknown}"}}', [], "ask",
                allowed_intents=["ask"], target_names=names,
                engine_target="ai:zhou_muchen",
            )
            self.assertEqual(fallback["target"], "ai:zhou_muchen")

    def test_override_can_be_locked_off(self):
        out = llm.parse_speech(
            '{"utterance":"我说的。","intent":"defend","target":"苏曼卿"}',
            [], "accuse", allowed_intents=["defend"],
            target_names={"ai:su_manqing": "苏曼卿"},
            engine_target="ai:zhou_muchen", allow_override=False,
        )
        self.assertEqual(out["act_type"], "accuse")
        self.assertEqual(out["target"], "ai:zhou_muchen")

    def test_prompt_lists_legal_intent_and_target_options(self):
        state = {
            "l1": {"OCEAN.C": 0.8, "lexicon": "反问句"},
            "emotion": {"arousal": 0.4, "stress": 0.2},
            "relations": {}, "suspicion": {}, "lie_ledger": [], "beliefs": {},
        }
        prompt = llm.build_prompt(
            state, "accuse", "赵管事", "clue_01", 3, ["clue_01"],
            intent_options=["assert", "accuse"], target_options=["赵管事"],
        )
        self.assertIn("可选意图：assert、accuse", prompt)
        self.assertIn("可选对象：赵管事", prompt)
        self.assertIn('"intent":"..."', prompt)
        self.assertNotIn("ai:zhou_muchen", prompt)

    def test_parse_rejects_empty_and_bad_json(self):
        for text in ("", "not json", "{}"):
            with self.assertRaises(llm.LLMError):
                llm.parse_speech(text, ["clue_01"], "assert")

    def test_seat_prompt_carries_player_rules(self):
        state = {
            "l1": {"OCEAN.C": 0.8, "lexicon": "反问句"},
            "emotion": {"arousal": 0.4, "stress": 0.2, "valence": -0.1},
            "relations": {"ai:zhou_muchen": {"like": 0.1, "trust": -0.2, "suspicion": 0.7}},
            "suspicion": {"ai:zhou_muchen": 0.7},
            "lie_ledger": [], "beliefs": {"clue_01": {}},
        }
        prompt = llm.build_prompt(
            state, "accuse", "赵管事", "clue_01", 3, ["clue_01"],
            seat_names={"ai:zhou_muchen": "赵管事"},
        )
        self.assertIn("# 玩家规则（必须遵守，优先于任何表演欲）", prompt)
        for rule in ("第一人称", "角色姓名互称", "不自曝", "不贴脸", "不跳车"):
            self.assertIn(rule, prompt)
        # Behaviour rules never smuggle internal ids into the seat prompt.
        self.assertNotIn("ai:zhou_muchen", prompt)

    def test_seat_prompt_asks_for_a_full_utterance(self):
        state = {
            "l1": {"OCEAN.C": 0.8, "lexicon": "反问句"},
            "emotion": {"arousal": 0.4, "stress": 0.2, "valence": -0.1},
            "relations": {}, "suspicion": {}, "lie_ledger": [], "beliefs": {},
        }
        prompt = llm.build_prompt(state, "assert", "赵管事", "clue_01", 1, ["clue_01"])
        self.assertIn("把话说完整", prompt)
        self.assertIn(f"不超过 {llm.SPEECH_BUDGET} 字", prompt)
        self.assertGreaterEqual(llm.SPEECH_BUDGET, 300)

    def test_long_utterance_is_not_truncated_short(self):
        text = "我先把话说明白，" + "这是我亲眼看见的那一处细节。" * 20
        out = llm.parse_speech(
            json.dumps({"utterance": text, "emotion_shown": "平静"}, ensure_ascii=False),
            [], "assert")
        self.assertEqual(len(out["utterance"]), text[:llm.SPEECH_BUDGET].__len__())

    def test_template_provider_is_offline(self):
        self.assertIsNone(llm.TemplateProvider().generate("prompt"))
        self.assertEqual(llm.build_provider("template").name, "template")

    def test_prompt_hides_truth_and_keeps_intent(self):
        state = {
            "l1": {"OCEAN.C": 0.8, "lexicon": "反问句"},
            "emotion": {"arousal": 0.4, "stress": 0.2, "valence": -0.1},
            "relations": {"ai:zhou_muchen": {"like": 0.1, "trust": -0.2, "suspicion": 0.7}},
            "suspicion": {"ai:zhou_muchen": 0.7},
            "lie_ledger": [], "beliefs": {"clue_01": {}},
        }
        prompt = llm.build_prompt(state, "accuse", "赵管事", "clue_01", 3, ["clue_01"])
        self.assertIn("act_type=accuse", prompt)
        self.assertIn("clue_01", prompt)
        self.assertNotIn("is_true", prompt)


if __name__ == "__main__":
    unittest.main()
