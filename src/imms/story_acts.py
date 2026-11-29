"""Public act objectives written in the script, never private motives.

盒装本自己带三幕结构（`plot_locks` 和每个角色的 `acts`）。这些句子告诉
GM「这一幕桌上该推进什么」，是公开目标；其中「拼出…四条动机」「发现
报名表早于认领」一类后半句会提前揭露私有事实，必须在进入 prompt 前剔除。

本模块只读、零 LLM：它不生成剧情，只把剧本已有的公开幕次文字整理成
按轮次可取的目标。真相、秘密目标、角色私有动机一律不进输出。
"""

import re

_ACT_RE = re.compile(r"第([一二三四五六七八九十百零〇\d]+)幕")
_CN_DIGITS = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}

# Revealing halves of an act sentence.  They are part of the script, but they
# belong to the reveal phase, not to the public objective of the act.
_REVEAL_RE = re.compile(
    r"拼出|揭示|揭露|曝出|真相|真身|凶手|作案|隐瞒|掩护|替他|"
    r"早于认领|早于|四条动机|动机|谁才是"
)


def _act_number(raw):
    raw = str(raw or "").strip()
    if raw.isdigit():
        return int(raw)
    if raw in _CN_DIGITS:
        return _CN_DIGITS[raw]
    if raw.startswith("十"):
        tail = raw[1:]
        return 10 + (_CN_DIGITS.get(tail, 0) if tail else 0)
    if "十" in raw:
        tens, _, ones = raw.partition("十")
        return _CN_DIGITS.get(tens, 0) * 10 + (_CN_DIGITS.get(ones, 0) if ones else 0)
    value = 0
    for char in raw:
        if char not in _CN_DIGITS:
            return 0
        value = value * 10 + _CN_DIGITS[char]
    return value


def _lines(value):
    if isinstance(value, (list, tuple)):
        items = value
    elif isinstance(value, str):
        items = value.splitlines()
    else:
        items = []
    out = []
    for item in items:
        text = str(item or "").strip()
        while text.startswith("-"):
            text = text[1:].strip()
        if text:
            out.append(text)
    return out


def acts(script_doc):
    """Return de-duplicated public act lines as ``[{act, label, text}]``."""
    onto = script_doc or {}
    buckets = {}
    sources = list(onto.get("plot_locks") or [])
    for character in onto.get("characters") or []:
        if isinstance(character, dict):
            sources.extend(_lines(character.get("acts")))
    for line in _lines(sources):
        match = _ACT_RE.match(line)
        if not match:
            continue
        number = _act_number(match.group(1))
        if not number:
            continue
        text = line[match.end():].lstrip("：: 　,，")
        if text and number not in buckets:
            buckets[number] = text
    return [
        {"act": number, "label": f"第{number}幕", "text": buckets[number]}
        for number in sorted(buckets)
    ]


def hidden_terms(script_doc):
    """Keywords of not-yet-public facts, used to trim a revealing act half."""
    onto = script_doc or {}
    terms = []
    for fact in onto.get("facts") or []:
        if not isinstance(fact, dict) or fact.get("visibility") == "public":
            continue
        for keyword in fact.get("keywords") or []:
            keyword = str(keyword or "").strip()
            if len(keyword) >= 3:
                terms.append(keyword)
    for character in onto.get("characters") or []:
        if not isinstance(character, dict):
            continue
        for key in ("secret", "stance"):
            text = str(character.get(key) or "").strip()
            if text:
                terms.append(text)
    return list(dict.fromkeys(terms))


def safe_text(text, keep_terms=()):
    """Keep the public, non-revealing clauses of one act sentence."""
    kept = []
    for sentence in re.split(r"[；;。]", str(text or "")):
        for clause in re.split(r"[，,]", sentence):
            clause = clause.strip(" 　:：")
            if not clause:
                continue
            if _REVEAL_RE.search(clause):
                continue
            if any(term and str(term) in clause for term in keep_terms):
                continue
            kept.append(clause)
    return "，".join(kept)


def global_goal(script_doc):
    """The public question the whole table is asked to settle."""
    onto = script_doc or {}
    for fact in onto.get("facts") or []:
        if not isinstance(fact, dict) or fact.get("visibility") != "public":
            continue
        content = str(fact.get("content") or "")
        for sentence in re.split(r"[。！？]", content):
            sentence = sentence.strip()
            if re.search(r"盘明白|查清|查明|搞清楚|到底|谁才是|真身|核验|对平", sentence):
                return sentence
    return ""


def public_question(script_doc):
    """The short public question the ballot answers, from public script text.

    C03 asks whether one or four people really came and who is the true
    visitor -- not "who is the culprit".  Strip the host's framing verb so the
    GM gets the question itself, never a hard-coded verdict word.
    """
    trim = "，。、 　「」『』\"'"
    goal = global_goal(script_doc)
    if goal:
        text = re.sub(r"^[^：:]{1,16}[：:]", "", goal).strip(trim)
        match = re.search(r"不把(.{2,60}?)盘明白", text)
        if match:
            return match.group(1).strip(trim)
        match = re.search(r"(?:查清|查明|搞清楚|盘明白|核验)(.{2,60})$", text)
        if match:
            return match.group(1).strip(trim)
        if text:
            return text.strip(trim)
    # Some scripts state the ballot's purpose instead of a "盘明白" question
    # (O01: 互投出一名 C 绩效).  Take that public sentence as the question.
    onto = script_doc or {}
    for fact in onto.get("facts") or []:
        if not isinstance(fact, dict) or fact.get("visibility") != "public":
            continue
        for sentence in re.split(r"[。！？]", str(fact.get("content") or "")):
            if not re.search(r"互投|投票|票最多|淘汰|核验|认领", sentence):
                continue
            tail = re.split(r"(?:宣布|要求)[：: ]?", sentence)[-1].strip(trim)
            if tail:
                return tail[:80].strip(trim)
    return ""


def for_round(script_doc, round_no, round_total=None):
    """Map one discussion round to the act the script says it belongs to."""
    acts_list = acts(script_doc)
    if not acts_list:
        return None
    total = max(1, int(round_total or round_no or 1))
    index = (max(1, int(round_no or 1)) - 1) * len(acts_list) // total
    index = min(index, len(acts_list) - 1)
    act = acts_list[index]
    objective = safe_text(act["text"], hidden_terms(script_doc)) or act["text"]
    return {
        "act": act["act"], "label": act["label"],
        "objective": objective, "index": index, "total_acts": len(acts_list),
    }


def opening(script_doc):
    """Public background goal + first act objective + why the vote happens."""
    acts_list = acts(script_doc)
    first = safe_text(acts_list[0]["text"], hidden_terms(script_doc)) if acts_list else ""
    question = public_question(script_doc) or "全场要盘明白的那件事"
    return {
        "goal": global_goal(script_doc),
        "question": question,
        "first": first,
        "final": safe_text(acts_list[-1]["text"], hidden_terms(script_doc)) if acts_list else "",
        "flow": (
            "先读本与自我介绍，再搜证，然后按幕进行若干轮公聊，"
            f"最后大家用一次投票，把各自的说法收到同一件事上——{question}；"
            "每一轮发言都是为最终核验积累可以核对的说法。"
        ),
    }


def vote_goal(script_doc):
    """What the ballot is for, stated in public terms only."""
    opening_doc = opening(script_doc)
    return {
        "question": opening_doc["goal"],
        "focus": opening_doc["question"],
        "final": opening_doc["final"],
        "use": "投票只能依据已公开线索、已说出口的话和已摆上桌的矛盾，回答全场要盘明白的那个问题。",
    }
