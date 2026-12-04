import altair as alt
import pandas as pd
import streamlit as st

from ita.ai.explainer import explain
from ita.ui import current_decision, decision_fingerprint, euro, need_row, record_decision, warehouse_terms

context = st.session_state["_ita_context"]
engine = context.engine
state = st.session_state

st.caption(
    "Work from the earliest stock-out first. At-risk lines are escalation cases; "
    "they are never shown as routine approvals."
)

if not context.needs:
    st.info("No warehouse is short with the current thresholds.")
    st.stop()

depot_col, risk_col = st.columns(2)
with depot_col:
    selected_depot = st.selectbox(
        "Warehouse",
        ["All warehouses", *context.depots],
        key="review_depot_filter",
    )
with risk_col:
    selected_risk = st.selectbox(
        "Shortage type",
        ["All shortages", "At risk", "Feasible options"],
        key="review_risk_filter",
    )

filtered_needs = [
    need
    for need in context.needs
    if (selected_depot == "All warehouses" or need.depot == selected_depot)
    and (
        selected_risk == "All shortages"
        or (selected_risk == "At risk" and need.at_risk)
        or (selected_risk == "Feasible options" and not need.at_risk)
    )
]

if not filtered_needs:
    st.info("No shortages match these filters. Choose another warehouse or shortage type.")
    st.stop()

decisions = {
    (need.depot, need.part): current_decision(
        state.log, need.depot, need.part, decision_fingerprint(need, context)
    )
    for need in filtered_needs
}
queue = pd.DataFrame([
    {
        **need_row(need, engine),
        "Review": (
            decisions[(need.depot, need.part)]["Decision"]
            if decisions[(need.depot, need.part)] else "Not reviewed"
        ),
    }
    for need in filtered_needs
])
st.caption("Review status reflects decisions recorded for the current evaluation.")
st.dataframe(
    queue,
    hide_index=True,
    alt="Shortages ordered by stock-out date, with status and recommended action",
)

labels = [
    f"{need.depot} · {need.part} · runs out {engine._d(need.need_by)}"
    + (" · at risk" if need.at_risk else "")
    + (f" · {decisions[(need.depot, need.part)]['Decision']}" if decisions[(need.depot, need.part)] else " · not reviewed")
    for need in filtered_needs
]
selected_label = st.selectbox(
    "Select a shortage to review",
    labels,
    index=next((i for i, need in enumerate(filtered_needs) if not decisions[(need.depot, need.part)]), 0),
    key="review_need_selection",
)
need = filtered_needs[labels.index(selected_label)]

with st.container(border=True):
    st.subheader(f"{need.depot} · {need.part}")
    with st.container(horizontal=True):
        st.metric("Days on hand", f"{need.position.doh:.1f}", help="How long usable stock will last at average daily demand.")
        st.metric("Minimum days", need.position.min_days, help="Supplier lead time plus safety days.")
        st.metric("Units needed", need.need_qty, help="Units needed to reach the target stock coverage.")
        st.metric("Runs out", engine._d(need.need_by))
    st.caption(
        f"Usable stock: {need.position.usable:.0f} · "
        f"Demand: {need.daily_demand}/day · "
        f"Unit price: {euro(context.net.part(need.part).unit_price)}"
    )

fingerprint = decision_fingerprint(need, context)
explanation_key = (need.depot, need.part, fingerprint, "EUR")
if explanation_key not in state.expl:
    with st.spinner("Preparing recommendation explanation…"):
        state.expl[explanation_key] = explain(need, engine, context.llm, format_amount=euro)
explanation = state.expl[explanation_key]
st.subheader("Escalation candidate" if need.at_risk else "Recommended action")
st.write(need.best.label)
st.info(warehouse_terms(explanation.text))
st.caption(f"Explanation: {explanation.source}. {explanation.note}")

matching_moves = [
    move
    for move in context.plan
    if move.part == need.part and move.to_depot == need.depot
]
if need.best.key != "wait":
    st.info(
        "This recommendation evaluates this shortage on its own. The weekly plan "
        "allocates available stock across all shortages, so the source or quantity "
        "may differ when warehouses compete for the same stock. "
        "Weekly plan for this shortage: "
        + (
            " + ".join(f"{move.qty} from {move.from_depot}" for move in matching_moves)
            if matching_moves
            else "no transfer is included."
        )
    )

decision = current_decision(state.log, need.depot, need.part, fingerprint)
if decision:
    st.success(
        f"{decision['Decision']} recorded at {decision['Time']}: {decision['Action']}"
    )
elif need.at_risk:
    st.warning(
        "No option arrives before stock-out. The fastest option shown above is only an "
        "escalation candidate, not an approvable recommendation.",
        icon=":material/report:",
    )
    if st.button("Record escalation", icon=":material/notification_important:"):
        record_decision(state.log, need, context, "Escalated", need.best.label)
        st.rerun()
else:
    feasible_alternatives = [
        option for option in need.feasible if option is not need.best
    ]
    primary, secondary = st.columns([1, 2])
    if primary.button(
        f"Approve: {need.best.label}",
        type="primary",
        icon=":material/check_circle:",
    ):
        record_decision(state.log, need, context, "Approved", need.best.label)
        st.rerun()
    if feasible_alternatives:
        with secondary:
            alternative_col, override_col = st.columns([3, 1])
            alternative_index = alternative_col.selectbox(
                "Alternative",
                range(len(feasible_alternatives)),
                format_func=lambda index: (
                    f"{feasible_alternatives[index].label} · "
                    f"{euro(feasible_alternatives[index].cost or 0)}"
                ),
                key="review_alternative",
            )
            if override_col.button("Override"):
                option = feasible_alternatives[alternative_index]
                record_decision(
                    state.log,
                    need,
                    context,
                    "Overridden",
                    option.label,
                    option.cost,
                )
                st.rerun()

st.subheader("Compare all options")
option_rows = [
    {
        "Option": option.label,
        "Arrives": (
            engine._d(option.arrival_day)
            if option.arrival_day is not None
            else "—"
        ),
        "Day": option.arrival_day,
        "Meets stock-out date": "Yes" if option.feasible else "No",
        "Cost": euro(option.cost) if option.cost is not None else "—",
        "Verdict": (
            "Escalation candidate"
            if need.at_risk and option is need.best
            else "Recommended"
            if option is need.best
            else "Feasible alternative"
            if option.feasible
            else "Misses date"
            if option.arrival_day is not None
            else "Not possible"
        ),
        "Why": warehouse_terms(option.why),
    }
    for option in need.options
]
options = pd.DataFrame(option_rows)
chart_data = options.dropna(subset=["Day"]).copy()
if not chart_data.empty:
    chart_data["Recommended"] = chart_data["Option"].eq(need.best.label)
    bars = alt.Chart(chart_data).mark_bar(height=18).encode(
        x=alt.X("Day:Q", title="Days from plan date"),
        y=alt.Y("Option:N", sort=None, title=None),
        color=alt.condition(
            "datum.Recommended",
            alt.value("#0F766E"),
            alt.value("#94A3B8"),
        ),
        tooltip=["Option", "Arrives", "Cost", "Meets stock-out date"],
    )
    stockout = (
        alt.Chart(pd.DataFrame({"Day": [need.need_by]}))
        .mark_rule(color="#B42318", strokeDash=[5, 4], size=2)
        .encode(x="Day:Q")
    )
    st.altair_chart(
        bars + stockout,
        width="stretch",
        alt="Arrival timing for each option compared with the stock-out date",
    )
    st.caption("Dashed line: stock-out date. Teal bar: engine-selected option.")
else:
    st.info("No timed option is available for this shortage.")

st.dataframe(
    options.drop(columns=["Day"]),
    hide_index=True,
    alt="Costs, timing, feasibility, and reasons for each replenishment option",
)

