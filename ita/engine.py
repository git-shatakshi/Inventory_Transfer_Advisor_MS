"""Deterministic core: days on hand, status, the four options and the decision rule.

Every number the app shows comes from this module (or optimizer.py). The AI layer
only reads these results; it never computes or changes them.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

from .rules import Rule


@dataclass(frozen=True)
class Part:
    name: str
    short: str
    unit_price: float
    lead_days: int
    express_days: int
    express_freight: float  # per unit
    normal_freight: float  # per unit


@dataclass(frozen=True)
class Depot:
    name: str
    region: str


@dataclass
class Stock:
    on_hand: float
    reserved: float
    daily_demand: float


@dataclass
class OpenPO:
    qty: int
    arrival_day: int  # days after plan date


@dataclass
class Settings:
    safety_days: int = 7
    target_days: int = 45
    max_days: int = 90
    handling_per_transfer: float = 1500.0


@dataclass
class Network:
    plan_date: date
    depots: list[Depot]
    parts: list[Part]
    stock: dict[tuple[str, str], Stock]
    open_pos: dict[tuple[str, str], OpenPO]
    lanes: dict[tuple[str, str], tuple[int, float]]  # (from, to) -> (transit days, cost per unit)

    def depot(self, name: str) -> Depot:
        return next(d for d in self.depots if d.name == name)

    def part(self, name: str) -> Part:
        return next(p for p in self.parts if p.name == name)

    def day(self, offset: int) -> date:
        return self.plan_date + timedelta(days=offset)


@dataclass
class Position:
    usable: float
    doh: float
    min_days: int
    status: str  # short | ok | excess | none
    raw_spare: int  # spare above max days, ignoring planner rules
    spare: int  # spare after planner rules


@dataclass
class Move:
    part: str
    from_depot: str
    to_depot: str
    qty: int
    transit_days: int
    freight: float
    purchase_avoided: float = 0.0
    donor_doh: float = 0.0
    donor_doh_after: float = 0.0
    donor_spare: int = 0

    @property
    def net(self) -> float:
        return self.purchase_avoided - self.freight


@dataclass
class Option:
    key: str  # wait | transfer | split | partial | buy | expedite
    label: str
    arrival_day: int | None
    cost: float | None
    feasible: bool
    why: str
    moves: list[Move] = field(default_factory=list)
    rest: dict | None = None  # for partial: {"key", "qty", "cost", "arrival_day"}


@dataclass
class Need:
    depot: str
    part: str
    position: Position
    daily_demand: float
    need_qty: int
    need_by: int
    options: list[Option]
    best: Option
    at_risk: bool
    feasible: list[Option]

    @property
    def next_best(self) -> Option | None:
        return self.feasible[1] if len(self.feasible) > 1 else None

    @property
    def saving(self) -> float:
        nb = self.next_best
        return (nb.cost - self.best.cost) if nb and not self.at_risk else 0.0


@dataclass(frozen=True)
class NeedSummary:
    short_lines: int
    at_risk: int
    excess_value: float


def rupees(x: float) -> str:
    """Indian digit grouping: 1234567 -> ₹12,34,567."""
    n = int(round(x))
    sign = "-" if n < 0 else ""
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return f"{sign}₹{s}"


def lakh(x: float) -> str:
    return f"₹{x / 1e5:.1f} lakh" if abs(x) >= 1e5 else rupees(x)


def days(n: int) -> str:
    return f"{n} day" if n == 1 else f"{n} days"


class Engine:
    def __init__(self, net: Network, settings: Settings | None = None, rules: list[Rule] | None = None):
        self.net = net
        self.s = settings or Settings()
        self.rules = list(rules or [])

    # ---- planner rules -------------------------------------------------
    def _rules(self, kind: str, part: str, depot: str | None = None):
        for r in self.rules:
            if r.type == kind and r.applies_to_part(part) and (depot is None or r.depot == depot):
                yield r

    def lane_allowed(self, part: str, frm: str, to: str, transit: int) -> bool:
        for r in self.rules:
            if not r.applies_to_part(part):
                continue
            if r.type == "no_transfer":
                return False
            if r.type == "same_region_only" and self.net.depot(frm).region != self.net.depot(to).region:
                return False
            if r.type == "max_transit_days" and transit > (r.days or 0):
                return False
        return True

    def is_priority(self, depot: str, part: str) -> bool:
        return any(True for _ in self._rules("priority", part, depot))

    # ---- core calculations ------------------------------------------------
    def lane(self, frm: str, to: str) -> tuple[int, float]:
        return self.net.lanes[(frm, to)]

    def position(self, depot: str, part: str) -> Position:
        st = self.net.stock[(depot, part)]
        p = self.net.part(part)
        usable = max(0.0, st.on_hand - st.reserved)
        doh = usable / st.daily_demand if st.daily_demand > 0 else math.inf
        min_days = p.lead_days + self.s.safety_days
        if st.daily_demand == 0:
            status = "none"
        elif doh < min_days:
            status = "short"
        elif doh > self.s.max_days:
            status = "excess"
        else:
            status = "ok"
        raw = math.floor(usable - self.s.max_days * st.daily_demand) if status == "excess" else 0
        keep = max([self.s.max_days] + [r.days for r in self._rules("keep_min_days", part, depot)])
        blocked = any(True for _ in self._rules("no_donate", part, depot))
        spare = max(0, math.floor(usable - keep * st.daily_demand)) if status == "excess" and not blocked else 0
        return Position(usable, doh, min_days, status, max(0, raw), spare)

    def evaluate(self, depot: str, part: str) -> Need | None:
        pos = self.position(depot, part)
        if pos.status != "short":
            return None
        p = self.net.part(part)
        demand = self.net.stock[(depot, part)].daily_demand
        need_by = max(1, math.floor(pos.doh))
        need = max(1, math.ceil(self.s.target_days * demand - pos.usable - 1e-9))
        opts: list[Option] = []

        po = self.net.open_pos.get((depot, part))
        if po:
            ok = po.arrival_day <= need_by and po.qty >= need
            if po.arrival_day > need_by:
                why = f"PO of {po.qty} lands {self._d(po.arrival_day)}, after stock-out"
            elif po.qty < need:
                why = f"Open PO covers only {po.qty} of {need}"
            else:
                why = f"Open PO of {po.qty} units lands {self._d(po.arrival_day)}"
            opts.append(Option("wait", "Wait for open PO", po.arrival_day, 0.0, ok, why))
        else:
            opts.append(Option("wait", "Wait", None, 0.0, False, "No open PO or transfer in transit"))

        candidates = []
        for d in self.net.depots:
            if d.name == depot:
                continue
            dp = self.position(d.name, part)
            if dp.raw_spare <= 0:
                continue
            t, c = self.lane(d.name, depot)
            candidates.append((d.name, dp, t, c))
        donors = [x for x in candidates if x[1].spare > 0 and self.lane_allowed(part, x[0], depot, x[2])]
        donors.sort(key=lambda x: (x[2], x[3], -x[1].spare))
        ruled = len(candidates) - len(donors)
        rnote = f" · {ruled} donor{'s' if ruled > 1 else ''} limited by planner rules" if ruled else ""

        left, moves = need, []
        for name, dp, t, c in [x for x in donors if x[2] <= need_by][:3]:
            if left <= 0:
                break
            q = min(left, dp.spare)
            dem = self.net.stock[(name, part)].daily_demand
            moves.append(Move(part, name, depot, q, t, q * c + self.s.handling_per_transfer,
                              q * p.unit_price, dp.doh, (dp.usable - q) / dem, dp.spare))
            left -= q
        tcost = sum(m.freight for m in moves)
        tarr = max((m.transit_days for m in moves), default=None)
        buy = Option("buy", "Buy normally", p.lead_days, need * (p.unit_price + p.normal_freight),
                     p.lead_days <= need_by, f"Supplier lead time {days(p.lead_days)}")
        exp = Option("expedite", "Expedite new order", p.express_days, need * (p.unit_price + p.express_freight),
                     p.express_days <= need_by, f"Express delivery {days(p.express_days)}")
        src = " + ".join(f"{m.from_depot} {m.qty}" for m in moves)

        if moves and left <= 0:
            split = len(moves) > 1
            opts.append(Option("split" if split else "transfer",
                               "Split transfer" if split else f"Transfer from {moves[0].from_depot}",
                               tarr, tcost, True, f"{src} · freight and handling{rnote}", moves))
        elif moves:
            got = need - left
            rests = []
            for o in (buy, exp):
                if o.feasible:
                    per = p.normal_freight if o.key == "buy" else p.express_freight
                    rests.append({"key": o.key, "qty": left, "cost": left * (p.unit_price + per), "arrival_day": o.arrival_day})
            rest = min(rests, key=lambda r: r["cost"], default=None)
            if rest:
                verb = "buy" if rest["key"] == "buy" else "expedite"
                opts.append(Option("partial", f"Transfer {got} + {verb} {left}", max(tarr, rest["arrival_day"]),
                                   tcost + rest["cost"], True, f"Only {got} spare in time ({src}){rnote}", moves, rest))
            else:
                opts.append(Option("partial", f"Transfer {got}", tarr, tcost, False,
                                   f"Covers only {got} of {need}; no purchase arrives in time", moves))
        else:
            if donors:
                why = f"Nearest spare stock ({donors[0][0]}) needs {days(donors[0][2])}"
            else:
                why = "No depot has spare stock above its maximum"
            opts.append(Option("transfer", "Transfer", donors[0][2] if donors else None, None, False, why + rnote))
        opts += [buy, exp]

        feasible = sorted([o for o in opts if o.feasible], key=lambda o: (o.cost, o.arrival_day))
        at_risk = not feasible
        if feasible:
            best = feasible[0]
        else:
            timed = [o for o in opts if o.arrival_day is not None and o.cost is not None and o.key != "wait"]
            best = min(timed, key=lambda o: o.arrival_day, default=exp)
        return Need(depot, part, pos, demand, need, need_by, opts, best, at_risk, feasible)

    def needs(self) -> list[Need]:
        out = [n for d in self.net.depots for p in self.net.parts if (n := self.evaluate(d.name, p.name))]
        return sorted(out, key=lambda n: (n.need_by, -n.saving))

    def excess_value(self) -> float:
        return sum(self.position(d.name, p.name).raw_spare * p.unit_price for d in self.net.depots for p in self.net.parts)

    def summary(self, needs: list[Need] | None = None) -> NeedSummary:
        rows = self.needs() if needs is None else needs
        return NeedSummary(
            short_lines=len(rows),
            at_risk=sum(need.at_risk for need in rows),
            excess_value=self.excess_value(),
        )

    def slow_movers(self) -> list[tuple[str, float]]:
        """Parts with stock but no demand at any depot, and the stock value."""
        out = []
        for p in self.net.parts:
            if all(self.net.stock[(d.name, p.name)].daily_demand == 0 for d in self.net.depots):
                val = sum(self.position(d.name, p.name).usable for d in self.net.depots) * p.unit_price
                if val > 0:
                    out.append((p.name, val))
        return out

    # ---- plain template explanation (fallback for the AI explainer) -------------
    def _d(self, offset: int) -> str:
        dt = self.net.day(offset)  # "%-d" is not portable to Windows
        return f"{dt.day} {dt.strftime('%b')}"

    def facts(self, n: Need, *, format_amount: Callable[[float], str] = rupees) -> dict:
        """Every value the explainer is allowed to mention, already formatted."""
        b, nb = n.best, n.next_best
        f = {
            "depot": n.depot, "part": n.part,
            "days_on_hand": f"{n.position.doh:.1f}", "minimum_days": str(n.position.min_days),
            "need_units": str(n.need_qty), "runs_out_on": self._d(n.need_by),
            "recommended": b.label, "recommended_cost": format_amount(b.cost or 0),
            "recommended_arrives": self._d(b.arrival_day) if b.arrival_day is not None else "n/a",
            "at_risk": n.at_risk,
            "other_options": [
                {"option": o.label, "feasible": o.feasible, "reason": o.why,
                 "cost": format_amount(o.cost) if o.cost is not None else "n/a",
                 "arrives": self._d(o.arrival_day) if o.arrival_day is not None else "n/a"}
                for o in n.options if o is not b],
        }
        if nb:
            f["next_best"] = nb.label
            f["saving_vs_next_best"] = format_amount(n.saving)
        if b.moves:
            f["moves"] = [{"from": m.from_depot, "units": str(m.qty), "transit_days": str(m.transit_days),
                           "donor_days_on_hand": str(round(m.donor_doh)), "donor_spare": str(m.donor_spare),
                           "donor_days_after": str(round(m.donor_doh_after))} for m in b.moves]
        if b.rest:
            f["remainder"] = {"action": b.rest["key"], "units": str(b.rest["qty"])}
        return f

    def explain(self, n: Need, *, format_amount: Callable[[float], str] = rupees) -> str:
        d, b, nb = n.depot, n.best, n.next_best
        cmp = f" against {format_amount(nb.cost)} for the next option ({nb.label.lower()}), saving {format_amount(n.saving)}" if nb else ""
        if n.at_risk:
            return (f"No option arrives before {d} runs out on {self._d(n.need_by)}. The fastest is "
                    f"{b.label.lower()}, arriving {self._d(b.arrival_day)}. Escalate and check customer orders at risk.")
        if b.key == "wait":
            return f"{b.why}, before {d} runs out on {self._d(n.need_by)}. No purchase or transfer is needed."
        if b.key == "transfer":
            m = b.moves[0]
            return (f"Transfer {m.qty} units from {m.from_depot}, which holds {round(m.donor_doh)} days of stock "
                    f"with {m.donor_spare} spare. They arrive {self._d(m.transit_days)}, before {d} runs out on "
                    f"{self._d(n.need_by)}. Freight and handling cost {format_amount(b.cost)}{cmp}. "
                    f"{m.from_depot} keeps {round(m.donor_doh_after)} days on hand.")
        if b.key == "split":
            parts = " and ".join(f"{m.qty} from {m.from_depot} ({days(m.transit_days)})" for m in b.moves)
            return (f"No single depot can spare {n.need_qty} units, so the move is split: {parts}. Everything "
                    f"arrives by {self._d(b.arrival_day)} for {format_amount(b.cost)}{cmp}.")
        if b.key == "partial":
            got = n.need_qty - b.rest["qty"]
            verb = "buy" if b.rest["key"] == "buy" else "expedite"
            return (f"Only {got} units can be spared in time ({', '.join(m.from_depot for m in b.moves)}). "
                    f"Transfer those and {verb} the remaining {b.rest['qty']}. Total {format_amount(b.cost)}{cmp}.")
        if b.key == "buy":
            return (f"A normal purchase arrives {self._d(b.arrival_day)}, before stock-out on {self._d(n.need_by)}, "
                    f"for {format_amount(b.cost)}{cmp}.")
        tr = next((o for o in n.options if o.key in ("transfer", "split", "partial")), None)
        return (f"Neither a transfer nor a normal purchase arrives before {self._d(n.need_by)}"
                f"{': ' + tr.why.lower() if tr else ''}. Expediting arrives {self._d(b.arrival_day)} "
                f"for {format_amount(b.cost)}{cmp}.")
