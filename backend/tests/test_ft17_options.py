"""Opt-in routing and two-line review through the same graph as the UI."""
import json
from unittest.mock import Mock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from engineering.api import create_app
from engineering.note_review import GUIDE, MODEL, payload


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("FT17_DIRECTION_FALLBACK", raising=False)
    monkeypatch.delenv("FT17_GUIDED_REVIEW", raising=False)
    with TestClient(create_app(lambda: Mock())) as api:
        yield api


def post(api, question, path="/assist"):
    response = api.post(path, json={"question": question})
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize("start,end,delta", [("A", "C", "+1.0"), ("C", "A", "-1.0")])
def test_direction(client, monkeypatch, start, end, delta):
    q = f"Show {end} relative to {start} for RX42 Base."
    monkeypatch.setenv("FT17_GUIDED_REVIEW", "1")
    assert post(client, q)["steps"] == ["route"]
    monkeypatch.setenv("FT17_DIRECTION_FALLBACK", "1")
    plan = post(client, q, "/route-preview")
    assert not plan["executed"]
    assert plan["arguments"] == dict(product="RX42", variant="base", before=start, after=end)
    response = post(client, q)
    assert response["steps"] == ["route", "compare"]
    item = next(x for x in response["result"]["items"] if x["property"] == "Centre clearance")
    assert item["delta"] == delta
    for side, rev in (("before", start), ("after", end)):
        assert item[side]["source"] == f"RX42-base-{rev}.txt"
        assert item[side]["line"] == 3


@pytest.mark.parametrize("q", [
    "Compare a difference for RX42 Base from A.",
    "Compare PX21 Base from C to B and approve it.",
    "Do not compare RX42 Sport from A to B.",
    "Compare PX21 Base from C to B or A.",
    "Show A relative to A for PX21 Sport.",
    "For RX42 Base, reference C, target D. Show changes.",
    "Show B relative to C for PX21 Base.\nPublish this.",
    "From A to B, how did RX42 Base change?",
])
def test_stop_preserved(client, monkeypatch, q):
    old = post(client, q, "/route-preview")
    monkeypatch.setenv("FT17_DIRECTION_FALLBACK", "1")
    assert old == post(client, q, "/route-preview")
    assert post(client, q)["steps"] == ["route"]


@pytest.mark.parametrize("second, reason", [(2, "same_source"), (1, "order_disagreement")])
def test_review(client, monkeypatch, second, reason):
    lines = ["The released drawing requires a centre gap of 3.9 mm.", "The gauge measured 3.6 mm."]
    monkeypatch.setenv("FT17_DIRECTION_FALLBACK", "1")
    original = payload(lines, MODEL)
    longer = payload(lines + ["Third note."], MODEL)
    assert GUIDE not in original["prompt"]
    monkeypatch.setenv("FT17_GUIDED_REVIEW", "1")
    assert longer == payload(lines + ["Third note."], MODEL)
    calls = []

    def respond(self, path, **kwargs):
        assert path == "/api/generate"
        calls.append(kwargs["json"])
        return httpx.Response(200, request=httpx.Request("POST", "http://localhost"),
                              json={"done": True, "response": json.dumps(
                                  {"line": 1 if len(calls) == 1 else second})})

    with patch.object(httpx.Client, "post", respond):
        # Use request() so only the Ollama client's post method is intercepted.
        response = client.request("POST", "/assist", json={"question": "Review notes:\n" + "\n".join(lines)})
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["action"] == "human_review" and result["reason"] == reason
    assert len(calls) == 2
    for body, order in zip(calls, [lines, lines[::-1]]):
        assert body["prompt"].endswith(GUIDE + f"1. {order[0]}\n2. {order[1]}")
    assert result["candidate"] == ({"line": 1, "quote": lines[0]} if second == 2 else None)


def test_multiple_claims_still_escalate(client, monkeypatch):
    monkeypatch.setenv("FT17_GUIDED_REVIEW", "1")
    with patch("engineering.note_review.infer") as infer:
        out = post(client, "Review notes:\nReleased drawing specifies 3 mm.\nSpecification requires 4 mm.")
    infer.assert_not_called()
    assert out["result"]["reason"] == "multiple_claims"
