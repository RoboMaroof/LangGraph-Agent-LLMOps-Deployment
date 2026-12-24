"""Streamlit view for the local FT17 pilot."""
import requests
import streamlit as st

st.set_page_config(page_title="Engineering Knowledge Assistant", layout="centered")
st.caption("EXTERIOR TRIM   /   FT17   ·   FICTIONAL SPECIFICATIONS")
st.title("Engineering Knowledge Assistant")
examples = {
    "Revision change": "How did the base gap change from revision A to revision B?",
    "Variant comparison": "Compare current sport and base gaps.",
    "Missing variant": "What is the current nominal gap?",
    "Missing property": "Which polymer grade is specified for base revision B?",
}
st.caption("Try a question or enter your own about the Base and Sport specifications.")


def select_example(text):
    st.session_state.question = text
    st.session_state.pop("last_result", None)


if "question" not in st.session_state:
    select_example(next(iter(examples.values())))
for col, (label, text) in zip(st.columns(4), examples.items()):
    col.button(label, on_click=select_example, args=(text,))

with st.form("ask"):
    q = st.text_input("Your question", max_chars=500, key="question")
    submit = st.form_submit_button("Check specifications", type="primary")
if submit:
    st.session_state.pop("last_result", None)
    if not q.strip():
        st.warning("Enter a question first.")
    else:
        try:
            with st.spinner("Checking FT17 requirements…"):
                response = requests.post("http://127.0.0.1:8000/ask",
                                         json={"question": q.strip()}, timeout=60)
                response.raise_for_status()
                st.session_state.last_result = (q.strip(), response.json())
        except requests.HTTPError as exc:
            st.error(f"API returned HTTP {exc.response.status_code}. Check /ask in /docs.")
        except (requests.RequestException, ValueError):
            st.error("Could not read the engineering API response. Check port 8000.")

if "last_result" in st.session_state:
    submitted, result = st.session_state.last_result
    st.caption("Result for “" + submitted + "”")
    comparison = result.get("comparison")
    if comparison:
        st.subheader("Revision comparison" if comparison["kind"] == "revisions"
                     else "Variant comparison")
        rows = comparison["items"]
        if comparison["unit"] == "mm":
            cols = st.columns(3 if comparison["delta"] is not None else 2)
            for col, row in zip(cols, rows):
                col.metric(f"{row['variant'].title()} · Rev {row['revision']}",
                           f"{row['value']} mm")
                col.caption(f"± {row['tolerance']} mm · {row['requirement_id']}")
            if comparison["delta"] is not None:
                cols[2].metric("Gap change", comparison["delta"] + " mm")
                cols[2].caption("Tolerance " + comparison["tolerance_change"])
        else:
            st.text(result["answer"])
    elif result["action"] in ("clarify", "review", "abstain"):
        st.info(result["answer"])
    else:
        st.text(result["answer"])
    if result["evidence"]:
        st.markdown("**Source requirements**")
    for item in result["evidence"]:
        label = f"{item['requirement_id']} · {item['source']} · line {item['line']}"
        with st.expander(label):
            st.write(item["text"])
            st.caption(item["status"].title())
    if "graph_retrieval" in result:
        n = result["graph_searches"]
        label = "search" if n == 1 else "searches"
        with st.expander(f"LangGraph workflow · {n} {label} · {result['elapsed_ms']} ms"):
            st.caption("Execution path")
            st.write(" → ".join(result["steps"][:-1]))
            st.markdown("**Decision** · " + result["action"].title())
            if n == 0:
                st.caption("Skipped embedding and retrieval.")
            else:
                st.caption("Retrieved candidates in search order")
                for i, batch in enumerate(result["graph_retrieval"], 1):
                    target = batch["variant"].title() + " · " + batch["period"]
                    st.write(f"{i}. {target}")
                    st.code("  ·  ".join(batch["candidates"]) or "No candidates", language=None)
            st.caption("Parsed request")
            st.json(result["intent"])
            if "node_timings" in result:
                st.caption("Node timings in execution order")
                for step, span in zip(result["steps"][:-1], result["node_timings"]):
                    st.text(f"{step:<28} {span['ms']:9.4f} ms")
                st.caption("Graph time includes orchestration. Lock wait is separate.")
                st.caption(f"Lock wait · {result['lock_wait_ms']:.3f} ms")
                st.caption("Trace ID")
                st.code(result["trace_id"], language=None)
            else:
                st.caption("Time covers graph execution inside the service.")
    else:
        with st.expander(f"Retrieval details · {result['elapsed_ms']} ms in service"):
            st.json({k: result[k] for k in ["intent", "searches", "elapsed_ms"]})
st.caption("Local BGE retrieval · Qdrant · Rule-based FT17 comparisons")
