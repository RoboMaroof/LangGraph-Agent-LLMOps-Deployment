"""Inject faults at the HTTP and store boundaries. No external services needed."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
import json
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from engineering import review_api
from engineering.api import create_app
from ingestion.local_specs import load_specs


ASK = "What is the current FT17 Base gap?"
COMPARE = "Compare RX42 Base from A to C"
REVIEW = "Review notes:\nReleased drawing requires a centre gap of 3.9 mm.\nSample measured 3.6 mm."
SECRET = "private-dependency-diagnostic"


def reply(line):
    return httpx.Response(200, json={"done": True, "response": json.dumps({"line": line})})


def install_transport(monkeypatch, send):
    # Only replace the review module's client factory. Leave TestClient intact.
    def client(**kwargs):
        return httpx.Client(transport=httpx.MockTransport(send), **kwargs)
    monkeypatch.setattr(review_api, "httpx", SimpleNamespace(Client=client))


@pytest.fixture
def pilot():
    store = Mock()
    store.embed.return_value = [0.1]
    store.find.return_value = [asdict(p) for p in load_specs()
                               if p.variant == "base" and p.revision == "B"]
    with patch("engineering.api.logger.info") as log, TestClient(create_app(lambda: store)) as api:
        yield api, store, log


def post(api, question, code=200):
    response = api.post("/assist", json={"question": question})
    assert response.status_code == code
    assert response.headers["cache-control"] == "no-store"
    assert SECRET not in response.text
    body = response.json()
    assert body["trace_id"] == response.headers["x-trace-id"]
    return body


def check_events(log, bodies, statuses):
    events = [json.loads(c.args[0]) for c in log.call_args_list]
    assert len(events) == len({e["trace_id"] for e in events}) == len(bodies)
    by_id = {e["trace_id"]: e for e in events}
    assert [by_id[b["trace_id"]]["status"] for b in bodies] == statuses
    for e in events:
        assert e["event"] == "ft17.assist"
        assert not any(s in json.dumps(e) for s in (SECRET, "Released drawing", "Sample measured", ASK))
    return by_id


@pytest.mark.parametrize("fault", [
    "offline", "timeout", "http_503", "invalid_envelope", "missing_response",
    "truncated", "invalid_json", "boolean", "out_of_range", "extra_field",
    "duplicate_line", "duplicate_response",
])
@pytest.mark.parametrize("phase", [1, 2])
def test_review_failure_and_recovery(pilot, monkeypatch, fault, phase):
    api, store, log = pilot
    count = 0

    def send(request):
        nonlocal count
        count += 1
        assert request.url.path == "/api/generate"
        if count != phase:
            return reply(1 if "1. Released drawing" in json.loads(request.content)["prompt"] else 2)
        if fault == "offline":
            raise httpx.ConnectError(SECRET)
        if fault == "timeout":
            raise httpx.ReadTimeout(SECRET)
        if fault == "http_503":
            return httpx.Response(503, text=SECRET)
        if fault == "invalid_envelope":
            return httpx.Response(200, text=SECRET)
        if fault == "missing_response":
            return httpx.Response(200, json={"done": True})
        if fault == "truncated":
            return httpx.Response(200, json={"done": True, "done_reason": "length",
                                            "response": '{"line":1}'})
        if fault == "duplicate_response":
            raw = '{"done":true,"response":"invalid","response":' + json.dumps(
                json.dumps({"line": phase})) + '}'
            return httpx.Response(200, text=raw)
        bad = {"invalid_json": "{", "boolean": '{"line":true}', "out_of_range": '{"line":3}',
               "extra_field": '{"line":1,"other":0}',
               "duplicate_line": '{"line":%d,"line":%d}' % (3-phase, phase)}
        return httpx.Response(200, json={"done": True, "response": bad[fault]})

    install_transport(monkeypatch, send)
    failed = post(api, REVIEW, 503)
    result = failed["result"]
    assert result["action"] == "human_review" and result["candidate"] is None
    assert result["reason"] == "inference_failed"
    assert len(result["checks"]) == phase-1 and count == phase
    other = post(api, COMPARE)
    assert other["result"]["action"] == "compare" and count == phase
    recovered = post(api, REVIEW)
    assert recovered["result"]["candidate"]["line"] == 1
    assert [x["source"] for x in recovered["result"]["checks"]] == [1, 1]
    assert count == phase+2 and not store.method_calls
    events = check_events(log, [failed, other, recovered], [503, 200, 200])
    assert events[failed["trace_id"]]["review_reason"] == "inference_failed"


@pytest.mark.parametrize("split", [False, True])
@pytest.mark.parametrize("resource", ["embed", "find"])
def test_store_failure_does_not_block_comparison(split, resource):
    store = Mock()
    store.embed.return_value = [0.1]
    store.find.return_value = [asdict(p) for p in load_specs()
                               if p.variant == "base" and p.revision == "B"]
    entered, release = Event(), Event()

    def fail(*args):
        entered.set()
        assert release.wait(8)
        raise RuntimeError(SECRET)

    dep = getattr(store, resource)
    dep.side_effect = fail
    with patch("engineering.api.logger.info") as log, \
            TestClient(create_app(lambda: store, split_locks=split)) as api:
        with ThreadPoolExecutor(2) as pool:
            pending = pool.submit(post, api, ASK, 500)
            try:
                assert entered.wait(5)
                independent = pool.submit(post, api, COMPARE).result(timeout=5)
                assert independent["result"]["action"] == "compare"
                assert not pending.done()
            finally:
                release.set()
            failed = pending.result(timeout=5)
        assert dep.call_count == 1 and "result" not in failed
        dep.side_effect = None
        recovered = post(api, ASK)
        assert recovered["result"]["evidence"][0]["requirement_id"] == "FT17-base-B-01"
        assert dep.call_count == 2
        events = check_events(log, [failed, independent, recovered], [500, 200, 200])
        assert events[failed["trace_id"]]["error_type"] == "RuntimeError"


def test_recovery_after_failed_startup():
    factory = Mock(side_effect=[RuntimeError(SECRET), Mock()])
    app = create_app(factory)
    with pytest.raises(RuntimeError, match=SECRET):
        with TestClient(app):
            pytest.fail("Startup should fail when the index is unavailable")
    with TestClient(app) as api:
        assert post(api, COMPARE)["action"] == "compare"
    assert factory.call_count == 2
