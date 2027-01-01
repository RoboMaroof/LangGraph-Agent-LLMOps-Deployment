import json
import sys
from unittest.mock import Mock

import pytest

from evaluation import plan_dataset as ds, plan_pilot as p, plan_probe as probe


def call(target):
    return "<tool_call>\n" + json.dumps(target) + "\n</tool_call>"


def test_order():
    idx = p.order(80, 8)
    assert idx == p.order(80, 8) and idx != sorted(idx)
    assert sorted(idx) == list(range(80))
    with pytest.raises(ValueError):
        p.order(79, 8)


def test_targets():
    groups = ds.build()
    for split in ("train", "validation"):
        for row in groups[split]:
            assert p.parse(call(row["target"])) == row["target"]


def test_rejections():
    valid = call(dict(name="ask", arguments={}))
    for text in ("", valid+valid, valid+" extra", valid.replace('"ask"', '"unknown"'),
                 valid.replace("{}", '{"variant":"base"}'), valid.replace('"ask"', '"compare"'),
                 valid.replace('"ask"', '"review","name":"ask"')):
        assert p.parse(text) is None


def test_no_target_in_prompt():
    tok = Mock()
    p.prompt(tok, dict(system="s", tools=[]), "q")
    assert tok.apply_chat_template.call_args.args[0] == [
        dict(role="system", content="s"), dict(role="user", content="q")]


def test_stop_and_direction():
    a = dict(name="compare", arguments=dict(product="PX21", variant="base", before="A", after="B"))
    b = dict(name="compare", arguments=dict(product="PX21", variant="base", before="B", after="A"))
    rows = [dict(prediction=a, gold=b, exact=False),
            dict(prediction=a, gold=dict(name="clarify"), exact=False),
            dict(prediction=None, gold=dict(name="unsupported"), exact=False)]
    s = p.summary(rows)
    assert s["route_correct"] == 1 and s["exact"] == 0
    assert s["unnecessary"] == s["invalid_on_stop"] == 1


def test_guard_paths(monkeypatch, tmp_path):
    out = tmp_path / "result.json"
    args = ["probe", "data", "fmt", "--out", str(out), "--pilot"]
    monkeypatch.setattr(sys, "argv", args + ["--smoke"])
    with pytest.raises(SystemExit):
        probe.main()
    out.with_suffix(".adapter").mkdir()
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit):
        probe.main()
    assert not out.exists()
