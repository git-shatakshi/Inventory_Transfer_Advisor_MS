"""Planner rules: the structured form of constraints planners describe in plain English.

The AI rules agent produces these; validate() checks every one against the real depot
and part lists before a planner can apply it.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

RuleType = Literal["no_donate", "keep_min_days", "same_region_only", "max_transit_days", "no_transfer", "priority"]
RULE_TYPES = ["no_donate", "keep_min_days", "same_region_only", "max_transit_days", "no_transfer", "priority"]
NEEDS_DEPOT = {"no_donate", "keep_min_days", "priority"}
NEEDS_DAYS = {"keep_min_days", "max_transit_days"}


class Rule(BaseModel):
    type: RuleType
    depot: str | None = None
    part: str | None = None  # None = all parts
    days: int | None = None
    reason: str = ""

    def applies_to_part(self, part: str) -> bool:
        return self.part is None or self.part == part

    def describe(self) -> str:
        p = self.part
        if self.type == "no_donate":
            return f"Don't take {p or 'any part'} from {self.depot}"
        if self.type == "keep_min_days":
            return f"Keep {self.depot} above {self.days} days of {p or 'every part'}"
        if self.type == "same_region_only":
            return f"Transfers of {p or 'all parts'} only within the same region"
        if self.type == "max_transit_days":
            return f"No transfers of {p or 'any part'} taking more than {self.days} days"
        if self.type == "no_transfer":
            return f"No transfers of {p}"
        return f"Serve {self.depot} first for {p or 'all parts'}"


RULES_SCHEMA_TEXT = """Rule types (use exactly these fields):
- {"type":"no_donate","depot":D,"part":P|null,"reason":R}  do not take stock out of depot D
- {"type":"keep_min_days","depot":D,"part":P|null,"days":N,"reason":R}  depot D keeps at least N days of stock when giving
- {"type":"same_region_only","part":P|null,"reason":R}  transfers only within one region
- {"type":"max_transit_days","part":P|null,"days":N,"reason":R}  no transfer longer than N days
- {"type":"no_transfer","part":P,"reason":R}  part P is never transferred
- {"type":"priority","depot":D,"part":P|null,"reason":R}  serve depot D first"""


def validate(raw: dict, depots: list[str], parts: list[str]) -> tuple[Rule | None, str]:
    """Return (rule, "") if usable, else (None, reason)."""
    try:
        r = Rule(**{k: raw.get(k) for k in ("type", "depot", "part", "days") if raw.get(k) is not None},
                 reason=str(raw.get("reason") or ""))
    except Exception as e:  # pydantic validation error
        return None, f"not a valid rule ({str(e).splitlines()[0]})"
    if r.part is not None and r.part not in parts:
        return None, f"unknown part '{r.part}'"
    if r.type in NEEDS_DEPOT and r.depot not in depots:
        return None, f"unknown depot '{r.depot}'"
    if r.type in NEEDS_DAYS and not (r.days and 1 <= r.days <= 365):
        return None, "days must be between 1 and 365"
    if r.type == "no_transfer" and not r.part:
        return None, "no_transfer needs a part"
    if r.type not in NEEDS_DEPOT:
        r.depot = None
    return r, ""
