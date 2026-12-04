"""Planted scenarios with known right answers, plus the AI layer's guardrails.
Run: pytest -q
"""
import pytest

from ita.ai.assistant import Assistant
from ita.ai.explainer import verify_numbers
from ita.ai.rules_agent import offline_parse
from ita.engine import Engine, rupees
from ita.optimizer import greedy, optimise
from ita.rules import Rule, validate
from ita.sample_data import network

NET = network()
DEPOTS = [d.name for d in NET.depots]
PARTS = [p.name for p in NET.parts]


@pytest.fixture
def eng():
    return Engine(NET)


@pytest.mark.parametrize("depot,part,expected", [
    ("Chennai", "LED driver 40W", "transfer"),       # S1 spare stock nearby
    ("Hyderabad", "Panel 2x2 36W", "partial"),       # S2 donor can spare only part
    ("Guwahati", "Downlight 12W", "expedite"),       # S3 spare only far away, too slow
    ("Lucknow", "Batten 20W", "wait"),               # S4 open PO lands before stock-out
    ("Indore", "Driver 12W", "buy"),                 # S5 freight exceeds the saving
    ("Jaipur", "Floodlight 100W", "split"),          # S6 two donors together
])
def test_planted_recommendations(eng, depot, part, expected):
    n = eng.evaluate(depot, part)
    assert n is not None and not n.at_risk
    assert n.best.key == expected


def test_chennai_numbers(eng):
    n = eng.evaluate("Chennai", "LED driver 40W")
    assert n.need_qty == 81 and n.need_by == 5
    assert n.best.moves[0].from_depot == "Pune" and rupees(n.best.cost) == "₹2,958"


def test_slow_mover_flagged(eng):
    assert [p for p, _ in eng.slow_movers()] == ["Street light 60W (old model)"]


def test_optimiser_serves_competing_depots(eng):
    plan = optimise(eng)
    got = lambda d: sum(m.qty for m in plan if m.part == "Batten 20W" and m.to_depot == d)
    for d in ("Goa", "Bengaluru"):
        assert got(d) >= eng.evaluate(d, "Batten 20W").need_qty
    greedy_got = sum(m.qty for m in greedy(eng) if m.part == "Batten 20W" and m.to_depot == "Bengaluru")
    assert greedy_got == 0  # nearest-first gives Mumbai's stock to Goa and leaves Bengaluru empty
    assert sum(m.net for m in plan) >= sum(m.net for m in greedy(eng))


def test_no_move_loses_money(eng):
    assert all(m.net > 0 for m in optimise(eng))


def test_rule_changes_recommendation():
    base = Engine(NET).evaluate("Chennai", "LED driver 40W").best.key
    ruled = Engine(NET, rules=[Rule(type="keep_min_days", depot="Pune", part="LED driver 40W", days=150)])
    assert base == "transfer" and ruled.evaluate("Chennai", "LED driver 40W").best.key != "transfer"


def test_no_donate_rule_removes_donor():
    eng = Engine(NET, rules=[Rule(type="no_donate", depot="Mumbai")])
    assert eng.position("Mumbai", "Batten 20W").spare == 0
    assert not any(m.from_depot == "Mumbai" for m in optimise(eng))


def test_validation_rejects_unknown_names():
    assert validate({"type": "no_donate", "depot": "Atlantis"}, DEPOTS, PARTS)[0] is None
    assert validate({"type": "keep_min_days", "depot": "Pune", "part": "Unobtainium"}, DEPOTS, PARTS)[0] is None
    assert validate({"type": "launch_rocket"}, DEPOTS, PARTS)[0] is None
    assert validate({"type": "max_transit_days", "days": 3}, DEPOTS, PARTS)[0] is not None


@pytest.mark.parametrize("text,kind", [
    ("Mumbai has a stock audit this week, don't move anything out of it.", "no_donate"),
    ("Keep Pune above 150 days of LED driver 40W, a customer project starts in January.", "keep_min_days"),
    ("Long-haul trucks are booked, so every transfer must arrive within 3 days.", "max_transit_days"),
    ("Hyderabad opens a showroom next week, serve Hyderabad first.", "priority"),
])
def test_offline_rule_parser(text, kind):
    out = offline_parse(text, DEPOTS, PARTS)
    assert [r.type for r in out.rules] == [kind]


def test_offline_parser_does_not_guess():
    out = offline_parse("Please be careful with the budget.", DEPOTS, PARTS)
    assert not out.rules and out.unmapped


def test_number_check(eng):
    facts = eng.facts(eng.evaluate("Chennai", "LED driver 40W"))
    assert verify_numbers("Transfer 81 units from Pune for ₹2,958; they arrive 4 Dec.", facts) == []
    assert verify_numbers("Transfer 81 units from Pune for ₹2,500.", facts) == ["2,500"]


def test_assistant_tools(eng):
    a = Assistant(eng, None)
    assert a.get_recommendation("chennai", "led driver")["recommended"] == "Transfer from Pune"
    wi = a.what_if(extra_rules=[{"type": "no_donate", "depot": "Pune", "part": "LED driver 40W"}])
    assert any(c["depot"] == "Chennai" for c in wi["changed_recommendations"])
    assert "Pune" in a.ask("What should Chennai do about LED driver 40W?")[0]
