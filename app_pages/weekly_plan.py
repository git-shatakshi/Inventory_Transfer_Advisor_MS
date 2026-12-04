import pandas as pd
import streamlit as st

from ita.engine import days
from ita.ui import euro

context = st.session_state["_ita_context"]

optimised_saving = context.plan_totals.net
greedy_saving = context.baseline_totals.net

st.caption(
    "The optimiser allocates spare stock across receivers. Every move shown "
    "arrives by the receiver's stock-out date and has positive net saving."
)
st.info(
    "The review queue evaluates each shortage separately. This plan allocates "
    "shared stock across the network, so it may choose different sources or quantities. "
    "Check both views before recording a decision; recording a decision does not execute a transfer."
)

metric_cols = st.columns(3)
metric_cols[0].metric("Optimised moves", context.plan_totals.moves, border=True)
metric_cols[1].metric("Optimised net saving", euro(optimised_saving), border=True)
metric_cols[2].metric(
    "Gain over nearest-first",
    euro(optimised_saving - greedy_saving),
    border=True,
)

with st.container(border=True):
    st.subheader("Recommended transfer plan")
    if context.plan_totals.moves:
        plan = pd.DataFrame(
            [
                {
                    "Part": move.part,
                    "From": move.from_depot,
                    "To": move.to_depot,
                    "Quantity": move.qty,
                    "Transit": days(move.transit_days),
                    "Freight": euro(move.freight),
                    "Purchase avoided": euro(move.purchase_avoided),
                    "Net saving": euro(move.net),
                }
                for move in context.plan
            ]
        )
        st.dataframe(
            plan,
            hide_index=True,
            alt="Optimised transfers between warehouses with quantity, cost, and net saving",
        )
    else:
        st.info("No transfer currently pays for its freight and handling.")

with st.expander("How the optimiser compares", icon=":material/insights:"):
    st.write(
        "The min-cost-flow optimiser solves across all warehouses at once. "
        "Nearest-first is a baseline that assigns stock to the closest receiver "
        "before considering the whole network."
    )
    comparison = pd.DataFrame(
        [
            {
                "Method": "Network optimiser",
                "Moves": context.plan_totals.moves,
                "Net saving": euro(optimised_saving),
            },
            {
                "Method": "Nearest-first baseline",
                "Moves": context.baseline_totals.moves,
                "Net saving": euro(greedy_saving),
            },
        ]
    )
    st.dataframe(
        comparison,
        hide_index=True,
        alt="Network optimiser compared with the nearest-first baseline",
    )
