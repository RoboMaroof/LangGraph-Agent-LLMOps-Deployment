"""Streamlit view for the local FT17 pilot."""
import json
import requests
import streamlit as st

from assistant_view import show_assistant

st.set_page_config(page_title="Engineering Knowledge Assistant", layout="centered")
with st.sidebar:
    st.caption("ENGINEERING  /  EXTERIOR TRIM")
    mode = st.radio("Workspace", ["Assistant", "Check specifications", "Review notes",
                                  "Compare revisions", "Find evidence"])
    st.divider()
    st.markdown("**Specification library**")
    st.caption("FT17 · Base and Sport · A, B")
    st.caption("PX21 and RX42 · Base and Sport · A, B, C")
    st.info("Fictional specifications. Verify against released records before use.")

if mode == "Assistant":
    show_assistant()
    st.stop()

st.title("Engineering Knowledge Assistant")
if mode == "Find evidence":
    st.subheader("Find trim requirements")
    st.caption("Trim v2 · Fictional data · Read-only source lookup")
    st.write("Enter product, variant, revision and fields in that order.")
    st.caption("PX21 or RX42 · Base, Sport or both variants · A, B, C or current")
    st.caption("Fields include centre gap, outboard gap, colour, texture, polymer grade, "
               "rib thickness, clip count and gloss. Use up to six scope and field combinations.")
    examples = ["RX42 Base rev A, centre gap and gloss", "PX21 Sport C through A clips",
                "RX42 both variants current polymer grade"]
    example = st.selectbox("Example", examples)
    question = st.text_input("Evidence request", value=example, max_chars=512,
                             key="trim_query_" + str(examples.index(example))).strip()
    if st.button("Find evidence", type="primary", disabled=not question):
        st.session_state.pop("trim_lookup", None)
        try:
            response = requests.post("http://127.0.0.1:8000/trim-evidence",
                                     json={"question": question}, timeout=10)
            response.raise_for_status()
            st.session_state["trim_lookup"] = (question, response.json())
        except (requests.RequestException, ValueError):
            st.error("Evidence lookup failed. Check the API and retry.")
            st.stop()
    saved = st.session_state.get("trim_lookup")
    if not saved or saved[0] != question:
        st.stop()
    report = saved[1]
    if report["status"] != "evidence":
        st.warning(report["reason"])
        st.stop()
    st.caption(f"{len(report['evidence'])} source lines in request order")
    for row in report["evidence"]:
        st.markdown(f"**{row['product']} {row['variant'].title()} · Revision {row['revision']}**"
                    f" · {row['status']}")
        st.write(row["text"])
        st.caption(f"{row['requirement_id']} · {row['source']} · line {row['line']}")
    st.download_button("Download evidence", json.dumps(dict(question=question, **report),
                       indent=2, ensure_ascii=False), file_name="trim-evidence.json",
                       mime="application/json")
    st.stop()

if mode == "Compare revisions":
    st.subheader("Compare trim revisions")
    st.caption("Trim v2 · Full specification comparison · Fictional evaluation data")
    left, right = st.columns(2)
    product = left.selectbox("Product", ["PX21", "RX42"])
    variant = right.selectbox("Variant", ["base", "sport"])
    before = left.selectbox("From revision", ["A", "B", "C"], index=1)
    after = right.selectbox("To revision", ["A", "B", "C"], index=2)
    scope = dict(product=product, variant=variant, before=before, after=after)
    if before == after:
        st.info("Choose two different revisions.")
        st.stop()
    if st.button("Compare revisions", type="primary"):
        st.session_state.pop("trim_report", None)
        try:
            response = requests.post("http://127.0.0.1:8000/compare-revisions",
                                     json=scope, timeout=10)
            response.raise_for_status()
            st.session_state.trim_report = response.json()
        except (requests.RequestException, ValueError):
            st.error("Comparison unavailable. Check the API and retry.")
            st.stop()
    report = st.session_state.get("trim_report")
    if not report or any(report.get(k) != v for k, v in scope.items()):
        st.stop()
    if report["action"] != "compare":
        st.warning("Review required. " + report["reason"])
        st.stop()
    st.subheader(f"{product} {variant.title()} · {before} → {after}")
    st.write(f"{report['changed_count']} of {len(report['items'])} properties changed")
    show_all = st.checkbox("Include unchanged properties")

    def display_value(item, side):
        evidence = item[side]
        value = evidence["value"]
        if evidence["tolerance"] is not None:
            value += " ± " + evidence["tolerance"]
        return (value + " " + (item["unit"] or "")).strip()

    visible = [row for row in report["items"] if show_all or row["changed"]]
    if visible:
        rows = [f"| Property | Rev {before} | Rev {after} | Change |", "|---|---|---|---|"]
        for row in visible:
            change = (row["delta"] or "Changed") if row["changed"] else "Unchanged"
            if row["tolerance_changed"]:
                change += " · tolerance changed"
            rows.append(f"| {row['property']} | {display_value(row, 'before')} | "
                        f"{display_value(row, 'after')} | {change} |")
        st.markdown("\n".join(rows))
        st.caption("Numeric change = destination minus starting value, in the displayed unit.")
        for row in visible:
            with st.expander(row["property"] + " · source requirements"):
                for side in ("before", "after"):
                    src = row[side]
                    st.caption(f"{src['requirement_id']} · {src['source']} · line {src['line']} · {src['status']}")
                    st.write(src["text"])
    else:
        st.info("All properties are unchanged.")
    st.download_button("Download full comparison", json.dumps(report, indent=2, ensure_ascii=False),
                       file_name=f"{product}-{variant}-{before}-to-{after}.json", mime="application/json")
    st.stop()

if mode == "Review notes":
    st.subheader("Review centre-gap notes")
    st.write("Use independent statements about one assembly at one point in time. "
             "Leave out timelines. These notes stay separate from the FT17 index.")
    samples = {
        "Drawing and observations": """The pilot assembly measured 2.9 mm at the centre datum.
The signed production drawing specifies a nominal centre gap of 3.2 mm.
A 3.6 mm centre gap is under discussion for the next programme.""",
        "Competing requirements": """Released drawing TR-21 specifies a centre gap of 3.2 mm.
Released specification TS-08 requires a centre gap of 3.8 mm for the same assembly.""",
        "My notes": "",
    }
    sample = st.selectbox("Starting point", list(samples))
    raw = st.text_area("One statement per line", value=samples[sample], height=150, key=sample)
    lines = raw.splitlines()
    if st.button("Review notes", type="primary"):
        if not 2 <= len(lines) <= 12 or any(not s.strip() or len(s) > 300 for s in lines):
            st.warning("Enter 2–12 nonempty lines of up to 300 characters each.")
            st.stop()
        try:
            with st.spinner("Screening the notes and checking source order when needed…"):
                response = requests.post("http://127.0.0.1:8000/review-notes",
                                         json={"lines": lines}, timeout=255)
                if response.status_code != 503:
                    response.raise_for_status()
                data = response.json()
                reason = data["reason"]
        except (requests.RequestException, ValueError, KeyError, TypeError):
            st.error("Review unavailable. Check the engineering API and retry.")
            st.stop()
        st.warning("Human review required. Verify the release in the authoritative record.")
        messages = {
            "multiple_claims": "Several lines contain release or requirement wording. "
                               "Check them together. Model skipped.",
            "order_disagreement": "The two orders gave different decisions. No line highlighted.",
            "both_withheld": "Neither pass selected a source. Verify the notes manually.",
            "same_source": "Both orders selected the same source. Check the suggested line.",
            "inference_failed": "Model check incomplete. Check Ollama and the Qwen model.",
        }
        st.write(messages[reason])
        for item in data["sources"]:
            number = item["line"]
            if data["candidate"] and number == data["candidate"]["line"]:
                st.markdown("**Suggested source for verification**")
            st.text(f"{number}. {item['text']}")
        with st.expander("Review details"):
            st.caption("Lines with release or requirement wording")
            st.text(str(data["flagged_lines"]))
            for check in data["checks"]:
                choice = f"source {check['source']}" if check["source"] else "withheld"
                st.text(f"Order {check['order']} → {choice} ({check['elapsed_ms']} ms)")
            st.caption("Trace ID " + data["trace_id"])
    st.stop()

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
