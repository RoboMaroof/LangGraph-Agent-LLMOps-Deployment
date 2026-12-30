"""LangGraph workflow for the FT17 application."""
from contextlib import closing
from threading import Lock
from time import perf_counter
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from engineering.service import Assistant, Plan, parse


class State(TypedDict, total=False):
    question: str
    plan: Plan
    vector: list[float]
    batches: list[list[dict]]
    result: dict
    steps: list[str]
    timings: list[dict]


class Snapshot:
    """Let the existing service validate and render only the captured searches."""
    def __init__(self, state):
        self.question = state["question"]
        self.hits = dict(zip(state["plan"].targets(), state["batches"]))

    def embed(self, question):
        if question != self.question:
            raise ValueError("Unexpected question during validation")
        return None

    def find(self, vector, variant, period):
        return self.hits[variant, period]


def needs_search(plan):
    return (plan.field != "unknown" and plan.variant != "unspecified"
            and plan.period != "unspecified" and len(plan.targets()) <= 2)


def timed(fn, lock=None):
    """Keep repeated retrieval calls separate and scoped to one invocation."""
    def run(state):
        start = perf_counter()
        wait = None
        if lock is None:
            update = fn(state)
        else:
            with lock:
                wait = round(1000 * (perf_counter() - start), 4)
                update = fn(state)
        ms = round(1000 * (perf_counter() - start), 4)
        span = {"node": fn.__name__, "ms": ms}
        if wait is not None:
            span["wait_ms"] = wait  # Included in ms. Do not add it twice.
        update["timings"] = state.get("timings", []) + [span]
        return update
    return run


def build(store, *, split_locks=False):
    def interpret(s):
        return {"plan": parse(s["question"]), "batches": [], "steps": ["interpret"]}

    def embed(s):
        return {"vector": store.embed(s["question"]), "steps": s["steps"] + ["embed"]}

    def retrieve(s):
        variant, period = s["plan"].targets()[len(s["batches"])]
        hits = store.find(s["vector"], variant, period)
        return {"batches": s["batches"] + [hits],
                "steps": s["steps"] + [f"retrieve({variant},{period})"]}

    def resolve(s):
        result = Assistant(Snapshot(s)).ask(s["question"])
        return {"result": result, "steps": s["steps"] + ["resolve", result["action"]]}

    graph = StateGraph(State)
    # Separate read-only resources. Never overlap two uses of the same one.
    guards = {embed: Lock(), retrieve: Lock()} if split_locks else {}
    for fn in (interpret, embed, retrieve, resolve):
        graph.add_node(fn.__name__, timed(fn, guards.get(fn)))
    graph.add_edge(START, "interpret")
    graph.add_conditional_edges("interpret", lambda s: needs_search(s["plan"]),
                                {True: "embed", False: "resolve"})
    graph.add_edge("embed", "retrieve")
    graph.add_conditional_edges("retrieve",
        lambda s: len(s["batches"]) < len(s["plan"].targets()),
        {True: "retrieve", False: "resolve"})
    graph.add_edge("resolve", END)
    return graph.compile()


class GraphAssistant:
    def __init__(self, store, *, split_locks=False):
        self.graph = build(store, split_locks=split_locks)

    def ask(self, question):
        started = perf_counter()
        state = self.graph.invoke({"question": question})
        result = state["result"].copy()
        result["elapsed_ms"] = round(1000 * (perf_counter() - started), 2)
        result["steps"] = state["steps"]
        result["node_timings"] = state["timings"]
        result["graph_searches"] = len(state["batches"])
        # The resolver can stop at an early evidence gap after the graph
        # has already fetched both targets. Report actual store calls separately.
        result["graph_retrieval"] = [
            dict(variant=v, period=r, candidates=[hit["requirement_id"] for hit in hits])
            for (v, r), hits in zip(state["plan"].targets(), state["batches"])
        ]
        return result


if __name__ == "__main__":
    import argparse
    import json
    from engineering.store import LocalStore

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    args = parser.parse_args()
    with closing(LocalStore()) as store:
        print(json.dumps(GraphAssistant(store).ask(args.question), ensure_ascii=False, indent=2))
