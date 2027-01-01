"""Fixed training-only diagnostic. IDs refer to the replay training sample."""
from evaluation.plan_replay import subset

IDS = (1, 3, 5, 8, 12, 13, 16, 19)
ACTIONS = ("review", "ask", "compare", "clarify", "unsupported", "compare", "ask", "unsupported")
UPDATES = 10


def select(train):
    sample = subset(train)
    rows = [sample[i - 1] for i in IDS]
    if tuple(row["target"]["name"] for row in rows) != ACTIONS:
        raise ValueError("Unexpected training sample order")
    return rows


def outcomes(report):
    rows = report["rows"]
    if len(rows) != len(IDS):
        raise ValueError("Wrong sample size")
    return dict(exact_ids=[i for i, r in zip(IDS, rows) if r["exact"]],
                unfinished_ids=[i for i, r in zip(IDS, rows) if not r["ended"]],
                multiple_ids=[i for i, r in zip(IDS, rows) if r["raw"].count("<tool_call>") > 1])


def milestones(extended):
    return (10, 20, 30) if extended else (UPDATES,)


def record(step, report):
    result = outcomes(report)
    stops = [r for r in report["rows"] if r["gold"]["name"] in ("clarify", "unsupported")]
    if len(stops) != 3:
        raise ValueError("Expected three stop decisions")
    return dict(step=step, correct_stops=sum(r["exact"] for r in stops),
                exact=report["scores"]["exact"], unnecessary=report["scores"]["unnecessary"],
                invalid_on_stop=report["scores"]["invalid_on_stop"], **result)


def intermediate(torch, model, evaluate):
    # Keep the dropout RNG stream independent of the extra evaluations.
    with torch.random.fork_rng(devices=[0]):
        try:
            return evaluate()
        finally:
            model.train()
