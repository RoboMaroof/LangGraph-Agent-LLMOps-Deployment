import json
from hashlib import sha256

import pytest

from evaluation import plan_dataset as ds


def test_distribution():
    groups = ds.build()
    assert ds.audit(groups) == 10
    assert [len(g) for g in groups.values()] == [80, 20, 20]


def test_direction_coverage():
    for rows in ds.build().values():
        args = [r["target"]["arguments"] for r in rows if r["target"]["name"] == "compare"]
        assert {a["before"] < a["after"] for a in args} == {True, False}
        assert len({(a["product"], a["variant"]) for a in args}) == 4


def test_overlap():
    groups = ds.build()
    groups["test"][0]["question"] = "  " + groups["train"][0]["question"].upper()
    with pytest.raises(ValueError, match="repeated"):
        ds.audit(groups)
    groups["test"][0]["question"] = ds.ref.cases()[0][0]
    with pytest.raises(ValueError, match="repeated"):
        ds.audit(groups)


def test_cross_split_family():
    groups = ds.build()
    groups["validation"][0]["family"] = groups["train"][0]["family"]
    with pytest.raises(ValueError, match="Family"):
        ds.audit(groups)


def test_bad_target():
    groups = ds.build()
    groups["train"][0]["target"]["arguments"]["extra"] = "bad"
    with pytest.raises(ValueError, match="Invalid target"):
        ds.audit(groups)


def test_reproducible(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    ds.export(a)
    ds.export(b)
    assert (a / "manifest.json").read_bytes() == (b / "manifest.json").read_bytes()
    manifest = json.loads((a / "manifest.json").read_text())
    for split in ds.SIZES:
        data = (a / (split + ".jsonl")).read_bytes()
        assert sha256(data).hexdigest() == manifest["sha256"][split]
    with pytest.raises(FileExistsError):
        ds.export(a)
