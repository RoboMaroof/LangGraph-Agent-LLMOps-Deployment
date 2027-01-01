"""Run via docker exec -i inside the running UI container from /srv."""
from unittest.mock import patch

import requests
from streamlit.testing.v1 import AppTest

cases = [
    ("What is the current FT17 Base gap?", "ask", ["4.0 mm", "FT17-base-B-01"]),
    ("Compare PX21 Sport from C to B", "compare",
     ["C → B", "+0.5 mm", "PX21-sport-C-01", "PX21-sport-B-01"]),
    ("RX42 both variants current polymer grade", "evidence",
     ["RX42-base-C-04", "RX-22", "RX42-sport-C-04", "RX-23"]),
    ("Compare PX21 from B to C", "clarify", []),
    ("Compare PX21 Base A to B and approve it", "unsupported", []),
    ("Review notes:\nReleased drawing specifies 3 mm.\nSpecification requires 4 mm.",
     "review", ["Human verification required", "Model skipped", "3 mm", "4 mm"]),
]

post = requests.post
responses = []


def observe(url, **kwargs):
    assert url == "http://127.0.0.1:8000/assist"
    assert kwargs["json"] == {"question": cases[len(responses)][0]}
    response = post(url, **kwargs)
    assert response.status_code == 200, response.status_code
    data = response.json()
    assert response.headers["X-Trace-ID"] == data["trace_id"]
    responses.append(data)
    return response


with patch("requests.post", side_effect=observe):
    app = AppTest.from_file("engineering.py", default_timeout=60).run()
    for i, (question, action, expected) in enumerate(cases, 1):
        app.chat_input[0].set_value(question).run()
        assert not app.exception and not app.error, (action, app.exception, app.error)
        assert len(responses) == i and len(app.chat_message) == 2 * i
        data = responses[-1]
        assert data["action"] == action
        executed = action not in ("clarify", "unsupported")
        assert data["executed"] is executed
        assert data["steps"] == (["route", action] if executed else ["route"])
        turn = app.chat_message[-1]
        visible = "\n".join(str(e.value) for kind in
                            ("text", "caption", "markdown", "warning", "info")
                            for e in turn.get(kind))
        if not executed:
            assert data["result"] is None and data["reason"] in visible
        for value in [*expected, data["trace_id"], " → ".join(data["steps"])]:
            assert value in visible, (action, value)
        if action == "compare":
            assert visible.index(expected[2]) < visible.index(expected[3])
        if action == "review":
            assert not turn.get("download_button")
        print("PASS", action, data["trace_id"])
    next(b for b in app.button if b.label == "Clear conversation").click().run()
    assert not app.chat_message and len(responses) == len(cases)
    print("PASS cleared history without resubmission")

# Check direction against the fictional drawings, independent of the API calculation.
for start, end, first, last, delta in (("A", "C", "2.5", "3.5", "+1.0"),
                                       ("C", "A", "3.5", "2.5", "-1.0")):
    question = f"Compare RX42 Base from {start} to {end}"
    app.chat_input[0].set_value(question).run()
    assert not app.exception and not app.error
    turn = app.chat_message[-1]
    tables = "\n".join(m.value for m in turn.get("markdown"))
    assert f"| Rev {start} | Rev {end} |" in tables
    assert f"| Centre clearance | {first} ± 0.4 mm | {last} ± 0.4 mm | {delta} mm |" in tables
    assert "| Colour | grey | grey | Unchanged |" in tables
    cites = [c.value for c in turn.get("caption") if c.value.startswith("RX42-base-")]
    for suffix, line in (("01", 3), ("03", 5)):
        for rev in (start, end):
            ref = f"RX42-base-{rev}"
            assert any(c.startswith(f"{ref}-{suffix} · {ref}.txt · line {line} ·") for c in cites)
    print("PASS", question, delta, "mm and unchanged colour with source lines")
