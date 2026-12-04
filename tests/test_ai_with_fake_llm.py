"""AI layer code paths, tested with a scripted fake LLM (no API key needed)."""
import json
from types import SimpleNamespace as NS

from ita.ai.assistant import Assistant
from ita.ai.explainer import explain
from ita.ai.llm import LLM
from ita.ai.rules_agent import interpret
from ita.engine import Engine
from ita.sample_data import network

NET = network()
DEPOTS = [d.name for d in NET.depots]
PARTS = [p.name for p in NET.parts]


def fake_llm(*replies):
    """Each reply is a message the fake model returns, in order."""
    queue = list(replies)
    seen = []

    def create(**kwargs):
        seen.append(kwargs)
        return NS(choices=[NS(message=queue.pop(0))])

    client = NS(chat=NS(completions=NS(create=create)))
    return LLM(client, "fake-model", "Fake LLM"), seen


def msg(content=None, tool_calls=None):
    return NS(content=content, tool_calls=tool_calls)


def call(id_, name, args):
    return NS(id=id_, function=NS(name=name, arguments=json.dumps(args)))


def test_rules_agent_validates_llm_output():
    out = {"rules": [{"type": "no_donate", "depot": "Mumbai", "part": None, "reason": "audit"},
                     {"type": "no_donate", "depot": "Atlantis", "part": None, "reason": "made up"}],
           "unmapped": [{"text": "be nice to suppliers", "reason": "no rule type"}]}
    llm, seen = fake_llm(msg(json.dumps(out)))
    res = interpret("Mumbai audit; Atlantis too; be nice to suppliers", DEPOTS, PARTS, llm)
    assert [r.depot for r in res.rules] == ["Mumbai"]
    assert res.rejected and "Atlantis" in res.rejected[0][1]
    assert res.unmapped and seen[0]["response_format"] == {"type": "json_object"}


def test_explainer_keeps_good_text_and_rejects_invented_numbers():
    eng = Engine(NET)
    n = eng.evaluate("Chennai", "LED driver 40W")
    good, _ = fake_llm(msg("Transfer 81 units from Pune; they arrive 4 Dec for ₹2,958, well before Chennai runs out on 6 Dec."))
    assert explain(n, eng, good).source == "Fake LLM"
    bad, _ = fake_llm(msg("Transfer 81 units from Pune for about ₹3,000, saving roughly 96%."))
    e = explain(n, eng, bad)
    assert e.source == "template" and "number check" in e.note


def test_assistant_calls_engine_tools():
    llm, seen = fake_llm(
        msg(tool_calls=[call("c1", "what_if", {"extra_rules": [{"type": "no_donate", "depot": "Pune", "part": "LED driver 40W"}]})]),
        msg("If Pune can't give LED drivers, Chennai's recommendation changes."))
    answer, trace = Assistant(Engine(NET), llm).ask("What if Pune can't give LED drivers?")
    assert trace[0]["tool"] == "what_if" and "Chennai" in answer
    tool_msg = seen[1]["messages"][-1]
    assert tool_msg["role"] == "tool" and "Chennai" in tool_msg["content"]
