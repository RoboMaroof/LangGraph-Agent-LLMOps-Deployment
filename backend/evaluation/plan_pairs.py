"""Join pilot loss and generated calls by validation case. CPU only."""
import argparse
import json
from pathlib import Path

from evaluation import plan_format, plan_loss, plan_replay


def pair(before, after, base, tuned):
    result = []
    for i, (a, b, x, y) in enumerate(zip(before, after, base, tuned, strict=True), 1):
        if any(row["id"] != i for row in (a, b, x, y)):
            raise ValueError("Validation order mismatch")
        if (a["gold"] != b["gold"] or a["question"] != b["question"]
                or not x["action"] == y["action"] == a["gold"]["name"]
                or x["tokens"] != y["tokens"]):
            raise ValueError("Different examples or targets")
        result.append(dict(id=i, action=x["action"], base_loss=x["loss"], pilot_loss=y["loss"],
                           base_exact=a["exact"], pilot_exact=b["exact"]))
    return result


def compare(folder):
    def load(name):
        return json.loads((folder / name).read_text())

    _, groups = plan_format.load_data(folder / "dataset-v1")
    pilot = load("pilot-v1.json")
    saved = load("replay-v1.json")
    audit = load("loss-audit-v1.json")
    scores = plan_replay.audit(pilot, groups["validation"])
    plan_loss.verify(saved, audit["adapter_sha256"])
    for key in ("model", "revision", "manifest", "versions", "dtype"):
        if audit[key] != pilot[key]:
            raise ValueError("Pilot mismatch: " + key)
    for phase in ("before", "after"):
        if saved[phase]["validation"] != pilot[phase]:
            raise ValueError("Replay mismatch")
    for phase in ("base", "pilot"):
        for split in ("train", "validation"):
            block = audit[phase][split]
            if plan_loss.aggregate(block["rows"]) != block["overall"]:
                raise ValueError("Inconsistent loss totals")
    rows = pair(pilot["before"]["rows"], pilot["after"]["rows"],
                audit["base"]["validation"]["rows"], audit["pilot"]["validation"]["rows"])
    lower = [r for r in rows if r["pilot_loss"] < r["base_loss"]]
    return dict(n=len(rows), lower_loss=len(lower),
                lower_loss_still_wrong=[r["id"] for r in lower if not r["base_exact"] and not r["pilot_exact"]],
                lost=scores["lost"], gained=scores["gained"], rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(compare(parser.parse_args().folder), indent=2))
