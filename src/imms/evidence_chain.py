"""Evidence attribution and table dramaturgy, derived strictly from script text.

Golden split: the engine owns which clue is public, what a clue can and cannot
establish, and how evidence weights compare.  Agents own the wording.  Nothing
here invents a fact; a clue with no authored attribution stays silent.
"""

import json

from . import infoguard

_WEIGHT_ORDER = {"direct": 0, "circumstantial": 1, "ambiguous": 2}
_ATTR_KEYS = ("found_by", "proves", "not_proves", "weight")


def _display(value, limit=240):
    return infoguard.display_text(value, limit)


def clue_by_id(onto, clue_id):
    """Return the authored clue doc for ``clue_id``, or None."""
    for clue in (onto or {}).get("clues") or []:
        if isinstance(clue, dict) and clue.get("id") == clue_id:
            return clue
    return None


def attribution(onto, clue_id):
    """Display-safe attribution fields authored on a clue.

    Returns ``{}`` when a script has no attribution for that clue.  ``weight``
    is a coarse wording hint (direct / circumstantial / ambiguous), never a
    numeric weight or a verdict.
    """
    doc = clue_by_id(onto, clue_id)
    attr = (doc or {}).get("attribution")
    if not isinstance(attr, dict):
        return {}
    out = {}
    for key in _ATTR_KEYS:
        value = _display(attr.get(key))
        if value:
            out[key] = value
    return out


def _revealed_ids(conn, session_id):
    from . import db, gm_direction
    try:
        raw = db.get_game_state(conn, session_id, "revealed_clues", []) or []
        return list(gm_direction.revealed_ids(raw))
    except (ValueError, KeyError, TypeError):
        return []


def released_in_round(conn, session_id, onto, round_no):
    """Clue ids released on the table during ``round_no`` (public only)."""
    rows = conn.execute(
        "SELECT payload_json FROM game_events "
        "WHERE session_id=? AND round=? AND act_type='clue_release' ORDER BY seq",
        (session_id, int(round_no)),
    ).fetchall()
    payloads = []
    for row in rows:
        try:
            payloads.append(json.loads(row["payload_json"] or "{}"))
        except (ValueError, TypeError):
            continue
    out = []
    for cid in _revealed_ids(conn, session_id):
        doc = clue_by_id(onto, cid)
        body = _display((doc or {}).get("content") or (doc or {}).get("title"))
        for payload in payloads:
            released = _display(payload.get("clue") or payload.get("label") or payload.get("title"))
            if (cid in str(payload.get("clue") or "")
                    or (body and released.startswith(body[:24]))):
                out.append(cid)
                break
    return out


def dramaturgy_lines(conn, session_id, onto, round_no):
    """Prompt lines for the GM: turn a newly public clue into a table action.

    Each line carries only authored attribution from the script.  It is a
    wording brief, not a narration: the GM agent still writes the scene.
    """
    out = []
    for cid in released_in_round(conn, session_id, onto, round_no):
        attr = attribution(onto, cid)
        if not attr:
            continue
        if attr.get("found_by"):
            out.append(f"- 新线索的发现动作：{attr['found_by']}")
        if attr.get("proves"):
            out.append(f"  它能证明：{attr['proves']}")
        if attr.get("not_proves"):
            out.append(f"  它不能证明：{attr['not_proves']}")
    if out:
        out.append("- 把这条线索写成谁翻到哪里、谁先看见、谁当场念出来，"
                   "再写在座的人对这句能证明/不能证明的即时反应；不要写成「公开线索：…」的系统播报。")
    return out


def clue_reaction_guide(conn, session_id, onto, round_no):
    """Wording-only guide for seats reacting to a just-revealed clue."""
    cids = released_in_round(conn, session_id, onto, max(0, int(round_no) - 1))
    lines = []
    for cid in cids[:1]:
        attr = attribution(onto, cid)
        if not attr:
            continue
        if attr.get("proves"):
            lines.append(f"桌上刚摆出的东西能证明：{attr['proves'][:90]}")
        if attr.get("not_proves"):
            lines.append(f"但它不能证明：{attr['not_proves'][:90]}")
        lines.append("本轮对它要有直接反应：说清你认哪一半、不认哪一半，"
                     "别绕回上一轮那套说法。")
        break
    return lines


def tie_weight_lines(conn, session_id, onto):
    """Evidence-weight comparison for a tie vote, from public clues only.

    No winner, no tally, no internal ids: the GM explains why one clue is
    more direct than another, while the formula still owns the verdict.
    """
    rows = []
    for cid in _revealed_ids(conn, session_id):
        attr = attribution(onto, cid)
        if not attr or not (attr.get("proves") or attr.get("not_proves")):
            continue
        rows.append({
            "weight": attr.get("weight", "circumstantial"),
            "proves": attr.get("proves", ""),
            "not_proves": attr.get("not_proves", ""),
        })
    rows.sort(key=lambda r: _WEIGHT_ORDER.get(r["weight"], 3))
    lines = []
    for row in rows:
        bits = [f"能证明：{row['proves']}" if row["proves"] else "",
                f"不能证明：{row['not_proves']}" if row["not_proves"] else ""]
        joined = "；".join(b for b in bits if b)
        if joined:
            lines.append(f"- 证据归因：{joined}")
    if len(rows) >= 2:
        lines.append("- 平票时把证据分量讲清：哪条直接指向核心动作，哪条只证明到过、领过或接触过；"
                     "不要说「谁也压不倒谁」，也不要念裁定条款。")
    return lines


def speech_continuity_guide(conn, session_id, seat_id, round_no, seat_names=None):
    """Wording-only anti-repetition and immediate-reaction guide for one seat.

    Reads this seat's own previous lines and the other seats' last lines from
    the public event log.  Never injects a fact, a number or an id.
    """
    if int(round_no) <= 1:
        return []
    names = seat_names or {}
    rows = conn.execute(
        "SELECT round, actor, payload_json FROM game_events "
        "WHERE session_id=? AND round<? AND round>=? ORDER BY seq",
        (session_id, int(round_no), max(1, int(round_no) - 2)),
    ).fetchall()
    own, others = [], []
    for row in rows:
        try:
            payload = json.loads(row["payload_json"] or "{}")
        except (ValueError, TypeError):
            continue
        text = str(payload.get("utterance") or "").strip()
        if not text:
            continue
        if row["actor"] == seat_id:
            own.append(text)
        else:
            others.append((names.get(row["actor"], row["actor"]), text))
    lines = []
    if own:
        last = own[-1].replace("\n", " ")[:16]
        lines.append(f"别重复自己上轮的开场或同一套回避措辞（上句起头：「{last}…」）；"
                     "换一个入口，从对方上一句的具体词或桌上刚翻出的东西接话。")
    if others:
        who, text = others[-1]
        snippet = text.replace("\n", " ")[:20]
        lines.append(f"对{who}上一句里的具体说法（「{snippet}…」）作即时反应，"
                     "可以反问、改口或短暂沉默，但改口要给出理由。")
    lines.append("允许一次不耐烦、过度解释或说一半留一半，别每轮都用同一副精准对仗的口气。")
    return [line for line in lines if len(line) < 190]


def imagery_guide(conn, session_id, round_no, lex=None):
    """Detect overused scenery motifs in past GM narrations (wording only)."""
    from . import gm_narrator
    lib = lex or gm_narrator.lexicon()
    motifs = [str(m) for m in (lib.get("motif_anchors") or []) if m]
    if not motifs:
        return []
    rows = conn.execute(
        "SELECT payload_json FROM game_events "
        "WHERE session_id=? AND act_type='gm_narration' AND round<? ORDER BY seq",
        (session_id, int(round_no)),
    ).fetchall()
    texts = []
    for row in rows:
        try:
            texts.append(str(json.loads(row["payload_json"] or "{}").get("narration") or ""))
        except (ValueError, TypeError):
            continue
    if not texts:
        return []
    counts = {m: sum(m in t for t in texts) for m in motifs}
    overused = sorted(((c, m) for m, c in counts.items() if c >= 2), reverse=True)[:3]
    lines = ["每轮只留一个核心意象，其余篇幅写人物动作、视线、停顿或对线索的反应；"
             "不要用环境复写替代推进，别把线索写成系统播报。"]
    if overused:
        lines.append("前几轮已反复出现：" + "、".join(f"{m}（{c}次）" for c, m in overused)
                     + "；本轮尽量避开，或最多只留一处，换一个观察视角。")
    return lines
