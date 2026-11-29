"""Plan an archetype cast without touching a script's persona.

An archetype card is the *fixed base* of an agent's personality (the 70%
substrate).  It must never be written into a script character's L1 -- the
script's own L1 is the 30% assignment layer.  This module only plans which
seat borrows which card; :func:`imms.persona_blend.compose` merges the two
layers at open time into a session-runtime-only view.

The cards in ``config/archetypes.json`` are evidence-backed and F29-normalised.
No new persona values are invented here, and the card's name never enters a
character card: the seat keeps the script character's identity.
"""

from pathlib import Path

from . import archetypes, db, random_source, scriptrepo
from .util import read_json

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


def _seat_ids(onto, include_victim=False):
    chars = onto.get("characters", [])
    if not include_victim:
        playable = [ch for ch in chars if not ch.get("is_victim")]
        if playable:
            chars = playable
    return [ch["id"] for ch in chars if ch.get("id")]


def _draw(card_ids, seats, seed, mapping=None, session_id=None):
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
        session_id or "persona_cast", purpose="cast", base_seed=seed,
    )
    pool = list(card_ids)
    rng.shuffle(pool)
    for index, seat in enumerate(seats):
        result[seat] = (mapping or {}).get(seat) or pool[index % len(pool)]
    return result


def cast(conn, script_id, config_dir=None, seed=None, mapping=None,
         include_victim=False, dry_run=False, session_id=None, persist=False,
         cards_doc=None, ontology=None):
    """Plan a cast.  Never writes persona_l1 or the YAML envelope.

    With ``persist=True`` the plan is attached to the session document under
    ``persona_cast`` so ``init_runtime`` can compose it at open time.  A plan
    without a session is a pure preview.
    """
    if cards_doc is None:
        cards_doc = read_json((config_dir or CONFIG_DIR) / "archetypes.json")
    archetypes.validate_cards(cards_doc)
    cards = {card["id"]: card for card in cards_doc.get("cards", [])}
    if not cards:
        raise ValueError("ERR_CAST_NO_CARDS")

    env = scriptrepo.envelope(conn, script_id) if ontology is None else {"ontology": ontology}
    onto = env.get("ontology") or {}
    seats = _seat_ids(onto, include_victim=include_victim)
    if not seats:
        raise ValueError("ERR_CAST_NO_SEATS")

    chosen = _draw(list(cards), seats, seed=seed, mapping=mapping,
                   session_id=session_id)
    result = {
        "script_id": script_id,
        "seed": seed,
        "dry_run": bool(dry_run),
        "written": False,
        "cast": {
            seat: {"archetype": cid, "role": cards[cid].get("role", "")}
            for seat, cid in chosen.items()
        },
    }
    if dry_run or not persist:
        return result

    session = db.get_session(conn, session_id)
    session["persona_cast"] = {seat: cid for seat, cid in chosen.items()}
    db.save_session(conn, session)
    result["written"] = True
    result["session_id"] = session_id
    result["extraction_version"] = None
    return result
