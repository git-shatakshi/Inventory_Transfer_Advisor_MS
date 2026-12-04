"""AI feature 1: planner rules in plain English -> structured, validated rules.

The LLM only translates. Every rule is validated against the real depot and part
lists, and nothing is applied until the planner ticks it in the UI.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from ..rules import RULES_SCHEMA_TEXT, Rule, validate
from .llm import LLM


@dataclass
class Interpretation:
    rules: list[Rule] = field(default_factory=list)
    rejected: list[tuple[dict, str]] = field(default_factory=list)  # LLM output that failed validation
    unmapped: list[tuple[str, str]] = field(default_factory=list)  # text the agent would not turn into a rule
    source: str = "offline"


SYSTEM = """You convert a supply planner's plain-English instructions into structured rules for an
inventory transfer engine. You never decide transfers yourself.
Return ONLY a JSON object: {{"rules":[...],"unmapped":[{{"text":"...","reason":"..."}}]}}.
{schema}
D must be exactly one of: {depots}.
P must be exactly one of: {parts}; null means all parts.
R is a short reason in the planner's words. One rule per instruction and per depot.
If an instruction does not fit a rule type, names an unknown depot or part, or is ambiguous,
put it in "unmapped" with the reason instead of guessing."""


def interpret(text: str, depots: list[str], parts: list[str], llm: LLM | None) -> Interpretation:
    if not text.strip():
        return Interpretation()
    if llm is None:
        return offline_parse(text, depots, parts)
    msg = llm.chat([
        {"role": "system", "content": SYSTEM.format(schema=RULES_SCHEMA_TEXT, depots=", ".join(depots), parts=", ".join(parts))},
        {"role": "user", "content": text},
    ], json_mode=True)
    try:
        data = json.loads(msg.content or "{}")
    except json.JSONDecodeError:
        return Interpretation(unmapped=[(text, "the model did not return valid JSON")], source=llm.provider)
    out = Interpretation(source=llm.provider)
    for raw in data.get("rules", []) if isinstance(data, dict) else []:
        rule, err = validate(raw if isinstance(raw, dict) else {}, depots, parts)
        if rule:
            out.rules.append(rule)
        else:
            out.rejected.append((raw, err))
    for u in data.get("unmapped", []) if isinstance(data, dict) else []:
        if isinstance(u, dict):
            out.unmapped.append((str(u.get("text", "")), str(u.get("reason", ""))))
    return out


# ---- offline fallback: a small pattern parser for common phrasings ------------
def _part_aliases(parts: list[str]) -> dict[str, str]:
    seen: dict[str, set[str]] = {}
    for p in parts:
        base = p.lower()
        for a in {base, re.sub(r"\s*\(.*?\)", "", base), re.sub(r"\s*\d+\s*(w|m)\b.*$", "", base)}:
            a = a.strip()
            if len(a) >= 4:
                seen.setdefault(a, set()).add(p)
    return {a: next(iter(ps)) for a, ps in seen.items() if len(ps) == 1}


def offline_parse(text: str, depots: list[str], parts: list[str]) -> Interpretation:
    out = Interpretation(source="offline pattern parser")
    aliases = _part_aliases(parts)
    for clause in [c.strip() for c in re.split(r"[.;\n]+", text) if c.strip()]:
        low = clause.lower()
        ds = [d for d in depots if re.search(rf"\b{re.escape(d.lower())}\b", low)]
        hits = sorted((a for a in aliases if a in low), key=len, reverse=True)
        part = aliases[hits[0]] if hits else None
        num = re.search(r"(\d+)\s*days?", low)
        n = int(num.group(1)) if num else None
        found: list[dict] = []
        if ds and re.search(r"audit|don.?t (move|take)|do not (move|take)|nothing out|freeze", low):
            found = [{"type": "no_donate", "depot": d, "part": part} for d in ds]
        elif ds and n and re.search(r"\b(keep|hold|protect|reserve|above)\b", low):
            found = [{"type": "keep_min_days", "depot": d, "part": part, "days": n} for d in ds]
        elif n and re.search(r"within|more than|longer than|max", low):
            found = [{"type": "max_transit_days", "part": part, "days": n}]
        elif re.search(r"same region|cross.region|within (the )?region", low):
            found = [{"type": "same_region_only", "part": part}]
        elif ds and re.search(r"\bfirst\b|priorit", low):
            found = [{"type": "priority", "depot": d, "part": part} for d in ds]
        elif part and re.search(r"no transfers? of|never transfer|don.?t transfer", low):
            found = [{"type": "no_transfer", "part": part}]
        if not found:
            out.unmapped.append((clause, "no matching pattern (offline parser; an LLM handles free phrasing)"))
            continue
        for raw in found:
            rule, err = validate({**raw, "reason": clause}, depots, parts)
            if rule:
                out.rules.append(rule)
            else:
                out.rejected.append((raw, err))
    return out
