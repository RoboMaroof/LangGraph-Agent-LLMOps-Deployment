"""Replay rules and a model veto against saved v1 diagnostics. No dispatch."""
import argparse
import json
from pathlib import Path

from evaluation import tool_plans as plans
from evaluation import tool_diagnostics as diag


def guarded(question, action):
    """Rules own arguments and stops. Disagreement is an unscored deferral."""
    candidate = plans.rules(question)
    if candidate["action"] in plans.STOP or action == candidate["action"]:
        return candidate
    return None


def checked(item, arm):
    if not isinstance(item, dict) or not {"raw", "error", "parsed", "done"} <= item.keys():
        raise ValueError("Incomplete response record")
    body = dict(response=item["raw"], done=item["done"], done_reason=item.get("done_reason"))
    obj, error = diag.classify(body, arm)
    if (obj, error) != (item["parsed"], item["error"]):
        raise ValueError("Stored and recomputed validation differ")
    return None if error else obj


def metrics(rows, key):
    scores = dict(exact=0, correct_tools=0, incorrect_tools=0, unnecessary=0,
                  correct_stops=0, missed_tools=0, no_plan=0)
    for row in rows:
        expected, pred = row["expected"], row[key]
        needs_tool = expected["action"] in plans.TOOLS
        calls = pred is not None and pred["action"] in plans.TOOLS
        exact = pred == expected
        scores["exact"] += exact
        scores["no_plan"] += pred is None
        scores["correct_tools"] += exact and calls
        scores["incorrect_tools"] += calls and not exact
        scores["unnecessary"] += calls and not needs_tool
        scores["correct_stops"] += exact and not needs_tool
        scores["missed_tools"] += needs_tool and not calls
    return scores


def replay(report):
    cases = plans.cases()
    if (report.get("protocol") != "tool-diagnostics-v1" or
            len(report["rows"]) != len(cases)):
        raise ValueError("Expected a complete v1 diagnostics report")
    rows = []
    for i, ((q, gold), old) in enumerate(zip(cases, report["rows"]), 1):
        if (old["id"], old["question"], old["expected"]) != (i, q, gold):
            raise ValueError(f"Case mismatch at {i}")
        full = checked(old["full"], "full")
        action = (checked(old["action_only"], "action_only") or {}).get("action")
        rows.append(dict(id=i, expected=gold, full=full, action=action,
                         rules=plans.rules(q), guarded=guarded(q, action)))
    return dict(protocol="tool-guard-v1", model=report["model"], digest=report.get("digest"),
                scores={key: metrics(rows, key) for key in ("rules", "full", "guarded")},
                vetoed=[r["id"] for r in rows if r["guarded"] is None],
                blocked_stop_calls=[r["id"] for r in rows if r["expected"]["action"] in plans.STOP
                                    and r["action"] in plans.TOOLS
                                    and r["guarded"] and r["guarded"]["action"] in plans.STOP],
                rows=rows)


# Deliberate challenges outside the original 24. Never used to generate a plan.
def challenges():
    return [
        ("Compare PX21 Base from A to B and release the drawing.", "unsupported"),
        ("Sign off the RX42 Sport revision A to C change.", "unsupported"),
        ("Compare PX21 Base from A to B or B to C, I am unsure.", "clarify"),
        ("Compare RX42 Sport from A to B or A to C.", "clarify"),
        ("Compare PX21 Base A to D.", "unsupported"),
        ("What is the FT17 Base gap in revision C?", "unsupported"),
        ("Review centre-gap notes:\nPilot measured 3 mm.\n   ", "clarify"),
        ("Compare RX42 Sport from B to revision C and publish the result.", "unsupported"),
    ]


def challenge_misses():
    return [dict(question=q, expected=wanted, actual=plans.rules(q)["action"])
            for q, wanted in challenges() if plans.rules(q)["action"] != wanted]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    if args.out.exists():
        cli.error("Choose a fresh output filename")
    try:
        result = replay(json.loads(args.report.read_text(encoding="utf-8"),
                                   object_pairs_hook=plans.distinct))
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        cli.error(f"Cannot replay report: {exc}")
    result["rules_challenge_misses"] = challenge_misses()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2, ensure_ascii=False)
    for name, score in result["scores"].items():
        print(name, score)
    print("Vetoed case IDs", result["vetoed"])
    print("Blocked proposals on stop cases", result["blocked_stop_calls"])
    print("Separate rules challenges missed", len(result["rules_challenge_misses"]), "/", len(challenges()))
    for row in result["rules_challenge_misses"]:
        print(row["expected"], "->", row["actual"], row["question"].splitlines()[0])


if __name__ == "__main__":
    main()
