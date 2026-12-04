import pandas as pd
import streamlit as st

from ita.ui import euro

context = st.session_state["_ita_context"]
engine = context.engine

st.caption(
    "Each cell shows rounded days on hand and an explicit status label, so "
    "meaning does not depend on color alone."
)

part_names = [part.name for part in context.net.parts]
selected_part = st.selectbox("Part", ["All parts", *part_names], key="network_part")
parts = context.net.parts if selected_part == "All parts" else [context.net.part(selected_part)]

rows = []
for depot in context.net.depots:
    row = {"Warehouse": depot.name}
    for part in parts:
        position = engine.position(depot.name, part.name)
        if position.status == "none":
            value = "No demand"
        else:
            label = {
                "short": "Short",
                "ok": "Healthy",
                "excess": "Excess",
            }[position.status]
            value = f"{position.doh:.0f} days · {label}"
        row[part.short] = value
    rows.append(row)

network = pd.DataFrame(rows)
st.dataframe(
    network,
    hide_index=True,
    height=650,
    alt="Days on hand and stock status by warehouse and part",
)
st.caption("Short = below supplier lead time plus safety days · Excess = above the configured maximum.")

slow_movers = engine.slow_movers()
if slow_movers:
    st.subheader("Slow-moving stock")
    st.dataframe(
        pd.DataFrame(
            [{"Part": name, "Stock value": euro(value)} for name, value in slow_movers]
        ),
        hide_index=True,
        alt="Parts with stock but no demand at any warehouse",
    )
else:
    st.caption("No slow-moving stock is flagged.")
