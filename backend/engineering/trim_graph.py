"""Explicit evidence requests only. Invalid plans end before source access."""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from engineering.trim_evidence import collect, plan


class EvidenceState(TypedDict, total=False):
    question: str
    request: dict
    result: dict
    steps: list[str]


def interpret(state):
    request = plan(state["question"])
    if request["status"] != "ready":
        return {"result": request, "steps": ["interpret"]}
    return {"request": request, "steps": ["interpret"]}


def retrieve(state):
    return {"result": collect(state["request"]), "steps": ["interpret", "retrieve"]}


def build():
    graph = StateGraph(EvidenceState)
    graph.add_node("interpret", interpret)
    graph.add_node("retrieve", retrieve)
    graph.add_edge(START, "interpret")
    graph.add_conditional_edges("interpret", lambda state: "request" in state,
                                {True: "retrieve", False: END})
    graph.add_edge("retrieve", END)
    return graph.compile()


workflow = build()


def run_evidence(question):
    state = workflow.invoke({"question": question})
    return dict(**state["result"], steps=state["steps"])
