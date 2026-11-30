import unittest
from pathlib import Path

import yaml

from imms import db, gm_debrief, replay, truth_chain


ROOT = Path(__file__).resolve().parents[1]


def _c18():
    return yaml.safe_load((ROOT / "scripts" / "C18.yaml").read_text(encoding="utf-8"))["ontology"]


class TestTruthChain(unittest.TestCase):
    def test_c18_answer_chain_comes_from_script_only(self):
        onto = _c18()
        chain = truth_chain.answer_chain(onto)
        self.assertEqual(chain["question"], "谁在冒名，以及那名字为何突然值钱")
        story = "".join(chain["beats"])
        self.assertIn("三千条没人认", story)
        self.assertIn("丁攥着去年对线账本", story)
        self.assertIn("们", story)
        self.assertIn("社团改名", chain["ending"])
        self.assertIn("真·无名结局", chain["branch"])
        self.assertEqual(len(chain["clues"]), 4)
        joined = "".join(item["text"] for item in chain["clues"])
        self.assertIn("旧路由器", joined)
        self.assertIn("金粉", joined)

    def test_clue_labels_use_seat_names(self):
        onto = _c18()
        names = {"c18_r02": "杠精·常有理（乙）", "c18_r03": "杠精·常有理（丙）"}
        chain = truth_chain.answer_chain(onto, names)
        labels = [item["labels"] for item in chain["clues"]]
        self.assertIn(["杠精·常有理（乙）"], labels)
        self.assertIn(["杠精·常有理（丙）"], labels)

    def test_missing_ending_fails_closed(self):
        chain = truth_chain.answer_chain({})
        self.assertEqual(chain["beats"], [])
        self.assertEqual(chain["ending"], "")
        self.assertEqual(chain["branch"], "")
        self.assertEqual(chain["clues"], [])


class TestPuzzleDebrief(unittest.TestCase):
    def test_puzzle_debrief_answers_public_question(self):
        onto = _c18()
        names = {"human:c18_r01": "杠精·常有理（甲）"}
        result = {"winner": "human:c18_r01", "solved": True}
        lines = gm_debrief.debrief(None, "s", onto, result, names)
        text = "\n".join(lines)
        self.assertIn("谁在冒名，以及那名字为何突然值钱", text)
        self.assertIn("故事真正的经过", text)
        self.assertIn("线索卡，各自说了什么", text)
        self.assertIn("旧路由器", text)
        self.assertIn("社团改名", text)
        self.assertIn("杠精·常有理（甲）", text)
        self.assertNotIn("human:c18_r01", text)
        self.assertNotIn("死者", text)
        self.assertNotIn("手法", text)
        self.assertNotIn("动手", text)

    def test_wrong_vote_still_gets_full_answer(self):
        onto = _c18()
        names = {"human:c18_r01": "杠精·常有理（甲）"}
        lines = gm_debrief.debrief(None, "s", onto,
                                   {"winner": "human:c18_r01", "solved": False}, names)
        text = "\n".join(lines)
        self.assertIn("大家被带偏了一步", text)
        self.assertIn("丁攥着去年对线账本", text)

    def test_murder_case_keeps_legacy_debrief(self):
        onto = {
            "evaluation": {"has_murder": True, "killer_id": "c1"},
            "characters": [{"id": "c1", "name": "张三", "is_killer": True}],
            "facts": [{"id": "t_method", "content": "用绳子"}],
            "endings": ["主结局：张三被抓"],
        }
        text = "\n".join(gm_debrief.debrief(None, "s", onto, {"winner": "c1", "solved": True}))
        self.assertIn("真正动手的是张三", text)
        self.assertIn("手法是这样的", text)
        self.assertNotIn("今晚要回答的是", text)


if __name__ == "__main__":
    unittest.main()
