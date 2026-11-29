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

from pathlib import Path

from . import archetypes, db, normalize, random_source, scriptrepo, scriptstore
from .util import read_json

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"
BASE_SCRIPT_ID = "trait-archetypes-001"
BASE_WEIGHT = 0.70
ASSIGNED_WEIGHT = 0.30
ANCHORS = (0.1, 0.3, 0.5, 0.7, 0.9)

OCEAN_KEYS = ("OCEAN.O", "OCEAN.C", "OCEAN.E", "OCEAN.A", "OCEAN.N")
NUMERIC_KEYS = (
    *OCEAN_KEYS,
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


def base_library(conn, config_dir=None):
    """{archetype_id: {key: value}} from the installation's digitised cards.

    The authoritative base is ``config/archetypes.json`` -- the same fixed
    source for every database, so ``imms.db`` and ``corpus.db`` behave alike.
    Only when that file is absent do we fall back to the legacy DB mirror.

    Values come from the same F29 normalisation used to import the cards;
    ``identity.*`` attributes are deliberately not part of a persona view,
    so a card's name can never reach an agent prompt.
    """
    path = (config_dir or CONFIG_DIR) / "archetypes.json"
    if path.exists():
        cards_doc = read_json(path)
        _, persona_doc = archetypes.build_persona_doc({
            "script_id": BASE_SCRIPT_ID,
            "cards": cards_doc.get("cards", []),
        })
        return {
            p["character_id"]: {
                a["key"]: a.get("value")
                for a in p.get("attributes", [])
                if a.get("key") and a.get("value") is not None
            }
            for p in persona_doc.get("personas", [])
            if p.get("character_id")
        }
    # Legacy fallback: an installation that only has the imported DB script.
    try:
        doc = db.get_persona_l1(conn, BASE_SCRIPT_ID)
    except (ValueError, NameError):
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


def _snap(value):
    """Round a weighted score to the nearest documented five-bin anchor."""
    return min(ANCHORS, key=lambda anchor: abs(anchor - float(value)))


def _parts(value):
    """Split a stored text slot into verbatim segments (no rewriting)."""
    if value is None:
        return []
    items = value if isinstance(value, (list, tuple)) else [value]
    return [str(v).strip() for v in items if str(v).strip()]


def _join(value):
    return "；".join(_parts(value))


def seeded_ocean(session_id, seat_id, base_seed=None):
    """Draw one deterministic OCEAN style seed for a seat in a session.

    Reproducible from ``(session_id, seat_id)`` so replay and GM branches get
    the same voice; a different session yields a different draw.  Values are
    the documented five anchors, never a free float -- speech_style's 5-band
    word map keys on those bins.
    """
    rng = random_source.rng_for(
        session_id, seat_id=seat_id, purpose="persona_variant", base_seed=base_seed,
    )
    return {key: rng.choice(ANCHORS) for key in OCEAN_KEYS}


def compose(conn, session_doc, variants=True):
    """Build the open-time persona view for every seat.

    Returns ``({character_id: {key: value}}, trace)``.  The merged values are
    a pure view: callers put them in session runtime state and never persist
    them as L1.  A session without a cast plan keeps the original L1 untouched
    (legacy sessions and scripts with no archetype library stay unchanged).

    ``variants=True`` (default) records a *style-only* OCEAN map in the trace
    under ``style_ocean``: evidence-backed values are reused, missing ones get
    a seeded five-anchor blended onto the base so seats sharing one archetype
    still speak differently.  That map is consumed only by speech_style via a
    seat's ``style_ocean`` runtime field.  It never replaces the mechanism
    OCEAN in the returned views -- ips.py/nu read those for leak thresholds and
    must see the stable evidence/base value.  Nothing here is evidence: missing
    seeds are flagged ``seeded_not_evidence``, non-OCEAN slots are untouched,
    and no L1/YAML row is written.  ``variants=False`` skips style seeds.
    """
    plan = (session_doc.get("persona_cast") or {})
    if not plan:
        return {}, {"enabled": False, "reason": "no_cast_plan"}
    library = base_library(conn)
    if not library:
        return {}, {"enabled": False, "reason": "no_base_library"}

    script_id = session_doc["script_id"]
    session_id = session_doc.get("session_id") or script_id
    base_seed = session_doc.get("seed")
    views, trace = {}, {"enabled": True, "base_weight": BASE_WEIGHT,
                        "assigned_weight": ASSIGNED_WEIGHT, "seats": {},
                        "gaps": [], "style_ocean": {},
                        "variant_policy": {
                            "enabled": bool(variants),
                            "keys": list(OCEAN_KEYS),
                            "source": "seeded_not_evidence",
                            "seed_basis": "session_id+seat_id",
                            "scope": "speech_style_only",
                        }}
    for cid, card_id in plan.items():
        if card_id not in library:
            trace["gaps"].append({
                "seat": cid, "archetype": card_id, "reason": "unknown_archetype",
            })
        base = library.get(card_id) or {}
        assigned = _values(conn, script_id, cid)
        seed = seeded_ocean(session_id, cid, base_seed) if variants else {}
        merged, detail, style = {}, {}, {}
        for key in NUMERIC_KEYS:
            b, a = base.get(key), assigned.get(key)
            b = b if isinstance(b, (int, float)) else None
            a = a if isinstance(a, (int, float)) else None
            if b is None and a is None:
                continue
            # Mechanism value stays evidence/base only -- ips.py and nu() read
            # it for leak thresholds.  Never let a style seed shift it.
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
            # Style-only value: evidence when present, seeded variant when the
            # assignment layer has no OCEAN for this key.
            if variants and key in OCEAN_KEYS:
                if a is not None:
                    style[key] = value
                    detail[key]["style"] = "evidence"
                elif b is not None:
                    sv = _snap(BASE_WEIGHT * b + ASSIGNED_WEIGHT * seed[key])
                    style[key] = sv
                    detail[key].update({
                        "seeded": seed[key], "style_result": sv,
                        "style": "seeded_not_evidence",
                    })
        trace["style_ocean"][cid] = style
        for key in TEXT_KEYS:
            # Composition, not selection: the script's own verbatim comes
            # first, the card's stored habits are appended, duplicates drop.
            # Nothing is generated or paraphrased here.
            seen = []
            for part in _parts(assigned.get(key)) + _parts(base.get(key)):
                if part not in seen:
                    seen.append(part)
            if not seen:
                continue
            value = "；".join(seen)
            merged[key] = value
            mode = ("composed" if _parts(assigned.get(key)) and _parts(base.get(key))
                    else "assigned" if _parts(assigned.get(key)) else "base")
            detail[key] = {
                "base": _join(base.get(key)), "assigned": _join(assigned.get(key)),
                "result": value, "mode": mode,
            }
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
