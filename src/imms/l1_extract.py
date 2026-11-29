"""Evidence-first L1 generation from an existing script.

An agent reads the script and *proposes* evidence tuples.  This module is the
deterministic gate before anything reaches the persona database:

* ``key`` must be a canonical L1 key;
* ``raw_e`` must be one of the five bins in ``config/anchors.json``;
* ``locator`` must name a character text field;
* ``quote`` must be a verbatim substring of that field (only markdown
  decoration and whitespace are normalised away);
* internal fact ids, ``logLR`` and diagnosis labels are rejected.

Accepted tuples are written into the authoritative YAML envelope's Ontology
and fed through the existing F29 normalizer, producing a new immutable
``persona_l1`` version.  The model never writes a value directly.
"""

import re

from . import db, normalize, scriptrepo, scriptstore

LOCATORS = frozenset({
    "role", "public_identity", "stance", "secret", "goals", "acts",
    "hide_hunt", "intro", "personality", "speaking_style", "lexicon",
})

# Canonical slots already supported by the normalizer/derived abilities.
KEY_WHITELIST = frozenset(normalize.STANDARD_KEYS) | frozenset({
    "values.loyalty", "values.ambition", "values.justice",
})

_INTERNAL_ID = re.compile(r"\b(?:f|clue|ev|t|p|c)_[A-Za-z0-9_-]+")
_LOG_LR = re.compile(r"logLR", re.I)
_DIAGNOSIS = re.compile(
    r"BPD|ADHD|ASD|PTSD|OCD|"
    r"人格障碍|精神分裂|抑郁症|焦虑症|双相|病娇|疯批",
    re.I,
)


def _field_text(character, locator):
    value = character.get(locator)
    if isinstance(value, (list, tuple)):
        return "\n".join(str(item) for item in value)
    return str(value or "")


def _normalise(text):
    """Remove markdown decoration/whitespace without changing any word."""
    return re.sub(r"\s+", "", str(text).replace("**", "").replace("> ", ""))


def validate(onto, entries, config_dir):
    """Split proposed tuples into accepted evidence and rejected reasons."""
    anchors = normalize.read_json(config_dir / "anchors.json")
    allowed = set(anchors["levels"])
    characters = {ch.get("id"): ch for ch in onto.get("characters", [])}

    accepted, rejected = [], []
    for index, entry in enumerate(entries or []):
        reason = None
        if not isinstance(entry, dict):
            reason = "not_mapping"
        else:
            cid = entry.get("character_id")
            key = entry.get("key")
            raw_e = entry.get("raw_e")
            locator = entry.get("locator")
            quote = entry.get("quote")
            if cid not in characters:
                reason = "unknown_character"
            elif key not in KEY_WHITELIST:
                reason = "key_not_allowed"
            elif raw_e is None or float(raw_e) not in allowed:
                reason = "anchor_bin_not_allowed"
            elif locator not in LOCATORS:
                reason = "locator_not_allowed"
            elif not isinstance(quote, str) or len(_normalise(quote)) < 4:
                reason = "quote_too_short"
            elif _INTERNAL_ID.search(quote) or _LOG_LR.search(quote) or _DIAGNOSIS.search(quote):
                reason = "quote_contains_internal_or_diagnosis"
            elif _normalise(quote) not in _normalise(_field_text(characters[cid], locator)):
                reason = "quote_not_in_source"
        if reason:
            rejected.append({"index": index, "reason": reason, "entry": entry})
        else:
            accepted.append({
                "character_id": entry["character_id"],
                "key": entry["key"],
                "raw_e": float(entry["raw_e"]),
                "quote": entry["quote"].strip(),
                "locator": entry["locator"],
            })
    return accepted, rejected


def _merge(onto, accepted, replace):
    """Return a copy of the Ontology with accepted evidence attached."""
    merged = dict(onto)
    by_char = {}
    for ev in accepted:
        by_char.setdefault(ev["character_id"], []).append({
            k: ev[k] for k in ("key", "raw_e", "quote", "locator")
        })
    chars = []
    for ch in onto.get("characters", []):
        item = dict(ch)
        current = list(item.get("canon_evidence") or [])
        if replace:
            current = []
        current.extend(by_char.get(ch.get("id"), []))
        item["canon_evidence"] = current
        chars.append(item)
    merged["characters"] = chars
    return merged


def apply(conn, script_id, entries, config_dir, replace=False, dry_run=False):
    """Validate proposals, persist evidence and regenerate versioned L1."""
    env = scriptrepo.envelope(conn, script_id)
    onto = env.get("ontology") or {}
    accepted, rejected = validate(onto, entries, config_dir)
    per_key = {}
    for ev in accepted:
        per_key[ev["key"]] = per_key.get(ev["key"], 0) + 1
    result = {
        "script_id": script_id,
        "accepted": len(accepted),
        "rejected": rejected,
        "per_key": per_key,
        "replace": bool(replace),
        "dry_run": bool(dry_run),
        "extraction_version": None,
        "written": False,
    }
    if dry_run or not accepted:
        return result

    merged_onto = _merge(onto, accepted, replace)
    updated_env = dict(env)
    updated_env["ontology"] = merged_onto
    # Mirror the new Ontology into the DB first; import_envelope only inserts
    # missing metadata rows, so existing immutable L1 versions are preserved.
    db.import_envelope(conn, updated_env)

    doc, report = normalize.normalize_persona(merged_onto, config_dir)
    version = db.save_persona_l1(conn, script_id, doc)
    # Keep the YAML envelope a faithful mirror of the DB, including new rows.
    updated_env.update(db.collect_metadata(conn, merged_onto))
    scriptstore.write_script(scriptrepo.root(conn), updated_env)

    result.update({
        "extraction_version": version,
        "written": True,
        "normalize_report": report,
    })
    return result
