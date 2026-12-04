"""Weekly network rebalancing.

optimise(): per part, a max-saving transportation problem solved as min-cost flow
(donors with spare -> short depots), honouring arrival dates and planner rules.
Moves whose freight + handling exceed the purchase they avoid are dropped and the
flow is re-solved. greedy(): nearest-donor-first baseline, shown for comparison.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from .engine import Engine, Move

PRIORITY_BONUS = 0.25  # extra weight per unit for priority depots (ranking only, not reported savings)


@dataclass(frozen=True)
class PlanSummary:
    moves: int
    purchase_avoided: float
    freight: float
    net: float


def summarize(plan: list[Move]) -> PlanSummary:
    return PlanSummary(
        moves=len(plan),
        purchase_avoided=sum(move.purchase_avoided for move in plan),
        freight=sum(move.freight for move in plan),
        net=sum(move.net for move in plan),
    )


def quantity_delivered_to(plan: list[Move], part: str, receiver: str) -> int:
    return sum(
        move.qty
        for move in plan
        if move.part == part and move.to_depot == receiver
    )


def _min_cost_flow(n: int, edges: list[tuple[int, int, float, float]], s: int, t: int) -> list[float]:
    """Successive shortest paths (SPFA). Stops when no negative-cost path remains,
    i.e. maximises total gain when gains are passed as negative costs.
    Returns the flow on each input edge, in input order."""
    graph: list[list[int]] = [[] for _ in range(n)]
    to, cap, cost, flow = [], [], [], []
    for u, v, c, w in edges:
        for a, b, cc, ww in ((u, v, c, w), (v, u, 0.0, -w)):
            graph[a].append(len(to))
            to.append(b); cap.append(cc); cost.append(ww); flow.append(0.0)
    for _ in range(1000):
        dist = [float("inf")] * n
        prev = [-1] * n
        inq = [False] * n
        dist[s] = 0.0
        q = deque([s])
        while q:
            u = q.popleft()
            inq[u] = False
            for e in graph[u]:
                if cap[e] - flow[e] > 1e-9 and dist[u] + cost[e] < dist[to[e]] - 1e-9:
                    dist[to[e]] = dist[u] + cost[e]
                    prev[to[e]] = e
                    if not inq[to[e]]:
                        inq[to[e]] = True
                        q.append(to[e])
        if prev[t] < 0 or dist[t] >= -1e-9:
            break
        f, v = float("inf"), t
        while v != s:
            e = prev[v]
            f = min(f, cap[e] - flow[e])
            v = to[e ^ 1]
        v = t
        while v != s:
            e = prev[v]
            flow[e] += f
            flow[e ^ 1] -= f
            v = to[e ^ 1]
    return [flow[2 * i] for i in range(len(edges))]


def _receivers(eng: Engine, part: str):
    return [n for d in eng.net.depots if (n := eng.evaluate(d.name, part)) and n.best.key != "wait"]


def optimise(eng: Engine) -> list[Move]:
    out: list[Move] = []
    h = eng.s.handling_per_transfer
    for p in eng.net.parts:
        recv = _receivers(eng, p.name)
        donors = [(d.name, sp) for d in eng.net.depots if (sp := eng.position(d.name, p.name).spare) > 0]
        if not recv or not donors:
            continue
        banned: set[tuple[str, str]] = set()
        for _ in range(8):
            nd, nr = len(donors), len(recv)
            S, T = 0, nd + nr + 1
            edges, lanes = [], []
            edges += [(S, 1 + a, float(sp), 0.0) for a, (_, sp) in enumerate(donors)]
            edges += [(1 + nd + b, T, float(r.need_qty), 0.0) for b, r in enumerate(recv)]
            for a, (dn, _) in enumerate(donors):
                for b, r in enumerate(recv):
                    if dn == r.depot or (dn, r.depot) in banned:
                        continue
                    t, c = eng.lane(dn, r.depot)
                    if t > r.need_by or not eng.lane_allowed(p.name, dn, r.depot, t):
                        continue
                    gain = p.unit_price - c + (p.unit_price * PRIORITY_BONUS if eng.is_priority(r.depot, p.name) else 0)
                    lanes.append((len(edges), dn, r.depot, t, c))
                    edges.append((1 + a, 1 + nd + b, 1e12, -gain))
            flows = _min_cost_flow(T + 1, edges, S, T)
            cur, dropped = [], False
            for idx, dn, rn, t, c in lanes:
                q = int(round(flows[idx]))
                if q <= 0:
                    continue
                m = Move(p.name, dn, rn, q, t, q * c + h, q * p.unit_price)
                if m.net <= 0:
                    banned.add((dn, rn))
                    dropped = True
                cur.append(m)
            if not dropped:
                out += cur
                break
    return sorted(out, key=lambda m: -m.net)


def greedy(eng: Engine) -> list[Move]:
    out: list[Move] = []
    h = eng.s.handling_per_transfer
    for p in eng.net.parts:
        pool = {d.name: eng.position(d.name, p.name).spare for d in eng.net.depots}
        recv = sorted(_receivers(eng, p.name), key=lambda r: (not eng.is_priority(r.depot, p.name), r.need_by))
        for r in recv:
            left = r.need_qty
            cands = []
            for dn, sp in pool.items():
                if dn == r.depot or sp <= 0:
                    continue
                t, c = eng.lane(dn, r.depot)
                if t <= r.need_by and eng.lane_allowed(p.name, dn, r.depot, t):
                    cands.append((t, -sp, dn, c))
            for t, _, dn, c in sorted(cands):
                if left <= 0:
                    break
                q = min(left, pool[dn])
                m = Move(p.name, dn, r.depot, q, t, q * c + h, q * p.unit_price)
                if m.net <= 0:
                    continue
                pool[dn] -= q
                left -= q
                out.append(m)
    return sorted(out, key=lambda m: -m.net)
