"""AI feature 3: "Ask the advisor", a tool-calling agent over the engine.

The LLM chooses which engine tool to call and phrases the answer; every number
comes from a tool result. It cannot approve or execute anything.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace

from ..engine import Engine, Settings, lakh, rupees
from ..optimizer import optimise
from ..rules import RULES_SCHEMA_TEXT, Rule, validate
from .llm import LLM

SYSTEM = """You are the Inventory Transfer Advisor assistant for supply planners across 23 depots.
Answer using ONLY results from your tools; call a tool whenever a question needs data.
Never calculate, estimate or invent numbers yourself: quote them from tool results.
Copy monetary values with their currency symbols exactly as shown in tool results.
For "what if" questions use the what_if tool. You cannot approve or execute transfers;
say the planner does that in the app. Keep answers short and specific."""


def _tool(name: str, desc: str, props: dict, required: list[str] | None = None) -> dict:
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props, "required": required or []}}}


TOOLS = [
    _tool("list_needs", "Short depot-part lines with their recommendation, soonest stock-out first.",
          {"depot": {"type": "string"}, "part": {"type": "string"}, "limit": {"type": "integer"}}),
    _tool("get_recommendation", "Full recommendation and all options for one depot and part.",
          {"depot": {"type": "string"}, "part": {"type": "string"}}, ["depot", "part"]),
    _tool("weekly_plan", "The optimised network transfer plan: totals and top moves.", {"limit": {"type": "integer"}}),
    _tool("network_status", "Days on hand and status of one part at every depot.", {"part": {"type": "string"}}, ["part"]),
    _tool("what_if", "Re-run the engine with changed thresholds and/or extra planner rules and compare with now. "
          + RULES_SCHEMA_TEXT.replace("\n", " "),
          {"safety_days": {"type": "integer"}, "target_days": {"type": "integer"}, "max_days": {"type": "integer"},
           "handling_per_transfer": {"type": "number"},
           "extra_rules": {"type": "array", "items": {"type": "object"}}}),
]


class Assistant:
    def __init__(
        self,
        eng: Engine,
        llm: LLM | None,
        *,
        format_amount: Callable[[float], str] | None = None,
    ):
        self.eng, self.llm = eng, llm
        self.format_amount = format_amount or rupees
        self.format_total = format_amount or lakh
        self.depots = [d.name for d in eng.net.depots]
        self.parts = [p.name for p in eng.net.parts]

    # ---- name matching --------------------------------------------------
    def _match(self, text: str | None, names: list[str]) -> str | None:
        if not text:
            return None
        t = text.lower().strip()
        exact = [n for n in names if n.lower() == t]
        if exact:
            return exact[0]
        hits = [n for n in names if t in n.lower() or n.lower() in t]
        return hits[0] if len(hits) == 1 else None

    # ---- tools (all numbers come from the engine) -----------------------------
    def list_needs(self, depot=None, part=None, limit=10):
        d, p = self._match(depot, self.depots), self._match(part, self.parts)
        rows = [n for n in self.eng.needs() if (not d or n.depot == d) and (not p or n.part == p)]
        return [{"depot": n.depot, "part": n.part, "days_on_hand": round(n.position.doh, 1), "need_units": n.need_qty,
                 "runs_out_on": self.eng._d(n.need_by), "recommended": n.best.label,
                 "cost": self.format_amount(n.best.cost or 0), "saving_vs_next": self.format_amount(n.saving),
                 "at_risk": n.at_risk}
                for n in rows[: int(limit or 10)]]

    def get_recommendation(self, depot, part):
        d, p = self._match(depot, self.depots), self._match(part, self.parts)
        if not d or not p:
            return {"error": f"Unknown depot or part. Depots: {', '.join(self.depots)}. Parts: {', '.join(self.parts)}"}
        n = self.eng.evaluate(d, p)
        if not n:
            pos = self.eng.position(d, p)
            return {"depot": d, "part": p, "status": pos.status,
                    "days_on_hand": None if pos.status == "none" else round(pos.doh, 1), "message": "Not short; no action needed."}
        return self.eng.facts(n, format_amount=self.format_amount)

    def weekly_plan(self, limit=10):
        moves = optimise(self.eng)
        return {"moves": len(moves), "units": sum(m.qty for m in moves),
                "purchases_avoided": self.format_total(sum(m.purchase_avoided for m in moves)),
                "net_saving": self.format_total(sum(m.net for m in moves)),
                "top_moves": [{"part": m.part, "from": m.from_depot, "to": m.to_depot, "units": m.qty,
                               "transit_days": m.transit_days, "net_saving": self.format_amount(m.net)}
                              for m in moves[: int(limit or 10)]]}

    def network_status(self, part):
        p = self._match(part, self.parts)
        if not p:
            return {"error": f"Unknown part. Parts: {', '.join(self.parts)}"}
        out = []
        for d in self.depots:
            pos = self.eng.position(d, p)
            out.append({"depot": d, "status": pos.status, "days_on_hand": None if pos.status == "none" else round(pos.doh),
                        "spare_units": pos.spare})
        return {"part": p, "depots": out}

    def what_if(self, safety_days=None, target_days=None, max_days=None, handling_per_transfer=None, extra_rules=None):
        changes = {k: v for k, v in {"safety_days": safety_days, "target_days": target_days, "max_days": max_days,
                                     "handling_per_transfer": handling_per_transfer}.items() if v is not None}
        rules, rejected = list(self.eng.rules), []
        for raw in extra_rules or []:
            r, err = validate(raw, self.depots, self.parts)
            (rules.append(r) if r else rejected.append({"rule": raw, "reason": err}))
        alt = Engine(self.eng.net, replace(self.eng.s, **changes), rules)
        before, after = {(n.depot, n.part): n for n in self.eng.needs()}, {(n.depot, n.part): n for n in alt.needs()}
        pb, pa = optimise(self.eng), optimise(alt)
        changed = [{"depot": k[0], "part": k[1], "before": before[k].best.label if k in before else "not short",
                    "after": after[k].best.label if k in after else "not short"}
                   for k in sorted(set(before) | set(after))
                   if (before[k].best.label if k in before else None) != (after[k].best.label if k in after else None)]
        return {"applied_settings": changes, "applied_rules": [r.describe() for r in rules[len(self.eng.rules):]],
                "rejected_rules": rejected,
                "short_lines": {"now": len(before), "what_if": len(after)},
                "plan_moves": {"now": len(pb), "what_if": len(pa)},
                "plan_net_saving": {"now": self.format_total(sum(m.net for m in pb)),
                                    "what_if": self.format_total(sum(m.net for m in pa))},
                "changed_recommendations": changed[:12], "changed_count": len(changed)}

    def call(self, name: str, args: dict):
        fn = {"list_needs": self.list_needs, "get_recommendation": self.get_recommendation,
              "weekly_plan": self.weekly_plan, "network_status": self.network_status, "what_if": self.what_if}.get(name)
        if not fn:
            return {"error": f"unknown tool {name}"}
        try:
            return fn(**args)
        except TypeError as e:
            return {"error": f"bad arguments: {e}"}

    # ---- conversation ---------------------------------------------------------
    def ask(self, question: str, history: list[dict] | None = None) -> tuple[str, list[dict]]:
        """Return (answer, trace of tool calls)."""
        if self.llm is None:
            return self._offline(question)
        msgs = [{"role": "system", "content": SYSTEM}] + (history or [])[-8:] + [{"role": "user", "content": question}]
        trace: list[dict] = []
        for _ in range(6):
            msg = self.llm.chat(msgs, tools=TOOLS)
            if not getattr(msg, "tool_calls", None):
                return (msg.content or "").strip(), trace
            msgs.append({"role": "assistant", "content": msg.content or "",
                         "tool_calls": [{"id": c.id, "type": "function",
                                         "function": {"name": c.function.name, "arguments": c.function.arguments}}
                                        for c in msg.tool_calls]})
            for c in msg.tool_calls:
                try:
                    args = json.loads(c.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                result = self.call(c.function.name, args)
                trace.append({"tool": c.function.name, "args": args})
                msgs.append({"role": "tool", "tool_call_id": c.id, "content": json.dumps(result, ensure_ascii=False)[:12000]})
        return "I could not finish within the tool-call limit. Try a narrower question.", trace

    def _offline(self, q: str) -> tuple[str, list[dict]]:
        low = q.lower()
        d = next((x for x in self.depots if x.lower() in low), None)
        p = next((x for x in self.parts if x.lower() in low), None) or next(
            (x for x in self.parts if x.split(" ")[0].lower() in low and len(x.split(" ")[0]) > 4), None)
        if d and p:
            n = self.eng.evaluate(d, p)
            answer = self.eng.explain(n, format_amount=self.format_amount) if n else f"{d} is not short of {p}."
            return answer, [{"tool": "get_recommendation", "args": {"depot": d, "part": p}}]
        if "plan" in low or "week" in low:
            r = self.weekly_plan(3)
            tops = "; ".join(f"{m['units']} {m['part']} {m['from']} → {m['to']} ({m['net_saving']})" for m in r["top_moves"])
            return f"This week's plan has {r['moves']} moves, {r['net_saving']} net saving. Top: {tops}.", [{"tool": "weekly_plan", "args": {}}]
        if d:
            rows = self.list_needs(depot=d)
            return (f"{d} is short of: " + "; ".join(f"{r['part']} ({r['recommended']}, runs out {r['runs_out_on']})" for r in rows)
                    if rows else f"{d} has no short parts."), [{"tool": "list_needs", "args": {"depot": d}}]
        return ("Offline mode (no LLM key): ask about a depot and part, e.g. 'Chennai LED driver 40W', or 'weekly plan'. "
                "With an LLM configured you can ask anything, including what-if questions."), []
