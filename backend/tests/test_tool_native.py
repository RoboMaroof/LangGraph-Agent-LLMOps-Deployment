import json
import sys

import httpx
import pytest

from evaluation import tool_native as n

ARGS = dict(product="RX42", variant="sport", before="C", after="A")


def response(name="compare", args=ARGS):
    call = dict(function=dict(name=name, arguments=args))
    return dict(done=True, message=dict(role="assistant", content="", tool_calls=[call]))


def test_function_schema():
    body = n.payload("m", "original")
    assert body["messages"][-1] == dict(role="user", content="original")
    assert "format" not in body and len(body["tools"]) == 5
    for tool in body["tools"]:
        fn = tool["function"]
        props = fn["parameters"]["properties"]
        assert set(props) == (set(ARGS) if fn["name"] == "compare" else set())
        assert all("" not in field["enum"] for field in props.values())


def test_normalise():
    assert n.classify(response()) == (n.ref.plan("compare", **ARGS), None)
    for name in ("ask", "review", "clarify", "unsupported"):
        assert n.classify(response(name, {})) == (n.ref.plan(name), None)


def test_invalid_arguments():
    for name, args in [("compare", {}), ("compare", dict(ARGS, before="A")),
                       ("compare", dict(ARGS, variant="")), ("ask", ARGS),
                       ("review", "{}"), ("compare", dict(ARGS, action="ask")),
                       ("delete", {})]:
        assert n.classify(response(name, args))[0] is None


def test_no_execution_credit():
    for count in (0, 2):
        body = response()
        body["message"]["tool_calls"] *= count
        assert n.classify(body)[0] is None
    body = response()
    body["message"]["content"] = "Approved"
    assert n.classify(body)[1] == "mixed_text"
    assert n.classify(dict(response(), done_reason="length"))[1] == "length"


def test_direction_and_invalid():
    gold = n.ref.plan("compare", **ARGS)
    rows = []
    for body in [response("compare", dict(ARGS, before="A", after="C")), response("compare", {})]:
        pred, error = n.classify(body)
        rows.append(dict(raw=body, predicted=pred, expected=gold, error=error, ms=1))
    s = n.score(rows)
    assert (s["raw_name_correct"], s["route_correct"], s["exact"]) == (2, 1, 0)


def test_http_error():
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(400, text="no tools")),
                      base_url="http://test") as client:
        row = n.probe(client, "m", "question")
        assert row["error"] == "http" and "no tools" in row["detail"]


def test_cli_no_dispatch(tmp_path, monkeypatch):
    seen = []
    def handler(req):
        if req.url.path == "/api/tags":
            return httpx.Response(200, json=dict(models=[dict(name="mock", digest="abc")]))
        assert req.url.path == "/api/chat"
        seen.append(json.loads(req.content))
        return httpx.Response(200, json=response("ask", {}))
    original = httpx.Client
    monkeypatch.setattr(n.httpx, "Client", lambda **kw: original(transport=httpx.MockTransport(handler), **kw))
    path = tmp_path / "report.json"
    monkeypatch.setattr(sys, "argv", ["native", "--model", "mock", "--out", str(path)])
    n.main()
    assert len(seen) == 33
    groups = json.loads(path.read_text())["groups"]
    assert groups["development"]["scores"]["exact"] == 4
    assert groups["development"]["scores"]["unnecessary"] == 9
    assert groups["challenge"]["scores"]["unnecessary"] == 8
    with pytest.raises(SystemExit):
        n.main()
