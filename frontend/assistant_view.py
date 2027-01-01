"""Session-local, independent engineering requests through the unified API."""
import json

import requests
import streamlit as st

URL = "http://127.0.0.1:8000/assist"
LABELS = {"ask": "FT17 specifications", "compare": "Revision comparison",
          "evidence": "Source evidence", "review": "Note review",
          "clarify": "More detail needed", "unsupported": "Outside scope"}
EXAMPLES = {
    "Specification": "What is the current FT17 Base gap?",
    "Revision changes": "Compare PX21 Sport from C to B",
    "Source evidence": "RX42 both variants current polymer grade",
    "Note conflict": "Review notes:\nReleased drawing specifies 3 mm.\nSpecification requires 4 mm.",
}
REASONS = {
    "multiple_claims": "Multiple claims need verification. Model skipped.",
    "order_disagreement": "Source order changed the selection. No suggestion made.",
    "both_withheld": "Neither pass selected a source.",
    "same_source": "Both passes suggested the same line. Verify it against the original.",
    "inference_failed": "Model check incomplete. Check Ollama and the local Qwen model.",
}


def request_assistance(question):
    try:
        response = requests.post(URL, json={"question": question}, timeout=(4, 255))
        if response.status_code != 503:
            response.raise_for_status()
        data = response.json()
        if (data["action"] not in LABELS or not isinstance(data["steps"], list)
                or (response.status_code == 503 and data["action"] != "review")):
            raise ValueError
        executed = data["action"] not in ("clarify", "unsupported")
        if (data["executed"] is not executed
                or data["steps"] != (["route", data["action"]] if executed else ["route"])
                or not isinstance(data["trace_id"], str) or not data["trace_id"]
                or (executed and not isinstance(data["result"], dict))
                or (not executed and (data["result"] is not None or not data["reason"]))):
            raise ValueError
        return data
    except requests.Timeout:
        return {"error": "Request timed out. Check the API before resubmitting."}
    except (requests.RequestException, ValueError, TypeError, KeyError):
        return {"error": "Cannot read the assistant response. Check /assist on port 8000."}


def cite(row):
    st.caption(f"{row['requirement_id']} · {row['source']} · line {row['line']} · {row['status']}")
    st.text(row["text"])


def render_changes(result):
    if result["action"] != "compare":
        st.warning(result["reason"])
        return
    a, b = result["before"], result["after"]
    st.markdown(f"**{result['product']} {result['variant'].title()} · {a} → {b}**")
    changed = [item for item in result["items"] if item["changed"]]
    same = [item for item in result["items"] if not item["changed"]]
    st.caption(f"{len(changed)} of {len(result['items'])} properties changed · "
               f"{len(same)} unchanged")
    st.caption(f"Change = revision {b} minus revision {a}. Values include specified tolerances.")
    if changed:
        property_table(changed, a, b)
    if same:
        with st.expander(f"Unchanged properties ({len(same)})"):
            property_table(same, a, b)
    for group, label in ((changed, "changed"), (same, "unchanged")):
        if group:
            with st.expander(f"Source lines for {label} properties"):
                for item in group:
                    st.markdown(f"**{item['property']}**")
                    for side, rev in (("before", a), ("after", b)):
                        st.caption(f"Revision {rev}")
                        cite(item[side])


def property_table(items, a, b):
    table = [f"| Property | Rev {a} | Rev {b} | Change |", "|---|---|---|---|"]
    for item in items:
        unit = " " + item["unit"] if item["unit"] else ""
        values = []
        for key in ("before", "after"):
            row = item[key]
            tol = " ± " + row["tolerance"] if row["tolerance"] is not None else ""
            values.append(row["value"] + tol + unit)
        delta = item["delta"] + unit if item["delta"] is not None else "Changed"
        if not item["changed"]:
            delta = "Unchanged"
        if item["tolerance_changed"]:
            delta += " · tolerance changed"
        table.append(f"| {item['property']} | {values[0]} | {values[1]} | {delta} |")
    st.markdown("\n".join(table))


def render_result(action, result):
    if action == "compare":
        render_changes(result)
    elif action == "ask":
        if result["action"] in ("answer", "compare"):
            st.text(result["answer"])
            with st.expander("Source requirements"):
                for row in result["evidence"]:
                    cite(row)
        else:
            st.info(result["answer"])
    elif action == "evidence":
        if result["status"] != "evidence":
            st.warning(result["reason"])
            return
        for row in result["evidence"]:
            cite(row)
    elif action == "review":
        st.warning("Human verification required. " + REASONS.get(result["reason"], "Check the original record."))
        candidate = result.get("candidate") or {}
        for source in result["sources"]:
            if candidate.get("line") == source["line"]:
                st.caption("Suggested line for verification")
            st.text(f"{source['line']}. {source['text']}")


def render_turn(question, data, index):
    with st.chat_message("user"):
        st.text(question)
    with st.chat_message("assistant"):
        if "error" in data:
            st.error(data["error"])
            return
        action = data["action"]
        st.caption(f"{LABELS[action]}  ·  {data['elapsed_ms']} ms")
        if data["executed"]:
            render_result(action, data["result"])
        else:
            st.info(data["reason"])
            if action == "clarify":
                st.caption("Resubmit the complete question, including the variant and revision.")
        with st.expander("Execution details"):
            st.text(" → ".join(data["steps"]))
            st.caption("Trace ID " + data["trace_id"])
            if action != "review" and "\n" not in question and not question.lower().startswith("review"):
                st.download_button("Download result", json.dumps(dict(question=question, **data),
                                   indent=2, ensure_ascii=False), mime="application/json",
                                   file_name=f"engineering-{data['trace_id']}.json",
                                   key=f"download-{index}-{data['trace_id']}")


def show_assistant():
    history = st.session_state.setdefault("assist_history", [])
    st.caption("ENGINEERING KNOWLEDGE ASSISTANT  /  LOCAL")
    if not history:
        st.title("Ask about a specification")
    else:
        st.subheader("Engineering requests")
    st.write("Include the product, variant and revision in each request. Questions are independent.")
    with st.sidebar:
        st.caption("Up to six requests are kept in this session, including note text.")
        if st.button("Clear conversation", disabled=not history):
            history.clear()
            st.rerun()
    selected = st.session_state.pop("assist_example", None)
    if not history and not selected:
        st.caption("Run an example")
        for (label, example), col in zip(EXAMPLES.items(), st.columns(2) + st.columns(2)):
            with col.container(border=True):
                st.markdown(f"**{label}**")
                st.text(example)
                st.button("Run example", key="run_" + label, use_container_width=True,
                          on_click=st.session_state.update, args=({"assist_example": example},))
    with st.sidebar.expander("Supported question formats"):
        for example in EXAMPLES.values():
            st.text(example)
        st.caption("For reviews, put each statement on its own line with Shift+Enter. "
                   "Use fictional notes only. Reviews may call local Ollama.")
    text = st.chat_input("Ask a complete question about FT17, PX21 or RX42", max_chars=4096)
    question = (selected or text or "").strip()
    if question:
        with st.spinner("Checking the engineering request…"):
            history.append((question, request_assistance(question)))
        del history[:-6]
        st.rerun()
    for index, (question, data) in enumerate(history):
        try:
            render_turn(question, data, index)
        except (KeyError, TypeError, ValueError, AttributeError):
            st.error("Unexpected result format. Check that the API and UI versions match.")
