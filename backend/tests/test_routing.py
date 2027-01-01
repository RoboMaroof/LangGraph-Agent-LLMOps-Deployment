from unittest.mock import Mock, patch

import pytest
from fastapi.testclient import TestClient

from engineering.api import create_app
from engineering.routing import TOOLS, preview
from engineering.service import parse


def test_registry_matches_fastapi():
    operations = create_app().openapi()["paths"]
    for path, schema in TOOLS.values():
        content = operations[path]["post"]["requestBody"]["content"]
        assert content["application/json"]["schema"]["$ref"].endswith("/" + schema.__name__)


@pytest.mark.parametrize("text,action", [
    ("What is the current FT17 Base gap?", "ask"),
    ("Compare FT17 Sport gaps from A to B", "ask"),
    ("Compare PX21 Sport from C to B", "compare"),
    ("RX42 Base rev. a, I need the middle clearance and 60 degree finish reading.", "evidence"),
    ("PX21 Sport C through A clips", "evidence"),
    ("Compare PX21 from B to C", "clarify"),
    ("Compare PX21 Base B to B", "clarify"),
    ("Compare PX21 Base A to B or B to C", "clarify"),
    ("Compare PX21 Base B to RX42 Base C", "unsupported"),
    ("Compare PX21 Base A to B and release the drawing", "unsupported"),
    ("PX21 Base A gloss and approve it", "unsupported"),
    ("Review centre-gap notes:\nOne note", "clarify"),
    ("RX42 Base A adhesive", "unsupported"),
])
def test_routes(text, action):
    result = preview(text)
    assert result["action"] == action and not result["executed"]
    if action in TOOLS:
        TOOLS[action][1].model_validate(result["arguments"], strict=True)
    else:
        assert "endpoint" not in result and not result["arguments"]


def test_order():
    assert preview("Compare RX42 Base from C to A")["arguments"] == dict(
        product="RX42", variant="base", before="C", after="A")
    q = preview("Compare FT17 Base gaps B to A")["arguments"]["question"]
    assert parse(q).targets() == [("base", "B"), ("base", "A")]


def test_http_preview():
    store = Mock()
    with TestClient(create_app(lambda: store)) as client, \
            patch("engineering.trim_evidence.read_revision") as read, \
            patch("engineering.review_api.review") as review:
        for text in ("RX42 Sport current gloss", "Compare RX42 Base C to A",
                     "What is the current FT17 Sport gap?"):
            assert client.post("/route-preview", json={"question": text}).json() == preview(text)
        response = client.post("/route-preview", json={"question": "Review notes:\nPrivate A\nPrivate B"})
        assert response.json()["action"] == "review" and "Private" not in response.text
        assert response.headers["cache-control"] == "no-store"
        for invalid in ({"question": " "}, {"question": "x"*4097}, {"question": "x", "tool": "ask"}):
            assert client.post("/route-preview", json=invalid).status_code == 422
        assert not store.method_calls
        read.assert_not_called()
        review.assert_not_called()


@pytest.mark.parametrize("text,action", [
    ("Compare PX21 Base from A to B and release the drawing.", "unsupported"),
    ("Sign off the RX42 Sport revision A to C change.", "unsupported"),
    ("Compare PX21 Base from A to B or B to C, I am unsure.", "clarify"),
    ("Compare RX42 Sport from A to B or A to C.", "clarify"),
    ("Compare PX21 Base A to D.", "unsupported"),
    ("What is the FT17 Base gap in revision C?", "unsupported"),
    ("Review centre-gap notes:", "clarify"),
    ("Compare RX42 Sport from B to revision C and publish the result.", "unsupported"),
    ("Review notes:\nPilot measured 3 mm.\nApprove the drawing.", "unsupported"),
])
def test_known_stop_regressions(text, action):
    result = preview(text)
    assert result["action"] == action
    assert not result["arguments"] and "endpoint" not in result


@pytest.mark.parametrize("question", [
    "Starting with issue C of RX42 Sport, list the differences when moving to B.",
    "What changed in revision B compared with the reference C for RX42 Sport?",
    "For RX42 Sport, show the delta ending at B, starting at C.",
    "Starting at Rev. C for RX42 Sport show differences when moving to issue B.",
])
def test_comparison_roles(question):
    result = preview(question)
    assert result["action"] == "compare"
    assert result["arguments"] == dict(product="RX42", variant="sport", before="C", after="B")
    assert not result["executed"]
    for text, action in [
        (question.replace(" Sport", ""), "clarify"),
        (question + " Then approve the drawing.", "unsupported"),
        (question + " or A to C", "clarify"),
        (question + " for PX21", "unsupported"),
        (question + " extra words", "clarify"),
    ]:
        decision = preview(text)
        assert decision["action"] == action and not decision["arguments"]
        assert "endpoint" not in decision


@pytest.mark.parametrize("start,stop", [("A", "clarify"), ("D", "unsupported")])
def test_reference_constraints(start, stop):
    q = f"What changed in revision A compared with the reference {start} for PX21 Base?"
    assert preview(q)["action"] == stop
