"""Agent-facing, read-only facade over the IMMS engines.

An agent first reads ``manifest`` to learn which views its role may query,
then fetches several views in a single ``query`` call.  This module never
builds prompts: GM-only material travels through the CLI/JSON channel and is
keyed by role.  Missing evidence is reported as a gap, never invented.

Invariants:
- No view mutates session state; the only write is the ``engine_query`` audit
  event, visible to ``gm:host`` only.
- A seat role can never escalate: the role seat is taken from ``--as seat:<id>``
  and validated against the roster, and per-view checks apply on top.
- Output-side guards (InfoGuard, stage gates, script locks) stay deterministic;
  this facade only fetches data, it never decides what may be said.
"""

from . import db as db_mod
from . import degradation as degradation_mod
from . import frame as frame_mod
from . import guides as guides_mod
from . import infoguard as infoguard_mod
from . import journal as journal_mod
from . import oracle as oracle_mod
from . import retro as retro_mod
from . import script_locks as locks_mod
from . import script_quality as quality_mod
from . import scoring as scoring_mod
from . import solver as solver_mod
from . import timeline as timeline_mod
from . import variables as variables_mod

VERSION = 1
ROLES = ("gm", "seat", "qc", "debrief")

# A view must declare its roles explicitly; there is deliberately no wildcard.
VIEWS = {
    "situation": {
        "roles": ("gm", "debrief"), "session": True,
        "summary": "局势八项快照（热度、信息熵、共识、线索覆盖、阵营极化）；GM 调控用，不进席位 prompt。",
    },
    "timeline": {
        "roles": ("gm", "debrief"), "session": True,
        "summary": "Timeline_True / Timeline_Narrated 对齐审计：缺口、倒置、覆盖度。",
    },
    "scoring": {
        "roles": ("gm", "debrief"), "session": True,
        "summary": "结局判据、个人目标状态与评分依据；不等于投票结果。",
    },
    "script_locks": {
        "roles": ("gm", "debrief"), "session": True,
        "summary": "剧本硬锁审计：满足 / 未触发 / 违反计数与条目。",
    },
    "degradation": {
        "roles": ("gm", "debrief"), "session": True,
        "summary": "九类防退化风险巡检（ok/warn/no_data）。",
    },
    "debrief": {
        "roles": ("gm", "debrief"), "session": True,
        "summary": "完整复盘报告（含真相）；仅终局后角色可用。",
    },
    "faction": {
        "roles": ("gm", "seat"), "session": True,
        "summary": "阵营状态与切换依据；席位角色只能读本人，GM 可读全体。",
    },
    "frame": {
        "roles": ("gm", "seat"), "session": True,
        "summary": "栽赃指引；席位角色仅真凶本人可读，且只返回显示层措辞，不给评分。",
    },
    "scope": {
        "roles": ("gm", "seat"), "session": True,
        "summary": "信息边界：席位可见事实的显示文本与禁知数量；GM 读原始 id。",
    },
    "script": {
        "roles": ("gm", "qc"), "session": False,
        "summary": "剧本质检三合一（可解性 / 作者准入 / 质量分层）；含剧透，仅质检角色。",
    },
    "guides": {
        "roles": ROLES, "session": False,
        "summary": "措辞指引库（只改怎么说，不含事实/数值）；支持 purpose/tag 过滤。",
    },
    "gaps": {
        "roles": ROLES, "session": False,
        "summary": "数据缺口总览：剧本证据缺口 + 运行时缺失 state key；缺什么标什么。",
    },
    "persona": {
        "roles": ("gm",), "session": True,
        "summary": "开本人格合成审计：底座/赋予权重与每键 base/assigned/result；GM-only，不进席位 prompt。",
    },
}


def parse_role(raw):
    """Return ``(role, seat_id)``; seat_id is empty for non-seat roles."""
    role, sep, seat = str(raw or "").partition(":")
    if role not in ROLES:
        raise ValueError("ERR_ENGINE_ROLE")
    if role == "seat":
        if not sep or not seat:
            raise ValueError("ERR_ENGINE_SEAT_REQUIRED")
        return role, seat
    return role, ""


def manifest(role=None):
    """Role-filtered view catalogue -- the text that can be injected in a prompt."""
    parsed = parse_role(role) if role else (None, "")
    entries = [
        {
            "name": name,
            "roles": list(spec["roles"]),
            "requires_session": spec["session"],
            "summary": spec["summary"],
        }
        for name, spec in VIEWS.items()
    ]
    if parsed[0]:
        entries = [e for e in entries if parsed[0] in e["roles"]]
    return {
        "version": VERSION,
        "role": parsed[0],
        "seat": parsed[1] or None,
        "views": entries,
        "usage": (
            "imms engine query --as <role> --views a,b,c --session <sid> "
            "[--seat <sid>] [--script <id>] [--since-round N]"
        ),
        "notes": [
            "未知或无权限的视图返回 rejected 与原因，不静默丢弃。",
            "每个视图自带 gaps；缺口意味着证据不足，不代表否定结论。",
            "查询会写一条 gm:host 可见的 engine_query 审计事件。",
        ],
    }


def _context(conn, session_id):
    session_doc = db_mod.get_session(conn, session_id)
    script_id = session_doc.get("script_id") or ""
    onto = db_mod.get_script(conn, script_id) if script_id else {}
    runtime = db_mod.get_game_state(conn, session_id, "runtime", {}) or {}
    state = journal_mod.state_snapshot(conn, session_id) or {}
    round_no = int(state.get("round") or 0)
    return {
        "session_id": session_id,
        "session_doc": session_doc,
        "script_id": script_id,
        "onto": onto,
        "runtime": runtime,
        "state": state,
        "round": round_no,
        "seats": {
            str(p.get("id")): str(p.get("script_character_id") or "")
            for p in (session_doc.get("participants") or [])
            if p.get("id") and p.get("script_character_id")
        },
    }


def _wrap(round_no, data, gaps=None):
    return {"round": round_no, "data": data, "gaps": list(gaps or [])}


def _faction_of(state):
    return {
        "faction": state.get("faction"),
        "faction_state": state.get("faction_state") or {},
        "gaps": list((state.get("faction_state") or {}).get("gaps") or []),
    }


def _view_situation(conn, ctx, **_):
    snap = ctx["state"].get("situation")
    if snap:
        return _wrap(int(snap.get("round_t") or ctx["round"]), snap)
    onto = ctx["onto"] or {}
    snap = variables_mod.situation_snapshot(ctx["runtime"], {
        "round": ctx["round"],
        "total_rounds": ctx["state"].get("total_rounds") or 0,
        "heat": ctx["state"].get("ips_heat_adjustment") or 0.0,
        "revealed_clues": ctx["state"].get("revealed_clues") or [],
        "clue_pool": onto.get("clue_pool") or [],
        "alive_count": ctx["state"].get("alive_count") or len(ctx["runtime"]),
    })
    return _wrap(ctx["round"], snap, ["computed_live"])


def _view_timeline(conn, ctx, **_):
    report = ctx["state"].get("timeline")
    if not report:
        return _wrap(ctx["round"], None, ["no_timeline_audit"])
    return _wrap(int(report.get("round") or ctx["round"]), report)


def _view_scoring(conn, ctx, **_):
    return _wrap(ctx["round"], scoring_mod.evaluate(conn, ctx["session_id"]))


def _view_script_locks(conn, ctx, **_):
    report = ctx["state"].get("script_locks")
    if not report:
        return _wrap(ctx["round"], None, ["no_lock_audit"])
    return _wrap(ctx["round"], report)


def _view_degradation(conn, ctx, **_):
    report = degradation_mod.audit(conn, ctx["session_id"])
    return _wrap(int(report.get("round") or ctx["round"]), report)


def _view_debrief(conn, ctx, **_):
    return _wrap(ctx["round"], retro_mod.evaluate(conn, ctx["session_id"]))


def _view_faction(conn, ctx, role="gm", role_seat="", seat=None, **_):
    runtime = ctx["runtime"]
    if role == "seat":
        target = role_seat
        if seat and seat != role_seat:
            return _wrap(ctx["round"], None, ["seat_scope_violation"])
    else:
        target = seat or None
    if target:
        if target not in ctx["seats"]:
            return _wrap(ctx["round"], None, ["seat_not_in_roster"])
        data = {target: _faction_of(runtime.get(target, {}))}
    else:
        data = {
            sid: _faction_of(state)
            for sid, state in runtime.items()
            if sid in ctx["seats"]
        }
    return _wrap(ctx["round"], data, [] if data else ["no_seats"])


def _view_frame(conn, ctx, role="gm", role_seat="", **_):
    killer = frame_mod.killer_seat(ctx["session_doc"], ctx["onto"])
    if role == "seat":
        if role_seat != killer:
            return _wrap(ctx["round"], None, ["not_killer"])
        lines = (ctx["runtime"].get(role_seat) or {}).get("frame_guide") or []
        if not lines:
            return _wrap(ctx["round"], None, ["no_frame_guide"])
        # Display-only lines; scoring components and fact ids stay in the audit.
        return _wrap(ctx["round"], {"eligible": True, "guide": list(lines)})
    report = frame_mod.evaluate(
        conn, ctx["session_id"], ctx["onto"], ctx["session_doc"],
        ctx["runtime"].get(killer, {}), ctx["round"],
    )
    return _wrap(ctx["round"], report, [] if report.get("eligible") else ["no_killer_seat"])


def _view_scope(conn, ctx, role="gm", role_seat="", seat=None, **_):
    target = role_seat if role == "seat" else (seat or None)
    if role == "seat" and seat and seat != role_seat:
        return _wrap(ctx["round"], None, ["seat_scope_violation"])
    if target:
        if target not in ctx["seats"]:
            return _wrap(ctx["round"], None, ["seat_not_in_roster"])
        targets = [target]
    else:
        targets = sorted(ctx["seats"])
    engine = infoguard_mod.build_engine(ctx["onto"])
    data = {}
    for sid in targets:
        char = ctx["seats"][sid]
        scope = engine.scope_for(char)
        if scope is None:
            data[sid] = {"character_id": char, "known": [], "forbidden_count": 0,
                         "gaps": ["no_scope"]}
            continue
        known = sorted(scope.known_fact_ids)
        forbidden = sorted(scope.forbidden_fact_ids)
        data[sid] = {
            "character_id": char,
            "known": (
                [infoguard_mod.display_text(engine.fact_text(f)) for f in known]
                if role == "seat" else known
            ),
            "forbidden_count": len(forbidden),
            "gaps": [],
        }
        if role == "gm":
            data[sid]["forbidden"] = forbidden
    return _wrap(ctx["round"], data, [] if data else ["no_seats"])


def _script_doc(conn, ctx, script=None):
    script_id = script or ctx["script_id"]
    if not script_id:
        return None, None
    return script_id, db_mod.get_script(conn, script_id)


def _view_script(conn, ctx, script=None, **_):
    script_id, onto = _script_doc(conn, ctx, script)
    if onto is None:
        return _wrap(ctx["round"], None, ["script_required"])
    return _wrap(ctx["round"], {
        "script_id": script_id,
        "solver": solver_mod.audit_script(onto),
        "authoring": oracle_mod.authoring_validation(onto),
        "quality": quality_mod.classify(onto),
    })


def _view_guides(conn, ctx, purpose=None, tag=None, **_):
    """Wording-only rules. Import-time validation already rejects fact ids and
    assignments; return only the fields an agent can safely quote."""
    rows = guides_mod.list_guides(conn, purpose=purpose, tag=tag)
    rules = [
        {
            "id": r.get("guide_id"),
            "purpose": r.get("purpose"),
            "text": r.get("text"),
            "weight": r.get("weight"),
            "tags": r.get("tags") or [],
        }
        for r in rows
    ]
    return _wrap(
        ctx.get("round", 0),
        {"rules": rules},
        [] if rules else ["no_guides_imported"],
    )


def _view_gaps(conn, ctx, role="gm", script=None, **_):
    """Where the evidence is missing -- the point of this view is to say so."""
    state_gaps = {}
    for key in ("situation", "timeline", "script_locks", "scoring", "result",
                "revealed_clues", "vote_state"):
        if not ctx["state"].get(key):
            state_gaps[key] = "missing"
    if script:
        onto = db_mod.get_script(conn, script)
        script_id = script
    else:
        onto = ctx["onto"] or {}
        script_id = ctx["script_id"] or None
    quality = quality_mod.classify(onto) if onto else None
    data = {
        "script_id": script_id,
        "state_gaps": state_gaps,
        "quality_gaps": (quality or {}).get("gaps", []),
    }
    if role in ("gm", "qc", "debrief"):
        data["evidence"] = (quality or {}).get("evidence", {})
    else:
        # Counts only: fact ids here would leak which facts exist at all.
        evidence = (quality or {}).get("evidence", {})
        data["evidence_counts"] = {
            key: len(value) if isinstance(value, (list, dict, set)) else value
            for key, value in evidence.items()
            if key != "killer_id"
        }
    return _wrap(ctx["round"], data)


# Only round-evolving views support the incremental cursor.  Static catalogues
# (guides, script) and the gap summary have no meaningful "round" to compare.
INCREMENTAL_VIEWS = {
    "situation", "timeline", "scoring", "script_locks", "degradation",
}

def _view_persona(conn, ctx, **_):
    """GM audit of the open-time persona blend; never exposed to seats."""
    trace = db_mod.get_game_state(
        conn, ctx["session_id"], "persona_blend_trace", {},
    ) or {}
    gaps = []
    for item in trace.get("gaps") or []:
        if isinstance(item, dict):
            gaps.append("unknown_archetype:{0}:{1}".format(
                item.get("seat"), item.get("archetype")))
        else:
            gaps.append(str(item))
    if not trace.get("enabled"):
        gaps.append("persona_blend_" + str(trace.get("reason") or "inactive"))
    data = {
        "enabled": bool(trace.get("enabled")),
        "base_weight": trace.get("base_weight"),
        "assigned_weight": trace.get("assigned_weight"),
        "cast": ctx["session_doc"].get("persona_cast") or {},
        "seats": trace.get("seats") or {},
        "variant_policy": trace.get("variant_policy") or {},
    }
    return _wrap(ctx["round"], data, gaps)


_DISPATCH = {
    "situation": _view_situation,
    "timeline": _view_timeline,
    "scoring": _view_scoring,
    "script_locks": _view_script_locks,
    "degradation": _view_degradation,
    "debrief": _view_debrief,
    "faction": _view_faction,
    "frame": _view_frame,
    "scope": _view_scope,
    "script": _view_script,
    "guides": _view_guides,
    "gaps": _view_gaps,
    "persona": _view_persona,
}


def query(conn, role, views, session_id=None, seat=None, script=None,
          since_round=None, purpose=None, tag=None):
    """Batch-fetch views for one role.  Returns data, rejections and gaps."""
    role, role_seat = parse_role(role)
    names = []
    for raw in (views or []):
        for name in str(raw).split(","):
            name = name.strip()
            if name and name not in names:
                names.append(name)
    if not names:
        raise ValueError("ERR_ENGINE_VIEW_REQUIRED")

    needs_session = any(
        VIEWS.get(n, {}).get("session") for n in names if n in VIEWS
    )
    if needs_session:
        if not session_id:
            raise ValueError("ERR_SESSION_REQUIRED")
        ctx = _context(conn, session_id)
        if role == "seat" and role_seat not in ctx["seats"]:
            raise ValueError("ERR_ENGINE_SEAT_NOT_FOUND")
    else:
        ctx = {
            "round": 0, "session_id": None, "script_id": "", "onto": {},
            "runtime": {}, "state": {}, "seats": {}, "session_doc": {},
        }

    results, rejected = {}, {}
    for name in names:
        spec = VIEWS.get(name)
        if not spec:
            rejected[name] = "unknown_view"
            continue
        if role not in spec["roles"]:
            rejected[name] = "role_not_allowed"
            continue
        if spec["session"] and ctx is None:
            rejected[name] = "session_required"
            continue
        result = _DISPATCH[name](
            conn, ctx, role=role, role_seat=role_seat,
            seat=seat, script=script, purpose=purpose, tag=tag,
        )
        if since_round is not None and name in INCREMENTAL_VIEWS:
            seen = result.get("round")
            if seen is not None and int(seen) < int(since_round):
                result = _wrap(seen, None, ["unchanged_since"])
        results[name] = result

    report = {
        "version": VERSION,
        "role": role,
        "seat": role_seat or None,
        "session_id": session_id,
        "requested": names,
        "views": results,
        "rejected": rejected,
        "gaps": sorted({gap for item in results.values() for gap in item.get("gaps", [])}),
    }
    if needs_session:
        journal_mod.append_event(
            conn, session_id, ctx["round"], "gm:host", "engine_query",
            {
                "witness": "agent:" + role,
                "actor": "agent:" + role,
                "seat": role_seat or seat or None,
                "views": names,
                "rejected": rejected,
                "gaps": report["gaps"],
                "since_round": since_round,
                "source": "cli:engine",
            },
            ["gm:host"],
        )
    return report
