"""Open-time composition of the fixed persona base and the script assignment.

Two read-only layers, one runtime-only result:

* **base** (70%) -- the digitised archetype cards stored in the read-only
  ``trait-archetypes-001`` library.  They never change and are never written
  to a script's persona.
* **assigned** (30%) -- the script character's own L1, derived from the
  script's canon evidence.  Missing evidence stays missing; nothing is made up.

The cast (which seat borrows which card) is planned once at assembly and kept
on the session document.  :func:`compose` runs at open time (``init_runtime``)
and returns a merged view that is written **only** into the session runtime
state -- neither persona_l1 nor the YAML envelope is touched.

This keeps the two layers strictly separate: the base is the stable substrate,
the assignment is the per-open variation, and the composite is ephemeral.
"""

from . import db, normalize, random_source, scriptrepo, scriptstore

BASE_SCRIPT_ID = "trait-archetypes-001"
BASE_WEIGHT = 0.70
ASSIGNED_WEIGHT = 0.30
ANCHORS = (0.1, 0.3, 0.5, 0.7, 0.9)

NUMERIC_KEYS = (
    "OCEAN.O", "OCEAN.C", "OCEAN.E", "OCEAN.A", "OCEAN.N",
    "values.honesty", "values.loyalty", "values.ambition", "values.justice",
    "health", "physique", "skill_set.observation", "skill_set.reasoning",
)
TEXT_KEYS = (
    "personality", "speaking_style", "lexicon",
    "trait.tags", "speech.habit_phrases",
)


def _values(conn, script_id, character_id):
    """Latest L1 values for one character; {} when the script has no persona."""
    try:
        doc = db.get_persona_l1(conn, script_id)
    except ValueError:
        return {}
    for persona in doc.get("personas", []):
        if persona.get("character_id") == character_id:
            return {
                attr["key"]: attr.get("value")
                for attr in persona.get("attributes", [])
                if attr.get("key")
            }
    return {}


def base_library(conn):
    """{archetype_id: {key: value}} from the read-only card library.

    Reads the latest version only.  The caller must not write the result back
    to this script -- the base is fixed for the whole installation.
    """
    try:
        doc = db.get_persona_l1(conn, BASE_SCRIPT_ID)
    except ValueError:
        return {}
    out = {}
    for persona in doc.get("personas", []):
        cid = persona.get("character_id")
        if not cid:
            continue
        out[cid] = {
            attr["key"]: attr.get("value")
            for attr in persona.get("attributes", [])
            if attr.get("key") and attr.get("value") is not None
        }
    return out


def plan_cast(conn, session_doc, seed=None, mapping=None, include_victim=False):
    """Deterministically pair each seat with an archetype card.

    The plan is stored on the session document (``persona_cast``); no persona
    row is written.  Explicit ``mapping`` wins over the seeded draw, so an
    operator can pin a card for a particular character.
    """
    library = base_library(conn)
    cards = sorted(library)
    if not cards:
        return {}
    onto = db.get_script(conn, session_doc["script_id"]) or {}
    chars = onto.get("characters", [])
    if not include_victim:
        playable = [ch for ch in chars if not ch.get("is_victim")]
        if playable:
            chars = playable
    seats = [ch["id"] for ch in chars if ch.get("id")]
    if mapping:
        unknown = set(mapping) - set(seats)
        if unknown:
            raise ValueError("ERR_CAST_UNKNOWN_SEAT")
        missing = set(mapping.values()) - set(cards)
        if missing:
            raise ValueError("ERR_CAST_UNKNOWN_CARD")

    rng = random_source.rng_for(
        session_doc["session_id"], purpose="persona_cast", base_seed=seed,
    )
    pool = list(cards)
    rng.shuffle(pool)
    plan = {}
    for index, seat in enumerate(seats):
        plan[seat] = (mapping or {}).get(seat) or pool[index % len(pool)]
    return plan


def _snap(value):
    """Round a weighted score to the nearest documented five-bin anchor."""
    return min(ANCHORS, key=lambda anchor: abs(anchor - float(value)))


def _text(value):
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return "；".join(str(v) for v in value if v)
    return str(value).strip()


def compose(conn, session_doc):
    """Build the open-time persona view for every seat.

    Returns ``({character_id: {key: value}}, trace)``.  The merged values are
    a pure view: callers put them in session runtime state and never persist
    them as L1.  A session without a cast plan keeps the original L1 untouched
    (legacy sessions and scripts with no archetype library stay unchanged).
    """
    plan = (session_doc.get("persona_cast") or {})
    if not plan:
        return {}, {"enabled": False, "reason": "no_cast_plan"}
    library = base_library(conn)
    if not library:
        return {}, {"enabled": False, "reason": "no_base_library"}

    script_id = session_doc["script_id"]
    views, trace = {}, {"enabled": True, "base_weight": BASE_WEIGHT,
                        "assigned_weight": ASSIGNED_WEIGHT, "seats": {}}
    for cid, card_id in plan.items():
        base = library.get(card_id) or {}
        assigned = _values(conn, script_id, cid)
        merged, detail = {}, {}
        for key in NUMERIC_KEYS:
            b, a = base.get(key), assigned.get(key)
            b = b if isinstance(b, (int, float)) else None
            a = a if isinstance(a, (int, float)) else None
            if b is None and a is None:
                continue
            if b is not None and a is not None:
                value = _snap(BASE_WEIGHT * b + ASSIGNED_WEIGHT * a)
                mode = "blended"
            elif b is not None:
                # The card's digitised score is fixed; never re-round it.
                value, mode = round(b, 4), "base_only"
            else:
                value, mode = round(a, 4), "assigned_only"
            merged[key] = value
            detail[key] = {"base": b, "assigned": a, "result": value, "mode": mode}
        for key in TEXT_KEYS:
            b, a = _text(base.get(key)), _text(assigned.get(key))
            # The card supplies the speech habits; the script's own persona
            # text (when present) leads the character description.  Both are
            # verbatim stored text -- no generated adjectives.
            value = a or b
            if not value:
                continue
            merged[key] = value
            detail[key] = {"base": b, "assigned": a, "result": value,
                           "mode": "assigned" if a else "base"}
        views[cid] = merged
        trace["seats"][cid] = {"archetype": card_id, "keys": detail}
    return views, trace


def restore_assigned(conn, script_id, config_dir):
    """Rebuild a script's assignment layer from its own canon evidence.

    Appends a new L1 version generated from ``canon_evidence`` only.  Used to
    undo an earlier cast that wrote archetype values into the script's L1;
    the old versions stay in the table for audit.
    """
    onto = db.get_script(conn, script_id)
    if not onto:
        raise ValueError("ERR_SCRIPT_NOT_FOUND")
    doc, report = normalize.normalize_persona(onto, config_dir)
    version = db.save_persona_l1(conn, script_id, doc)
    # Keep the authoritative YAML envelope in step with the rebuilt DB rows.
    env = scriptrepo.envelope(conn, script_id)
    env.update(db.collect_metadata(conn, onto))
    scriptstore.write_script(scriptrepo.root(conn), env)
    return {"script_id": script_id, "extraction_version": version,
            "personas": len(doc["personas"]), "report": report,
            "envelope_synced": True}
