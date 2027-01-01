from unittest.mock import Mock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from engineering.api import create_app


@pytest.fixture
def pilot():
    store = Mock()
    store.embed.return_value = [0.1]
    store.find.return_value = []
    with TestClient(create_app(lambda: store)) as client:
        yield client, store


def submit(client, question, status=200):
    response = client.post("/assist", json={"question": question})
    assert response.status_code == status
    data = response.json()
    assert response.headers["x-trace-id"] == data["trace_id"]
    assert response.headers["cache-control"] == "no-store"
    return data


def test_trim_parity(pilot):
    client, store = pilot
    for text in ("Compare PX21 Sport from C to B", "RX42 both variants current polymer grade"):
        route = client.post("/route-preview", json={"question": text}).json()
        baseline = client.post(route["endpoint"], json=route["arguments"]).json()
        data = submit(client, text)
        assert data["result"] == baseline
        assert data["steps"] == ["route", route["action"]] and data["executed"]
    assert not store.method_calls


def test_ft17_uses_existing_store(pilot):
    client, store = pilot
    data = submit(client, "What is the current FT17 Base gap?")
    assert data["steps"] == ["route", "ask"]
    assert data["result"]["trace_id"] == data["trace_id"]
    assert data["result"]["evidence"] == []
    store.embed.assert_called_once_with("FT17 base gap current")
    store.find.assert_called_once_with([0.1], "base", "current")


def test_stops(pilot):
    client, store = pilot
    with patch("engineering.dispatch.run_review") as review, \
            patch("engineering.dispatch.compare_revisions") as compare, \
            patch("engineering.dispatch.trim_evidence") as evidence:
        for q, action in [("Compare PX21 from B to C", "clarify"),
                          ("PX21 Base A gloss and approve it", "unsupported"),
                          ("Review notes:\nOne line", "clarify")]:
            data = submit(client, q)
            assert data["action"] == action and data["reason"]
            assert data["steps"] == ["route"] and data["result"] is None and not data["executed"]
        for tool in (review, compare, evidence):
            tool.assert_not_called()
    assert not store.method_calls


def test_no_client_dispatch(pilot):
    client, store = pilot
    for extra in ("action", "endpoint", "arguments", "executed"):
        assert client.post("/assist", json={"question": "PX21 Base A clips", extra: "ask"}).status_code == 422
    assert not store.method_calls


def test_review_conflict(pilot):
    client, store = pilot
    lines = ["Released drawing specifies 3 mm.", "Specification requires 4 mm."]
    with patch("engineering.note_review.infer") as infer:
        data = submit(client, "Review notes:\n" + "\n".join(lines))
        infer.assert_not_called()
    assert data["steps"] == ["route", "review"]
    result = data["result"]
    assert result["action"] == "human_review" and result["reason"] == "multiple_claims"
    assert [s["text"] for s in result["sources"]] == lines
    assert not store.method_calls


def test_review_failure(pilot):
    client, store = pilot
    with patch("engineering.note_review.infer", side_effect=httpx.ConnectError("offline")):
        data = submit(client, "Review notes:\nPilot measured 3 mm.\nDrawing specifies 4 mm.", 503)
    assert data["result"]["reason"] == "inference_failed"
    assert data["result"]["candidate"] is None
    assert not store.method_calls


def test_error_no_retry(pilot):
    client, store = pilot
    store.embed.side_effect = RuntimeError("private diagnostics")
    data = submit(client, "What is the current FT17 Base gap?", 500)
    assert "private" not in str(data)
    store.embed.assert_called_once()
