"""The complete control flow lives here. Checkpoints contain only plain values."""

import operator
from typing import Annotated, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command, Send, interrupt

from . import policy, reasoning
from .market import (
    BATCH_SIZE,
    Candidate,
    Plan,
    Question,
    Reading,
    Request,
    broaden,
    key,
    make_plan,
    questions,
)
from .models import Brief, Edit, Intake
from .report import assemble


class State(TypedDict, total=False):
    original: Request
    request: Request
    as_of: str
    pending: list[Question]
    answers: list[dict[str, str]]
    plan: Plan
    rounds: list[dict]
    seen: list[str]
    jobs: list[Candidate]
    readings: Annotated[list[Reading], operator.add]
    notes: Annotated[list[str], operator.add]
    evidence: list[dict]
    brief: dict


class BatchInput(TypedDict):
    request: Request
    plan: Plan
    jobs: list[Candidate]


def clarify(state: State):
    reply = interrupt({"kind": "clarify", "questions": state["pending"]})
    return policy.answer(state, reply)


def review(state: State):
    plan = state["plan"]
    edited = interrupt({"kind": "review", "plan": plan, "request": state["request"]})
    changes = Edit.model_validate(edited).model_dump()
    changes["titles"] = list(dict.fromkeys(changes["titles"]))
    note = (
        "Search plan approved."
        if {**plan, **changes} == plan
        else "Search plan edited and approved."
    )
    return {"plan": {**plan, **changes}, "notes": [note]}


def fan_out(state: State):
    jobs = state["jobs"]
    return [
        Send(
            "analyse",
            BatchInput(request=state["request"], plan=state["plan"], jobs=jobs[i : i + BATCH_SIZE]),
        )
        for i in range(0, len(jobs), BATCH_SIZE)
    ] or "merge"


def build(model=None, *, saver=None, store=None):
    store = store or InMemoryStore()

    def assess(state: State, config: RunnableConfig):
        req = state["request"]
        pending = questions(req)
        if pending:
            return {"pending": pending}
        if req["mode"] == "live" and model is None:
            raise ValueError("Set OPENAI_API_KEY in .env and restart for live search.")
        if req["mode"] == "snapshot" and (
            key(req["location"]) not in {"united states", "us", "usa"} or req["work"] != "Remote"
        ):
            raise ValueError("The snapshot covers US remote jobs. Use Live for another market.")
        choice, notes = reasoning.draft(model, req)
        if choice.questions:
            by_field = {q["field"]: q for q in choice.questions}
            return {"pending": list(by_field.values()), "notes": notes}
        default = ""
        if req["mode"] == "live":
            namespace = ("preferences", config["configurable"].get("user_id", "local"))
            if req["currency"]:
                store.put(namespace, "currency", {"value": req["currency"]})
            elif item := store.get(namespace, "currency"):
                default = item.value["value"]
                notes.append(f"Using saved currency {default}. No exchange rates applied.")
        plan = make_plan(req, choice.country, choice.variants, default)
        return {"pending": [], "plan": plan, "notes": notes}

    def fetch(state: State):
        result, notes = reasoning.search(model, state)
        return {**policy.ingest(state, result), "notes": notes}

    def analyse(batch: BatchInput):
        readings, notes = reasoning.analyse_jobs(
            model, batch["request"], batch["plan"], batch["jobs"]
        )
        return {"readings": readings, "notes": notes}

    def write(state: State):
        return {"brief": Brief.model_validate(assemble(state)).model_dump(mode="json")}

    graph = StateGraph(State)
    graph.add_node("assess", assess)
    graph.add_node("clarify", clarify)
    graph.add_node("review", review)
    graph.add_node("fetch", fetch)
    graph.add_node("analyse", analyse)
    graph.add_node("merge", policy.reconcile)
    graph.add_node("broaden", lambda state: {"plan": broaden(state["plan"])})
    graph.add_node("write", write)

    graph.add_edge(START, "assess")
    graph.add_conditional_edges(
        "assess",
        lambda s: "clarify" if s["pending"] else ("review" if s["request"]["review"] else "fetch"),
        ["clarify", "review", "fetch"],
    )
    graph.add_edge("clarify", "assess")
    graph.add_edge("review", "fetch")
    graph.add_conditional_edges("fetch", fan_out, ["analyse", "merge"])
    graph.add_edge("analyse", "merge")
    graph.add_conditional_edges("merge", policy.route, ["broaden", "write"])
    graph.add_edge("broaden", "fetch")
    graph.add_edge("write", END)
    return graph.compile(checkpointer=saver or InMemorySaver(), store=store)


def config(thread_id, user_id="local"):
    return {
        "configurable": {"thread_id": thread_id, "user_id": user_id},
        "max_concurrency": 4,
        "recursion_limit": 40,
    }


def begin(graph, thread_id, request, user_id="local"):
    params = config(thread_id, user_id)
    if graph.get_state(params).values:
        raise ValueError("This thread already exists.")
    return graph.invoke(policy.start(Intake.model_validate(request).model_dump()), params)


def resume(graph, thread_id, reply, user_id="local"):
    params = config(thread_id, user_id)
    snapshot = graph.get_state(params)
    if not snapshot.interrupts:
        raise ValueError("This thread has no pending question.")
    prompt = snapshot.interrupts[0].value
    if prompt["kind"] == "review":
        Edit.model_validate(reply)
    elif set(reply) != {q["field"] for q in prompt["questions"]}:
        raise ValueError("Answer each pending question.")
    return graph.invoke(Command(resume=reply), params)
