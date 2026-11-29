"""Cast anonymized archetype personas onto a script's character seats.

The archetype cards in ``config/archetypes.json`` are already evidence-backed
and F29-normalized.  This module only *assigns* them: it picks cards with the
deterministic project RNG (or an explicit operator mapping), re-keys their L1
envelopes under the script's character ids at a higher extraction version, and
mirrors the result into the authoritative YAML envelope.

No new persona values are invented here.  The cards' names never enter a
character card: the seat keeps the script character's identity, and only the
behaviour anchors and verbatim habit text are borrowed.
"""

import copy

from . import archetypes, db, normalize, random_source, scriptrepo, scriptstore
from .util import read_json


def _arc_text_slot(card, key, text, locator):
    """Verbatim card text slot, explicitly labelled as an archetype source."""
    value = str(text).strip() if text is not None else ""
    return {
        "key": key,
        "value": value or None,
        "layer": "L1",
        "scope": "self",
        "domain": None,
        "visibility": "self",
        "confidence": 1.0 if value else 0.0,
        "source": "archetype_card",
        "evidence": [{
            "source_id": f"arc_{card['id']}_{key}",
            "quote": value,
            "locator": locator,
            "weight": 1.0,
        }] if value else [],
        "updated_at_round": 0,
        "updated_by": "pipeline:persona_cast",
        "locked": True,
        "extraction_version": 1,
        "reason": None if value else "missing_evidence",
    }


def _seat_ids(onto, include_victim=False):
    chars = onto.get("characters", [])
    if not include_victim:
        playable = [ch for ch in chars if not ch.get("is_victim")]
        if playable:
            chars = playable
    return [ch["id"] for ch in chars if ch.get("id")]


def _draw(card_ids, seats, seed, mapping=None):
    """Return {seat: card_id}; explicit mapping wins over the seeded draw."""
    result = {}
    if mapping:
        unknown = set(mapping) - set(seats)
        if unknown:
            raise ValueError("ERR_CAST_UNKNOWN_SEAT")
        missing = set(mapping.values()) - set(card_ids)
        if missing:
            raise ValueError("ERR_CAST_UNKNOWN_CARD")
    rng = random_source.rng_for(
        "persona_cast", purpose="cast", base_seed=seed,
    )
    pool = list(card_ids)
    rng.shuffle(pool)
    for index, seat in enumerate(seats):
        result[seat] = (mapping or {}).get(seat) or pool[index % len(pool)]
    return result


def cast(conn, script_id, config_dir, seed=None, mapping=None,
         include_victim=False, dry_run=False, cards_doc=None):
    """Assign archetype L1 cards to script seats and persist a new version."""
    if cards_doc is None:
        cards_doc = read_json(config_dir / "archetypes.json")
    # Validate the source library once (leak guard, evidence strength, unique
    # card identities).  Multiple seats may legitimately share one card.
    archetypes.validate_cards(cards_doc)
    cards = {card["id"]: card for card in cards_doc.get("cards", [])}
    if not cards:
        raise ValueError("ERR_CAST_NO_CARDS")

    env = scriptrepo.envelope(conn, script_id)
    onto = env.get("ontology") or {}
    seats = _seat_ids(onto, include_victim=include_victim)
    if not seats:
        raise ValueError("ERR_CAST_NO_SEATS")

    chosen = _draw(list(cards), seats, seed=seed, mapping=mapping)
    # build_persona_doc enforces unique card ids; deduplicate the draw so two
    # seats may share one persona without tripping that library-level guard.
    unique_cards = list(dict.fromkeys(chosen.values()))
    _, arche_doc = archetypes.build_persona_doc({
        "script_id": "persona_cast_tmp",
        "cards": [cards[cid] for cid in unique_cards],
    })
    attrs_by_card = {
        p["character_id"]: p["attributes"] for p in arche_doc["personas"]
    }

    personas = []
    for seat in seats:
        cid = chosen[seat]
        card = cards[cid]
        attrs = [copy.deepcopy(a) for a in attrs_by_card[cid]]
        # speech_style / speech_style engine only read these text slots; the
        # raw card's speech_habit_phrases list is not consumed downstream.
        attrs.append(_arc_text_slot(
            card, "lexicon", "。".join(card.get("speech_habits") or []),
            f"archetype:{cid}.speech_habits"))
        attrs.append(_arc_text_slot(
            card, "personality", "，".join(card.get("traits") or []),
            f"archetype:{cid}.traits"))
        attrs.append(_arc_text_slot(
            card, "speaking_style", "；".join(card.get("speech_habits") or []),
            f"archetype:{cid}.speech_habits"))
        personas.append({"character_id": seat, "attributes": attrs})

    result = {
        "script_id": script_id,
        "seed": seed,
        "dry_run": bool(dry_run),
        "written": False,
        "extraction_version": None,
        "cast": {
            seat: {"archetype": cid, "role": cards[cid].get("role", "")}
            for seat, cid in chosen.items()
        },
    }
    if dry_run:
        return result

    version = db.save_persona_l1(conn, script_id, {"personas": personas})
    updated_env = dict(env)
    updated_env.update(db.collect_metadata(conn, onto))
    scriptstore.write_script(scriptrepo.root(conn), updated_env)
    result.update({"written": True, "extraction_version": version})
    return result
