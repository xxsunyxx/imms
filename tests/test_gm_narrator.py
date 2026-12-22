"""Tests for the GM narrator: narrative / vote / drift-correction prompts.

Contract under test: the GM borrows character *wording* only, and never
produces facts, numbers, truth fields, invented quotes or vote outcomes.
"""

import json
import tempfile
import unittest
from pathlib import Path

import yaml

from imms import db, gm_narrator as gn


class FakeProvider:
    name = "http"

    def __init__(self, replies=None):
        self.replies = list(replies or [])
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        return self.replies.pop(0) if self.replies else ""


def _conn(td):
    root = td.name if hasattr(td, "name") else td
    conn = db.connect(str(Path(root) / "t.db"))
    return conn


def _view(ocean_c=0.9):
    return {
        "tone_baseline": "O: 联想丰富；C: 收敛",
        "syntax": "流水句、短应答",
        "rhythm": "破碎化、句末带刺",
        "catchphrase": "「请允许我为您补全推演」",
        "ocean_anchor": {"OCEAN.C": ocean_c},
    }


class TestVoice(unittest.TestCase):
    def test_voice_has_wording_only(self):
        lines = gn.voice_from_fingerprint(_view())
        self.assertTrue(any("语气底色" in x for x in lines))
        self.assertTrue(any("句式" in x for x in lines))
        joined = "\n".join(lines)
        self.assertNotIn("0.9", joined)
        self.assertNotIn("OCEAN", joined)

    def test_voice_drops_facts_and_numbers(self):
        fp = _view()
        fp["tone_baseline"] = "f_setup 是关键，heat=0.42"
        lines = gn.voice_from_fingerprint(fp)
        self.assertFalse(any("f_setup" in x or "heat" in x or "0.42" in x for x in lines))

    def test_voice_uses_script_persona(self):
        fp = dict(_view())
        fp["personality"] = "谨慎克制，忠于沈家"
        fp["speaking_style"] = '简短恭敬，多用"是""老爷"'
        joined = "\n".join(gn.voice_from_fingerprint(fp))
        self.assertIn("人设底色：谨慎克制", joined)
        self.assertIn("说话习惯：简短恭敬", joined)
        self.assertNotIn('"', joined)

    def test_inject_voice_has_duty_boundary(self):
        prompt = gn.inject_voice("base", _view(), duty="vote")
        self.assertIn("借用的讲述气质", prompt)
        self.assertIn("绝不宣布票数", prompt)
        self.assertIn("只学怎么说", prompt)

    def test_voice_portrait_sounds_like_speech_not_a_form(self):
        fp = dict(_view())
        fp["_voice_label"] = "群主·孟美琪"
        text = gn.voice_portrait(fp)
        self.assertIn("群主·孟美琪", text)
        self.assertNotIn("语气底色：", text)
        self.assertNotIn("句式习惯：", text)
        self.assertIn("只借口气和节奏", text)


class TestArchetypeVoice(unittest.TestCase):
    def test_voice_draws_from_archetype_library_not_script_seats(self):
        fp = gn.archetype_voice_fp("O01-s001", seed=42)
        self.assertIsNotNone(fp)
        self.assertEqual(fp["_voice_source"], "archetype_library")
        self.assertIn(fp["_voice_card_id"],
                      {c["id"] for c in gn.load_archetype_cards()})
        names = {c["name"] for c in gn.load_archetype_cards()}
        self.assertIn(fp["_voice_label"], names)
        self.assertNotIn("HRBP", str(fp))

    def test_voice_is_stable_per_session_and_pinned_by_id(self):
        first = gn.archetype_voice_fp("O01-s001", seed=42)
        again = gn.archetype_voice_fp("O01-s001", seed=42)
        self.assertEqual(first["_voice_card_id"], again["_voice_card_id"])
        pinned = gn.archetype_voice_fp("O01-s001", seed=42, voice_id="arch_03")
        self.assertEqual(pinned["_voice_card_id"], "arch_03")
        self.assertIn("苏疏影", pinned["_voice_label"])

    def test_pick_voice_ignores_runtime_and_legacy_modes(self):
        seats = {"ai:a": {"seat_label": "卷王·赵 P7", "character_id": "o01_r01"}}
        fp = gn.pick_voice_fp(None, "O01-s001", seats, voice_seat="random", seed=42)
        self.assertEqual(fp["_voice_source"], "archetype_library")
        self.assertNotIn("卷王", str(fp))
        self.assertIsNone(gn.pick_voice_fp(None, "s", seats, voice_seat="none"))

    def test_voice_portrait_stays_spoken_and_names_no_archetype_in_narration(self):
        fp = gn.archetype_voice_fp("O01-s001", seed=42, voice_id="arch_03")
        text = gn.voice_portrait(fp)
        self.assertIn("苏疏影", text)
        self.assertNotIn("语气底色：", text)
        self.assertNotIn("脾气是", text)
        self.assertIn("别在叙述里叫出这个名字", text)


class TestNarrationLength(unittest.TestCase):
    def test_lexicon_allows_full_story_and_seeds_minimum(self):
        lib = gn.lexicon()
        self.assertGreaterEqual(int(lib["max_chars"]), 600)
        self.assertGreaterEqual(int(lib["opening_max_chars"]), 1000)
        self.assertGreaterEqual(int(lib["min_chars"]), 150)

    def test_short_narration_is_rejected_when_minimum_set(self):
        out = gn.parse_narration(
            '{"narration":"桌上安静了一瞬，谁都没先开口。","tone":"克制"}',
            min_chars=180)
        self.assertEqual(out["reason"], "ERR_GM_TOO_SHORT")

    def test_case_brief_keeps_full_public_fact(self):
        raw = yaml.safe_load((Path(__file__).resolve().parents[1] / "scripts" / "O01.yaml")
                             .read_text(encoding="utf-8"))["ontology"]
        long_fact = next(f["content"] for f in raw["facts"] if f["id"] == "f_o01_pub")
        self.assertEqual(len(gn.case_text(long_fact)), len(gn.case_text(long_fact, 2000)))


class TestHostWording(unittest.TestCase):
    def test_accusation_meta_style_is_rejected(self):
        out = gn.parse_narration(
            '{"narration":"几轮公聊之后，收束成一次指控。","tone":"克制"}')
        self.assertEqual(out["reason"], "ERR_GM_META_STYLE")


class TestParsing(unittest.TestCase):
    def test_valid_narration(self):
        out = gn.parse_narration(
            '{"narration":"灯下众人各自沉默，话头无人接起。","tone":"克制"}')
        self.assertEqual(out["status"], "narrated")

    def test_plain_prose_accepted_when_clean(self):
        out = gn.parse_narration("桌上安静了一瞬，谁都没先开口。")
        self.assertEqual(out["status"], "narrated")

    def test_fact_id_rejected(self):
        out = gn.parse_narration('{"narration":"f_setup 是关键","tone":"x"}')
        self.assertEqual(out["reason"], "ERR_GM_DATA_LEAK")

    def test_number_rejected(self):
        out = gn.parse_narration('{"narration":"两票对三票 2:3","tone":"x"}')
        self.assertEqual(out["reason"], "ERR_GM_DATA_LEAK")

    def test_truth_field_rejected(self):
        out = gn.parse_narration('{"narration":"真凶已定","tone":"x"}')
        self.assertEqual(out["reason"], "ERR_GM_TRUTH_LEAK")

    def test_invented_quote_rejected(self):
        out = gn.parse_narration('{"narration":"他说「我认罪」","tone":"x"}')
        self.assertEqual(out["reason"], "ERR_GM_INVENTED_QUOTE")

    def test_allowed_quote_passes(self):
        out = gn.parse_narration(
            '{"narration":"他说「我认罪」","tone":"x"}',
            allowed_quotes=["我认罪"])
        self.assertEqual(out["status"], "narrated")

    def test_empty_falls_back(self):
        self.assertEqual(gn.parse_narration("")["status"], "fallback")

    def test_ungrounded_narration_falls_back(self):
        empty = '{"narration":"灯芯晃了一下，谁都没有急着开口。","tone":"克制"}'
        out = gn.parse_narration(empty, required_anchors=["高志远", "会议室"])
        self.assertEqual(out["reason"], "ERR_GM_UNGROUNDED")
        grounded = '{"narration":"会议室里，高志远躺在沙发上。","tone":"克制"}'
        self.assertEqual(
            gn.parse_narration(grounded, required_anchors=["高志远"])["status"],
            "narrated")


class TestPrompts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = _conn(self.tmp)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_narration_prompt_has_craft_and_no_truth(self):
        p = gn.build_narration_prompt(self.conn, "s", 1, 5, voice_fp=_view())
        self.assertIn("像真人讲故事的技法", p)
        self.assertIn("借用的讲述气质", p)
        self.assertIn("责任边界", p)
        self.assertNotIn("TruthGraph", p)
        self.assertNotIn("culprit", p)

    def test_vote_prompt_phases(self):
        for phase in ("before", "tie", "reveal"):
            p = gn.build_vote_prompt(self.conn, "s", phase,
                                     {"solved": True, "tie": phase == "tie"})
            self.assertIn("主持", p)
            self.assertIn("本阶段特别指引", p)
            self.assertNotIn("真凶是", p)

    def test_drift_guidance_stays_inside_narration(self):
        lines = gn.drift_guidance(
            {"cold": {"desc": "冷场", "evidence": "无人被点名"}}, {})
        text = "\n".join(lines)
        self.assertIn("冷场", text)
        self.assertIn("写在本轮叙述里", text)
        self.assertIn("另起", text)  # 明确禁止第二个主持词
        self.assertFalse(hasattr(gn, "build_redirect_prompt"))

    def test_stage_guides_are_wording_only(self):
        guides = gn.build_stage_guides(self.conn, "s", 1, 5)
        self.assertTrue(guides)
        for g in guides:
            self.assertFalse(gn._NUM_RE.search(g))
            self.assertFalse(gn._FACT_RE.search(g))

    def test_narrate_empty_reply_falls_back(self):
        out = gn.narrate(self.conn, "s", 1, FakeProvider([]))
        self.assertEqual(out["status"], "fallback")  # empty reply -> validation fallback
        self.assertIn("prompt", out)

    def test_narrate_with_good_reply(self):
        scene = (
            "灯下众人沉默了片刻，桌上的杯子被谁轻轻推了一下，停在纸边。"
            "有人翻着记录，纸角翘起来又被人按回去；有人盯着那扇门，像在等一个不会来的回答。"
            "屋里安静得能听见风声，每个人都把没说出口的话压在舌头底下。"
            "谁都不肯先开口，因为先开口的人就要先把自己摆到桌面上，"
            "而这张桌上的每一句话，最后都要拿去和别人说过的对一遍。"
            "灯把几个人的影子拉得很长，影子叠在桌布上，谁也看不清哪一道是谁的。"
            "主持人没有催，只是把那叠纸往中间推了推，纸页在灯下响了一声，"
            "所有人的目光都跟着落过去。有人终于吸了一口气，像是要亲手把这段沉默划开。"
            "走廊里的脚步声在门口停住，屋里的人不约而同抬起头。"
            "杯壁上的水汽慢慢滑下来，在桌布上留了一道浅痕。"
            "这一刻谁都明白，接下来开口的每一句都会被记住，再被反复拿出来对，"
            "沉默因此比任何一句话都重，压在每个人喉头，连呼吸都放轻了。"
            "门口那道影子挪了一下，又停住，像有人在外面听了很久也没有决定要不要进来。"
            "桌上那叠纸被翻到最下面一页，边角卷着，露出先前被人用指腹压过的一道印子。"
            "有人终于把手从杯子上松开，指尖在桌沿上轻轻叩了两下，"
            "这两声在静下来的屋里显得格外清楚，像给这段沉默划了个记号。"
            "没有人抬头看他，可每个人都把那两声听进去了，"
            "等到真要开口的时候，谁都知道自己说的是接在什么东西后面。"
        )
        reply = json.dumps({"narration": scene, "tone": "克制"}, ensure_ascii=False)
        out = gn.narrate(self.conn, "s", 1, FakeProvider([reply]))
        self.assertEqual(out["status"], "narrated")
        self.assertIn("像真人讲故事的技法", out["prompt"])

    def test_narrate_template_falls_back(self):
        class T:
            name = "template"
        out = gn.narrate(self.conn, "s", 1, T())
        self.assertEqual(out["status"], "fallback")


class TestPublicCast(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = _conn(self.tmp)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_narration_prompt_carries_public_persona_not_private_facts(self):
        from imms import assemble, normalize, ontology
        root = Path(__file__).resolve().parents[1]
        onto = ontology.parse_script_dir(str(root / "examples" / "scripts"
                                             / "snow-night-villa.yaml"))
        db.save_script(self.conn, onto)
        doc, _ = normalize.normalize_persona(onto, root / "config")
        db.save_persona_l1(self.conn, onto["script_id"], doc)
        chars = [c["id"] for c in onto["characters"] if not c.get("is_victim")]
        session = assemble.assemble(self.conn, onto["script_id"], chars[0])
        prompt = gn.build_narration_prompt(self.conn, session["session_id"], 1)
        public_part = prompt.split(gn.gm_direction._GM_HEADER)[0]
        self.assertIn("# 场上人物（公开人设，仅供你把握说话与节奏）", public_part)
        self.assertIn("谨慎克制", public_part)
        self.assertIn("简短恭敬", public_part)
        self.assertNotIn("胰岛素", public_part)
        self.assertNotIn("私生女", public_part)
        # The host alone knows the whole story; it must never enter the
        # public-facing part of the prompt.
        self.assertIn(gn.gm_direction._GM_HEADER, prompt)
        self.assertIn("真凶是", prompt)


class TestDirectionAndNames(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = _conn(self.tmp)
        root = Path(__file__).resolve().parents[1]
        self.script_dir = root / "examples" / "scripts"
        self.config = root / "config"

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def _midnight(self):
        from imms import assemble, normalize, ontology
        onto = ontology.parse_script_dir(str(self.script_dir / "midnight-meeting.yaml"))
        db.save_script(self.conn, onto)
        doc, _ = normalize.normalize_persona(onto, self.config)
        db.save_persona_l1(self.conn, onto["script_id"], doc)
        session = assemble.assemble(self.conn, onto["script_id"], "shen_wei")
        return onto, session

    def test_truth_brief_is_gm_only_and_has_no_fact_ids(self):
        from imms import gm_direction
        onto, _ = self._midnight()
        text = "\n".join(gm_direction.truth_brief(onto))
        self.assertIn("真凶是 韩子昂", text)
        self.assertNotIn("t_source", text)
        self.assertNotIn("killer_id", text)

    def test_private_directions_include_goals_conflicts_and_framing(self):
        from imms import gm_direction
        onto, _ = self._midnight()
        dirs = gm_direction.private_directions(onto)
        killer = "\n".join(dirs["han_ziang"])
        self.assertIn("不被发现", killer)
        self.assertIn("搅浑水", killer)
        self.assertIn("挡箭牌", killer)
        zheng = "\n".join(dirs["zheng_kexin"])
        self.assertIn("目标", zheng)
        self.assertIn("暗线", zheng)
        self.assertNotIn("真凶", zheng)

    def _puzzle_onto(self):
        """A non-murder script that still carries a truth-bearing killer_id."""
        return {
            "script_id": "puzzle", "title": "枯井",
            "evaluation": {"has_murder": False, "killer_id": "r1",
                           "role_kind": "core_truth_bearer"},
            "characters": [
                {"id": "r1", "name": "禄嫂", "goals": ["起出井底木匣"],
                 "known_fact_ids": ["f_s1"]},
                {"id": "r2", "name": "篾叔", "goals": ["守住旧事"],
                 "known_fact_ids": []},
            ],
            "facts": [
                {"id": "f_s1", "visibility": "private", "content": "旧匣沉井"},
                {"id": "f_pub", "visibility": "public", "content": "旱塬枯井"},
            ],
        }

    def test_puzzle_case_skips_all_murder_only_direction(self):
        from imms import frame, gm_direction
        onto = self._puzzle_onto()
        self.assertTrue(gm_direction.is_puzzle_case(onto))
        brief = "\n".join(gm_direction.truth_brief(onto))
        self.assertNotIn("真凶是", brief)
        self.assertNotIn("死者是", brief)
        self.assertIn("核心真相承载者", brief)
        dirs = gm_direction.private_directions(onto)
        bearer = "\n".join(dirs.get("r1", []))
        self.assertNotIn("心衰", bearer)
        self.assertNotIn("监控或门禁", bearer)
        self.assertNotIn("搅浑水", bearer)
        self.assertNotIn("挡箭牌", bearer)
        self.assertIn("起出井底木匣", bearer)
        session = {"participants": [
            {"id": "ai:r1", "script_character_id": "r1", "kind": "ai_character"},
            {"id": "ai:r2", "script_character_id": "r2", "kind": "ai_character"},
        ]}
        self.assertIsNone(frame.killer_seat(session, onto))

    def test_murder_case_keeps_killer_direction(self):
        from imms import gm_direction
        onto, _ = self._midnight()
        self.assertFalse(gm_direction.is_puzzle_case(onto))
        self.assertIn("真凶是", "\n".join(gm_direction.truth_brief(onto)))

    def test_hidden_terms_skip_public_and_revealed_wording(self):
        from imms import gm_direction
        onto, _ = self._midnight()
        terms = gm_direction.hidden_truth_terms(onto, [])
        self.assertIn("花生油", terms)
        self.assertNotIn("门禁", terms)  # public fact uses the same word
        revealed = gm_direction.hidden_truth_terms(onto, ["c_report"])
        self.assertNotIn("过敏", revealed)  # t_method revealed by c_report

    def test_act_focus_words_are_not_forbidden_terms(self):
        from imms import gm_direction
        path = Path(__file__).resolve().parents[1] / "scripts" / "T15.yaml"
        onto = yaml.safe_load(path.read_text(encoding="utf-8"))["ontology"]
        terms = gm_direction.hidden_truth_terms(onto, [])
        # "逼写" repeats private-fact wording, but it survives safe_text in
        # act one's public objective -- the GM prompt explicitly asks for it.
        self.assertNotIn("逼写", terms)
        self.assertNotIn("逼写谋财", terms)
        # Genuinely revealing wording is still forbidden.
        self.assertIn("我早看出墨不对", terms)

    def test_public_character_names_are_not_forbidden_terms(self):
        from imms import gm_direction
        path = Path(__file__).resolve().parents[1] / "scripts" / "O01.yaml"
        onto = yaml.safe_load(path.read_text(encoding="utf-8"))["ontology"]
        terms = gm_direction.hidden_truth_terms(onto, [])
        for name in ("卷王", "老黄牛", "表哥", "HRBP", "李姐", "P7", "P6"):
            self.assertNotIn(name, terms)
        self.assertTrue(any("转账的备注" in t for t in terms))

    def test_stored_revealed_string_normalises_to_clue_id(self):
        from imms import gm_direction
        onto, _ = self._midnight()
        stored = ["c_report 急救初步判断记录|logLR:han_ziang=1.5"]
        self.assertEqual(gm_direction.revealed_ids(stored), {"c_report"})
        self.assertNotIn("过敏", gm_direction.hidden_truth_terms(onto, stored))

    def test_forbidden_term_blocks_narration(self):
        out = gn.parse_narration(
            '{"narration":"他动了花生油瓶","tone":"紧绷"}',
            forbidden_terms=["花生油"])
        self.assertEqual(out["reason"], "ERR_GM_TRUTH_LEAK")

    def test_seat_prompt_uses_character_name_not_seat_id(self):
        from imms import speech_style
        view = {"relations": {"ai:zheng_kexin": {"like": 0.8, "trust": 0.7}}}
        parts = speech_style.render(
            view, {"target_name": "郑可欣", "target_id": "ai:zheng_kexin"})
        self.assertIn("对 郑可欣 称呼按真实关系", parts["prompt"])
        self.assertNotIn("ai:", parts["prompt"])

    def test_gm_event_lines_use_names_and_drop_loglr(self):
        onto, session = self._midnight()
        db.append_game_event(
            self.conn, session["session_id"], 1, "gm:host", "clue_release",
            {"clue": "c_report 急救初步判断记录|logLR:han_ziang=1.5"}, ["public"])
        prompt = gn.build_narration_prompt(
            self.conn, session["session_id"], 1,
            seat_names={"gm:host": "主持人", "ai:han_ziang": "韩子昂"})
        self.assertIn("主持人·公开线索：急救初步判断记录", prompt)
        self.assertNotIn("gm:host", prompt.split(gn.gm_direction._GM_HEADER)[0])
        self.assertNotIn("logLR", prompt)

    def test_redirect_requires_human_mislead_and_followers(self):
        onto, session = self._midnight()
        sid = session["session_id"]
        self.assertEqual(gn.detect_drift(self.conn, sid, 1), {})
        misleading = "最了解咖啡机的人，未必是签字最多的人。"
        db.append_game_event(self.conn, sid, 1, "human:shen_wei", "accuse",
                             {"utterance": misleading, "target": "ai:han_ziang",
                              "claimed_facts": []}, ["public"])
        # One leader alone is not a stampede.
        self.assertEqual(gn.detect_drift(self.conn, sid, 1), {})
        for actor in ("ai:zheng_kexin", "ai:meng_xiaomeng"):
            db.append_game_event(self.conn, sid, 1, actor, "accuse",
                                 {"utterance": "我看也是。", "target": "ai:han_ziang"},
                                 ["public"])
        drift = gn.detect_drift(self.conn, sid, 1)
        self.assertIn("human_mislead", drift)
        self.assertEqual(drift["human_mislead"]["target"], "ai:han_ziang")

    def test_narration_prompt_carries_case_facts_and_revealed_truth(self):
        onto, session = self._midnight()
        sid = session["session_id"]
        prompt = gn.build_narration_prompt(self.conn, sid, 1)
        public = prompt.split(gn.gm_direction._GM_HEADER)[0]
        self.assertIn("# 案情事实", public)
        self.assertIn("客观事实：", public)
        self.assertIn("四十八岁", public)  # stored as 48, spoken in Chinese
        self.assertNotIn("花生油", public)  # still hidden
        # Runtime stores a display string, not a bare clue id.
        db.set_game_state(self.conn, sid, "revealed_clues",
                          ["c_report 急救初步判断记录|logLR:han_ziang=1.5"])
        later = gn.build_narration_prompt(self.conn, sid, 2)
        public_later = later.split(gn.gm_direction._GM_HEADER)[0]
        self.assertIn("发绀", public_later)
        self.assertIn("过敏", public_later)  # t_method now on the table

    def test_fallback_narration_still_carries_a_case_fact(self):
        onto, session = self._midnight()
        out = gn.fallback_narration(self.conn, session["session_id"], 1)
        self.assertIn("高志远", out["narration"])
        self.assertNotIn("48", out["narration"])

    def test_drift_is_written_into_the_one_narration(self):
        onto, session = self._midnight()
        sid = session["session_id"]
        db.append_game_event(self.conn, sid, 1, "human:shen_wei", "accuse",
                             {"utterance": "最了解咖啡机的人，未必是签字最多的人。",
                              "target": "ai:han_ziang", "claimed_facts": []}, ["public"])
        for actor in ("ai:zheng_kexin", "ai:meng_xiaomeng"):
            db.append_game_event(self.conn, sid, 1, actor, "accuse",
                                 {"utterance": "我看也是。", "target": "ai:han_ziang"},
                                 ["public"])
        drift = gn.detect_drift(self.conn, sid, 1)
        self.assertIn("human_mislead", drift)
        prompt = gn.build_narration_prompt(self.conn, sid, 1, drift=drift)
        self.assertIn("# 本轮拉回指引（写进叙述里，不单独输出）", prompt)
        self.assertIn("拉回就写在本轮叙述里", prompt)
        scene = (
            "会议室里高志远躺在沙发上，表格被人重新翻回桌面，纸边压着一道新折痕。"
            "有人把杯子挪开，腾出一小块空处，好让那张表摊得更平；"
            "另一个人站在门边，手还搭在把手上，却迟迟没有转身。"
            "刚才那句话落下去以后，屋里的声音像被谁一把按住，只剩下纸页被风掀起又落回去的轻响。"
            "桌上摊着的东西一件也没有少，可每个人看它们的眼神都变了："
            "先前随手翻过的那一行，现在被人盯了很久；先前没人问的那一栏，"
            "忽然成了谁都想先弄清楚的地方。主持人不急着往下走，只把那点空隙留在场上，"
            "让刚才被带偏的话头自己凉一凉。有人低头去看自己的笔记，"
            "有人把目光挪回沙发那边，像是在等一个能接下去的说法。"
            "窗外的光斜着照进来，把桌上的字照得一半亮一半暗，"
            "谁也没先把那句话再说一遍，可它已经落在每个人心里，"
            "接下来的话都得绕过它，或者正面撞上它。"
            "沙发上的人换了个姿势，衣服蹭过皮面发出很轻的一声，"
            "靠垫被压出的那道褶皱还留在原处，像替谁记着刚才那一下停顿。"
            "有人把笔帽扣回去，扣得很慢，扣好以后又拿起来，"
            "仿佛还想在那张纸上补点什么，最后却只是把纸角抻平。"
            "这间屋子里的每个人都清楚，桌上摊开的不止是几页纸，"
            "还有他们彼此心照不宣、却谁都不肯先说破的那几件事。"
            "主持人站在桌子的另一头，没有再追问，"
            "只让安静继续待了一会儿，好让每个人自己想清楚，"
            "下一句话是要绕着走，还是就这么直直地说出来。"
        )
        reply = json.dumps({"narration": scene, "tone": "转场"}, ensure_ascii=False)
        out = gn.narrate(self.conn, sid, 1, FakeProvider([reply]), drift=drift)
        self.assertEqual(out["status"], "narrated")
        self.assertEqual(out["drift"], drift)

    def test_gm_prompt_carries_dm_duties_and_taboos(self):
        onto, session = self._midnight()
        sid = session["session_id"]
        prompt = gn.build_narration_prompt(self.conn, sid, 1)
        self.assertIn("# DM 职责与禁忌（你是主持人，不是玩家）", prompt)
        self.assertIn("控节奏、发线索", prompt)
        self.assertIn("不参与玩家对话", prompt)
        self.assertIn("不剧透", prompt)
        vote = gn.build_vote_prompt(self.conn, sid, "reveal", {"solved": True}, {})
        self.assertIn("# DM 职责与禁忌（你是主持人，不是玩家）", vote)

    def test_supported_human_accusation_is_not_drift(self):
        onto, session = self._midnight()
        sid = session["session_id"]
        db.append_game_event(self.conn, sid, 1, "human:shen_wei", "accuse",
                             {"utterance": "门禁和监控都摆着，先说清楚。",
                              "target": "ai:han_ziang", "claimed_facts": []}, ["public"])
        for actor in ("ai:zheng_kexin", "ai:meng_xiaomeng"):
            db.append_game_event(self.conn, sid, 1, actor, "accuse",
                                 {"utterance": "确实该说清楚。", "target": "ai:han_ziang"},
                                 ["public"])
        self.assertEqual(gn.detect_drift(self.conn, sid, 1), {})


class TestRoundObjectives(unittest.TestCase):
    """Per-round goals come from the script; the host still speaks like a human."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = _conn(self.tmp)
        root = Path(__file__).resolve().parents[1]
        import yaml
        from imms import assemble, normalize
        raw = yaml.safe_load((root / "scripts" / "C03.yaml").read_text(encoding="utf-8"))
        onto = raw["ontology"]
        db.save_script(self.conn, onto)
        doc, _ = normalize.normalize_persona(onto, root / "config")
        db.save_persona_l1(self.conn, onto["script_id"], doc)
        self.session = assemble.assemble(self.conn, onto["script_id"], "c03_r01")
        self.sid = self.session["session_id"]

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_round_prompt_carries_public_act_goal_without_private_motive(self):
        prompt = gn.build_narration_prompt(self.conn, self.sid, 1, 6)
        public = prompt.split(gn.gm_direction._GM_HEADER)[0]
        self.assertIn("# 本轮要推进的事", public)
        self.assertIn("红娘摊主锁摊", public)
        self.assertIn("盘明白", public)
        self.assertNotIn("本群今日活跃家长数", public)
        self.assertNotIn("四条动机", public)

    def test_later_round_goal_changes_with_act(self):
        prompt = gn.build_narration_prompt(self.conn, self.sid, 5, 6)
        public = prompt.split(gn.gm_direction._GM_HEADER)[0]
        self.assertIn("最终核验", public)
        self.assertIn("定格小品", public)
        self.assertNotIn("红娘摊主锁摊", public)

    def test_narration_cannot_sound_like_a_form(self):
        out = gn.parse_narration(
            '{"narration":"本轮公开目标：先把到场与登记盘明白。","tone":"平"}')
        self.assertEqual(out["reason"], "ERR_GM_META_STYLE")
        out = gn.parse_narration(
            '{"narration":"第一幕：红娘锁了摊，四张卡还压在桌上。","tone":"平"}')
        self.assertEqual(out["reason"], "ERR_GM_META_STYLE")

    def test_fallback_narration_uses_natural_wording(self):
        out = gn.fallback_narration(self.conn, self.sid, 1)
        self.assertIn("绕不开的是", out["narration"])
        self.assertNotIn("本轮要推进", out["narration"])

    def test_vote_prompt_explains_what_the_ballot_is_for(self):
        prompt = gn.build_vote_prompt(self.conn, self.sid, "before")
        self.assertIn("# 投票要回答的事", prompt)
        self.assertIn("到底来了几位、谁才是真身", prompt)
        self.assertIn("已公开线索", prompt)


if __name__ == "__main__":
    unittest.main()
