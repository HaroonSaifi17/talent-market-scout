"""Bounded adapters. Credentials and raw response bodies never enter graph state."""

import html
import json
import os
import re
import time
from datetime import UTC, datetime
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request as HttpRequest
from urllib.request import urlopen

from .market import CURRENCIES, Plan, Posting, Request, clean, key, number

ROOT = Path(__file__).resolve().parents[1]


class ProviderError(Exception):
    """A safe message that can be displayed directly."""


def get_json(url: str, params: dict) -> dict:
    req = HttpRequest(
        url + "?" + urlencode(params),
        headers={"Accept": "application/json", "User-Agent": "TalentScout/1.0"},
    )
    for attempt in range(3):
        delay = 2**attempt
        try:
            with urlopen(req, timeout=10) as response:
                raw = response.read(8_000_001)
            if len(raw) > 8_000_000:
                raise ProviderError("Response over 8 MB. Narrow the search.")
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ProviderError("Unexpected provider response.")
            return data
        except HTTPError as error:
            reason = f"Jobs API returned HTTP {error.code}."
            if error.code not in {408, 429, 500, 502, 503, 504}:
                raise ProviderError(reason + " Check credentials and market.") from None
            retry = error.headers.get("Retry-After") if error.headers else None
            if retry:
                if not retry.isdigit() or int(retry) > 6:
                    raise ProviderError(reason + " Retry later.") from None
                delay = int(retry)
        except (URLError, HTTPException, TimeoutError, OSError, ValueError):
            reason = "Jobs API unreachable or returned invalid JSON."
        if attempt == 2:
            raise ProviderError(reason + " Three attempts exhausted.") from None
        time.sleep(delay)


def text_only(value) -> str:
    return clean(html.unescape(re.sub(r"<[^>]*>", " ", str(value or ""))))[:5000]


def from_himalayas(row: dict, as_of: str) -> Posting | None:
    def day(t):
        return datetime.fromtimestamp(float(t), UTC).date().isoformat()

    if row.get("expiryDate") and day(row["expiryDate"]) < as_of:
        return None
    locations = row["locationRestrictions"]
    if not isinstance(locations, list):
        raise ValueError
    return Posting(
        title=clean(row["title"]),
        employer=clean(row["companyName"]),
        location=", ".join(locations) or "Worldwide",
        url=clean(row["applicationLink"]),
        date=day(row["pubDate"]),
        description=text_only(row.get("description")),
        low=number(row.get("minSalary")),
        high=number(row.get("maxSalary")),
        period=clean(row.get("salaryPeriod") or "annual").lower(),
        currency=clean(row.get("currency")).upper() or None,
    )


def from_adzuna(row: dict, country: str) -> Posting:
    # The API supplies annualised amounts for its country market. Don't pass
    # a salary prediction off as an employer disclosure.
    observed = str(row.get("salary_is_predicted", "")).lower() in {"0", "false"}
    return Posting(
        title=clean(row["title"]),
        employer=clean((row.get("company") or {}).get("display_name")),
        location=clean(row["location"]["display_name"]),
        url=clean(row["redirect_url"]),
        date=clean(row["created"])[:10],
        description=text_only(row.get("description")),
        low=number(row.get("salary_min")) if observed else None,
        high=number(row.get("salary_max")) if observed else None,
        period="annual",
        currency=CURRENCIES.get(country),
    )


def fetch_page(req: Request, plan: Plan, query: str, page: int, as_of: str):
    if req["mode"] == "snapshot":
        rows = json.loads((ROOT / "samples/observations.json").read_text())
        return [r for r in rows if page == 1 and key(query) in key(r["title"])], 0
    remote = plan["provider"] == "Himalayas"
    if remote:
        data = get_json(
            "https://himalayas.app/jobs/api/search",
            {"q": query, "country": plan["country"].upper(), "page": page, "sort": "recent"},
        )
    else:
        app_id = os.getenv("ADZUNA_APP_ID")
        app_key = os.getenv("ADZUNA_APP_KEY")
        if not (app_id and app_key):
            raise ProviderError(
                "Adzuna credentials missing. Set ADZUNA_APP_ID and ADZUNA_APP_KEY in .env."
            )
        data = get_json(
            f"https://api.adzuna.com/v1/api/jobs/{plan['country']}/search/{page}",
            {
                "app_id": app_id,
                "app_key": app_key,
                "what": query,
                "where": req["location"],
                "max_days_old": plan["days"],
                "sort_by": "date",
                "results_per_page": 50,
            },
        )
    raw = data.get("jobs" if remote else "results")
    if not isinstance(raw, list):
        raise ProviderError("Jobs API returned an unrecognised schema.")
    jobs = []
    invalid = 0
    for row in raw:
        try:
            job = from_himalayas(row, as_of) if remote else from_adzuna(row, plan["country"])
            if job:
                jobs.append(job)
        except (KeyError, ValueError, TypeError, OverflowError, OSError, AttributeError):
            invalid += 1
    return jobs, invalid


def collect(req: Request, plan: Plan, titles: list[str], pages: int, as_of: str) -> dict:
    rows = []
    malformed = 0
    calls = []
    error = ""
    for title in titles:
        for page in range(1, pages + 1):
            calls.append(f"{title} · {page}")
            try:
                jobs, bad = fetch_page(req, plan, title, page, as_of)
            except ProviderError as exc:
                error = str(exc)
                break
            rows.extend(jobs)
            malformed += bad
            if not jobs:
                break
        if error:
            break
    return {"rows": rows, "malformed": malformed, "calls": calls, "error": error}
