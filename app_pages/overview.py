import pandas as pd
import streamlit as st

from ita.ui import euro
from ita.ui import need_row

context = st.session_state["_ita_context"]
engine = context.engine

st.write(
    "Find stock shortages and decide whether to transfer, buy, expedite, or wait. "
    "Start with the review queue, then check the network-wide plan."
)
st.caption(
    f"Planning date: {context.net.plan_date:%d %b %Y} · Source: {context.source} · "
    "Decisions are saved in this session and can be downloaded from Activity."
)

with st.container(border=True):
    st.subheader("Start here")
    st.write(
        "1. **Review shortages:** start with the earliest stock-out and record a decision. "
        "Escalate cases where nothing arrives in time.\n\n"
        "2. **Check the weekly plan:** see how available stock is allocated across warehouses. "
        "Individual recommendations may differ because they are assessed separately."
    )
    st.page_link(
        "app_pages/review_queue.py",
        label="Start reviewing shortages",
        icon=":material/task_alt:",
    )

with st.expander("Try the sample walkthrough", icon=":material/play_circle:"):
    st.write(
        "With the supplied CSV sample data and default settings, open the review queue, "
        "choose Chennai and select LED driver 40W. Read the proposed transfer and compare "
        "its timing with the alternatives. Then open the weekly plan to see the network allocation. "
        "Finally, ask the advisor ‘Chennai LED driver 40W’ or ‘weekly plan’. "
        "Changing settings or rules can change the results."
    )
    st.caption(
        "Offline mode uses predefined responses; connected AI can answer broader questions. "
        "Approvals are recorded in this session and do not create orders."
    )

st.subheader("Network at a glance")

with st.container(horizontal=True):
    st.metric("Shortages", context.need_summary.short_lines, border=True, help="Warehouse and part combinations below their minimum stock level.")
    st.metric("At risk", context.need_summary.at_risk, border=True, help="Shortages with no option that arrives before stock-out.")
    st.metric("Excess stock value", euro(context.need_summary.excess_value), border=True, help="Value of stock above the maximum stock threshold.")
    st.metric(
        "Purchases avoided",
        euro(context.plan_totals.purchase_avoided),
        border=True,
        help="Value of purchases avoided by the proposed weekly transfers.",
    )
    st.metric("Plan net saving", euro(context.plan_totals.net), border=True, help="Purchase value avoided minus transfer freight and handling.")

if context.need_summary.at_risk:
    st.warning(
        f"{context.need_summary.at_risk} shortage(s) have no option that arrives before stock-out. "
        "Treat these as escalations, not routine approvals.",
        icon=":material/warning:",
    )
else:
    st.success("Every shortage has at least one feasible option.", icon=":material/check_circle:")

left, right = st.columns([3, 2])
with left:
    with st.container(border=True):
        st.subheader("Most urgent shortages")
        if context.needs:
            urgent = pd.DataFrame(
                [need_row(need, engine) for need in context.needs[:8]]
            )
            st.dataframe(
                urgent,
                hide_index=True,
                alt="The eight shortages with the earliest stock-out dates",
            )
        else:
            st.info("No warehouse is short with the current thresholds.")

with right:
    with st.container(border=True):
        st.subheader("Next steps")
        st.write(
            "Review one shortage at a time. The queue separates feasible "
            "recommendations from cases that need escalation."
        )
        st.page_link(
            "app_pages/review_queue.py",
            label="Open review queue",
            icon=":material/task_alt:",
        )
        st.write(
            "Once individual shortages are understood, review the network-wide "
            "transfer allocation."
        )
        st.page_link(
            "app_pages/weekly_plan.py",
            label="Review weekly plan",
            icon=":material/local_shipping:",
        )

st.caption("Planning settings in the sidebar apply only to this session.")
