"""YAML-backed external script store: one self-contained envelope per script.

The envelope mirrors the DB tables that describe a script, so a YAML file is
authoritative and complete rather than a partial export:

    envelope_version: "1.0"
    script_id: <db.scripts.script_id>
    title: <db.scripts.title>
    created_at: <db.scripts.created_at>
    source_files: <db.scripts.source_files_json>
    ontology: <canonical Ontology>          # db.scripts.ontology_json
    persona_l1: [<db.persona_l1 rows>]
    registry: <db.script_registry row or null>
    skeletons: [<db.script_skeletons rows>]
    script_events: [<db.script_events rows>]

Ontology inside the envelope is a direct serialization of the canonical
Ontology, NOT the ``examples/scripts/*.yaml`` source format.  Missing/invalid
files are reported as gaps; nothing is reconstructed.
"""

import hashlib
import json
import re
from pathlib import Path

import yaml

ENVELOPE_VERSION = "1.0"
_BAD_FILENAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def safe_filename(script_id):
    """Human-readable, filesystem-safe stem for a script id."""
    stem = _BAD_FILENAME.sub("_", str(script_id or "")).strip()
    return stem or "untitled"


def script_path(root, script_id):
    """Resolve a script id to its YAML path under ``root``."""
    return Path(root) / (safe_filename(script_id) + ".yaml")


def new_envelope(onto, created_at="", source_files=None, persona_l1=None,
                 registry=None, skeletons=None, script_events=None):
    """Build a DB-shaped envelope from an Ontology plus optional table rows."""
    return {
        "envelope_version": ENVELOPE_VERSION,
        "script_id": onto.get("script_id"),
        "title": onto.get("title", onto.get("script_id")),
        "created_at": created_at or "",
        "source_files": source_files or onto.get("source_files") or [],
        "ontology": onto,
        "persona_l1": persona_l1 or [],
        "registry": registry,
        "skeletons": skeletons or [],
        "script_events": script_events or [],
    }


def dump_yaml(envelope):
    """Serialize an envelope deterministically as UTF-8 YAML text."""
    return yaml.safe_dump(
        envelope, allow_unicode=True, sort_keys=False, default_flow_style=False,
        width=4096,
    )


def load_yaml(text):
    """Load an envelope from YAML text; raise ValueError on bad content."""
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ValueError("ERR_SCRIPT_YAML_NOT_MAPPING")
    if not data.get("script_id"):
        raise ValueError("ERR_SCRIPT_YAML_NO_ID")
    if not isinstance(data.get("ontology"), dict):
        # A bare Ontology (legacy/canonical YAML) is accepted as an envelope
        # with empty metadata, so hand-written scripts remain usable.
        data = new_envelope(data)
    return data


def write_script(root, envelope):
    """Write one envelope to YAML; return (path, sha256)."""
    path = script_path(root, envelope.get("script_id"))
    path.parent.mkdir(parents=True, exist_ok=True)
    # .gitattributes enforces LF; write it explicitly so Windows checkouts
    # do not churn every line on the next git add.
    path.write_text(dump_yaml(envelope), encoding="utf-8", newline="\n")
    return path, content_hash(envelope["ontology"])


def read_script(path):
    """Read one envelope from disk, failing loudly on missing/invalid data."""
    path = Path(path)
    if not path.exists():
        raise ValueError("ERR_SCRIPT_FILE_MISSING")
    return load_yaml(path.read_text(encoding="utf-8"))


def content_hash(onto):
    """Stable hash of the canonical Ontology bytes (sorted keys)."""
    payload = json.dumps(onto, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def round_trip_ok(envelope):
    """Verify that dump/load preserves the envelope exactly."""
    return load_yaml(dump_yaml(envelope)) == envelope
