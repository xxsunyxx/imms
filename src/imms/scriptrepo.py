"""Unified script repository: the one interface for external YAML envelopes.

Everything that reads or writes a script goes through this module.  SQLite
remains an index/cache; the YAML envelope in ``scripts/`` is authoritative.

Public API
----------
    root(conn)                     configured YAML directory
    list(conn)                     index rows (script_id, title, created_at)
    get(conn, script_id)           canonical Ontology dict
    envelope(conn, script_id)      full DB-shaped envelope dict
    put(conn, onto)                write envelope + refresh index
    import_from(conn, envelope)    rehydrate a YAML envelope into DB tables
    sync_to_db(conn, script_id)    pull envelope rows back into DB
    migrate_all(conn, src_conns)   export legacy DB scripts to YAML
    backfill_from_db(conn, ...)    fill missing envelope metadata rows from DB
    validate(conn, script_id)      report gaps without mutating anything
"""

import json
from pathlib import Path

from . import db, ingest, scriptstore, timeline_infer
from .script_quality import TIERS, classify


def _tier_rank(tier):
    """Numeric quality rank (lower is better); unknown tiers rank last."""
    try:
        return TIERS.index(tier)
    except ValueError:
        return len(TIERS)


DEFAULT_SKILLS_NOTE = ""


def root(conn):
    """External YAML directory bound to this connection's DB."""
    return db.scripts_dir(conn)


def list_scripts(conn):
    """List indexed scripts.  No ontology is loaded."""
    return db.list_scripts(conn)


def get(conn, script_id):
    """Return the canonical Ontology for ``script_id``."""
    return db.get_script(conn, script_id)


def envelope(conn, script_id):
    """Return the full YAML envelope, including persona/registry rows."""
    return db.load_envelope(conn, script_id)


def put(conn, onto):
    """Write a script as a self-contained YAML envelope."""
    return db.save_script(conn, onto)


def import_from(conn, envelope_doc, write_db=True):
    """Load an external YAML envelope into this DB (migration entry point)."""
    path = None
    if isinstance(envelope_doc, (str, Path)):
        path = Path(envelope_doc)
        envelope_doc = scriptstore.read_script(path)
    onto = envelope_doc.get("ontology")
    if not isinstance(onto, dict) or not onto.get("script_id"):
        raise ValueError("ERR_SCRIPT_YAML_NO_ONTOLOGY")
    if write_db:
        db.import_envelope(conn, envelope_doc)
    written, _digest = scriptstore.write_script(root(conn), envelope_doc)
    return {
        "script_id": onto["script_id"],
        "yaml_path": str(written if path is None else path),
        "imported": bool(write_db),
    }


def latest_persona_rows(rows):
    """Keep only the highest extraction_version per character/key.

    The DB is append-only for audit; a distribution envelope does not need the
    superseded versions, and re-importing stale rows could resurrect a value
    that was later corrected (e.g. C01 v2's archetype-cast text slots).
    """
    best = {}
    for row in rows or []:
        key = (row.get("character_id"), row.get("key"))
        version = int(row.get("extraction_version") or 0)
        if key not in best or version > int(best[key].get("extraction_version") or 0):
            best[key] = row
    return list(best.values())


def export_to(conn, script_id, out_dir=None, latest_only=False):
    """Write one script's envelope to YAML; return its path.

    ``latest_only`` drops superseded persona_l1 versions so a distribution
    copy cannot re-import a corrected value.  Defaults to False to preserve
    the full audit trail in the canonical repository.
    """
    env = envelope(conn, script_id)
    if latest_only:
        env = dict(env)
        env["persona_l1"] = latest_persona_rows(env.get("persona_l1") or [])
    target = Path(out_dir) if out_dir else root(conn)
    path, _digest = scriptstore.write_script(target, env)
    return str(path)


def sync_to_db(conn, script_id):
    """Rehydrate an envelope's rows into this DB (repair after file edit)."""
    env = envelope(conn, script_id)
    db.import_envelope(conn, env)
    return {
        "script_id": script_id,
        "ontology": True,
        "persona_l1_rows": len(env.get("persona_l1") or []),
        "skeletons": len(env.get("skeletons") or []),
        "script_events": len(env.get("script_events") or []),
    }


def backfill_from_db(conn, script_id=None, dry_run=False):
    """Copy missing DB metadata rows into existing YAML envelopes.

    Early migrations wrote ontology-only envelopes, leaving persona_l1 and
    other metadata in SQLite.  Rebuilding a DB from those YAML files silently
    lost the rows.  This only fills empty envelope fields; it never replaces
    the authoritative YAML ontology or overwrites rows already in the file.
    """
    ids = [script_id] if script_id else [
        item["script_id"] for item in db.list_scripts(conn)
    ]
    written, unchanged, missing = [], [], []
    for sid in ids:
        path = scriptstore.script_path(root(conn), sid)
        if not path.exists():
            missing.append(sid)
            continue
        env = scriptstore.read_script(path)
        rows = db.collect_metadata(conn, env["ontology"])
        merged = dict(env)
        changed = False
        for key in ("persona_l1", "registry", "skeletons", "script_events"):
            if not env.get(key) and rows.get(key):
                merged[key] = rows[key]
                changed = True
        if changed:
            if not dry_run:
                scriptstore.write_script(root(conn), merged)
            written.append({
                "script_id": sid,
                "persona_l1_rows": len(rows["persona_l1"]),
            })
        else:
            unchanged.append(sid)
    return {
        "written": written, "unchanged": len(unchanged),
        "missing": missing, "dry_run": bool(dry_run),
    }


def migrate_all(conn, sources=()):
    """Export every legacy DB script into the unified external YAML store.

    ``sources`` are other SQLite connections (e.g. corpus.db).  Scripts are
    read from their own DB mirror and written once into this connection's
    YAML directory; conflicts keep the highest quality tier.
    """
    seen, written = {}, []
    for src in (conn, *sources):
        for item in db.list_scripts(src):
            sid = item["script_id"]
            onto = db.get_script(src, sid)
            quality = classify(onto).get("tier", "")
            rank = _tier_rank(quality)
            if sid in seen and seen[sid] <= rank:
                continue
            seen[sid] = rank
            try:
                env = db.load_envelope(conn if src is conn else src, sid)
            except ValueError:
                env = scriptstore.new_envelope(onto)
            # Keep source provenance when migrating from another DB.
            if src is not conn:
                env["source_db"] = str(
                    Path(getattr(src, "database", "") or "unknown").name
                )
            path, digest = scriptstore.write_script(root(conn), env)
            written.append({
                "script_id": sid, "tier": quality,
                "yaml_path": str(path), "sha256": digest,
            })
    return {"count": len(written), "scripts": written}


def lift_timelines(conn, script_id=None, all_scripts=False, dry_run=False,
                   redo=False):
    """Lift precise-clock-only timelines into YAML envelopes.

    A script that already declares ``timeline_true`` is never overwritten,
    except in ``redo`` mode where a previously *inferred* timeline is
    discarded first.  Each generated line stays verbatim and carries a
    provenance record with ``inferred=true``; a script with no precise clock
    anchor is reported as a gap rather than filled with prose time words.
    """
    if not script_id and not all_scripts:
        raise ValueError("ERR_SCRIPT_REQUIRED")
    ids = [script_id] if script_id else [
        item["script_id"] for item in db.list_scripts(conn)
    ]
    done, skipped, gaps, redone = [], [], [], []
    for sid in ids:
        env = envelope(conn, sid)
        onto = env["ontology"]
        prov = onto.get("timeline_provenance") or []
        inferred_before = bool(prov) and all(
            p.get("inferred") for p in prov
        )
        if redo and inferred_before:
            onto = dict(onto)
            onto["timeline_true"] = []
            onto.pop("timeline_provenance", None)
            redone.append(sid)
        elif timeline_infer.has_existing_timeline(onto):
            skipped.append({"script_id": sid, "reason": "already_declared"})
            continue
        result = timeline_infer.infer_timeline(onto)
        if not result["timeline_true"]:
            if redo and inferred_before and not dry_run:
                scriptstore.write_script(root(conn), dict(env, ontology=onto))
                db.import_envelope(conn, dict(env, ontology=onto))
            gaps.append({"script_id": sid, "reason": "no_precise_clock_anchor"})
            continue
        new_onto = dict(onto)
        new_onto["timeline_true"] = result["timeline_true"]
        new_onto["timeline_provenance"] = result["timeline_provenance"]
        new_env = dict(env, ontology=new_onto)
        if not dry_run:
            scriptstore.write_script(root(conn), new_env)
            db.import_envelope(conn, new_env)
        done.append({
            "script_id": sid,
            "lines": len(result["timeline_true"]),
            "inferred": True,
        })
    return {
        "written": done, "skipped": skipped, "gaps": gaps,
        "redone": redone, "dry_run": bool(dry_run),
    }


def validate(conn, script_id, require_provenance=False):
    """Validate the external envelope without changing any file or table."""
    env = envelope(conn, script_id)
    onto = env["ontology"]
    checks = ingest.validate_canonical_data(onto)
    gaps = [k for k, v in checks.items() if not v]
    if require_provenance and "has_provenance" in gaps:
        gaps.remove("has_provenance")
    return {
        "script_id": script_id,
        "yaml_ok": scriptstore.round_trip_ok(env),
        "envelope_version": env.get("envelope_version"),
        "persona_l1_rows": len(env.get("persona_l1") or []),
        "checks": checks,
        "gaps": gaps,
    }
