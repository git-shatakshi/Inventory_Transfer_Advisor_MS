import streamlit as st

from ita.ai.rules_agent import interpret
from ita.engine import Engine
from ita.optimizer import optimise, summarize
from ita.ui import euro, warehouse_terms

EXAMPLES = [
    "Mumbai has a stock audit this week, don't move anything out of it.",
    "Keep Pune above 150 days of LED driver 40W, a large customer project starts in January.",
    "Long-haul trucks are booked, so every transfer must arrive within 3 days.",
    "Hyderabad opens a new showroom next week, serve Hyderabad first.",
]

context = st.session_state["_ita_context"]
state = st.session_state

st.caption(
    "Turn written constraints into checked rules. Nothing affects the plan "
    "until you confirm the rules below."
)

st.subheader("Add a planner constraint")


def use_example() -> None:
    state.rule_text = state.rule_example


st.pills(
    "Examples",
    EXAMPLES,
    selection_mode="single",
    key="rule_example",
    on_change=use_example,
    label_visibility="collapsed",
)

text = st.text_area(
    "Instructions for this planning cycle",
    key="rule_text",
    height=100,
    placeholder="For example: do not move stock out of Mumbai during its audit.",
)
if st.button(
    "Interpret instructions",
    type="primary",
    icon=":material/translate:",
    disabled=not text.strip(),
):
    with st.spinner("Checking the instruction…"):
        try:
            state.proposal = interpret(
                text, context.depots, context.parts, context.llm
            )
        except Exception as error:
            st.error(
                f"The rules service failed ({type(error).__name__}). "
                "Try again or select offline mode."
            )

proposal = state.proposal
if proposal:
    st.subheader("Confirm proposed rules")
    st.caption(f"Interpreted by: {proposal.source}")
    selected_rules = [
        st.checkbox(
            f"{rule.describe()} · _{warehouse_terms(rule.reason)}_",
            value=True,
            key=f"proposed_rule_{index}",
        )
        for index, rule in enumerate(proposal.rules)
    ]
    for raw, reason in proposal.rejected:
        st.warning(warehouse_terms(f"Not usable: {raw} ({reason})"))
    for instruction, reason in proposal.unmapped:
        st.warning(f"Not mapped: “{instruction}” ({warehouse_terms(reason)})")

    apply_col, discard_col = st.columns([1, 1])
    if apply_col.button(
        "Apply checked rules",
        type="primary",
        disabled=not proposal.rules or not any(selected_rules),
    ):
        before_totals = context.plan_totals
        before_needs = {
            (need.depot, need.part): need.best.label for need in context.needs
        }
        state.rules = state.rules + [
            rule for rule, keep in zip(proposal.rules, selected_rules) if keep
        ]
        updated_engine = Engine(context.net, context.settings, state.rules)
        updated_plan = optimise(updated_engine)
        updated_totals = summarize(updated_plan)
        updated_needs = {
            (need.depot, need.part): need.best.label
            for need in updated_engine.needs()
        }
        changed = [
            key
            for key, label in updated_needs.items()
            if key in before_needs and before_needs[key] != label
        ]
        state.effect = (
            f"Plan: {before_totals.moves} → {updated_totals.moves} moves, net saving "
            f"{euro(before_totals.net)} → {euro(updated_totals.net)}. "
            + (
                "Recommendations changed for: "
                + "; ".join(
                    f"{depot} · {part} now “{updated_needs[(depot, part)]}”"
                    for depot, part in changed[:4]
                )
                + "."
                if changed
                else "No single-need recommendation changed."
            )
        )
        state.proposal = None
        st.rerun()
    if discard_col.button("Discard proposal"):
        state.proposal = None
        st.rerun()

if state.effect:
    st.info(state.effect)

st.subheader("Active rules")
if not state.rules:
    st.caption("No active rules. Recommendations use the data and sidebar thresholds.")
else:
    for index, rule in enumerate(state.rules):
        rule_col, remove_col = st.columns([6, 1])
        rule_col.write(f"{rule.describe()} · _{warehouse_terms(rule.reason)}_")
        if remove_col.button("Remove", key=f"remove_rule_{index}"):
            state.rules = [
                existing
                for rule_index, existing in enumerate(state.rules)
                if rule_index != index
            ]
            state.effect = ""
            st.rerun()
