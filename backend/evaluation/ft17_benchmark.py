"""Serial loopback HTTP regression and timing benchmark for the traced FT17 API."""
import argparse
import json
import math
import random
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import httpx

A = "Base revision A: 3.0 mm ± 0.5 mm [FT17-base-A-01]"
B = "Base revision B: 4.0 mm ± 0.5 mm [FT17-base-B-01]"
S = "Sport revision B: 5.0 mm ± 0.5 mm [FT17-sport-B-01]"
# Independent expected strings for the current deterministic renderer.
CASES = {
    "forward": ("How did the base gap change from revision A to revision B?", "compare", 2,
                A + "\n" + B + "\nGap change +1.0 mm. Tolerance unchanged.", "+1.0"),
    "reverse": ("Base clearance from B to A", "compare", 2,
                B + "\n" + A + "\nGap change -1.0 mm. Tolerance unchanged.", "-1.0"),
    "variants": ("Compare current sport and base gaps.", "compare", 2, B + "\n" + S, None),
    "current": ("Current base nominal gap?", "answer", 1, B, None),
    "history": ("Base gap in revision A?", "answer", 1, A, None),
    "finish": ("Latest sport finish?", "answer", 1,
               "Sport revision B: satin grey [FT17-sport-B-02]", None),
    "variant": ("What is the current nominal gap?", "clarify", 0,
                "Which FT17 variant do you mean, Base or Sport?", None),
    "period": ("What is the base gap?", "clarify", 0,
               "Which release should I use? Specify current, A, B or A to B.", None),
    "absent": ("Which polymer grade is required for base revision B?", "abstain", 1,
               "No matching evidence for this request in the retrieved specifications.", None),
    "product": ("Current FT18 base gap?", "review", 0,
                "Ask about one FT17 property: gap, finish or polymer grade.", None),
}


def assess(name, body, header):
    _, action, count, answer, delta = CASES[name]
    ids = re.findall(r"\[(FT17-[^\]]+)\]", answer)
    spans = body["node_timings"]
    nodes = [s["node"] for s in spans]
    expected = ["interpret"] + (["embed"] if count else []) + ["retrieve"] * count + ["resolve"]
    comp = body["comparison"]
    ok = comp is None
    if action == "compare":
        ok = (isinstance(comp, dict) and comp.get("delta") == delta
              and comp.get("kind") == ("variants" if delta is None else "revisions")
              and [v["requirement_id"] for v in comp["items"]] == ids
              and all(v["tolerance"] == "0.5" and
                      v["value"] == {"FT17-base-A-01": "3.0", "FT17-base-B-01": "4.0",
                                     "FT17-sport-B-01": "5.0"}.get(v["requirement_id"])
                      for v in comp["items"]))
    checks = dict(action=body["action"] == action, exact_answer=body["answer"] == answer,
                  evidence=[x["requirement_id"] for x in body["evidence"]] == ids,
                  comparison=ok, route=nodes == expected and body["graph_searches"] == count,
                  trace=bool(header) and header == body["trace_id"])
    times = dict(graph=body["elapsed_ms"], lock=body["lock_wait_ms"])
    for s in spans:
        key = s["node"]
        times[key] = times.get(key, 0) + s["ms"]
    if not all(math.isfinite(v) and v >= 0 for v in times.values()):
        raise ValueError("Invalid timing")
    return [k for k, passed in checks.items() if not passed], times


def sample(client, name):
    row = dict(case=name, expected=CASES[name][1], failures=[])
    start = perf_counter()
    try:
        response = client.post("/ask", json={"question": CASES[name][0]})
        row.update(client_ms=round((perf_counter()-start)*1000, 4), status=response.status_code,
                   trace=response.headers.get("x-trace-id"))
        if response.status_code != 200:
            row["failures"] = ["http"]
        else:
            row["failures"], row["ms"] = assess(name, response.json(), row["trace"])
    except httpx.HTTPError as exc:
        row["failures"] = [type(exc).__name__]
    except (KeyError, TypeError, ValueError, AttributeError):
        row["failures"] = ["schema"]
    return row


def stats(values):
    values = sorted(values)
    n = len(values)
    return dict(n=n, **{f"p{q}": round(values[math.ceil(n*q/100)-1], 4)
                        for q in (50, 95, 99) if n and (q != 99 or n >= 100)})


def summarize(rows):
    good = [r for r in rows if "ms" in r]
    keys = sorted({k for r in good for k in r["ms"]})
    return dict(attempts=len(rows), passed=sum(not r["failures"] for r in rows),
                failures=dict(Counter(f for r in rows for f in r["failures"])),
                client_ms=stats(r["client_ms"] for r in good),
                nodes_and_graph_ms={k: stats(r["ms"][k] for r in good if k in r["ms"]) for k in keys})


def run(client, rounds):
    rng = random.Random(17)
    names = list(CASES)
    warm = [sample(client, name) for name in names]
    rows = []
    seen = set()
    for _ in range(rounds):
        rng.shuffle(names)
        for name in names:
            r = sample(client, name)
            if r.get("trace"):
                if r["trace"] in seen:
                    r["failures"].append("duplicate_trace")
                seen.add(r["trace"])
            rows.append(r)
    return dict(rounds=rounds, seed=17, warmup=summarize(warm), warmup_samples=warm, overall=summarize(rows),
                by_expected_action={k: summarize([r for r in rows if r["expected"] == k])
                                    for k in sorted({r["expected"] for r in rows})},
                per_case={k: summarize([r for r in rows if r["case"] == k]) for k in names},
                samples=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=50)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.rounds < 1 or args.out.exists():
        parser.error("Use positive rounds and a new output filename")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=10, trust_env=False) as client:
        try:
            client.get("/health").raise_for_status()
        except httpx.HTTPError:
            parser.error("Start engineering.api:app on 127.0.0.1:8000")
        result = run(client, args.rounds)
    result["finished_utc"] = datetime.now(timezone.utc).isoformat()
    with args.out.open("x", encoding="utf8") as f:
        json.dump(result, f, indent=2, allow_nan=False)
    print("Warmup passed", result["warmup"]["passed"], "/", len(CASES))
    print("Overall", result["overall"])
    for key, group in result["by_expected_action"].items():
        print(key, group["passed"], "/", group["attempts"], "client ms", group["client_ms"])
    print("Report", args.out)
    if result["overall"]["failures"] or result["warmup"]["failures"]:
        raise SystemExit(1)
