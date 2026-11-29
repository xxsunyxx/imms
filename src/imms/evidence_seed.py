"""Deterministic assignment-layer evidence from a script's own verbatim text.

This is *not* an LLM scorer.  It splits each character's public text fields
into clauses, matches them against ``config/evidence_rules.json`` (whose every
rule cites an anchors.json behavioural description), and proposes
``(character_id, key, raw_e, quote, locator)`` tuples.  Quotes are verbatim
substrings; :func:`imms.l1_extract.apply` re-validates them before writing.

A key is proposed only when at least two distinct quotes support it -- the
normalizer emits ``insufficient_evidence`` (null) below that threshold.
Scripts that already carry canon_evidence are left untouched unless
``force=True``.  Unmatched characters are reported as gaps, never guessed.
"""

import json
import re

from . import l1_extract, scriptrepo
from .util import read_json

_SPLIT = re.compile(r"[、，。；：！？「」『』\n]+")


def _clauses(value):
    items = value if isinstance(value, (list, tuple)) else [value]
    out = []
    for item in items:
        for part in _SPLIT.split(str(item or "")):
            part = part.strip()
            if len(part) >= 4:
                out.append(part)
    return out


def load_rules(config_dir):
    doc = read_json(config_dir / "evidence_rules.json")
    compiled = [
        (rule["key"], float(rule["raw_e"]), re.compile(rule["pattern"]),
         rule.get("rationale", ""))
        for rule in doc.get("rules", [])
    ]
    return doc.get("locators", []), compiled


def propose(onto, config_dir, force=False):
    """Return ``(entries, report)`` without touching any store."""
    locators, rules = load_rules(config_dir)
    entries, report = [], {
        "script_id": onto.get("script_id"), "characters": [], "gaps": [],
        "proposed": 0, "skipped_existing": 0,
    }
    for ch in onto.get("characters", []):
        cid = ch.get("id")
        if not cid:
            continue
        if not force and ch.get("canon_evidence"):
            report["skipped_existing"] += 1
            continue
        by_key = {}
        seen = set()
        for locator in locators:
            raw = ch.get(locator)
            if isinstance(raw, (list, tuple)):
                raw = "\n".join(str(v) for v in raw)
            for clause in _clauses(raw):
                for key, raw_e, pattern, _why in rules:
                    for match in pattern.finditer(clause):
                        # Quote the matched behaviour phrase itself (with a
                        # little verbatim context), so one sentence can supply
                        # several distinct, independently auditable quotes --
                        # exactly how O09's hand-curated evidence is built.
                        start = match.start()
                        end = min(len(clause), match.end() + 2)
                        quote = clause[start:end].strip("，。、；：「」")
                        if len(quote) < 4:
                            quote = clause[start:min(len(clause), start + 6)]
                        quote = quote.strip()
                        if len(quote) < 4 or quote not in clause:
                            continue
                        identity = (key, quote)
                        if identity in seen:
                            continue
                        seen.add(identity)
                        by_key.setdefault(key, []).append({
                            "character_id": cid, "key": key, "raw_e": raw_e,
                            "quote": quote, "locator": locator,
                        })
        accepted = {}
        for key, items in by_key.items():
            if len(items) >= 2:
                accepted[key] = items
            else:
                report["gaps"].append({
                    "character_id": cid, "key": key,
                    "reason": "insufficient_verbatim_quotes", "quotes": len(items),
                })
        for items in accepted.values():
            entries.extend(items)
        if accepted:
            report["characters"].append({
                "character_id": cid, "keys": sorted(accepted),
                "quotes": sum(len(v) for v in accepted.values()),
            })
    report["proposed"] = len(entries)
    return entries, report


def apply(conn, script_id, config_dir, dry_run=False, force=False):
    """Propose, re-validate through l1_extract, then write a versioned L1."""
    env = scriptrepo.envelope(conn, script_id)
    onto = env.get("ontology") or {}
    entries, report = propose(onto, config_dir, force=force)
    validated, rejected = l1_extract.validate(onto, entries, config_dir)
    report["validated"] = len(validated)
    report["rejected"] = rejected
    result = dict(report)
    result["written"] = False
    if dry_run or not validated:
        return result
    written = l1_extract.apply(conn, script_id, validated, config_dir)
    result.update({
        "written": bool(written.get("written")),
        "extraction_version": written.get("extraction_version"),
        "normalize_report": written.get("normalize_report"),
    })
    return result
