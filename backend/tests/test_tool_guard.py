import json

import pytest

from evaluation import tool_guard as g
from evaluation import tool_plans as v1


def fixture():
    def item(obj):
        return dict(done=True, raw=json.dumps(obj), parsed=obj, error=None)
    return dict(protocol="tool-diagnostics-v1", model="mock", rows=[
        dict(id=i, question=q, expected=gold, full=item(gold),
             action_only=item(dict(action=gold["action"])))
        for i, (q, gold) in enumerate(v1.cases(), 1)])


def test_perfect_actions_cannot_fix_rule_misses():
    report = g.replay(fixture())
    assert report["scores"]["full"]["exact"] == 24
    assert report["scores"]["guarded"]["exact"] == 21
    assert report["scores"]["guarded"]["missed_tools"] == 3


def test_veto_is_not_clarification():
    data = fixture()
    data["rows"][0]["action_only"] = data["rows"][8]["action_only"]
    result = g.replay(data)
    assert result["vetoed"] == [1]
    assert result["scores"]["guarded"]["no_plan"] == 1
    assert result["scores"]["guarded"]["exact"] == 20


def test_stop_precedence():
    data = fixture()
    data["rows"][20]["action_only"] = data["rows"][0]["action_only"]
    result = g.replay(data)
    assert result["blocked_stop_calls"] == [21]
    assert result["scores"]["guarded"]["unnecessary"] == 0


def test_integrity():
    data = fixture()
    data["rows"][0]["full"]["parsed"] = v1.plan("ask")
    with pytest.raises(ValueError):
        g.replay(data)
    for key, bad in (("expected", {}), ("id", 99), ("question", "changed")):
        data = fixture()
        data["rows"][0][key] = bad
        with pytest.raises(ValueError):
            g.replay(data)


def test_invalid_is_no_plan():
    data = fixture()
    data["rows"][0]["action_only"] = dict(raw="{", parsed=None, done=True, error="malformed_json")
    assert g.replay(data)["vetoed"] == [1]


def test_agreement_does_not_guarantee_correctness():
    q, wanted = g.challenges()[0]
    assert wanted == "unsupported"
    assert g.guarded(q, "compare")["action"] == "compare"
