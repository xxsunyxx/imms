"""The script's own act objectives must be readable without leaking reveals."""

import unittest
from pathlib import Path

import yaml

from imms import story_acts


ROOT = Path(__file__).resolve().parents[1]


def _c03():
    data = yaml.safe_load((ROOT / "scripts" / "C03.yaml").read_text(encoding="utf-8"))
    return data["ontology"]


class TestStoryActs(unittest.TestCase):
    def test_acts_are_de_duplicated_and_ordered(self):
        acts = story_acts.acts(_c03())
        self.assertEqual([a["act"] for a in acts], [1, 2, 3])
        self.assertIn("红娘摊主锁摊", acts[0]["text"])
        self.assertIn("最终核验", acts[-1]["text"])

    def test_first_round_goal_has_public_action_not_private_motive(self):
        goal = story_acts.for_round(_c03(), 1, 6)
        self.assertEqual(goal["act"], 1)
        self.assertIn("红娘摊主锁摊", goal["objective"])
        self.assertNotIn("四条动机", goal["objective"])
        self.assertNotIn("早于认领", goal["objective"])

    def test_rounds_map_evenly_across_acts(self):
        onto = _c03()
        self.assertEqual([story_acts.for_round(onto, r, 6)["act"]
                          for r in range(1, 7)], [1, 1, 2, 2, 3, 3])

    def test_final_goal_is_public_verification(self):
        goal = story_acts.for_round(_c03(), 6, 6)
        self.assertIn("最终核验", goal["objective"])
        self.assertIn("定格小品", goal["objective"])
        self.assertNotIn("真身", goal["objective"])

    def test_opening_and_vote_goal_carry_the_whole_case_question(self):
        onto = _c03()
        self.assertIn("盘明白", story_acts.opening(onto)["goal"])
        self.assertIn("投票", story_acts.opening(onto)["flow"])
        vote = story_acts.vote_goal(onto)
        self.assertIn("盘明白", vote["question"])
        self.assertIn("已公开线索", vote["use"])

    def test_vote_flow_answers_the_case_question_not_an_accusation(self):
        onto = _c03()
        flow = story_acts.opening(onto)["flow"]
        self.assertEqual(story_acts.public_question(onto), "到底来了几位、谁才是真身")
        self.assertIn("到底来了几位、谁才是真身", flow)
        self.assertNotIn("指控", flow)
        vote = story_acts.vote_goal(onto)
        self.assertEqual(vote["focus"], "到底来了几位、谁才是真身")
        self.assertNotIn("指控", vote["use"])

    def test_other_script_uses_its_own_ballot_purpose(self):
        onto = yaml.safe_load(
            (ROOT / "scripts" / "O01.yaml").read_text(encoding="utf-8"))["ontology"]
        flow = story_acts.opening(onto)["flow"]
        self.assertIn("互投出一名 C 绩效", flow)
        self.assertNotIn("指控", flow)

    def test_missing_acts_fail_closed(self):
        self.assertEqual(story_acts.acts({}), [])
        self.assertIsNone(story_acts.for_round({}, 1, 3))
        self.assertEqual(story_acts.global_goal({}), "")
        self.assertEqual(story_acts.public_question({}), "")


if __name__ == "__main__":
    unittest.main()
