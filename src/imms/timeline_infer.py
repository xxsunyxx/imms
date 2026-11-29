"""Evidence-bound timeline reconstruction for boxed scripts.

Only sentences carrying a **precise clock anchor** are lifted into
``timeline_true``.  Relative prose ("去年", "今晚", "当晚") and folk watch
names ("子时") are deliberately excluded: they are narrative colour, not
timestamps, and ``solver._time_point`` cannot order them.  Feeding them into
the truth track would make ``build_tracks`` / ``gm_debrief`` treat background
rhetoric as dated case events and break solvability audits.

Stage labels (第一幕) are flow structure, not case timestamps, and are
excluded too.  No clock value, ordering or event is invented.
"""

import re

from . import solver

# Precise, orderable anchors only.  Relative prose and watches are NOT here.
CLOCK = re.compile(r"(?<!\d)(\d{1,2}[:：]\d{2}(?::\d{2})?)")
HOUR = re.compile(r"(?<!\d)(\d{1,2})\s*点(?!\d)(?!钟)")
MARKERS = (CLOCK, HOUR)


def precise_anchor(text):
    """Return the matched clock anchor for ordering, or None."""
    for pattern in MARKERS:
        match = pattern.search(str(text or ""))
        if match:
            return match.group(0)
    return None


# Split on sentence terminators while keeping them.
_SENTENCES = re.compile(r"(?<=[。！？；!?;])")


def has_time_marker(text):
    """True when the text carries a precise, orderable clock anchor."""
    return precise_anchor(str(text or "")) is not None


_STAGE_PREFIX = re.compile(r"^\s*[-—*]\s*第[一二三四五六七八九十百]+幕[：:]\s*")


def _sentences(text):
    text = str(text or "").strip()
    if not text:
        return []
    parts = []
    for raw in _SENTENCES.split(text):
        line = raw.strip(" \t-—*")
        # Acts lines often start with "- 第三幕：..."; keep only the sentence
        # after the stage label, since stage labels are not case timestamps.
        line = _STAGE_PREFIX.sub("", line).strip()
        if line and has_time_marker(line):
            parts.append(line)
    return parts


def _sources(onto):
    """Yield (field, text) pairs that are legitimate source evidence."""
    for line in onto.get("truth_graph") or []:
        yield "truth_graph", str(line)
    for fact in onto.get("facts") or []:
        yield "facts[%s].content" % fact.get("id"), str(fact.get("content") or "")
    for char in onto.get("characters") or []:
        yield "characters[%s].acts" % char.get("id"), str(char.get("acts") or "")


def infer_timeline(onto):
    """Build an evidence-bound truth timeline.

    Returns a dict with ``timeline_true`` (string lines, same shape as an
    author-declared timeline) and ``timeline_provenance`` (one record per
    line).  Returns empty lists when the source has no usable evidence.
    """
    lines, provenance, seen = [], [], set()
    for field, text in _sources(onto or {}):
        for sentence in _sentences(text):
            key = re.sub(r"\s+", "", sentence)
            if key in seen:
                continue
            seen.add(key)
            minute = solver._time_point(sentence)
            lines.append(sentence)
            provenance.append({
                "line": sentence,
                "source_field": field,
                "source_quote": sentence,
                "inferred": True,
                "minute": minute,
                "basis": "explicit_time_marker",
            })
    ordered = sorted(
        zip(lines, provenance),
        key=lambda pair: (pair[1]["minute"] is None, pair[1]["minute"] or 0),
    )
    return {
        "timeline_true": [line for line, _ in ordered],
        "timeline_provenance": [rec for _, rec in ordered],
    }


def has_existing_timeline(onto):
    """True if the script already declares a truth timeline."""
    return bool((onto or {}).get("timeline_true"))
