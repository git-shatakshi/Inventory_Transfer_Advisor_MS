"""Shared Streamlit state and data-loading helpers."""
from __future__ import annotations

import hashlib
import json
import re
import tomllib
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import streamlit as st

from . import sample_data
from .ai import get_llm
from .ai.llm import LLM
from .data import load_csv, load_snowflake
from .engine import Engine, Move, Need, NeedSummary, Network, Settings
from .optimizer import PlanSummary, greedy, optimise, summarize
from .rules import Rule

ROOT = Path(__file__).resolve().parent.parent
CFG = tomllib.loads((ROOT / "config" / "settings.toml").read_text(encoding="utf-8"))


def warehouse_terms(text: str) -> str:
    """Use frontend terminology in text produced by the engine or AI."""
    names = {
        "depot": "warehouse",
        "depots": "warehouses",
        "Depot": "Warehouse",
        "Depots": "Warehouses",
        "DEPOT": "WAREHOUSE",
        "DEPOTS": "WAREHOUSES",
    }
    return re.sub(r"\b(?:[Dd]epots?|DEPOTS?)\b", lambda match: names[match[0]], text)


def euro(amount: float) -> str:
    rounded = round(amount)
    sign = "-" if rounded < 0 else ""
    return f"{sign}€{abs(rounded):,}"


@dataclass
class AppContext:
    net: Network
    source: str
    llm: LLM | None
    settings: Settings
    rules: list[Rule]
    engine: Engine
    needs: list[Need]
    plan: list[Move]
    baseline: list[Move]
    need_summary: NeedSummary
    plan_totals: PlanSummary
    baseline_totals: PlanSummary
    depots: list[str]
    parts: list[str]


@st.cache_resource
def load_network() -> tuple[Network, str]:
    plan_date = datetime.strptime(CFG["plan"]["plan_date"], "%Y-%m-%d").date()
    if CFG["data"]["source"] == "snowflake":
        return load_snowflake(CFG["snowflake"], plan_date), "Snowflake"
    folder = ROOT / CFG["data"]["csv_dir"]
    if not (folder / "stock.csv").exists():
        sample_data.write(folder)
    return load_csv(folder, plan_date), f"CSV ({CFG['data']['csv_dir']}/)"


@st.cache_resource
def load_llm() -> LLM | None:
    return get_llm()


def build_context() -> AppContext:
    state = st.session_state
    state.setdefault("rules", [])
    state.setdefault("log", [])
    state.setdefault("chat", [])
    state.setdefault("expl", {})
    state.setdefault("proposal", None)
    state.setdefault("effect", "")

    thresholds = CFG["thresholds"]
    with st.sidebar:
        st.subheader("Planning settings")
        st.caption("Adjust these for this session, then select Apply thresholds.")
        with st.form("planning_settings"):
            st.slider(
                "Safety days",
                0,
                21,
                int(thresholds["safety_days"]),
                key="threshold_safety_days",
                help="Extra days of stock added to the supplier lead time to determine the minimum.",
            )
            st.slider(
                "Target days after a refill",
                20,
                75,
                int(thresholds["target_days"]),
                key="threshold_target_days",
                help="The stock coverage a refill aims to restore.",
            )
            st.slider(
                "Maximum days before excess",
                50,
                150,
                int(thresholds["max_days"]),
                step=5,
                key="threshold_max_days",
                help="Stock above this coverage can be considered for transfer, subject to rules.",
            )
            st.slider(
                "Handling per transfer (€)",
                0,
                5000,
                int(thresholds["handling_per_transfer"]),
                step=250,
                key="threshold_handling",
                help="Fixed cost added to each transfer's freight.",
            )
            applied = st.form_submit_button("Apply thresholds", type="primary")
        if applied:
            st.caption("Thresholds applied to this session.")
        if st.button("Refresh source data", icon=":material/refresh:", width="stretch"):
            load_network.clear()
            st.rerun()

    settings = Settings(
        safety_days=int(state.get("threshold_safety_days", thresholds["safety_days"])),
        target_days=int(state.get("threshold_target_days", thresholds["target_days"])),
        max_days=int(state.get("threshold_max_days", thresholds["max_days"])),
        handling_per_transfer=float(
            state.get("threshold_handling", thresholds["handling_per_transfer"])
        ),
    )
    net, source = load_network()
    llm = load_llm()
    depots = [depot.name for depot in net.depots]
    parts = [part.name for part in net.parts]
    rules = state.rules
    engine = Engine(net, settings, rules)
    needs = engine.needs()
    plan = optimise(engine)
    baseline = greedy(engine)
    need_summary = engine.summary(needs)
    return AppContext(
        net=net,
        source=source,
        llm=llm,
        settings=settings,
        rules=rules,
        engine=engine,
        needs=needs,
        plan=plan,
        baseline=baseline,
        need_summary=need_summary,
        plan_totals=summarize(plan),
        baseline_totals=summarize(baseline),
        depots=depots,
        parts=parts,
    )


def decision_fingerprint(need: Need, context: AppContext) -> str:
    payload = {
        "plan_date": context.net.plan_date.isoformat(),
        "settings": asdict(context.settings),
        "rules": [rule.model_dump(mode="json") for rule in context.rules],
        "facts": context.engine.facts(need),
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def current_decision(
    log: list[dict], depot: str, part: str, fingerprint: str
) -> dict | None:
    return next(
        (
            entry
            for entry in log
            if entry.get("Depot") == depot
            and entry.get("Part") == part
            and entry.get("_context") == fingerprint
        ),
        None,
    )


def record_decision(
    log: list[dict],
    need: Need,
    context: AppContext,
    decision: str,
    action: str,
    cost: float | None = None,
) -> None:
    if need.at_risk and decision != "Escalated":
        raise ValueError("An at-risk need must be recorded as an escalation.")
    if not need.at_risk and decision == "Escalated":
        raise ValueError("Only an at-risk need can be recorded as an escalation.")
    log.insert(
        0,
        {
            "Time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "Depot": need.depot,
            "Part": need.part,
            "Decision": decision,
            "Action": action,
            "Cost": euro(
                cost if cost is not None else need.best.cost or 0
            ),
            "_context": decision_fingerprint(need, context),
        },
    )


def need_row(need: Need, engine: Engine) -> dict:
    return {
        "Warehouse": need.depot,
        "Part": need.part,
        "Days left": round(need.position.doh, 1),
        "Need": need.need_qty,
        "Runs out": engine._d(need.need_by),
        "Status": "At risk" if need.at_risk else "Needs review",
        "Recommendation": need.best.label,
        "Saving": euro(need.saving) if need.saving else "—",
    }
