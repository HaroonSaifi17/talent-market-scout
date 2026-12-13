"""Search policy and evidence preparation. No network or model calls."""

import hashlib
import math
import re
from datetime import date
from typing import Literal, TypedDict
from urllib.parse import urlsplit

SNAPSHOT = "2026-12-13"
BATCH_SIZE = 16
MAX_ROUNDS = 3
FACTORS = {"hourly": 2080, "weekly": 52, "fortnightly": 26, "monthly": 12, "annual": 1}
CURRENCIES = {
    "us": "USD",
    "gb": "GBP",
    "in": "INR",
    "ca": "CAD",
    "au": "AUD",
    "nz": "NZD",
    "br": "BRL",
    "za": "ZAR",
    "sg": "SGD",
    "ch": "CHF",
    "pl": "PLN",
    "mx": "MXN",
}
CURRENCIES.update(dict.fromkeys("de at fr es it nl be ie pt".split(), "EUR"))


class Request(TypedDict):
    role: str
    location: str
    work: Literal["Remote", "On-site", "Hybrid", "Any"]
    level: str
    currency: str
    target: int
    days: int
    review: bool
    mode: Literal["snapshot", "live"]


class Plan(TypedDict):
    titles: list[str]
    country: str
    currency: str
    provider: str
    days: int
    target: int


class Question(TypedDict):
    field: Literal["role", "location"]
    text: str


class Posting(TypedDict):
    title: str
    employer: str
    location: str
    url: str
    date: str
    description: str
    low: float | None
    high: float | None
    period: str | None
    currency: str | None


class Candidate(Posting):
    id: str


class Reading(TypedDict):
    id: str
    relevant: bool
    skills: list[str]
    pay_issue: str


def clean(value) -> str:
    return " ".join(str(value or "").split())


def key(s: str) -> str:
    return " ".join(re.findall(r"[\w+#]+", s.casefold()))


def questions(req: Request) -> list[Question]:
    role, place = key(req["role"]), key(req["location"])
    vague = {
        "",
        "unknown",
        "any",
        "whatever",
        "not sure",
        "idk",
        "n a",
        "unsure",
        "anything",
        "yes",
        "no",
        "same",
        "i don t know",
    }
    result = []
    if len(role) < 2 or role in vague | {
        "engineer",
        "designer",
        "analyst",
        "developer",
        "manager",
        "specialist",
        "consultant",
        "staff",
        "someone",
    }:
        examples = {
            "designer": "product, graphic or industrial design",
            "engineer": "software, civil or mechanical engineering",
            "analyst": "data, finance or business analysis",
        }
        example = examples.get(role, "a specific job title or discipline")
        result.append(
            {"field": "role", "text": f"Which role should we search for? Specify {example}."}
        )
    if len(place) < 2 or place in vague | {"remote", "here", "local", "anywhere"}:
        result.append(
            {
                "field": "location",
                "text": "Which country or local market should candidates be based in?",
            }
        )
    elif place in {
        "texas",
        "california",
        "georgia",
        "washington",
        "florida",
        "new york state",
        "ontario",
        "victoria",
    }:
        result.append(
            {
                "field": "location",
                "text": f"Which city in {req['location']}, or should we cover the entire region? Include the country.",
            }
        )
    return result


def make_plan(req: Request, country: str, variants: list[str], default: str = "") -> Plan:
    country = country.lower()
    if not re.fullmatch("[a-z]{2}", country):
        raise ValueError("Provide a location with its country.")
    titles = list(dict.fromkeys(t.strip()[:100] for t in [req["role"], *variants] if t.strip()))
    currency = req["currency"] or default or CURRENCIES.get(country, "USD")
    return Plan(
        titles=titles[:5],
        country=country,
        currency=currency,
        days=req["days"],
        target=req["target"],
        provider="Himalayas" if req["work"] == "Remote" else "Adzuna",
    )


def broaden(plan: Plan) -> Plan:
    # A new window also reconsiders older records excluded on the previous pass.
    return {**plan, "days": min(180, plan["days"] + 30)}


def number(value) -> float | None:
    try:
        x = float(value)
        return x if math.isfinite(x) and 0 < x <= 1e10 and not isinstance(value, bool) else None
    except (ValueError, TypeError, OverflowError):
        return None


def dedupe(rows: list[Posting], seen: list[str], as_of: str, days: int):
    known, fresh = set(seen), []
    counts = {"outside_window": 0, "duplicates": 0, "invalid": 0}
    for job in rows:
        try:
            link = urlsplit(job["url"])
            age = (date.fromisoformat(as_of) - date.fromisoformat(job["date"])).days
            if not job["title"] or not link.hostname or link.scheme not in ("https", "http"):
                raise ValueError
        except (TypeError, ValueError, KeyError):
            counts["invalid"] += 1
            continue
        if not 0 <= age < days:
            counts["outside_window"] += 1
            continue
        # Preserve query strings for job boards where the ID is in the query.
        tokens = {job["url"].split("#")[0]}
        if job["employer"] and job["description"]:
            tokens.add(
                "|".join(key(job[k]) for k in ("employer", "title", "location", "description"))
            )
        hashes = {hashlib.sha256(s.encode()).hexdigest()[:16] for s in tokens}
        if known & hashes:
            counts["duplicates"] += 1
            continue
        known.update(hashes)
        fresh.append({**job, "id": hashlib.sha256(job["url"].encode()).hexdigest()[:10]})
    return fresh, sorted(known), counts


ALIASES = {
    "PostgreSQL": ["postgres", "postgresql"],
    "Apache Spark": ["spark", "apache spark"],
    "AWS": ["amazon web services", "aws"],
    "JavaScript": ["js", "javascript"],
    "Google Cloud": ["gcp", "google cloud", "google cloud platform"],
    "Node.js": ["node.js", "nodejs", "node js"],
    "Kubernetes": ["k8s", "kubernetes"],
    "React": ["reactjs", "react.js", "react"],
    "Data modeling": ["data modelling", "data modeling"],
    "Design systems": ["design systems", "design system"],
    "User research": ["user research", "ux research"],
    "Wireframing": ["wireframing", "wireframes"],
    "Prototyping": ["prototype", "prototyping"],
    "Machine learning": ["machine learning", "ml"],
    "Excel": ["excel", "microsoft excel"],
}
KNOWN = [
    "Python",
    "SQL",
    "Java",
    "Snowflake",
    "Azure",
    "Tableau",
    "Power BI",
    "Airflow",
    "dbt",
    "PySpark",
    "Data governance",
    "Data pipelines",
    "Databricks",
    "Terraform",
    "Docker",
    "Git",
    "MySQL",
    "TypeScript",
    "Figma",
    "Usability testing",
    "Interaction design",
    "Visual design",
    "Product analytics",
    "Claude",
    "Lovable",
    "HTML",
    "CSS",
    "Linux",
    "C++",
    "C#",
    "Salesforce",
    "SAP",
    "Go",
    "Rust",
    "Swift",
    "React Native",
]
ALIASES.update({name: [name.lower()] for name in KNOWN})
NAMES = {v: name for name, variants in ALIASES.items() for v in variants}


def skills_in(text: str, suggestions: list[str] | None = None) -> list[str]:
    """Only accept short, literal mentions. Count canonical skills once per posting."""
    result = {}
    for raw in ALIASES if suggestions is None else suggestions:
        token = clean(raw).casefold()
        if (
            not token
            or len(token) > 48
            or len(token.split()) > 6
            or re.search(r"[<>\[\]{}|]", token)
        ):
            continue
        name = NAMES.get(token, token.capitalize())
        for variant in ALIASES.get(name, [token]):
            if re.search(r"(?<!\w)" + re.escape(variant) + r"(?!\w)", text, re.I):
                result[name.casefold()] = name
                break
    return sorted(result.values(), key=str.casefold)


def literal_read(job: Candidate, req: Request, plan: Plan) -> Reading:
    title = " " + re.sub(r"\bsr\b", "senior", key(job["title"])) + " "
    match = any(" " + key(t) + " " in title for t in plan["titles"])
    if req["level"]:
        match = match and key(req["level"]) in title.split()
    if req["work"] in ("On-site", "Hybrid"):
        match = match and key(req["work"]) in key(job["description"] + " " + title)
    return Reading(id=job["id"], relevant=match, skills=skills_in(job["description"]), pay_issue="")


def pay(job: Candidate, currency: str, issue: str) -> dict:
    lo, hi = number(job["low"]), number(job["high"])
    result = {
        "low": lo,
        "high": hi,
        "currency": job["currency"],
        "period": job["period"],
        "disclosed": bool(lo or hi),
        "annual_midpoint": None,
        "excluded": None,
    }
    if not (lo or hi):
        result["excluded"] = "No observed pay"
    elif not lo or not hi:
        result["excluded"] = "One-sided range"
    elif hi < lo:
        result["excluded"] = "Inverted range"
    elif job["currency"] != currency:
        result["excluded"] = "Different or missing currency"
    elif job["period"] not in FACTORS:
        result["excluded"] = "Unknown period"
    elif issue:
        result["excluded"] = issue
    else:
        result["annual_midpoint"] = round((lo + hi) * FACTORS[job["period"]] / 2, 2)
    return result


def evidence(jobs: list[Candidate], readings: list[Reading], currency: str) -> list[dict]:
    by_id = {r["id"]: r for r in readings}
    rows = []
    for job in jobs:
        r = by_id[job["id"]]
        if r["relevant"]:
            rows.append(
                {
                    **{k: job[k] for k in ("id", "title", "location", "employer", "url", "date")},
                    "skills": skills_in(job["description"], r["skills"]),
                    "pay": pay(job, currency, r["pay_issue"]),
                }
            )
    return rows
