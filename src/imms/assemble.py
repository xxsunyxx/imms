"""Assemble GM + N-1 AI character agents + one human seat from parsed script and L1 cards."""

from . import persona_cast
from .db import get_persona_l1, get_script, save_session, set_attribute


def assemble(conn, script_id, human_character_id, difficulty=3):
    onto = get_script(conn, script_id)
    personas = get_persona_l1(conn, script_id)
    chars = {c["id"]: c for c in onto.get("characters", [])}

    if human_character_id not in chars:
        raise ValueError("ERR_NO_HUMAN_SEAT")
    selectable = onto.get("world", {}).get("player_selectable", "")
    if selectable and human_character_id not in selectable.split(","):
        raise ValueError("ERR_CHAR_NOT_SELECTABLE")
    playable = {cid: ch for cid, ch in chars.items() if not ch.get("is_victim")}
    if len(playable) < 2:
        raise ValueError("ERR_CHAR_COUNT")
    if not onto.get("truth_graph"):
        raise ValueError("ERR_TRUTH_INCONSISTENT")

    session_id = f"{script_id}-s001"
    participants = [{
        "id": f"gm:{session_id}",
        "kind": "gm",
        "seat_label": "主持人",
        "persona_ref": None,
        "visibility": "all",
    }]

    for cid, ch in playable.items():
        is_human = cid == human_character_id
        participants.append({
            "id": f"{'human' if is_human else 'ai'}:{cid}",
            "kind": "human_character" if is_human else "ai_character",
            "script_character_id": cid,
            "seat_label": ch.get("name", cid),
            "persona_ref": f"persona_l1:{script_id}:{cid}",
            "l0": {
                "difficulty": difficulty,
                "acting_skill": 0.5,
                "lying_skill": 0.5,
                "play_style": "steady",
            },
            "initial_l3": {},
            "script_locks": [],
            "visibility": "self",
        })

    session_doc = {
        "session_id": session_id,
        "script_id": script_id,
        "human_character_id": human_character_id,
        "persona_count": len(personas["personas"]),
        "ontology": f"scripts:{script_id}",
        "participants": participants,
        "visibility_matrix": {
            f"gm:{session_id}": ["all"],
            **{p["id"]: ["self", "public", "faction"] for p in participants if p["kind"] != "gm"},
        },
    }
    # Open-time persona base: pair each seat with a fixed archetype card using
    # a deterministic seed derived from the session.  The plan is stored on the
    # session; persona_blend.compose() mixes it with the script's own evidence
    # when init_runtime opens the game.  No persona_l1 row is written here.
    # An installation without the archetype library stays backward compatible.
    try:
        cast_plan = persona_cast.cast(
            conn, script_id, seed=session_id, ontology=onto,
        )["cast"]
        session_doc["persona_cast"] = {
            seat: info["archetype"] for seat, info in cast_plan.items()
        }
    except (FileNotFoundError, ValueError):
        session_doc["persona_cast"] = {}
        session_doc["persona_cast_status"] = "unavailable"
    save_session(conn, session_doc)
    # Bridge: the script's own public_identity is an assigned (L2) value, not
    # canon. Persist it so the prompt's identity block stops rendering
    # （未配置） while L1 stays evidence-first and read-only.
    for cid, ch in playable.items():
        identity = str(ch.get("public_identity") or ch.get("role") or "").strip()
        if identity:
            set_attribute(
                conn, session_doc, "L2", cid, "public_identity", identity,
                "script_assigned_public_identity", 0, actor="pipeline:v1",
            )
    return session_doc
