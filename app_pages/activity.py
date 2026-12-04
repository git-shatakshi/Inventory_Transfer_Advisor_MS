import pandas as pd
import streamlit as st

from ita.engine import Engine
from ita.optimizer import optimise, quantity_delivered_to

WORD = {
    "transfer": "Transfer",
    "split": "Split transfer",
    "partial": "Part transfer",
    "buy": "Buy",
    "expedite": "Expedite",
    "wait": "Wait",
}

context = st.session_state["_ita_context"]

st.caption(
    "Sample-scenario checks are illustrative. The full automated suite runs with "
    "`pytest -q`; decisions shown here are stored only in this browser session."
)

cases = [
    ("Chennai", "LED driver 40W", "transfer"),
    ("Hyderabad", "Panel 2x2 36W", "partial"),
    ("Guwahati", "Downlight 12W", "expedite"),
    ("Lucknow", "Batten 20W", "wait"),
    ("Indore", "Driver 12W", "buy"),
    ("Jaipur", "Floodlight 100W", "split"),
]
reference = Engine(context.net)
test_rows = []
for depot, part, expected in cases:
    need = reference.evaluate(depot, part)
    recommendation = need.best.key if need else "not short"
    test_rows.append(
        {
            "Scenario": f"{depot} · {part}",
            "Expected": WORD[expected],
            "Advisor": WORD.get(recommendation, recommendation),
            "Result": "Pass" if recommendation == expected else "Fail",
        }
    )

network_plan = optimise(reference)
both_served = all(
    quantity_delivered_to(network_plan, "Batten 20W", depot)
    >= reference.evaluate(depot, "Batten 20W").need_qty
    for depot in ("Goa", "Bengaluru")
)
test_rows.append(
    {
        "Scenario": "Goa and Bengaluru compete for Mumbai",
        "Expected": "Both served",
        "Advisor": "Both served" if both_served else "One served",
        "Result": "Pass" if both_served else "Fail",
    }
)
slow_movers = [name for name, _ in reference.slow_movers()]
test_rows.append(
    {
        "Scenario": "Old street light, no demand",
        "Expected": "Flag slow-moving",
        "Advisor": "Flagged" if slow_movers else "—",
        "Result": "Pass" if slow_movers else "Fail",
    }
)

st.subheader("Planted scenarios")
st.dataframe(
    pd.DataFrame(test_rows),
    hide_index=True,
    alt="Live results for the advisor's planted sample scenarios",
)

st.subheader("Decision log")
if st.session_state.log:
    log = pd.DataFrame(st.session_state.log).drop(columns=["_context"], errors="ignore")
    log = log.rename(columns={"Depot": "Warehouse"})
    st.dataframe(
        log,
        hide_index=True,
        alt="Approvals, overrides, and escalations recorded in this session",
    )
    st.download_button(
        "Download decision log",
        log.to_csv(index=False).encode("utf-8"),
        "decision_log.csv",
        "text/csv",
        icon=":material/download:",
    )
else:
    st.caption("No approvals, overrides, or escalations have been recorded.")
