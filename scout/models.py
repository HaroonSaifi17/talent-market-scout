"""Contracts at the human, model and report boundaries."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .market import Plan, Question, Request, pay
from .report import distribution, ranks


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Intake(Contract):
    role: str = Field(default="", max_length=100)
    location: str = Field(default="", max_length=100)
    work: Literal["Remote", "On-site", "Hybrid", "Any"] = "Any"
    level: Literal["", "Junior", "Senior", "Lead", "Staff"] = ""
    currency: str = Field(default="", pattern="^([A-Z]{3})?$")
    target: int = Field(default=20, ge=1, le=300)
    days: int = Field(default=30, ge=7, le=90)
    review: bool = False
    mode: Literal["snapshot", "live"] = "live"


class Draft(Contract):
    country: str
    variants: list[str] = Field(max_length=4)
    questions: list[Question] = Field(max_length=2)


class Edit(Contract):
    titles: list[str] = Field(min_length=1, max_length=5)
    days: int = Field(ge=7, le=90)
    target: int = Field(ge=1, le=300)

    @model_validator(mode="after")
    def valid_titles(self):
        if any(not t or len(t) > 100 for t in self.titles):
            raise ValueError("Each title needs 1 to 100 characters.")
        return self


class Selection(Contract):
    titles: list[str] = Field(min_length=1, max_length=3)
    pages: int = Field(ge=1, le=3)


class Annotation(Contract):
    id: str
    relevant: bool
    skills: list[str] = Field(max_length=16)
    pay_issue: Literal["", "Conflicting pay", "One-sided range", "Variable or non-base pay"]


class Batch(Contract):
    items: list[Annotation]


class Pay(Contract):
    low: float | None
    high: float | None
    currency: str | None
    period: str | None
    disclosed: bool
    annual_midpoint: float | None
    excluded: str | None


class Source(Contract):
    id: str
    employer: str
    title: str
    location: str
    date: str
    url: str = Field(pattern=r"^https?://")
    skills: list[str]
    pay: Pay


class Finding(Contract):
    topic: str
    text: str
    confidence: Literal["High", "Medium", "Low"]
    n: int = Field(ge=0)
    ids: list[str]


class Rank(Contract):
    name: str
    count: int
    ids: list[str]


class Demand(Contract):
    count: int
    recent_ids: list[str]
    employers: list[Rank]


class Compensation(Contract):
    currency: str
    period: Literal["annual"]
    disclosed_ids: list[str]
    disclosure_pct: float | None
    comparable_ids: list[str]
    median: float | None
    q1: float | None
    q3: float | None


class Band(Contract):
    low: float
    high: float
    currency: str
    period: Literal["annual"]


class Recommendation(Contract):
    title: str
    salary_band: Band | None
    skills: list[str]
    action: str


class Outlook(Contract):
    label: Literal["Favourable", "Competitive", "Hard to fill"]
    reason: str


class SearchRound(Contract):
    number: int
    days: int
    received: int
    duplicates: int
    outside_window: int
    invalid: int
    calls: list[str]
    error: str
    accepted: int


class RunNotes(Contract):
    as_of: str
    original: Request
    request: Request
    questions: list[dict[str, str]]
    plan: Plan
    rounds: list[SearchRound]
    postings_analysed: int
    assumptions: list[str]


class Brief(Contract):
    summary: str
    insights: list[Finding]
    recommendations: Recommendation
    hiring_outlook: Outlook
    demand: Demand
    compensation: Compensation
    skills: list[Rank]
    run_notes: RunNotes
    evidence: list[Source]

    @model_validator(mode="after")
    def verify_evidence(self):
        rows = [r.model_dump() for r in self.evidence]
        ids = {r.id for r in self.evidence}
        if not (len(rows) == len(ids) == self.demand.count):
            raise ValueError("Mismatched posting count")
        for item in self.insights:
            if not (item.n == len(item.ids) == len(set(item.ids)) and set(item.ids) <= ids):
                raise ValueError("Untraceable finding")
        if distribution(rows, self.run_notes.plan["currency"]) != self.compensation.model_dump():
            raise ValueError("Compensation cannot be reproduced")
        if ranks(rows, "skills") != [r.model_dump() for r in self.skills]:
            raise ValueError("Skills cannot be reproduced")
        if ranks(rows, "employer") != [r.model_dump() for r in self.demand.employers]:
            raise ValueError("Employers cannot be reproduced")
        for row in rows:
            observed = row["pay"]
            issue = observed["excluded"] or ""
            if observed != pay(observed, self.run_notes.plan["currency"], issue):
                raise ValueError("Invalid annual midpoint or disclosure")
        rounds = self.run_notes.rounds
        screened = [r.received - r.duplicates - r.outside_window - r.invalid for r in rounds]
        if any(not 0 <= r.accepted <= n for r, n in zip(rounds, screened, strict=True)):
            raise ValueError("Invalid search pass count")
        if sum(screened) != self.run_notes.postings_analysed:
            raise ValueError("Mismatched number of screened ads")
        if sum(r.accepted for r in rounds) != len(rows):
            raise ValueError("Mismatched number of accepted ads")
        return self
