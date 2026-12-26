from itertools import permutations, product
from unittest.mock import Mock, patch

import pytest
from fastapi.testclient import TestClient

from engineering.api import create_app
from engineering.trim_revision import DOCS, PRODUCTS, VARIANTS, REVISIONS, compare


def test_all_scopes_and_provenance():
    ids = set()
    for p, v, (first, last) in product(PRODUCTS, VARIANTS, permutations(REVISIONS, 2)):
        report = compare(p, v, first, last)
        assert report["action"] == "compare" and len(report["items"]) == 8
        for row in report["items"]:
            for side, rev in (("before", first), ("after", last)):
                src = row[side]
                assert src["source"] == f"{p}-{v}-{rev}.txt"
                line = (DOCS / src["source"]).read_text(encoding="utf-8").splitlines()[src["line"]-1]
                assert line == f"[{src['requirement_id']}] {src['text']}"
                ids.add(src["requirement_id"])
    assert len(ids) == 84


def test_changes_and_reverse():
    for a, b, gap, gloss in (("B", "C", "+0.5", "-1"), ("C", "B", "-0.5", "+1")):
        result = compare("PX21", "base", a, b)
        changes = {x["property"]: x["delta"] for x in result["items"] if x["changed"]}
        assert result["changed_count"] == 4
        assert changes == {"Outboard clearance": gap, "Gloss at 60°": gloss,
                           "Colour": None, "Polymer grade": None}


@pytest.fixture
def docs(tmp_path):
    for file in DOCS.glob("PX21-base-*.txt"):
        (tmp_path / file.name).write_bytes(file.read_bytes())
    return tmp_path


def test_tolerance_only_and_reordered_sources(docs):
    file = docs / "PX21-base-C.txt"
    lines = file.read_text().replace("± 0.4", "± 0.5").splitlines()
    lines[2], lines[3] = lines[3], lines[2]
    file.write_text("\n".join(lines))
    result = compare("PX21", "base", "B", "C", folder=docs)
    centre = result["items"][0]
    assert result["changed_count"] == 5
    assert centre["tolerance_changed"] and centre["delta"] == "0.0"
    assert centre["after"]["line"] == 4


@pytest.mark.parametrize("issue", ["missing", "duplicate_id", "duplicate_field", "scope",
                                   "status", "unparsed", "absent"])
def test_incomplete_evidence(docs, issue):
    file = docs / "PX21-base-C.txt"
    lines = file.read_text().splitlines()
    if issue == "missing":
        lines.pop()
    elif issue == "duplicate_id":
        lines.append(lines[2])
    elif issue == "duplicate_field":
        lines.append(lines[2].replace("-01]", "-99]"))
    elif issue == "scope":
        lines[2] = lines[2].replace("base", "sport")
    elif issue == "status":
        lines[0] = lines[0].replace("current", "historical")
    elif issue == "unparsed":
        lines[2] += " Withdrawn."
    file.write_text("\n".join(lines))
    if issue == "absent":
        file.unlink()
    with patch("engineering.trim_revision.DOCS", docs):
        result = compare("PX21", "base", "B", "C")
    assert result["action"] == "review" and result["items"] == [] and result["reason"]


def test_http_contract():
    store = Mock()
    body = dict(product="PX21", variant="base", before="B", after="C")
    with TestClient(create_app(lambda: store)) as client:
        url = "/compare-revisions"
        assert client.post(url, json=body).json() == compare(**body)
        for change in (dict(after="B"), dict(product="../"), dict(variant="both"),
                       dict(before="D"), dict(folder="ignored")):
            assert client.post(url, json={**body, **change}).status_code == 422
        assert not store.method_calls
