"""Pure state transitions shared by the graph and the reproducibility checks."""

from datetime import UTC, datetime

from .market import MAX_ROUNDS, SNAPSHOT, clean, dedupe, evidence, key


def start(request):
    day = SNAPSHOT if request["mode"] == "snapshot" else datetime.now(UTC).date().isoformat()
    return {
        "original": request,
        "request": request,
        "as_of": day,
        "answers": [],
        "rounds": [],
        "seen": [],
        "evidence": [],
        "notes": [],
    }


def answer(state, reply):
    req = state["request"].copy()
    history = state["answers"].copy()
    for q in state["pending"]:
        value = clean(reply.get(q["field"]))[:100]
        history.append({"question": q["text"], "answer": value})
        original = state["original"][q["field"]]
        if (
            q["field"] == "role"
            and key(original) in {"engineer", "analyst", "designer", "developer"}
            and key(value)
            in {
                "software",
                "mechanical",
                "electrical",
                "civil",
                "data",
                "business",
                "product",
                "graphic",
                "industrial",
                "ux",
                "ui",
                "web",
                "frontend",
                "backend",
            }
        ):
            value = f"{value} {original}"
        elif (
            q["field"] == "location"
            and original
            and key(value) in {"statewide", "whole state", "entire state", "whole region"}
        ):
            value = f"{original} (entire region)"
        req[q["field"]] = value
    return {"request": req, "answers": history}


def ingest(state, result):
    days = state["plan"]["days"]
    jobs, seen, counts = dedupe(result["rows"], state["seen"], state["as_of"], days)
    counts["invalid"] += result["malformed"]
    entry = dict(
        number=len(state["rounds"]) + 1,
        days=days,
        received=len(result["rows"]) + result["malformed"],
        calls=result["calls"],
        error=result["error"],
        accepted=0,
        **counts,
    )
    return {"jobs": jobs, "seen": seen, "rounds": [*state["rounds"], entry]}


def reconcile(state):
    rows = evidence(state["jobs"], state["readings"], state["plan"]["currency"])
    rounds = state["rounds"]
    return {
        "evidence": [*state["evidence"], *rows],
        "jobs": [],
        "rounds": [*rounds[:-1], {**rounds[-1], "accepted": len(rows)}],
    }


def route(state):
    if state["rounds"][-1]["error"] or len(state["rounds"]) >= MAX_ROUNDS:
        return "write"
    return "broaden" if len(state["evidence"]) < state["plan"]["target"] else "write"
