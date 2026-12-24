import requests
import streamlit as st

st.set_page_config(page_title="Engineering Knowledge Assistant", layout="centered")
st.caption("FT17   /   EXTERIOR TRIM   ·   FICTIONAL SPECIFICATIONS")
st.title("Engineering Knowledge Assistant")
st.write("Check a nominal gap, compare finishes or find the requirements behind a change.")
sample = st.selectbox("Example question", [
    "How did the base gap change from revision A to revision B?",
    "Compare current sport and base gaps.",
    "What is the current nominal gap?",
    "Which polymer grade is specified for base revision B?",
])
with st.form("ask"):
    q = st.text_input("Your question", value=sample, max_chars=500, key=sample)
    submit = st.form_submit_button("Check specifications", type="primary")
if submit and q.strip():
    try:
        with st.spinner("Checking FT17 requirements…"):
            response = requests.post("http://127.0.0.1:8000/ask", json={"question": q}, timeout=60)
            response.raise_for_status()
            result = response.json()
    except requests.RequestException:
        st.error("Cannot reach the engineering API. Check the server and /docs on port 8000.")
        st.stop()
    st.subheader(result["action"].title())
    st.text(result["answer"])
    for item in result["evidence"]:
        with st.expander(item["requirement_id"], expanded=True):
            st.write(item["text"])
            st.caption(f"{item['source']} · line {item['line']} · {item['status']}")
    with st.expander("How this answer was produced"):
        st.json({k: result[k] for k in ["intent", "searches", "elapsed_ms"]})
st.caption("Local BGE retrieval · Qdrant · Rule-based FT17 comparisons")
