"""Inventory Transfer Advisor Streamlit entry point."""
from __future__ import annotations

import streamlit as st

from ita.ui import build_context

st.set_page_config(
    page_title="Inventory transfer advisor",
    page_icon=":material/inventory_2:",
    layout="wide",
)

page = st.navigation(
    {
        "": [
            st.Page(
                "app_pages/overview.py",
                title="Overview",
                icon=":material/dashboard:",
                help="See network risk, the most urgent shortages, and this week's expected savings.",
                default=True,
            ),
            st.Page(
                "app_pages/review_queue.py",
                title="Review queue",
                icon=":material/task_alt:",
                help="Review each shortage, compare options, and record an approval or escalation.",
            ),
            st.Page(
                "app_pages/weekly_plan.py",
                title="Weekly plan",
                icon=":material/local_shipping:",
                help="Review the optimised transfers and compare them with the nearest-first baseline.",
            ),
        ],
        "Tools": [
            st.Page(
                "app_pages/planner_rules.py",
                title="Planner rules",
                icon=":material/tune:",
                help="Translate planner constraints into checked rules and review their impact.",
            ),
            st.Page(
                "app_pages/advisor.py",
                title="Ask the advisor",
                icon=":material/chat:",
                help="Ask questions or run what-if scenarios through deterministic engine tools.",
            ),
            st.Page(
                "app_pages/network.py",
                title="Network",
                icon=":material/lan:",
                help="Explore days on hand and slow-moving stock across warehouses and parts.",
            ),
            st.Page(
                "app_pages/activity.py",
                title="Activity",
                icon=":material/history:",
                help="Check the planted scenarios and export this session's decision log.",
            ),
        ],
    },
    position="top",
)

context = build_context()
st.session_state["_ita_context"] = context

st.sidebar.caption(f"Data: {context.source} · plan date {context.net.plan_date:%d %b %Y}")
st.sidebar.caption(
    f"AI layer: **{context.llm.provider} ({context.llm.model})**"
    if context.llm
    else "AI layer: **offline fallbacks**"
)

st.title(page.title, icon=page.icon)
page.run()
