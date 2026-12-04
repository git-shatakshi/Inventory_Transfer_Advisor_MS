"""AI feature 2: a plain-language explanation of each recommendation, with a number check.

The LLM receives only the engine's facts. verify_numbers() then checks that every
number in its text appears in those facts; if not, the template explanation is shown.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from ..engine import Engine, Need, rupees
from .llm import LLM

SYSTEM = """You explain an inventory recommendation to a supply planner in 2 to 3 short sentences.
Use ONLY the facts in the JSON you are given. Say what to do, why it beats the alternatives,
and what the donor depot keeps, if relevant. Copy numbers, dates and currency amounts exactly as
written in the facts; do not calculate new numbers, round, or convert units. No advice beyond the facts."""

NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _norm(tok: str) -> str:
    t = tok.replace(",", "")
    return t[:-2] if t.endswith(".0") else t


def verify_numbers(text: str, facts: dict) -> list[str]:
    """Numbers in text that are not in the facts (small counts 0-3 are allowed)."""
    allowed = {_norm(t) for t in NUM.findall(json.dumps(facts, ensure_ascii=False))}
    bad = []
    for tok in NUM.findall(text):
        t = _norm(tok)
        if t not in allowed and not (t.isdigit() and int(t) <= 3):
            bad.append(tok)
    return bad


@dataclass
class Explanation:
    text: str
    source: str  # provider name or "template"
    note: str = ""


def explain(
    need: Need,
    eng: Engine,
    llm: LLM | None,
    *,
    format_amount: Callable[[float], str] = rupees,
) -> Explanation:
    template = eng.explain(need, format_amount=format_amount)
    if llm is None:
        return Explanation(template, "template")
    facts = eng.facts(need, format_amount=format_amount)
    try:
        msg = llm.chat([{"role": "system", "content": SYSTEM},
                        {"role": "user", "content": json.dumps(facts, ensure_ascii=False)}])
        text = (msg.content or "").strip()
    except Exception as e:  # network or quota problem: never block the planner
        return Explanation(template, "template", f"AI explainer unavailable ({type(e).__name__}); template shown.")
    bad = verify_numbers(text, facts)
    if not text or bad:
        return Explanation(template, "template", f"AI text failed the number check ({', '.join(bad[:3]) or 'empty'}); template shown.")
    return Explanation(text, llm.provider, "Every number checked against the engine.")
