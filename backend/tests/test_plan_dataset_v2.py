from collections import Counter, defaultdict
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from evaluation import plan_bundle, plan_dataset_v2 as ds, plan_epochs, plan_format, plan_probe


def test_export(tmp_path):
    path = tmp_path / "v2"
    ds.export(path)
    with pytest.raises(ValueError):
        plan_format.load_data(path)
    _, groups = plan_format.load_data(path, plan_format.V2)
    assert groups == ds.build()
    assert not (path / "test.jsonl").exists()
    with pytest.raises(FileExistsError):
        ds.export(path)
    (path / "validation.jsonl").write_bytes(b"x")
    with pytest.raises(ValueError):
        plan_format.load_data(path, plan_format.V2)


def test_duplicates():
    g = ds.build()
    g["validation"][0]["question"] = g["train"][0]["question"].upper()
    with pytest.raises(ValueError):
        ds.audit(g)


def test_family_boundary():
    g = ds.build()
    g["train"][0]["family"] = g["validation"][0]["family"]
    with pytest.raises(ValueError):
        ds.audit(g)


@pytest.mark.parametrize("split,n", [("train", 4), ("validation", 1)])
def test_pairs(split, n):
    pairs = defaultdict(list)
    calls = Counter()
    for row in ds.build()[split]:
        pairs[row["pair"]].append(row["target"])
        args = row["target"]["arguments"]
        if args:
            calls[tuple(sorted(args.items()))] += 1
    assert len(calls) == 24 and set(calls.values()) == {n}
    for key, targets in pairs.items():
        names = sorted(t["name"] for t in targets)
        if "-direction-" in key:
            assert names == ["compare", "compare", "unsupported"]
            a, b = [t["arguments"] for t in targets if t["name"] == "compare"]
            assert a == dict(b, before=b["after"], after=b["before"])
        if "-variant-" in key:
            assert names == ["ask", "clarify"]


def test_schedule(tmp_path):
    g = ds.build()
    args = SimpleNamespace(integration=False, epochs=2, patience=2, out=tmp_path/"run.json")
    result = dict(manifest=plan_format.V2)
    _, _, batch = plan_epochs.prepare(g, list(range(480)), args, result)
    assert len(batch) == 960
    for order in result["epoch_orders"]:
        assert sorted(order) == list(range(480))


def test_guard():
    report = dict(model=plan_format.MODEL, revision=plan_probe.REV, manifest_sha256=plan_format.V2,
                  train=dict(n=480, tokens=dict(max=700)), validation=dict(n=120, tokens=dict(max=700)))
    plan_probe.verify(report, plan_format.V2)
    with pytest.raises(ValueError):
        plan_probe.verify(report)
    report["validation"]["n"] = 20
    with pytest.raises(ValueError):
        plan_probe.verify(report, plan_format.V2)


def test_bundle(tmp_path):
    path = tmp_path/"data"
    ds.export(path)
    (path/"test.jsonl").write_text("excluded")
    archive = tmp_path/"pilot.zip"
    plan_bundle.package(path, archive, v2=True)
    with ZipFile(archive) as z:
        assert "dataset-v2/train.jsonl" in z.namelist()
        assert not any("test.jsonl" in name for name in z.namelist())
