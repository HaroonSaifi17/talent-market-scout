"""Exercise real LangGraph, SQLite and LangChain tools. Only external endpoints are doubled."""

import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.store.sqlite import SqliteStore
from pydantic import ValidationError

from scout import graph, providers, samples
from scout.market import BATCH_SIZE
from scout.models import Batch, Brief, Draft
from scout.web import handle


@pytest.mark.parametrize("case", samples.CASES)
def test_snapshot_matches_checked_in_brief(case):
    actual = samples.run(case)
    assert actual == json.loads((providers.ROOT / "samples" / case / "brief.json").read_text())


def test_restart_and_second_pause(tmp_path):
    file = str(tmp_path / "pause.db")
    with SqliteSaver.from_conn_string(file) as saver:
        first = graph.begin(
            graph.build(saver=saver), "abc", {**samples.request("ambiguous"), "review": True}
        )
        assert first["__interrupt__"][0].value["kind"] == "clarify"
        assert not first["rounds"]
    with SqliteSaver.from_conn_string(file) as saver:
        app = graph.build(saver=saver)
        with pytest.raises(ValueError):
            graph.resume(app, "other", {"role": "Product Designer"})
        again = graph.resume(app, "abc", {"role": "not sure"})
        assert again["__interrupt__"][0].value["kind"] == "clarify"
        review = graph.resume(app, "abc", {"role": "Senior Product Designer"})
        assert review["__interrupt__"][0].value["kind"] == "review"
        assert not review["rounds"]
        with pytest.raises(ValidationError):
            graph.resume(app, "abc", {"titles": [], "days": 30, "target": 1})
        final = graph.resume(
            app, "abc", {"titles": ["Senior Product Designer"], "days": 30, "target": 1}
        )
        assert len(final["answers"]) == 2
        assert final["brief"]["demand"]["count"] == 2
        assert len(final["rounds"]) == 1
        with pytest.raises(ValueError):
            graph.resume(app, "abc", {})


def test_web_same_thread():
    app = graph.build()
    first = handle(app, {"action": "start", "request": samples.request("ambiguous")})
    assert first["prompt"]["kind"] == "clarify"
    assert first == handle(app, {"action": "status", "thread": first["thread"]})
    final = handle(
        app,
        {
            "action": "resume",
            "thread": first["thread"],
            "reply": {"role": "Senior Product Designer"},
        },
    )
    assert final["thread"] == first["thread"]
    assert final["brief"]["demand"]["count"] == 6
    assert "## Source ledger" in final["markdown"]


def test_empty_send_path():
    data = graph.begin(
        graph.build(), "empty", {**samples.request("clear"), "role": "Lighthouse Keeper"}
    )
    assert [r["accepted"] for r in data["rounds"]] == [0, 0, 0]
    assert not data["brief"]["evidence"]


class Model:
    """Emulate just the two model methods, never LangGraph or @tool."""

    def __init__(self, bad=False):
        self.bad = bad
        self.bound = 0
        self.batches = []

    def bind_tools(self, tools, tool_choice):
        self.bound += 1
        assert tools[0].name == tool_choice == "search_jobs"
        query = "Unapproved" if self.bad else "Data Engineer"
        response = SimpleNamespace(
            tool_calls=[{"name": "search_jobs", "args": {"titles": [query], "pages": 1}}]
        )
        return SimpleNamespace(invoke=lambda messages: response)

    def with_structured_output(self, schema, method):
        def send(messages):
            if schema is Draft:
                return Draft(country="US", variants=[], questions=[])
            assert schema is Batch
            jobs = json.loads(messages[1][1])["jobs"]
            self.batches.append(len(jobs))
            return Batch(
                items=[
                    {
                        "id": "invented" if self.bad else j["id"],
                        "relevant": "irrelevant" not in j["title"],
                        "skills": ["Python", "UnseenSkill"],
                        "pay_issue": "",
                    }
                    for j in jobs
                ]
            )

        return SimpleNamespace(invoke=send)


def postings(n):
    from datetime import UTC, datetime

    item = json.loads((providers.ROOT / "samples/observations.json").read_text())[0]
    return [
        {
            **item,
            "url": f"https://example.org/{i}",
            "employer": f"Firm {i}",
            "date": datetime.now(UTC).date().isoformat(),
        }
        for i in range(n)
    ]


LIVE = {**samples.request("clear"), "mode": "live"}


def test_send_fan_in_and_tool_binding():
    model = Model()
    rows = postings(217)
    with patch.object(providers, "fetch_page", return_value=(rows + rows[:3], 0)):
        final = graph.begin(graph.build(model), "large", LIVE)
    assert model.bound == 1
    assert max(model.batches) <= BATCH_SIZE and sum(model.batches) == 217
    assert final["rounds"][0]["duplicates"] == 3
    assert final["brief"]["skills"][0]["count"] == 217
    assert len(final["brief"]["skills"]) == 1


def test_enough_is_decided_after_relevance():
    rows = postings(10)
    for job in rows[:9]:
        job["title"] = "irrelevant"
    with patch.object(providers, "fetch_page", return_value=(rows, 0)):
        final = graph.begin(graph.build(Model()), "few", LIVE)
    assert [r["accepted"] for r in final["rounds"]] == [1, 0, 0]
    assert final["brief"]["run_notes"]["postings_analysed"] == 10
    assert final["brief"]["demand"]["count"] == 1


def test_invalid_tool_and_missing_ids_fall_back():
    model = Model(bad=True)
    with patch.object(providers, "fetch_page", return_value=(postings(8), 0)) as page:
        final = graph.begin(graph.build(model), "repair", LIVE)
    assert page.call_count == 1 and page.call_args.args[2] == "Data Engineer"
    assert model.bound == 2 and len(model.batches) == 2
    assert any("literal" in note for note in final["notes"])
    assert len(final["evidence"]) == 8


def test_currency_persists_only_for_same_user(tmp_path):
    file = str(tmp_path / "store.db")
    with patch.object(providers, "fetch_page", return_value=(postings(8), 0)):
        for thread, user, currency, expected in [
            ("1", "alice", "CAD", "CAD"),
            ("2", "alice", "", "CAD"),
            ("3", "bob", "", "USD"),
        ]:
            with SqliteStore.from_conn_string(file) as store:
                store.setup()
                result = graph.begin(
                    graph.build(Model(), store=store), thread, {**LIVE, "currency": currency}, user
                )
                assert result["plan"]["currency"] == expected


def test_untraceable_claim_fails_validation():
    data = samples.run("clear")
    data["insights"][0]["ids"][0] = "fabricated"
    with pytest.raises(ValidationError):
        Brief.model_validate(data)


def test_midpoint_must_agree_with_original_range():
    data = samples.run("clear")
    row = next(r for r in data["evidence"] if r["pay"]["annual_midpoint"] is not None)
    row["pay"]["low"] += 500
    with pytest.raises(ValidationError, match="annual midpoint"):
        Brief.model_validate(data)


def test_screening_count_must_agree_with_passes():
    data = samples.run("ambiguous")
    data["run_notes"]["postings_analysed"] += 1
    with pytest.raises(ValidationError, match="screened ads"):
        Brief.model_validate(data)
