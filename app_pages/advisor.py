import json

import streamlit as st

from ita.ai.assistant import Assistant
from ita.ui import euro, warehouse_terms

context = st.session_state["_ita_context"]
state = st.session_state

st.caption(
    "Ask about a warehouse, part, weekly plan, or a what-if. The assistant reads "
    "facts from the engine and cannot approve or execute actions."
)
if context.llm:
    st.info("Connected AI is available. Try: ‘What if safety stock is 10 days?’ or ‘Which warehouses are short of Batten 20W?’")
else:
    st.info("Offline mode uses predefined responses. Try ‘Chennai LED driver 40W’ or ‘weekly plan’. Free-form what-if questions require connected AI.")

assistant = Assistant(context.engine, context.llm, format_amount=euro)
for message in state.chat:
    with st.chat_message(message["role"]):
        content = message["content"]
        st.markdown(warehouse_terms(content) if message["role"] == "assistant" else content)
        if message.get("trace"):
            with st.expander("Engine lookups", icon=":material/build:"):
                st.code(
                    "\n".join(
                        f"{tool['tool']}({warehouse_terms(json.dumps(tool['args'], ensure_ascii=False))})"
                        for tool in message["trace"]
                    ),
                    language="text",
                )

question = st.chat_input(
    "Ask about a warehouse, a part, the plan, or a what-if"
)
if question:
    history = [
        {"role": message["role"], "content": message["content"]}
        for message in state.chat
    ]
    with st.spinner("Checking the engine…"):
        try:
            answer, trace = assistant.ask(question, history)
        except Exception as error:
            answer = (
                f"The advisor request failed ({type(error).__name__}). "
                "Check the API settings or use offline mode."
            )
            trace = []
    state.chat += [
        {"role": "user", "content": question},
        {"role": "assistant", "content": answer, "trace": trace},
    ]
    st.rerun()
