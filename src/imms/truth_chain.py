"""Read-only answer chain for post-vote debrief.

A finished game must be able to answer the script's *public question*, not
just announce a ballot winner.  This module pulls the answer straight out of
the script's own ending text and clue cards -- it never invents a motive, a
culprit or a causal link.  When a script has no ending text, the chain is
empty and the caller says so explicitly instead of filling the gap.

Everything here is deterministic and side-effect free; it is consumed by the
debrief renderer after the vote, never by the GM narration before it.
"""

import re

from . import gm_direction, story_acts

_SENTENCE_RE = re.compile(r"(?<=[。！？])")


def _ending_text(onto):
    """Longest non-empty ending line; prefer the one holding the main ending."""
    entries = [str(x).strip() for x in (onto or {}).get("endings", []) if str(x).strip()]
    if not entries:
        return ""
    return max(entries, key=len)


def _split_ending(text):
    """Return (story beats, story text, main ending, branch ending)."""
    if not text:
        return [], "", "", ""
    # The ending card often starts with "主结局：" and repeats the marker
    # before the actual closing scene.  Strip the leading label first so the
    # story beats, the closing scene and the branch stay separate.
    text = re.sub(r"^\s*主结局[：:]\s*", "", text)
    head, sep, tail = text.partition("主结局：")
    branch = ""
    if sep:
        story = head
        ending, bsep, branch = tail.partition("分支：")
        if not bsep:
            ending = tail
        else:
            branch = branch.strip()
    else:
        story, bsep, branch = text.partition("分支：")
        ending = ""
        if bsep:
            branch = branch.strip()
    beats = []
    for piece in _SENTENCE_RE.split(story):
        sentence = gm_direction._clean(piece, 320).strip()
        if len(sentence) >= 6:
            beats.append(sentence)
    return beats, story.strip(), ending.strip(), branch


def _clue_beats(onto, names, char_names):
    """Each clue card, with the people its revealed facts belong to."""
    facts = {f.get("id"): f for f in (onto or {}).get("facts", [])
             if isinstance(f, dict)}
    out = []
    for clue in (onto or {}).get("clues", []) or []:
        if not isinstance(clue, dict):
            continue
        text = gm_direction._clean(clue.get("content"), 300)
        if not text:
            continue
        owners = []
        for fid in clue.get("reveals_fact_ids") or []:
            fact = facts.get(fid) or {}
            owner = fact.get("owner")
            if owner and owner not in owners:
                owners.append(owner)
        labels = []
        for owner in owners:
            label = names.get(owner) or char_names.get(owner) or owner
            if label not in labels:
                labels.append(label)
        out.append({"text": text, "labels": labels})
    return out


def answer_chain(onto, names=None, char_names=None):
    """Build the answer chain from stored script truth.

    ``question`` comes from public facts only.  ``beats`` / ``ending`` come
    from the script's own ending card.  ``clues`` are the published clue
    cards.  No field is inferred from a model or from session chatter.
    """
    onto = onto or {}
    names, char_names = names or {}, char_names or {}
    beats, story, ending, branch = _split_ending(_ending_text(onto))
    return {
        "question": story_acts.public_question(onto),
        "beats": beats,
        "story": story,
        "ending": ending,
        "branch": branch,
        "clues": _clue_beats(onto, names, char_names),
    }
