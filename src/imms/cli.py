"""Command-line entry point for IMMS script parsing, normalization and session assembly."""

import argparse
import json
from pathlib import Path

from . import __version__
from . import archetypes as archetypes_mod
from . import assemble as assemble_mod
from . import boxed as boxed_mod
from . import branch as branch_mod
from . import corpus as corpus_mod
from . import persona_cast as persona_cast_mod
from . import persona_blend as persona_blend_mod
from . import evidence_seed as evidence_seed_mod
from . import profile as profile_mod
from . import prompt_engine as prompt_mod
from . import random_source as random_mod
from . import db as db_mod
from . import derive as derive_mod
from . import director as director_mod
from . import driver as driver_mod
from . import engine as engine_mod
from . import events as events_mod
from . import facets as facets_mod
from . import gm as gm_mod
from . import guides as guides_mod
from . import infoguard as infoguard_mod
from . import ingest as ingest_mod
from . import journal as journal_mod
from . import l1_extract as l1_extract_mod
from . import l4 as l4_mod
from . import memory as memory_mod
from . import longterm as longterm_mod
from . import normalize as normalize_mod
from . import ontology as ontology_mod
from . import oracle as oracle_mod
from . import registry as registry_mod
from . import replay as replay_mod
from . import scriptrepo as scriptrepo_mod
from . import timeline_infer as timeline_infer_mod
from . import script_quality as quality_mod
from . import retro as retro_mod
from . import runtime as runtime_mod
from . import solver as solver_mod
from . import vote as vote_mod
from . import variables as variables_mod
from .util import print_json, read_json, write_json

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config"


def _value(raw):
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return raw


def audit_all_with_gate(conn, limit=None):
    """Solvability summary plus the G12 authoring admission gate per script."""
    report = solver_mod.audit_all(conn, limit)
    for item in report:
        onto = db_mod.get_script(conn, item["script_id"])
        authoring = oracle_mod.authoring_validation(onto)
        item["authoring"] = authoring["verdict"]
        item["authoring_checks"] = authoring["checks"]
        item["admitted"] = authoring["verdict"] == "pass"
        quality = quality_mod.classify(onto)
        item["quality"] = quality["tier"]
        item["source_type"] = quality["source_type"]
        item["quality_gaps"] = quality["gaps"]
    return report


def build_parser():
    p = argparse.ArgumentParser(prog="imms", description="Assemble a playable murder-mystery session")
    p.add_argument("--version", action="version", version=f"imms {__version__}")
    p.add_argument("--db", default="imms.db", help="SQLite database path")
    sub = p.add_subparsers(dest="cmd", required=True)

    parse_p = sub.add_parser("parse", help="Parse a user-provided script into Ontology and store it")
    parse_p.add_argument("--script", required=True)
    parse_p.add_argument("--out", help="Optional ontology JSON export")

    norm_p = sub.add_parser("normalize", help="Extract read-only L1 persona cards")
    norm_p.add_argument("--script-id", required=True)
    norm_p.add_argument("--report")

    asm_p = sub.add_parser("assemble", help="Assemble GM + AI agents + human seat")
    asm_p.add_argument("--script-id", required=True)
    asm_p.add_argument("--human", required=True)
    asm_p.add_argument("--difficulty", type=int, default=3)

    show_p = sub.add_parser("persona", help="Read persona attributes")
    show_p.add_argument("action", choices=["show"])
    show_p.add_argument("--script-id", required=True)
    show_p.add_argument("--char", required=True)

    ev_p = sub.add_parser(
        "persona-evidence",
        help="Generate versioned L1 from source-verified evidence proposals",
    )
    ev_p.add_argument("--script-id", required=True)
    ev_p.add_argument("--file", required=True, help="JSON with an evidence[] list")
    ev_p.add_argument("--replace", action="store_true",
                      help="Replace existing canon_evidence instead of appending")
    ev_p.add_argument("--dry-run", action="store_true")

    cast_p = sub.add_parser(
        "persona-cast",
        help="Plan an archetype cast (base layer only; no persona_l1 writes)",
    )
    cast_p.add_argument("--script-id", required=True)
    cast_p.add_argument("--seed", help="Base seed for the deterministic card draw")
    cast_p.add_argument("--mapping", help="JSON {character_id: archetype_id} override")
    cast_p.add_argument("--include-victim", action="store_true")
    cast_p.add_argument("--dry-run", action="store_true")
    cast_p.add_argument("--session", help="Session to attach the plan to")
    cast_p.add_argument("--persist", action="store_true",
                        help="Store the plan on the session for open-time blending")

    restore_p = sub.add_parser(
        "persona-restore",
        help="Rebuild a script's assignment L1 from its own canon evidence",
    )
    restore_p.add_argument("--script-id", required=True)

    seed_p = sub.add_parser(
        "persona-seed",
        help="Generate assignment evidence from a script's own verbatim text",
    )
    seed_p.add_argument("--script-id")
    seed_p.add_argument("--all", action="store_true", help="Seed every script with L1 rows")
    seed_p.add_argument("--force", action="store_true",
                        help="Also seed scripts that already carry canon_evidence")
    seed_p.add_argument("--dry-run", action="store_true")

    der_p = sub.add_parser("derive", help="Compute a derived ability without persisting it")
    der_p.add_argument("--script-id", required=True)
    der_p.add_argument("--char", required=True)
    der_p.add_argument("--key", required=True)

    cmp_p = sub.add_parser("compare", help="Compare two characters on the canonical vector")
    cmp_p.add_argument("--script-id", required=True)
    cmp_p.add_argument("--a", required=True)
    cmp_p.add_argument("--b", required=True)

    for layer in ("assigned", "emergent"):
        lp = sub.add_parser(layer, help=f"Mutate L{'2' if layer == 'assigned' else '3'}")
        lsp = lp.add_subparsers(dest="action", required=True)
        sp = lsp.add_parser("set")
        sp.add_argument("--session", required=True)
        sp.add_argument("--char", required=True)
        sp.add_argument("--key", required=True)
        sp.add_argument("--value", required=True)
        sp.add_argument("--reason", required=True)
        sp.add_argument("--round", type=int, default=0)
        sp.add_argument("--target", default="")
        sp.add_argument("--lock", action="store_true")
        sp.add_argument("--layer-code", choices=["L2", "L3"], default="L2" if layer == "assigned" else "L3")

    aud_p = sub.add_parser("audit", help="Query attribute change events")
    aud_p.add_argument("--session", required=True)
    aud_p.add_argument("--char")
    aud_p.add_argument("--since", type=int, default=0)

    imp_p = sub.add_parser("import-boxed", help="Bulk import 盒装本 scripts into the database")
    imp_p.add_argument("--dir", default="refer/mystery-scripts-100/盒装本")
    imp_p.add_argument("--limit", type=int)
    imp_p.add_argument("--report", help="Optional JSON import report path")

    arc_p = sub.add_parser("import-archetypes", help="Import anonymized trait cards into the persona database")
    arc_p.add_argument("--file", default=str(ROOT / "config" / "archetypes.json"))

    build_p = sub.add_parser("build-corpus", help="Build project-owned corpus from disposable refer sources")
    build_p.add_argument("--source-root", default=str(ROOT / "refer"))
    build_p.add_argument("--out", default=str(ROOT / "corpus"))
    build_p.add_argument("--report", help="Optional JSON manifest report path")

    import_corpus_p = sub.add_parser("import-corpus", help="Import accepted corpus scripts into the database")
    import_corpus_p.add_argument("--dir", default=str(ROOT / "corpus"))
    import_corpus_p.add_argument("--report", help="Optional JSON import report path")

    corpus_report_p = sub.add_parser("corpus-report", help="Show admission decisions from the corpus manifest")
    corpus_report_p.add_argument("--dir", default=str(ROOT / "corpus"))

    ing_p = sub.add_parser("ingest", help="Convert arbitrary script sources into canonical Ontology JSON")
    ing_sp = ing_p.add_subparsers(dest="ingest_action", required=True)
    ing_d = ing_sp.add_parser("detect", help="Detect a source format without converting it")
    ing_d.add_argument("--path", required=True)
    ing_c = ing_sp.add_parser("convert", help="Dry-run a conversion and optionally export canonical JSON")
    ing_c.add_argument("--path", required=True)
    ing_c.add_argument("--out")
    ing_c.add_argument("--llm", choices=["auto", "template", "http"], default="auto")
    ing_s = ing_sp.add_parser("skeleton", help="Show the fixed skeleton for a source without storing it")
    ing_s.add_argument("--path", required=True)
    ing_s.add_argument("--out")
    ing_s.add_argument("--llm", choices=["auto", "template", "http"], default="auto")
    ing_a = ing_sp.add_parser("add", help="Ingest one source into the self-contained corpus")
    ing_a.add_argument("--path", required=True)
    ing_a.add_argument("--root", default=str(ROOT / "corpus"))
    ing_a.add_argument("--force", action="store_true")
    ing_a.add_argument("--llm", choices=["auto", "template", "http"], default="auto")
    ing_b = ing_sp.add_parser("batch", help="Ingest every recognised source under a directory")
    ing_b.add_argument("--path", required=True)
    ing_b.add_argument("--root", default=str(ROOT / "corpus"))
    ing_b.add_argument("--limit", type=int)
    ing_b.add_argument("--force", action="store_true")
    ing_b.add_argument("--llm", choices=["auto", "template", "http"], default="auto")
    ing_r = ing_sp.add_parser("report", help="Summarise ingestion decisions")
    ing_r.add_argument("--root", default=str(ROOT / "corpus"))
    ing_v = ing_sp.add_parser("validate", help="Validate a canonical Ontology JSON file")
    ing_v.add_argument("--file", required=True)

    sub.add_parser("scripts", help="List stored scripts").add_argument("action", choices=["list"], nargs="?", default="list")

    sc_p = sub.add_parser("script", help="Manage script lifecycle, skeletons and history")
    sc_sp = sc_p.add_subparsers(dest="script_action", required=True)
    sc_l = sc_sp.add_parser("list", help="List registered scripts")
    sc_l.add_argument("--status")
    sc_s = sc_sp.add_parser("show", help="Show one registry record")
    sc_s.add_argument("--script-id", required=True)
    sc_k = sc_sp.add_parser("skeleton", help="Show the latest or a specific skeleton version")
    sc_k.add_argument("--script-id", required=True)
    sc_k.add_argument("--version", type=int)
    sc_h = sc_sp.add_parser("history", help="Show lifecycle events")
    sc_h.add_argument("--script-id", required=True)
    sc_m = sc_sp.add_parser("promote", help="Move a script to another lifecycle status")
    sc_m.add_argument("--script-id", required=True)
    sc_m.add_argument("--status", required=True)
    sc_m.add_argument("--notes", default="")

    repo_p = sub.add_parser("repo", help="Unified external YAML script repository")
    repo_sp = repo_p.add_subparsers(dest="repo_action", required=True)
    repo_sp.add_parser("path", help="Show the external YAML directory")
    r_migrate = repo_sp.add_parser("migrate", help="Export legacy DB scripts into YAML envelopes")
    r_migrate.add_argument("--from-db", action="append", default=[],
                           help="Additional legacy DB to merge (repeatable)")
    r_migrate.add_argument("--limit", type=int,
                           help="Limit reported scripts only; migration writes all")
    r_export = repo_sp.add_parser("export", help="Write one script envelope to YAML")
    r_export.add_argument("--script-id", required=True)
    r_export.add_argument("--out")
    r_export.add_argument("--latest-only", action="store_true",
                          help="Drop superseded persona_l1 versions (no corrected values leak)")
    r_import = repo_sp.add_parser("import", help="Rehydrate a YAML envelope into this DB")
    r_import.add_argument("--file", required=True)
    r_validate = repo_sp.add_parser("validate", help="Validate envelopes without mutation")
    r_validate.add_argument("--script-id")
    r_tl = repo_sp.add_parser("timeline", help="Lift precise-clock timelines into YAML")
    r_tl.add_argument("--script-id")
    r_tl.add_argument("--all", action="store_true")
    r_tl.add_argument("--dry-run", action="store_true")
    r_tl.add_argument("--redo", action="store_true",
                      help="Discard earlier inferred timelines before re-lifting")
    r_sync = repo_sp.add_parser("sync", help="Rehydrate one envelope's rows into the DB")
    r_sync.add_argument("--script-id", required=True)
    r_backfill = repo_sp.add_parser("backfill", help="Copy DB metadata rows into existing YAML envelopes")
    r_backfill.add_argument("--script-id")
    r_backfill.add_argument("--dry-run", action="store_true")

    seats_p = sub.add_parser("seats", help="List assembled seats")
    seats_p.add_argument("--session", required=True)

    mem_p = sub.add_parser("memory", help="Inspect the listener-aware memory ledger")
    mem_sp = mem_p.add_subparsers(dest="memory_action", required=True)
    ms = mem_sp.add_parser("show", help="Show remembered statements or F26 recall")
    ms.add_argument("--session", required=True)
    ms.add_argument("--seat")
    ms.add_argument("--round", type=int)
    ms.add_argument("--cue")
    ms.add_argument("--limit", type=int, default=10)
    mc = mem_sp.add_parser("commitments", help="Show the commitment state machine")
    mc.add_argument("--session", required=True)
    mc.add_argument("--seat")
    ml = mem_sp.add_parser("longterm", help="Inspect cross-session experiential memory (G23)")
    ml.add_argument("--session", help="Session id (needed for settle)")
    ml.add_argument("--owner", help="Filter by owner character id")
    ml.add_argument("--target", help="Filter by target id")
    ml.add_argument("--as-of", help="ISO time used to compute decay weights")
    ml.add_argument("--forget", action="store_true", help="Delete matching rows (operator only)")
    ml.add_argument("--settle", action="store_true", help="Settle a finished session into long-term memory")

    priv_p = sub.add_parser("private", help="Private chat rooms ordered by global seq")
    priv_sp = priv_p.add_subparsers(dest="private_action", required=True)
    po = priv_sp.add_parser("open", help="Open a room for 2+ seats")
    po.add_argument("--session", required=True)
    po.add_argument("--round", type=int, default=1)
    po.add_argument("--seats", required=True, help="comma-separated seat ids")
    ps = priv_sp.add_parser("say", help="Speak inside a room")
    ps.add_argument("--session", required=True)
    ps.add_argument("--room", required=True)
    ps.add_argument("--actor", required=True)
    ps.add_argument("--utterance", required=True)
    ps.add_argument("--to", help="target seat id inside the room")
    ps.add_argument("--claimed-fact", action="append", default=[])
    ps.add_argument("--inner-intent")
    pc = priv_sp.add_parser("close", help="Close a room")
    pc.add_argument("--session", required=True)
    pc.add_argument("--room", required=True)
    pl = priv_sp.add_parser("list", help="List rooms of a session")
    pl.add_argument("--session", required=True)

    fac_p = sub.add_parser("facets", help="Manage long-term persona facets (G25)")
    fac_sp = fac_p.add_subparsers(dest="facet_action", required=True)
    fl = fac_sp.add_parser("list", help="List registered facets for a seat")
    fl.add_argument("--session", required=True)
    fl.add_argument("--seat", required=True)
    fr = fac_sp.add_parser("register", help="Register a derivative facet from behaviour dimensions")
    fr.add_argument("--session", required=True)
    fr.add_argument("--seat", required=True)
    fr.add_argument("--facet", required=True)
    fr.add_argument("--kind", choices=list(facets_mod.KINDS), required=True)
    fr.add_argument("--dim", action="append", default=[], metavar="KEY=VALUE",
                    help="Behaviour dimension, e.g. goal_fixation=0.7")
    fr.add_argument("--derived", action="append", default=[], metavar="TEXT",
                    help="Evidence note (session/event id); no clinical labels")
    fs = fac_sp.add_parser("switch", help="Switch the active facet for a seat")
    fs.add_argument("--session", required=True)
    fs.add_argument("--seat", required=True)
    fs.add_argument("--facet", help="Facet id; omit to return to the base self")
    fs.add_argument("--trigger", default="gm_token")

    br_p = sub.add_parser("branch", help="GM branch regression: fork at a round and replay")
    br_sp = br_p.add_subparsers(dest="branch_action", required=True)
    bf = br_sp.add_parser("fork", help="Fork at the start of a round, replay and regress-check")
    bf.add_argument("--session", required=True)
    bf.add_argument("--at-round", type=int, required=True)
    bf.add_argument("--override-round", type=int, help="Round whose user utterance to replace")
    bf.add_argument("--override-utterance", help="Replacement user utterance")
    bf.add_argument("--seed", type=int, default=42)
    bf.add_argument("--llm", choices=["auto", "template", "http"], default="template")
    bf.add_argument("--out", help="JSON report path")

    gm_p = sub.add_parser("gm", help="GM decision core: policy, branch tree, merge and rollback")
    gm_sp = gm_p.add_subparsers(dest="gm_action", required=True)
    gd = gm_sp.add_parser("decide", help="Suggest the GM decision for a round")
    gd.add_argument("--session", required=True)
    gd.add_argument("--round", type=int, required=True)
    gd.add_argument("--policy", choices=["heat", "information", "adaptive"], default="adaptive")
    gi = gm_sp.add_parser("inject", help="Inject one deterministic external perturbation event")
    gi.add_argument("--session", required=True)
    gi.add_argument("--round", type=int)
    gi.add_argument("--event", help="Force an event id; otherwise pick the strongest trigger")
    gi.add_argument("--dry-run", action="store_true", help="List candidates without applying")
    gb = gm_sp.add_parser("branch", help="Create a replayed branch and register it in the tree")
    gb.add_argument("--session", required=True)
    gb.add_argument("--at-round", type=int, required=True)
    gb.add_argument("--label", default="")
    gb.add_argument("--override-round", type=int)
    gb.add_argument("--override-utterance")
    gb.add_argument("--policy", choices=["heat", "information", "adaptive"], default="adaptive")
    gb.add_argument("--release-clue", help="Force the GM to release this clue (must be in clue_pool)")
    gb.add_argument("--inject-event", help="Force a deterministic event injection on the forked round")
    gb.add_argument("--seed", type=int, default=42)
    gt = gm_sp.add_parser("tree", help="List the branch tree")
    gt.add_argument("--session", required=True)
    gdf = gm_sp.add_parser("diff", help="Show narrative diff of one branch")
    gdf.add_argument("--branch", required=True)
    ga = gm_sp.add_parser("activate", help="Set a branch as canonical")
    ga.add_argument("--branch", required=True)
    gmrg = gm_sp.add_parser("merge", help="Merge a branch into the canonical line")
    gmrg.add_argument("--branch", required=True)
    gmrg.add_argument("--rationale", default="")
    grb = gm_sp.add_parser("rollback", help="Roll a branch back to its parent")
    grb.add_argument("--branch", required=True)

    ig_p = sub.add_parser("infoguard", help="Inspect the information boundary")
    ig_sp = ig_p.add_subparsers(dest="infoguard_action", required=True)
    igs = ig_sp.add_parser("scopes", help="List known/forbidden facts per character")
    igs.add_argument("--session", required=True)
    igc = ig_sp.add_parser("check", help="Check one text against a character's scope")
    igc.add_argument("--session", required=True)
    igc.add_argument("--char", required=True)
    igc.add_argument("--text", required=True)
    igc.add_argument("--direction", choices=["in", "out"], default="out")

    style_p = sub.add_parser("style", help="Speech-style engine: inspect drift ledger")
    style_sp = style_p.add_subparsers(dest="style_action", required=True)
    style_led = style_sp.add_parser("ledger", help="Show per-round style drift records")
    style_led.add_argument("--session", required=True)
    style_led.add_argument("--seat", default=None)
    style_led.add_argument("--out", default=None)
    style_comp = style_sp.add_parser("compiled", help="Show LLM style-compiler outcomes")
    style_comp.add_argument("--session", required=True)
    style_comp.add_argument("--seat", default=None)
    style_comp.add_argument("--out", default=None)

    audit_script_p = sub.add_parser("audit-script", help="Audit script solvability and consistency")
    audit_script_p.add_argument("--script-id", required=True)
    audit_script_p.add_argument("--out", help="Optional JSON report path")

    audit_all_p = sub.add_parser("audit-all", help="Audit every stored script (summary only)")
    audit_all_p.add_argument("--limit", type=int)
    audit_all_p.add_argument("--by-tier", action="store_true", help="Summarize by quality tier")
    audit_all_p.add_argument("--out", help="Optional JSON report path")

    quality_p = sub.add_parser("quality", help="Script quality tiers and derived manifest")
    quality_sp = quality_p.add_subparsers(dest="quality_action", required=True)
    qs = quality_sp.add_parser("summary", help="Summarize stored scripts by tier/source")
    qs.add_argument("--manifest", default=str(ROOT / "corpus" / "manifest.json"))
    qs.add_argument("--out", help="Optional JSON report path")
    qb = quality_sp.add_parser("build", help="Write a derived quality manifest")
    qb.add_argument("--manifest", default=str(ROOT / "corpus" / "manifest.json"))
    qb.add_argument("--out", default=str(ROOT / "corpus" / "quality_manifest.json"))

    drive_p = sub.add_parser("drive", help="Headless step-by-step session driver")
    drive_sp = drive_p.add_subparsers(dest="drive_action", required=True)
    dst = drive_sp.add_parser("status", help="Show cursor/rounds for a resumable session")
    dst.add_argument("--session", required=True)
    dstep = drive_sp.add_parser("step", help="Advance one discussion round")
    dstep.add_argument("--session", required=True)
    dstep.add_argument("--utterance", default="")
    dstep.add_argument("--vote", default=None)
    dstep.add_argument("--rounds", type=int, default=None)
    dstep.add_argument("--out", help="Append new events as JSONL")
    drun = drive_sp.add_parser("run", help="Drive all remaining rounds from a JSON input file")
    drun.add_argument("--session", required=True)
    drun.add_argument("--inputs", required=True, help="JSON array of per-round inputs")
    drun.add_argument("--rounds", type=int, default=None)
    drun.add_argument("--phases", action="store_true", help="Run intro/investigate first")
    drun.add_argument("--out", help="Append new events as JSONL")

    oracle_p = sub.add_parser("oracle", help="Blind oracle, authoring gate and balance smoke")
    oracle_sp = oracle_p.add_subparsers(dest="oracle_action", required=True)
    oc = oracle_sp.add_parser("check", help="Check one session or one script")
    oc.add_argument("--session", help="Session id for a blind-play check")
    oc.add_argument("--script-id", help="Script id for static authoring validation")
    oc.add_argument("--out", help="Optional JSON report path")
    osm = oracle_sp.add_parser("smoke", help="Run fixed-seed headless games")
    osm.add_argument("--script-id", required=True)
    osm.add_argument("--games", type=int, default=oracle_mod.GAMES)
    osm.add_argument("--rounds", type=int, default=oracle_mod.ROUNDS)
    osm.add_argument("--seed", type=int, default=42)
    osm.add_argument("--out", help="Optional JSON report path")

    vote_p = sub.add_parser("vote", help="Run and audit the voting phase")
    vote_sp = vote_p.add_subparsers(dest="vote_action", required=True)
    vr = vote_sp.add_parser("run", help="Run a voting phase against the current runtime")
    vr.add_argument("--session", required=True)
    vr.add_argument("--scripted", help="JSON with vote / votes / vote_config")
    vr.add_argument("--seed", type=int, default=42)
    vc = vote_sp.add_parser("cast", help="Record one manual ballot")
    vc.add_argument("--session", required=True)
    vc.add_argument("--voter", required=True)
    vc.add_argument("--target", required=True)
    vc.add_argument("--reason", default="")
    vc.add_argument("--round", type=int)
    vre = vote_sp.add_parser("replay", help="Recompute the tally from the stored ledger")
    vre.add_argument("--session", required=True)
    vre.add_argument("--out", help="Optional JSON output path")
    va = vote_sp.add_parser("audit", help="Audit ballot legality and evidence support")
    va.add_argument("--session", required=True)
    va.add_argument("--out", help="Optional JSON output path")
    vcfg = vote_sp.add_parser("config", help="Show effective voting rules")
    vcfg.add_argument("--session", required=True)

    retro_p = sub.add_parser("retro", help="Evaluate a completed session and render the assessment")
    retro_p.add_argument("--session", required=True)
    retro_p.add_argument("--out", help="Optional JSON evaluation path")
    retro_p.add_argument("--markdown", help="Optional Markdown evaluation path")

    dir_p = sub.add_parser("director", help="Set or inspect IPS director dials on a session")
    dir_p.add_argument("--session", required=True)
    dir_p.add_argument("--preset", choices=sorted(director_mod.PRESETS), help="Apply a style preset")
    dir_p.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                       help="Set one dial; repeat for several")

    rep_p = sub.add_parser("replay", help="Generate five-section post-game replay")
    rep_p.add_argument("--session", required=True)
    rep_p.add_argument("--out", help="Markdown output path")
    rep_p.add_argument("--with-eval", action="store_true", help="Append the retrospective evaluation section")

    exp_p = sub.add_parser("export", help="Export DB tables to JSON")
    exp_p.add_argument("--out", required=True)

    play_p = sub.add_parser("play", help="Run a deterministic headless session")
    play_p.add_argument("--session", required=True)
    play_p.add_argument("--rounds", type=int, default=3)
    play_p.add_argument("--scripted", help="JSON file with user utterances and optional vote")
    play_p.add_argument("--seed", type=int, default=42)
    play_p.add_argument("--llm", choices=["auto", "template", "http"], default=None,
                        help="Speech provider; auto uses http when IMMS_LLM_URL is set")
    play_p.add_argument("--ai-human", action="store_true",
                        help="Drive the human-labelled seat with AI too (headless four-AI tests)")
    play_p.add_argument("--phased", action="store_true",
                        help="Run the full 剧本杀 flow: intro → self-intro → investigate → discuss → vote")

    core_p = sub.add_parser("core", help="Core rule modules: extraction, prompt, variables, seed")
    core_sp = core_p.add_subparsers(dest="core_action", required=True)
    cp = core_sp.add_parser("profile", help="Extract rule-driven character profiles from stored data")
    cp.add_argument("--script", required=True)
    cp.add_argument("--character")
    cv = core_sp.add_parser("variables", help="Compute a variable snapshot from a session state")
    cv.add_argument("--session", required=True)
    cv.add_argument("--seat", required=True)
    cpm = core_sp.add_parser("prompt", help="Render a prompt from state via the block engine")
    cpm.add_argument("--session", required=True)
    cpm.add_argument("--seat", required=True)
    cpm.add_argument("--intent", default="assert")
    cpm.add_argument("--round", type=int, default=0)
    cpm.add_argument("--guide", action="append", default=[], help="Wording guide (facts/numbers stripped)")
    cpm.add_argument("--guide-purpose", action="append", default=[], help="Fetch a guide from the library by purpose")
    cpm.add_argument("--perceived", action="store_true", help="Include the L4 projection of other seats")
    cpm.add_argument("--seed", type=int, default=42, help="Seed for speech-style drift (matches play)")
    cpm.add_argument("--no-style", action="store_true",
                     help="Omit the [ANCHOR]/[DRIFT]/[BOUNDARY] blocks (legacy skeleton view)")
    cj = core_sp.add_parser("journal", help="Unified session state/event view with audit trail")
    cj.add_argument("--session", required=True)
    cj.add_argument("--seat", default="gm", help="Seat whose event view is rendered")
    cj.add_argument("--round", type=int, default=None)
    cj.add_argument("--state-key", default=None, help="Show only one state key")
    cj.add_argument("--full", action="store_true", help="Host audit view: ignore visibility/redaction")
    cj.add_argument("--audit", action="store_true", help="Include state change audit entries")
    cs = core_sp.add_parser("seed", help="Derive a deterministic seed from explicit fields")
    cs.add_argument("--session", required=True)
    cs.add_argument("--seat", default="")
    cs.add_argument("--round", type=int, default=0)
    cs.add_argument("--seq", type=int, default=0)
    cs.add_argument("--purpose", default="")
    cs.add_argument("--base", type=int, default=None)

    guides_p = sub.add_parser("guides", help="Manage the wording guide library")
    guides_sp = guides_p.add_subparsers(dest="guides_action", required=True)
    gimp = guides_sp.add_parser("import", help="Import guides from a YAML source")
    gimp.add_argument("--file", default=None)
    gls = guides_sp.add_parser("list", help="List current-version enabled guides")
    gls.add_argument("--purpose")
    gls.add_argument("--tag")
    gsel = guides_sp.add_parser("select", help="Deterministically select guides")
    gsel.add_argument("--purpose", action="append", default=[])
    gsel.add_argument("--tag", action="append", default=[])
    gsel.add_argument("--limit", type=int, default=1)
    gsel.add_argument("--session", default="")
    gsel.add_argument("--seat", default="")
    gsel.add_argument("--round", type=int, default=0)

    eng_p = sub.add_parser("engine", help="Agent-facing read-only engine facade")
    eng_sp = eng_p.add_subparsers(dest="engine_action", required=True)
    eng_m = eng_sp.add_parser("manifest", help="List views available to one role")
    eng_m.add_argument("--as", dest="as_role", required=True,
                       help="gm | seat:<seat_id> | qc | debrief")
    eng_q = eng_sp.add_parser("query", help="Fetch several views in one role-gated call")
    eng_q.add_argument("--as", dest="as_role", required=True,
                       help="gm | seat:<seat_id> | qc | debrief")
    eng_q.add_argument("--views", default="", help="Comma-separated view names")
    eng_q.add_argument("--all", action="store_true",
                       help="Query every view allowed for this role")
    eng_q.add_argument("--session", default=None)
    eng_q.add_argument("--seat", default=None, help="GM-only: target seat id")
    eng_q.add_argument("--script", default=None, help="QC: script id override")
    eng_q.add_argument("--since-round", type=int, default=None,
                       help="Skip views whose round is older than this")
    eng_q.add_argument("--purpose", default=None,
                       help="guides view: filter by purpose")
    eng_q.add_argument("--tag", default=None,
                       help="guides view: filter by tag")
    return p


def prompt_engine_bridge(state, intent, guides=None, perceived=None, style_parts=None):
    """Render a prompt for a stored seat without invoking any LLM provider.

    ``style_parts`` carries the [ANCHOR]/[DRIFT]/[BOUNDARY] blocks built by the
    runtime speech-style engine; when supplied the debug view matches the real
    in-game prompt.  Left ``None`` it falls back to the legacy skeleton.
    """
    allowed = sorted(set(state.get("beliefs", {})))
    seat_names = {}
    return prompt_mod.build_from_state(
        state, intent, "在座各位", allowed[0] if allowed else "现有线索",
        state.get("round", 0), allowed, seat_names=seat_names, guides=guides,
        perceived=perceived, style_parts=style_parts,
    )


def main(argv=None):
    args = build_parser().parse_args(argv)
    conn = db_mod.connect(args.db)
    try:
        if args.cmd == "parse":
            result = ingest_mod.canonicalize(args.script)
            if result["decision"] != "import":
                raise ValueError("ERR_SCRIPT_NOT_PLAYABLE: " + ", ".join(
                    r["code"] for r in result["reasons"]
                ))
            onto = result["onto"]
            db_mod.save_script(conn, onto)
            registry_mod.register(
                conn, onto["script_id"], title=onto.get("title"),
                source_kind=result["detected"]["kind"],
                canonical_version=onto.get("schema_version", ""),
            )
            if result["skeleton"]:
                registry_mod.save_skeleton(conn, onto["script_id"], result["skeleton"])
            if args.out:
                write_json(args.out, onto)
            print_json({
                "script_id": onto["script_id"], "detected": result["detected"]["kind"],
                "checks": result["checks"], "stored": True,
            })

        elif args.cmd == "normalize":
            onto = db_mod.get_script(conn, args.script_id)
            doc, report = normalize_mod.normalize_persona(onto, CONFIG)
            version = db_mod.save_persona_l1(conn, args.script_id, doc)
            if args.report:
                write_json(args.report, report)
            print_json({"script_id": args.script_id, "extraction_version": version, "personas": len(doc["personas"]), "report": report})

        elif args.cmd == "assemble":
            session = assemble_mod.assemble(conn, args.script_id, args.human, args.difficulty)
            print_json(session)

        elif args.cmd == "persona":
            doc = db_mod.get_persona_l1(conn, args.script_id)
            found = [p for p in doc["personas"] if p["character_id"] == args.char]
            if not found:
                raise ValueError("ERR_CHAR_NOT_FOUND")
            print_json(found[0]["attributes"])

        elif args.cmd == "persona-evidence":
            payload = json.loads(Path(args.file).read_text(encoding="utf-8"))
            entries = payload.get("evidence", []) if isinstance(payload, dict) else payload
            print_json(l1_extract_mod.apply(
                conn, args.script_id, entries, CONFIG,
                replace=args.replace, dry_run=args.dry_run,
            ))

        elif args.cmd == "persona-cast":
            mapping = json.loads(args.mapping) if args.mapping else None
            seed = args.seed or (args.session or args.script_id)
            print_json(persona_cast_mod.cast(
                conn, args.script_id, CONFIG, seed=seed, mapping=mapping,
                include_victim=args.include_victim, dry_run=args.dry_run,
                session_id=args.session, persist=args.persist,
            ))

        elif args.cmd == "persona-restore":
            print_json(persona_blend_mod.restore_assigned(
                conn, args.script_id, CONFIG,
            ))

        elif args.cmd == "persona-seed":
            if bool(args.all) == bool(args.script_id):
                raise ValueError("ERR_SEED_NEED_SCRIPT_OR_ALL")
            if args.all:
                ids = [r["script_id"] for r in db_mod.list_scripts(conn)]
                print_json([evidence_seed_mod.apply(
                    conn, sid, CONFIG, dry_run=args.dry_run, force=args.force,
                ) for sid in ids])
            else:
                print_json(evidence_seed_mod.apply(
                    conn, args.script_id, CONFIG,
                    dry_run=args.dry_run, force=args.force,
                ))

        elif args.cmd == "derive":
            value = derive_mod.derive_from_db(conn, args.script_id, args.char, args.key)
            print_json({"key": args.key, "value": round(value, 4)})

        elif args.cmd == "compare":
            print_json(derive_mod.compare_from_db(conn, args.script_id, args.a, args.b))

        elif args.cmd in {"assigned", "emergent"}:
            session = db_mod.get_session(conn, args.session)
            layer = args.layer_code
            after = db_mod.set_attribute(
                conn, session, layer, args.char, args.key, _value(args.value),
                args.reason, args.round, target=args.target, lock=args.lock,
            )
            print_json(after)

        elif args.cmd == "audit":
            print_json(db_mod.audit(conn, args.session, args.char, args.since))

        elif args.cmd == "import-boxed":
            report = boxed_mod.import_boxes(conn, args.dir, CONFIG, args.limit)
            if args.report:
                write_json(args.report, report)
            print_json({"imported": report["imported"], "ocr": "skipped", "scripts": report["scripts"][:5]})

        elif args.cmd == "import-archetypes":
            print_json(archetypes_mod.import_cards(conn, read_json(args.file)))

        elif args.cmd == "build-corpus":
            manifest = corpus_mod.build_corpus(args.source_root, args.out)
            if args.report:
                write_json(args.report, manifest)
            print_json({"summary": manifest["summary"], "entries": [
                {
                    "source_id": e["source_id"],
                    "decision": e["decision"],
                    "reasons": [r["code"] for r in e.get("reasons", [])],
                }
                for e in manifest["entries"]
            ]})

        elif args.cmd == "import-corpus":
            report = corpus_mod.import_corpus(conn, args.dir, CONFIG)
            if args.report:
                write_json(args.report, report)
            print_json({
                "imported": report["imported"], "skipped": report["skipped"],
                "scripts": report["scripts"], "skipped_detail": report["skipped_detail"],
            })

        elif args.cmd == "corpus-report":
            print_json(corpus_mod.corpus_report(args.dir))

        elif args.cmd == "ingest":
            if args.ingest_action == "detect":
                print_json(ingest_mod.detect(args.path))
            elif args.ingest_action == "convert":
                result = ingest_mod.canonicalize(args.path, llm=args.llm)
                if args.out and result["onto"]:
                    ingest_mod.write_canonical(args.out, result["onto"])
                print_json({
                    "detected": result["detected"]["kind"],
                    "decision": result["decision"],
                    "reasons": [r["code"] for r in result["reasons"]],
                    "script_id": (result["onto"] or {}).get("script_id"),
                    "completions": [c["rule"] for c in result["completions"]],
                    "checks": result["checks"],
                    "skeleton_gaps": [g["slot"] for g in (result["skeleton"] or {}).get("gaps", [])],
                    "llm": result["llm"],
                    "out": args.out,
                })
            elif args.ingest_action == "skeleton":
                result = ingest_mod.canonicalize(args.path, llm=args.llm)
                skel = result["skeleton"]
                if args.out and skel:
                    ingest_mod.write_canonical(args.out, skel)
                print_json({
                    "decision": result["decision"],
                    "skeleton": skel, "llm": result["llm"], "out": args.out,
                })
            elif args.ingest_action == "add":
                result = ingest_mod.ingest_source(args.path, args.root, args.force, args.llm)
                print_json({
                    "detected": result["detected"]["kind"],
                    "decision": result["decision"],
                    "script_id": (result.get("entry") or {}).get("script_id"),
                    "reasons": [r["code"] for r in result["reasons"]],
                    "raw_files": (result.get("entry") or {}).get("raw_files", []),
                    "skeleton_file": (result.get("entry") or {}).get("skeleton_file"),
                })
            elif args.ingest_action == "batch":
                print_json(ingest_mod.ingest_tree(
                    args.path, args.root, args.limit, args.force, args.llm
                ))
            elif args.ingest_action == "report":
                print_json(ingest_mod.ingest_report(args.root))
            elif args.ingest_action == "validate":
                print_json(ingest_mod.validate_canonical(args.file))

        elif args.cmd == "scripts":
            print_json(db_mod.list_scripts(conn))

        elif args.cmd == "script":
            if args.script_action == "list":
                print_json(registry_mod.list_scripts(conn, args.status))
            elif args.script_action == "show":
                print_json(registry_mod.get(conn, args.script_id))
            elif args.script_action == "skeleton":
                print_json(registry_mod.skeleton(conn, args.script_id, args.version))
            elif args.script_action == "history":
                print_json(registry_mod.history(conn, args.script_id))
            elif args.script_action == "promote":
                print_json(registry_mod.promote(conn, args.script_id, args.status, args.notes))

        elif args.cmd == "repo":
            action = args.repo_action
            if action == "path":
                print_json({"scripts_dir": str(scriptrepo_mod.root(conn))})
            elif action == "migrate":
                sources = []
                for db_path in args.from_db:
                    sources.append(db_mod.connect(db_path))
                result = scriptrepo_mod.migrate_all(conn, sources)
                limit = args.limit
                if limit is not None:
                    result["scripts"] = result["scripts"][:limit]
                    result["count"] = len(result["scripts"])
                print_json(result)
            elif action == "export":
                print_json({"yaml_path": scriptrepo_mod.export_to(
                    conn, args.script_id, args.out,
                    latest_only=args.latest_only,
                )})
            elif action == "import":
                print_json(scriptrepo_mod.import_from(conn, args.file))
            elif action == "validate":
                ids = [args.script_id] if args.script_id else [
                    item["script_id"] for item in scriptrepo_mod.list_scripts(conn)]
                print_json([scriptrepo_mod.validate(conn, sid) for sid in ids])
            elif action == "timeline":
                print_json(scriptrepo_mod.lift_timelines(
                    conn, script_id=args.script_id, all_scripts=args.all,
                    dry_run=args.dry_run, redo=args.redo))
            elif action == "sync":
                print_json(scriptrepo_mod.sync_to_db(conn, args.script_id))
            elif action == "backfill":
                print_json(scriptrepo_mod.backfill_from_db(
                    conn, script_id=args.script_id, dry_run=args.dry_run))

        elif args.cmd == "seats":
            print_json(db_mod.get_session(conn, args.session)["participants"])

        elif args.cmd == "facets":
            state_map = db_mod.get_game_state(conn, args.session, "runtime", {}) or {}
            seat_state = state_map.get(args.seat) or {}
            reg = seat_state.get("facets") or facets_mod.new_registry()
            if args.facet_action == "register":
                profile = {}
                for item in args.dim:
                    if "=" not in item:
                        raise ValueError(f"ERR_FACET_DIM_FORMAT: {item}")
                    key, value = item.split("=", 1)
                    if key not in facets_mod.BEHAVIOUR_KEYS:
                        raise ValueError(f"ERR_UNKNOWN_FACET_DIM: {key}")
                    try:
                        profile[key] = float(value)
                    except ValueError:
                        raise ValueError(f"ERR_FACET_DIM_VALUE: {value}")
                derived = [{"note": x} for x in args.derived]
                item = facets_mod.register(
                    reg, args.facet, args.kind, profile, derived_from=derived
                )
                seat_state["facets"] = reg
                db_mod.set_game_state(conn, args.session, "runtime", state_map)
                facets_mod.save_registry(
                    conn, args.session, seat_state.get("character_id") or args.seat, reg
                )
                print_json(item)
            elif args.facet_action == "switch":
                entry = facets_mod.switch(
                    seat_state, args.facet,
                    round_no=db_mod.get_game_state(conn, args.session, "round", 0),
                    trigger=args.trigger,
                )
                if entry is None:
                    raise ValueError("ERR_FACET_ALREADY_ACTIVE")
                db_mod.set_game_state(conn, args.session, "runtime", state_map)
                facets_mod.save_registry(
                    conn, args.session, seat_state.get("character_id") or args.seat, reg
                )
                db_mod.append_game_event(
                    conn, args.session,
                    db_mod.get_game_state(conn, args.session, "round", 0),
                    args.seat, "facet_switch", entry, ["gm:host"],
                )
                print_json(entry)
            else:
                print_json({
                    "active_facet_id": reg.get("active_facet_id"),
                    "facets": reg.get("facets", {}),
                    "problems": facets_mod.validate(reg),
                    "switch_log": seat_state.get("facet_switch_log", []),
                })

        elif args.cmd == "memory":
            if args.memory_action == "longterm":
                if args.settle:
                    if not args.session:
                        raise ValueError("ERR_SESSION_REQUIRED")
                    print_json({"settled": len(longterm_mod.settle_session(conn, args.session))})
                elif args.forget:
                    print_json({"deleted": longterm_mod.forget(conn, args.owner, args.target)})
                else:
                    longterm_mod.refresh_faded(conn, at=args.as_of)
                    rows = longterm_mod.list_for(conn, args.owner, args.target)
                    for row in rows:
                        row["weight"] = longterm_mod.decay_weight(
                            row["last_interacted_at"], at=args.as_of,
                            half_life_days=row["decay_half_life_days"],
                        )
                    print_json(rows)
            else:
                db_mod.get_session(conn, args.session)
                runtime_state = db_mod.get_game_state(conn, args.session, "runtime", {})
                seats = [args.seat] if args.seat else sorted(runtime_state)
                if args.memory_action == "show":
                    out = {}
                    for seat in seats:
                        state = runtime_state.get(seat, {})
                        if args.cue:
                            out[seat] = memory_mod.recall(
                                state, args.round or db_mod.get_game_state(conn, args.session, "round", 0),
                                cue=args.cue, limit=args.limit,
                            )
                        else:
                            items = [m for m in state.get("memory", []) if isinstance(m, dict)]
                            if args.round is not None:
                                items = [m for m in items if m.get("round") == args.round]
                            out[seat] = items[-args.limit:]
                    print_json(out)
                elif args.memory_action == "commitments":
                    print_json({seat: runtime_state.get(seat, {}).get("commitments", {}) for seat in seats})

        elif args.cmd == "private":
            db_mod.get_session(conn, args.session)
            if args.private_action == "open":
                seats = [s.strip() for s in args.seats.split(",") if s.strip()]
                print_json(db_mod.open_private_room(conn, db_mod.get_session(conn, args.session), args.round, seats))
            elif args.private_action == "say":
                print_json(db_mod.private_say(
                    conn, args.session, args.room, args.actor, args.utterance,
                    target=args.to, claimed_facts=args.claimed_fact, inner_intent=args.inner_intent,
                ))
            elif args.private_action == "close":
                print_json(db_mod.close_private_room(conn, args.session, args.room))
            elif args.private_action == "list":
                print_json(db_mod.list_private_rooms(conn, args.session))

        elif args.cmd == "branch":
            report = branch_mod.fork_and_regress(
                conn, args.session, args.at_round, args.override_round,
                args.override_utterance, args.seed, args.llm,
            )
            if args.out:
                write_json(args.out, report)
            print_json(report)

        elif args.cmd == "gm":
            if args.gm_action == "decide":
                session_doc = db_mod.get_session(conn, args.session)
                onto = db_mod.get_script(conn, session_doc["script_id"])
                state = db_mod.get_game_state(conn, args.session, "runtime", {})
                print_json(gm_mod.suggest_decision(
                    conn, args.session, args.round, onto, state, args.policy
                ))
            elif args.gm_action == "inject":
                ctx = events_mod.build_context(conn, args.session, args.round)
                if args.dry_run:
                    print_json({
                        "session_id": args.session, "round": ctx["round"],
                        "candidates": events_mod.select(ctx, only=[args.event] if args.event else None),
                    })
                else:
                    guard = infoguard_mod.build_engine(ctx["onto"])
                    print_json(events_mod.apply(
                        conn, args.session, args.event, args.round, ctx["runtime"], guard,
                    ))
            elif args.gm_action == "branch":
                decision = {"policy": args.policy}
                overrides = {}
                if args.release_clue:
                    overrides["release_clue"] = args.release_clue
                if args.inject_event:
                    overrides["inject_event"] = args.inject_event
                if overrides:
                    decision["overrides"] = overrides
                print_json(gm_mod.create_branch(
                    conn, args.session, args.at_round, args.label,
                    args.override_round, args.override_utterance, decision, args.seed,
                ))
            elif args.gm_action == "tree":
                print_json(gm_mod.branch_tree(conn, args.session))
            elif args.gm_action == "diff":
                print_json(gm_mod.branch_diff(conn, args.branch))
            elif args.gm_action == "activate":
                print_json(gm_mod.activate(conn, args.branch))
            elif args.gm_action == "merge":
                print_json(gm_mod.merge(conn, args.branch, args.rationale))
            elif args.gm_action == "rollback":
                print_json(gm_mod.rollback(conn, args.branch))

        elif args.cmd == "infoguard":
            session = db_mod.get_session(conn, args.session)
            onto = db_mod.get_script(conn, session["script_id"])
            engine = infoguard_mod.build_engine(onto)
            if args.infoguard_action == "scopes":
                print_json({
                    cid: {"known": sorted(s.known_fact_ids), "forbidden": sorted(s.forbidden_fact_ids)}
                    for cid, s in engine.scopes.items()
                })
            elif args.direction == "in":
                result = engine.guard_input(args.char, args.text)
                print_json({
                    "character_id": args.char, "wrapped": bool(result.findings),
                    "text": result.text,
                    "findings": [
                        {"fact_id": h.fact_id, "matched_text": h.matched_text, "method": h.method}
                        for h in result.findings
                    ],
                })
            else:
                findings = engine.check_output(args.char, args.text)
                print_json({"character_id": args.char, "findings": [f.as_dict() for f in findings]})

        elif args.cmd == "style":
            if args.style_action == "ledger":
                rows = db_mod.get_drift_ledger(conn, args.session, args.seat)
                report = {
                    "session": args.session, "count": len(rows),
                    "drift_total_mean": round(
                        sum(float(r["drift_total"]) for r in rows) / max(1, len(rows)), 4),
                    "structure_ok_count": sum(
                        1 for r in rows if r["structure_ratio"] is not None
                        and 0.78 <= r["structure_ratio"] <= 0.82),
                    "forced_baseline_count": sum(1 for r in rows if r["forced_baseline"]),
                    "rows": rows,
                }
                if args.out:
                    write_json(args.out, report)
                    print_json({"written": args.out, "count": len(rows)})
                else:
                    print_json(report)
            elif args.style_action == "compiled":
                rows = db_mod.get_style_compile_ledger(conn, args.session, args.seat)
                report = {
                    "session": args.session, "count": len(rows),
                    "compiled_count": sum(1 for r in rows if r["status"] == "compiled"),
                    "cache_hit_count": sum(1 for r in rows if r["status"] == "cache_hit"),
                    "fallback_count": sum(1 for r in rows if r["status"] == "fallback"),
                    "rows": rows,
                }
                if args.out:
                    write_json(args.out, report)
                    print_json({"written": args.out, "count": len(rows)})
                else:
                    print_json(report)

        elif args.cmd == "audit-script":
            report = solver_mod.audit_script_by_id(conn, args.script_id)
            if args.out:
                write_json(args.out, report)
            print_json({
                "script_id": report["script_id"], "verdict": report["verdict"],
                "checks": report["checks"], "solution": report["solution"],
                "summary": report["summary"],
            })

        elif args.cmd == "audit-all":
            report = audit_all_with_gate(conn, args.limit)
            if args.by_tier:
                summary = quality_mod.summarize(conn)
                summary["admitted"] = sum(1 for item in report if item["admitted"])
                summary["needs_work"] = sum(1 for item in report if not item["admitted"])
                payload = summary
            else:
                payload = report
            if args.out:
                write_json(args.out, payload)
            print_json(payload)

        elif args.cmd == "quality":
            if args.quality_action == "summary":
                report = quality_mod.summarize(conn, args.manifest)
            else:
                report = quality_mod.build_quality_manifest(conn, args.manifest, args.out)
            if args.out and args.quality_action == "summary":
                write_json(args.out, report)
            print_json(report)

        elif args.cmd == "drive":
            if args.drive_action == "status":
                d = driver_mod.HeadlessDriver(conn, args.session)
                print_json(d.status())
            else:
                writer = open(args.out, "a", encoding="utf-8") if args.out else None
                try:
                    stream = driver_mod.EventStream(writer=writer)
                    d = driver_mod.HeadlessDriver(
                        conn, args.session, rounds=args.rounds, stream=stream
                    )
                    if args.drive_action == "step":
                        result = d.step(args.utterance, args.vote)
                    else:
                        result = d.run(driver_mod.load_inputs(args.inputs), phases=args.phases)
                    print_json(result)
                finally:
                    if writer is not None:
                        writer.close()

        elif args.cmd == "oracle":
            if args.oracle_action == "check":
                if args.session:
                    report = oracle_mod.oracle_report(conn, args.session)
                elif args.script_id:
                    report = oracle_mod.authoring_validation(
                        db_mod.get_script(conn, args.script_id)
                    )
                else:
                    raise ValueError("ERR_ORACLE_NEED_SESSION_OR_SCRIPT")
                if args.out:
                    write_json(args.out, report)
                print_json(report)
            else:
                report = oracle_mod.smoke(
                    conn, args.script_id, args.games, args.rounds, args.seed
                )
                if args.out:
                    write_json(args.out, report)
                print_json(report)

        elif args.cmd == "vote":
            if args.vote_action == "run":
                scripted = read_json(args.scripted) if args.scripted else None
                result = vote_mod.run_vote(conn, args.session, scripted=scripted, seed=args.seed)
                result.pop("_changes", None)
                db_mod.set_game_state(conn, args.session, "result", result)
                print_json(result)
            elif args.vote_action == "cast":
                print_json(vote_mod.cast_ballot(
                    conn, args.session, args.voter, args.target,
                    reason=args.reason, round_no=args.round,
                ))
            elif args.vote_action == "replay":
                report = vote_mod.replay_tally(conn, args.session)
                if args.out:
                    write_json(args.out, report)
                print_json(report)
            elif args.vote_action == "audit":
                report = vote_mod.audit(conn, args.session)
                if args.out:
                    write_json(args.out, report)
                print_json(report)
            elif args.vote_action == "config":
                state = db_mod.get_game_state(conn, args.session, "vote_state", {}) or {}
                print_json(state.get("rules") or vote_mod.normalize_rules())

        elif args.cmd == "director":
            session_doc = db_mod.get_session(conn, args.session)
            changes = {}
            for item in args.set:
                if "=" not in item:
                    raise ValueError(f"ERR_DIAL_FORMAT: {item}")
                key, value = item.split("=", 1)
                if key not in director_mod.RANGES:
                    raise ValueError(f"ERR_UNKNOWN_DIAL: {key}")
                changes[key] = value
            if args.preset or changes:
                director_mod.set_session_dials(session_doc, changes, preset=args.preset)
                db_mod.save_session(conn, session_doc)
            print_json({
                "session_id": args.session,
                "style": (session_doc.get("l0") or {}).get("style"),
                "dials": director_mod.from_session(session_doc) or director_mod.DEFAULT,
                "presets": sorted(director_mod.PRESETS),
            })

        elif args.cmd == "retro":
            report, markdown = retro_mod.evaluate_and_render(conn, args.session)
            if args.out:
                write_json(args.out, report)
            if args.markdown:
                Path(args.markdown).write_text(markdown, encoding="utf-8")
            print_json({
                "session_id": args.session,
                "metrics": report["metrics"],
                "improvisation": report["retrospective"]["improvisation"],
                "solvability": report["retrospective"]["solvability"]["verdict"],
            })

        elif args.cmd == "replay":
            text = replay_mod.build_replay(conn, args.session)
            sections = list(replay_mod.SECTIONS)
            if args.with_eval:
                _, evaluation_md = retro_mod.evaluate_and_render(conn, args.session)
                text = text.rstrip() + "\n\n" + evaluation_md
                sections.append("回溯评估")
            out = args.out or f"replay_{args.session}.md"
            Path(out).write_text(text, encoding="utf-8")
            print_json({"out": out, "sections": sections, "bytes": len(text.encode("utf-8"))})

        elif args.cmd == "export":
            print_json(db_mod.export_db(conn, args.out))

        elif args.cmd == "play":
            scripted = read_json(args.scripted) if args.scripted else None
            runner = runtime_mod.run_phased_session if getattr(args, "phased", False) \
                else runtime_mod.run_session
            if getattr(args, "ai_human", False):
                print_json(runtime_mod.run_session(
                    conn, args.session, args.rounds, scripted, args.seed, args.llm,
                    ai_human=True,
                ))
            else:
                print_json(runner(conn, args.session, args.rounds, scripted, args.seed, args.llm))

        elif args.cmd == "core":
            if args.core_action == "profile":
                if args.character:
                    print_json(profile_mod.character_profile(conn, args.script, args.character))
                else:
                    print_json({"profiles": profile_mod.script_profiles(conn, args.script)})
            elif args.core_action == "seed":
                print_json({"seed": random_mod.derive_seed(
                    args.session, seat_id=args.seat or None, round_no=args.round or None,
                    event_seq=args.seq or None, purpose=args.purpose or None,
                    base_seed=args.base,
                )})
            elif args.core_action == "journal":
                if args.state_key:
                    state = {args.state_key: journal_mod.get_state(conn, args.session, args.state_key)}
                else:
                    state = journal_mod.state_snapshot(conn, args.session)
                if args.full:
                    events = journal_mod.audit_events(conn, args.session, round_no=args.round)
                else:
                    events = []
                    for row in journal_mod.visible_events(conn, args.session, args.seat, args.round):
                        item = dict(row)
                        item["payload"] = json.loads(item["payload_json"])
                        item["visibility"] = json.loads(item["visibility_json"])
                        events.append(item)
                payload = {
                    "session_id": args.session,
                    "state": state,
                    "events": events,
                }
                if args.audit:
                    payload["state_audit"] = journal_mod.state_audit(conn, args.session)
                print_json(payload)
            else:
                runtime = db_mod.get_game_state(conn, args.session, "runtime", {})
                state = runtime.get(args.seat)
                if not state:
                    raise ValueError("ERR_SEAT_NOT_FOUND")
                if args.core_action == "variables":
                    print_json(variables_mod.snapshot(state))
                elif args.core_action == "prompt":
                    guides = list(args.guide)
                    if args.guide_purpose:
                        guides += guides_mod.select(
                            conn, purpose=args.guide_purpose,
                            session_id=args.session, seat_id=args.seat,
                            round_no=args.round,
                        )
                    perceived = None
                    if args.perceived:
                        seen = l4_mod.project_table(
                            runtime, args.session, args.round
                        ).get(args.seat, {})
                        perceived = seen
                    style_parts = None
                    if not args.no_style:
                        session_doc = db_mod.get_session(conn, args.session)
                        allowed_facts = sorted(set(state.get("beliefs", {})))
                        style_parts, _ = runtime_mod._style_for_seat(
                            conn, args.session, args.seat, state, args.round,
                            args.seed, "", "在座各位", allowed_facts,
                            session_doc["script_id"],
                        )
                    print_json({"prompt": prompt_engine_bridge(
                        state, args.intent, guides, perceived, style_parts,
                    )})
        elif args.cmd == "guides":
            if args.guides_action == "import":
                print_json(guides_mod.import_guides(conn, args.file))
            elif args.guides_action == "list":
                print_json({"guides": guides_mod.list_guides(
                    conn, purpose=args.purpose, tag=args.tag
                )})
            elif args.guides_action == "select":
                print_json({"guides": guides_mod.select(
                    conn, purpose=args.purpose or None,
                    tags=args.tag or None, limit=args.limit,
                    session_id=args.session, seat_id=args.seat,
                    round_no=args.round,
                )})
        elif args.cmd == "engine":
            if args.engine_action == "manifest":
                print_json(engine_mod.manifest(args.as_role))
            elif args.engine_action == "query":
                if args.all:
                    names = [v["name"] for v in
                             engine_mod.manifest(args.as_role)["views"]]
                else:
                    names = [x.strip() for x in args.views.split(",") if x.strip()]
                print_json(engine_mod.query(
                    conn, args.as_role, names, session_id=args.session,
                    seat=args.seat, script=args.script,
                    since_round=args.since_round,
                    purpose=args.purpose, tag=args.tag,
                ))
        return 0
    except ValueError as exc:
        print_json({"error": str(exc)})
        return 1
    except Exception as exc:
        print_json({"error": f"ERR_INTERNAL: {exc}"})
        return 2
    finally:
        conn.close()
