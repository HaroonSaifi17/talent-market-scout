"""Local single-user entry point for the CLI and web application."""

import argparse
import os
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID, uuid4

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.store.sqlite import SqliteStore
from pydantic import ValidationError

from .graph import begin, build, config, resume
from .report import markdown
from .samples import CASES, request, save


@contextmanager
def application():
    load_dotenv()
    model = None
    if os.getenv("OPENAI_API_KEY"):
        model = ChatOpenAI(
            model=os.getenv("SCOUT_MODEL") or "gpt-4.1-mini",
            base_url=os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1",
            timeout=45,
            max_retries=1,
        )
    Path("runs").mkdir(exist_ok=True)
    with (
        SqliteSaver.from_conn_string("runs/threads.sqlite") as saver,
        SqliteStore.from_conn_string("runs/preferences.sqlite") as store,
    ):
        store.setup()
        yield build(model, saver=saver, store=store)


def current(graph, thread):
    snapshot = graph.get_state(config(thread))
    if snapshot.interrupts:
        return {"thread": thread, "prompt": snapshot.interrupts[0].value}
    if brief := snapshot.values.get("brief"):
        return {"thread": thread, "brief": brief, "markdown": markdown(brief)}
    raise ValueError("No completed run or pending question found for that thread.")


def cli(graph, args):
    thread = args.resume or uuid4().hex
    print(f"Thread {thread}")
    if not args.resume:
        req = (
            request(args.sample)
            if args.sample
            else {
                "role": args.role,
                "location": args.location,
                "currency": args.currency,
                "work": args.work,
                "target": args.target,
                "days": args.days,
                "level": args.level,
            }
        )
        begin(graph, thread, {**req, "review": args.review})
    status = current(graph, thread)
    while prompt := status.get("prompt"):
        if prompt["kind"] == "clarify":
            reply = {q["field"]: input(q["text"] + " ") for q in prompt["questions"]}
        else:
            plan = prompt["plan"]
            print(
                f"{plan['provider']} · {plan['country'].upper()} · {plan['currency']} · press Enter to approve each field"
            )

            def edit(label, value):
                return input(f"{label} [{value}] ").strip() or value

            reply = {
                "titles": edit("Titles", ", ".join(plan["titles"])).split(","),
                "days": edit("Days", plan["days"]),
                "target": edit("Target", plan["target"]),
            }
        try:
            resume(graph, thread, reply)
        except ValidationError as exc:
            print(exc.errors()[0]["msg"])
            continue
        status = current(graph, thread)
    folder = Path("runs") / thread
    save(folder, status["brief"])
    print(status["markdown"])
    print(f"Saved to {folder}")


def main():
    parser = argparse.ArgumentParser(description="Scout a hiring market")
    parser.add_argument("--web", action="store_true")
    parser.add_argument("--open", action="store_true", help="Open the web app in your browser")
    parser.add_argument("--port", type=int, default=8040)
    parser.add_argument("--sample", choices=list(CASES))
    parser.add_argument("--role", default="")
    parser.add_argument("--location", default="")
    parser.add_argument("--work", choices=["Remote", "Hybrid", "On-site", "Any"], default="Any")
    parser.add_argument("--level", choices=["Junior", "Senior", "Lead", "Staff"], default="")
    parser.add_argument("--currency", type=str.upper, default="")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--target", type=int, default=20)
    parser.add_argument("--review", action="store_true")
    parser.add_argument("--resume", type=lambda x: UUID(x).hex)
    args = parser.parse_args()
    try:
        with application() as graph:
            if args.web:
                from .web import serve

                serve(graph, args.port, launch=args.open)
            else:
                cli(graph, args)
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Use --resume THREAD for a pending prompt.")
    except ValidationError as exc:
        parser.error(exc.errors()[0]["msg"])
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
