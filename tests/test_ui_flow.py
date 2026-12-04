import pytest
from streamlit.testing.v1 import AppTest

from ita.engine import Engine, Settings
from ita.optimizer import summarize
from ita.sample_data import network
from ita.ui import (
    AppContext,
    current_decision,
    decision_fingerprint,
    record_decision,
)


NET = network()


def app_context(settings=None, rules=None):
    settings = settings or Settings()
    rules = rules or []
    engine = Engine(NET, settings, rules)
    needs = engine.needs()
    return AppContext(
        net=NET,
        source="sample",
        llm=None,
        settings=settings,
        rules=rules,
        engine=engine,
        needs=needs,
        plan=[],
        baseline=[],
        need_summary=engine.summary(needs),
        plan_totals=summarize([]),
        baseline_totals=summarize([]),
        depots=[depot.name for depot in NET.depots],
        parts=[part.name for part in NET.parts],
    )


def test_prior_decision_is_not_current_after_recommendation_basis_changes():
    original = app_context()
    need = original.engine.evaluate("Chennai", "LED driver 40W")
    fingerprint = decision_fingerprint(need, original)
    log = []
    record_decision(log, need, original, "Approved", need.best.label)

    changed = app_context(Settings(safety_days=8))
    changed_need = changed.engine.evaluate("Chennai", "LED driver 40W")
    changed_fingerprint = decision_fingerprint(changed_need, changed)

    assert current_decision(log, need.depot, need.part, fingerprint) is log[0]
    assert current_decision(log, need.depot, need.part, changed_fingerprint) is None


def test_at_risk_need_can_only_be_recorded_as_escalation():
    context = app_context()
    need = next(need for need in context.needs if need.at_risk)
    log = []

    with pytest.raises(ValueError, match="must be recorded as an escalation"):
        record_decision(log, need, context, "Approved", need.best.label)

    record_decision(log, need, context, "Escalated", need.best.label)
    assert log[0]["Decision"] == "Escalated"


def test_review_queue_shows_current_decisions_and_escalation(monkeypatch):
    monkeypatch.setenv("ITA_LLM", "offline")
    app = AppTest.from_file("../app.py", default_timeout=30).run()
    app.switch_page("app_pages/review_queue.py").run()
    assert not app.exception
    warehouse_filter = app.selectbox(key="review_depot_filter")
    assert warehouse_filter.label == "Warehouse"
    assert warehouse_filter.options[0] == "All warehouses"
    assert "Warehouse" in app.dataframe[0].value.columns
    assert "Not reviewed" in app.dataframe[0].value["Review"].values

    app.selectbox(key="review_risk_filter").select("At risk").run()
    assert any(button.label == "Record escalation" for button in app.button)
    assert not any(button.label.startswith("Approve:") for button in app.button)
    next(button for button in app.button if button.label == "Record escalation").click().run()
    assert not app.exception
    assert "Escalated" in app.dataframe[0].value["Review"].values


def test_demo_guidance_and_plan_explanation_in_offline_mode(monkeypatch):
    monkeypatch.setenv("ITA_LLM", "offline")
    app = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not app.exception
    assert any("sample walkthrough" in item.label.lower() for item in app.expander)
    app.switch_page("app_pages/weekly_plan.py").run()
    assert not app.exception
    assert any("allocates" in item.value and "separately" in item.value for item in app.info)
    app.switch_page("app_pages/advisor.py").run()
    assert not app.exception
    assert any("Offline mode" in item.value for item in app.info)


def test_frontend_displays_amounts_in_euros(monkeypatch):
    monkeypatch.setenv("ITA_LLM", "offline")
    app = AppTest.from_file("../app.py", default_timeout=30).run()
    assert any(slider.label == "Handling per transfer (€)" for slider in app.slider)
    assert app.metric[4].value.startswith("€")

    app.switch_page("app_pages/review_queue.py").run()
    app.selectbox(key="review_depot_filter").select("Chennai").run()
    shortage = app.selectbox(key="review_need_selection")
    shortage.select(next(label for label in shortage.options if "LED driver 40W" in label)).run()
    assert not app.exception
    assert "€2,958" in app.dataframe[1].value["Cost"].values
    assert any("€2,958" in message.value for message in app.info)
    next(button for button in app.button if button.label.startswith("Approve:")).click().run()

    app.switch_page("app_pages/activity.py").run()
    assert app.dataframe[1].value.iloc[0]["Cost"] == "€2,958"
    assert app.dataframe[1].value.iloc[0]["Warehouse"] == "Chennai"

    app.switch_page("app_pages/advisor.py").run()
    app.chat_input[0].set_value("Chennai LED driver 40W").run()
    assert not app.exception
    assert any("€2,958" in message.value for message in app.markdown)
    assert any('"warehouse": "Chennai"' in snippet.value for snippet in app.code)
