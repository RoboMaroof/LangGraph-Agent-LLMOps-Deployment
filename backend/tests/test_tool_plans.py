import json

import httpx
import pytest

from evaluation import tool_plans as t


def test_reference():
    dataset = t.cases()
    assert len(set(q for q, _ in dataset)) == len(dataset) == 24
    assert all(t.validate(gold) for _, gold in dataset)
    score = t.summary(t.run(t.rules, dataset))
    assert score["misses"] == [4, 6, 8]
    assert score["compare_exact"] == 5
    assert score["unnecessary_calls"] == 0


def test_direction_counts_separately():
    gold = t.plan("compare", "PX21", "base", "C", "A")
    score = t.summary(t.run(lambda q: dict(gold, before="A", after="C"), [("q", gold)]))
    assert score["route_correct"] == 1 and score["compare_exact"] == score["exact"] == 0


def test_stop_and_invalid():
    rows = t.run(lambda q: t.plan(q), [("ask", t.plan("clarify")), ("bad", t.plan("unsupported"))])
    score = t.summary(rows)
    assert score["invalid"] == score["unnecessary_calls"] == 1
    assert score["exact"] == score["http_errors"] == 0


def test_reject_bad_arguments():
    for obj in (t.plan("compare"), t.plan("compare", "RX42", "sport", "A", "A"),
                t.plan("ask", "RX42"), dict(t.plan("review"), url="x"), {}):
        with pytest.raises(ValueError):
            t.validate(obj)


def test_mock_ollama():
    def handler(req):
        assert req.url.path == "/api/generate"
        body = json.loads(req.content)
        assert json.loads(body["prompt"]) == {"request": "demo"}
        assert body["format"] == t.SCHEMA
        return httpx.Response(200, json={"done": True, "response": json.dumps(t.plan("review"))})

    with httpx.Client(transport=httpx.MockTransport(handler), base_url="http://test") as client:
        assert t.infer(client, "model", "demo") == t.plan("review")


def test_invalid_and_http():
    with pytest.raises(ValueError):
        json.loads('{"action":"ask","action":"review"}', object_pairs_hook=t.distinct)
    for status, error in [(200, "invalid"), (503, "HTTPStatusError")]:
        def handler(req):
            return httpx.Response(status, json={"done": True, "done_reason": "length",
                                                "response": json.dumps(t.plan("clarify"))})
        with httpx.Client(transport=httpx.MockTransport(handler), base_url="http://test") as client:
            rows = t.run(lambda q: t.infer(client, "model", q), [("q", t.plan("clarify"))])
            assert rows[0]["error"] == error and rows[0]["predicted"] is None
            assert t.summary(rows)["valid_median_ms"] is None
