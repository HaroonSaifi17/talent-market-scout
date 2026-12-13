"""Pure policy and provider checks. No credentials, network or graph runtime."""

import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from scout import market, policy, providers, report
from scout.samples import request


def observation(**changes):
    return {**json.loads((providers.ROOT / "samples/observations.json").read_text())[0], **changes}


class Market(unittest.TestCase):
    def test_question_targets(self):
        self.assertEqual(market.questions(request("clear")), [])
        vague = {**request("clear"), "role": "Engineer", "location": "Texas"}
        self.assertEqual([q["field"] for q in market.questions(vague)], ["role", "location"])
        self.assertEqual(
            market.questions({**vague, "role": "Civil Engineer", "location": "Austin, TX"}), []
        )

    def test_vague_reply_is_not_a_plan(self):
        state = policy.start(request("ambiguous"))
        state["pending"] = market.questions(state["request"])
        reply = policy.answer(state, {"role": "Not sure"})
        self.assertEqual(len(market.questions(reply["request"])), 1)
        self.assertEqual(state["original"]["role"], "Designer")

    def test_short_answers_retain_context_and_verbatim_history(self):
        state = policy.start({**request("clear"), "role": "Engineer", "location": "Texas"})
        state["pending"] = market.questions(state["request"])
        update = policy.answer(state, {"role": "Software", "location": "statewide"})
        self.assertEqual(update["request"]["role"], "Software Engineer")
        self.assertEqual(update["request"]["location"], "Texas (entire region)")
        self.assertEqual(update["answers"][1]["answer"], "statewide")

    def test_skill_aliases_and_non_mentions(self):
        text = "Postgres, PostgreSQL POSTGRES. React.js and React, JS. MySQL."
        self.assertEqual(market.skills_in(text), ["JavaScript", "MySQL", "PostgreSQL", "React"])
        self.assertEqual(
            market.skills_in(text, ["PostgreSQL", "SQL", "Docker", "Postgres"]), ["PostgreSQL"]
        )

    def test_reconsider_older_skip_unsafe_and_future(self):
        rows = [observation(date=date) for date in ["2026-11-01", "not a date", "2027-01-01"]]
        rows.append(observation(url="javascript:bad"))
        fresh, seen, stats = market.dedupe(rows, [], market.SNAPSHOT, 30)
        self.assertFalse(fresh)
        self.assertEqual(stats, {"outside_window": 2, "invalid": 2, "duplicates": 0})
        fresh, _, _ = market.dedupe(rows, seen, market.SNAPSHOT, 60)
        self.assertEqual(len(fresh), 1)

    def test_dedup_across_pages_by_content_and_url(self):
        a = observation()
        fresh, seen, _ = market.dedupe([a, a], [], market.SNAPSHOT, 30)
        self.assertEqual(len(fresh), 1)
        fresh, _, stats = market.dedupe(
            [{**a, "url": "https://example.org/another"}, a], seen, market.SNAPSHOT, 30
        )
        self.assertFalse(fresh)
        self.assertEqual(stats["duplicates"], 2)

    def test_periods_and_non_comparable_pay(self):
        for period, multiplier in market.FACTORS.items():
            pay = market.pay(observation(low=45, high=55, period=period), "USD", "")
            self.assertEqual(pay["annual_midpoint"], 50 * multiplier)
        for changes in (
            {"low": None},
            {"high": None},
            {"currency": "INR"},
            {"period": None},
            {"low": float("inf")},
            {"low": -1},
            {"high": True},
            {"high": 1},
        ):
            pay = market.pay(observation(**changes), "USD", "")
            self.assertTrue(pay["disclosed"])
            self.assertIsNone(pay["annual_midpoint"])
        self.assertIsNone(market.pay(observation(), "USD", "Conflicting pay")["annual_midpoint"])

    def test_missing_pay_and_singleton(self):
        no = market.pay(observation(low=None, high=None), "USD", "")
        yes = market.pay(observation(low=150, high=150), "USD", "")
        rows = [{"pay": no, "id": "a"}, {"pay": yes, "id": "b"}]
        result = report.distribution(rows, "USD")
        self.assertEqual(
            (result["median"], result["q1"], result["disclosure_pct"]), (150, None, 50)
        )
        self.assertIsNone(report.distribution([], "USD")["disclosure_pct"])

    def test_201_rows_unequal_batches_have_one_global_median(self):
        rows = [
            observation(
                url=f"https://example.org/{i}",
                employer=f"Employer {i}",
                low=i,
                high=i,
                description="Postgres PostgreSQL",
            )
            for i in range(1, 202)
        ]
        jobs, _, _ = market.dedupe(rows, [], market.SNAPSHOT, 30)
        req = request("clear")
        plan = market.make_plan(req, "us", [])
        readings = [market.literal_read(j, req, plan) for j in reversed(jobs)]
        evidence = market.evidence(jobs, readings, "USD")
        stats = report.distribution(evidence, "USD")
        self.assertEqual((stats["q1"], stats["median"], stats["q3"]), (51, 101, 151))
        self.assertEqual(report.ranks(evidence, "skills")[0]["count"], 201)

    def test_no_results_and_retry_budget(self):
        state = policy.start(request("clear"))
        state.update(plan=market.make_plan(state["request"], "us", []), readings=[])
        for expected in ("broaden", "broaden", "write"):
            state.update(
                policy.ingest(state, {"rows": [], "malformed": 0, "error": "", "calls": []})
            )
            state.update(policy.reconcile(state))
            self.assertEqual(policy.route(state), expected)
            if expected == "broaden":
                state["plan"] = market.broaden(state["plan"])
        brief = report.assemble(state)
        self.assertIsNone(brief["recommendations"]["salary_band"])
        self.assertIn("inconclusive", report.markdown(brief))
        self.assertTrue(all(x["confidence"] == "Low" for x in brief["insights"]))

    def test_saved_figures_are_reproducible(self):
        for name, median, expected in [("clear", 126000, [8]), ("ambiguous", 158750, [2, 3, 1])]:
            folder = providers.ROOT / "samples" / name
            brief = json.loads((folder / "brief.json").read_text())
            self.assertEqual(brief["compensation"], report.distribution(brief["evidence"], "USD"))
            self.assertEqual(brief["compensation"]["median"], median)
            self.assertEqual([r["accepted"] for r in brief["run_notes"]["rounds"]], expected)
            self.assertEqual(report.markdown(brief), (folder / "brief.md").read_text())
            self.assertEqual(brief["skills"], report.ranks(brief["evidence"], "skills"))


class Providers(unittest.TestCase):
    def test_adzuna_excludes_predictions(self):
        row = {
            "salary_is_predicted": "1",
            "salary_min": 100,
            "salary_max": 120,
            "created": "2026-12-12T00:00Z",
            "title": "RN",
            "location": {"display_name": "Boston"},
            "redirect_url": "https://example.org/job",
        }
        self.assertIsNone(providers.from_adzuna(row, "us")["low"])
        self.assertEqual(providers.from_adzuna({**row, "salary_is_predicted": 0}, "us")["low"], 100)

    def test_himalayas_dates_and_html(self):
        row = {
            "title": "Data Engineer",
            "locationRestrictions": [],
            "companyName": "Example",
            "description": "<b>Python</b> &amp; SQL",
            "applicationLink": "https://example.org/1",
            "pubDate": 1797145411,
            "expiryDate": 1802329411,
        }
        job = providers.from_himalayas(row, market.SNAPSHOT)
        self.assertEqual((job["date"], job["description"]), ("2026-12-13", "Python & SQL"))
        self.assertIsNone(providers.from_himalayas(row, "2027-12-12"))

    @patch("scout.providers.time.sleep")
    @patch("scout.providers.urlopen")
    def test_retry_bounded_and_redacted(self, fetch, sleep):
        for error, attempts in [
            (TimeoutError(), 3),
            (HTTPError("private", 429, "busy", {}, None), 3),
            (HTTPError("private", 429, "busy", {"Retry-After": "60"}, None), 1),
            (HTTPError("private", 403, "bad", {}, None), 1),
        ]:
            fetch.reset_mock()
            fetch.side_effect = error
            with self.assertRaises(providers.ProviderError) as failure:
                providers.get_json("https://example.org", {"app_key": "private"})
            self.assertNotIn("private", str(failure.exception))
            self.assertEqual(fetch.call_count, attempts)

    @patch("scout.providers.fetch_page")
    def test_partial_provider_failure_stops_new_searches(self, page):
        page.side_effect = [([observation()], 0), providers.ProviderError("Rate limited")]
        req = request("clear")
        result = providers.collect(
            req, market.make_plan(req, "us", []), ["Data Engineer"], 2, market.SNAPSHOT
        )
        self.assertEqual(len(result["rows"]), 1)
        self.assertEqual(policy.route({"rounds": [result]}), "write")
