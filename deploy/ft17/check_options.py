"""Opt-in application acceptance. Only send bundled fictional cases to the local API."""
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys
from urllib.request import build_opener, ProxyHandler, Request

CASES = Path(__file__).with_name("options_cases.json")
OPENER = build_opener(ProxyHandler({}))


def send(question):
    req = Request("http://127.0.0.1:8000/assist", json.dumps({"question": question}).encode(),
                  {"Content-Type": "application/json"})
    with OPENER.open(req, timeout=270) as response:
        return json.load(response)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check(cases, post, output):
    for q, product, variant, start, end in cases["compare"]:
        record = post(q)
        require(record["steps"] == ["route", "compare"] and record["executed"], q)
        result = record["result"]
        require([result[k] for k in ("product", "variant", "before", "after")] ==
                [product, variant, start, end], q)
        require(result["action"] == "compare" and len(result["items"]) == 8, q)
        for item in result["items"]:
            for side, rev in (("before", start), ("after", end)):
                source = item[side]
                require(source["source"] == f"{product}-{variant}-{rev}.txt" and source["line"] > 0, q)
            if item["unit"]:
                delta = Decimal(item["after"]["value"]) - Decimal(item["before"]["value"])
                require(Decimal(item["delta"]) == delta, q)
    for q in cases["stop"]:
        record = post(q)
        require(not record["executed"] and record["steps"] == ["route"] and
                record["action"] in ("clarify", "unsupported"), q)
    print("PASS", len(cases["compare"]), "comparisons and", len(cases["stop"]), "stops", flush=True)
    rows = []
    for case, first, second, target in cases["review"]:
        record = post("Review notes:\n" + first + "\n" + second)
        result = record["result"]
        require(record["steps"] == ["route", "review"] and result["action"] == "human_review", case)
        reason = result["reason"]
        checks = result["checks"]
        if reason == "multiple_claims":
            require(not checks and result["candidate"] is None, case)
            outcome = "escalated"
        else:
            require([r["order"] for r in checks] == [[1, 2], [2, 1]], case)
            a, b = [r["source"] for r in checks]
            if a != b:
                require(result["candidate"] is None and reason == "order_disagreement", case)
                outcome = "disagree"
            elif a == 0:
                require(result["candidate"] is None and reason == "both_withheld", case)
                outcome = "withheld" if target == 0 else "missed"
            else:
                require(reason == "same_source" and result["candidate"] ==
                        {"line": a, "quote": [first, second][a-1]}, case)
                outcome = "correct_pick" if target == a else "wrong_pick"
        rows.append(dict(case=case, target=target, outcome=outcome, reason=reason, checks=checks,
                         trace=record["trace_id"], elapsed_ms=record["elapsed_ms"]))
        print(case, outcome, flush=True)
    counts = Counter(row["outcome"] for row in rows)
    report = dict(fixture=hashlib.sha256(CASES.read_bytes()).hexdigest(),
                  compare=len(cases["compare"]), stops=len(cases["stop"]), review=rows, counts=counts)
    with output.open("x") as f:
        json.dump(report, f, indent=2, allow_nan=False)
    print(dict(counts), output)
    require(not counts["wrong_pick"], "Wrong recommendation. Preserve the report and review before enabling.")


if __name__ == "__main__":
    if len(sys.argv) != 2 or Path(sys.argv[1]).exists():
        raise SystemExit("Provide one unused report path.")
    check(json.loads(CASES.read_text()), send, Path(sys.argv[1]))
