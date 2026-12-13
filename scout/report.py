"""Build every client-facing claim from the same immutable observations."""

import re
from collections import defaultdict
from datetime import date
from statistics import median, quantiles
from urllib.parse import quote


def ranks(rows, field):
    groups = defaultdict(list)
    for row in rows:
        names = row[field] if field == "skills" else [row[field]]
        for name in names:
            if name:
                groups[name].append(row["id"])
    return sorted(
        [{"name": k, "count": len(v), "ids": v} for k, v in groups.items()],
        key=lambda item: (-item["count"], item["name"].lower()),
    )


def distribution(rows, currency):
    disclosed = [r["id"] for r in rows if r["pay"]["disclosed"]]
    matched = {
        r["id"]: r["pay"]["annual_midpoint"]
        for r in rows
        if r["pay"]["annual_midpoint"] is not None
    }
    amounts = list(matched.values())
    q1 = q3 = None
    if len(amounts) >= 2:
        q1, _, q3 = [round(x, 2) for x in quantiles(amounts, n=4, method="inclusive")]
    return {
        "currency": currency,
        "period": "annual",
        "disclosed_ids": disclosed,
        "disclosure_pct": round(100 * len(disclosed) / len(rows), 1) if rows else None,
        "comparable_ids": list(matched),
        "median": round(median(amounts), 2) if amounts else None,
        "q1": q1,
        "q3": q3,
    }


def insight(topic, text, ids, rows, weak=False):
    companies = {r["employer"] for r in rows if r["id"] in ids and r["employer"]}
    strength = "Low"
    if len(ids) >= 8 and len(companies) >= 3:
        strength = "Medium"
    if len(ids) >= 30 and len(companies) >= 8:
        strength = "High"
    if weak:
        strength = {"High": "Medium", "Medium": "Low", "Low": "Low"}[strength]
    return {"topic": topic, "text": text, "confidence": strength, "n": len(ids), "ids": ids}


def outlook(n, recent, companies, short):
    if n < 8 or short:
        return {
            "label": "Competitive",
            "reason": "Provisional planning default. The sample is too thin to judge hiring pressure.",
        }
    if recent >= 30 and companies >= 10:
        return {
            "label": "Hard to fill",
            "reason": f"{recent} recent ads and {companies} employers in the sample suggest strong competition.",
        }
    if recent <= 2 and 0 < companies <= 3:
        return {
            "label": "Favourable",
            "reason": f"Only {recent} recent ads across a sample of {companies} employers suggest limited competing demand.",
        }
    return {
        "label": "Competitive",
        "reason": f"{companies} employers appear in the sample. Make the pay range and role scope clear up front.",
    }


def money(num):
    return f"{num:,.0f}"


def assemble(state):
    req, plan = state["request"], state["plan"]
    rows = sorted(state["evidence"], key=lambda r: (r["date"], r["id"]), reverse=True)
    n = len(rows)
    ids = [r["id"] for r in rows]
    as_of = date.fromisoformat(state["as_of"])
    recent = [r["id"] for r in rows if (as_of - date.fromisoformat(r["date"])).days < 7]
    firms = ranks(rows, "employer")
    skills = ranks(rows, "skills")
    currency = plan["currency"]
    pay = distribution(rows, currency)
    paid = pay["comparable_ids"]
    observed = pay["disclosed_ids"]
    short = n < plan["target"]
    snapshot = req["mode"] == "snapshot"
    notes = list(dict.fromkeys(state["notes"]))
    if short:
        notes.append(
            f"Below target ({n} of {plan['target']}) after {len(state['rounds'])} search {'pass' if len(state['rounds']) == 1 else 'passes'}. Treat the sample as directional."
        )
    if snapshot:
        notes.append(
            "Historical, hand-selected observations. Dates are the displayed posting dates. Skill lists are curated and some pay ranges are rounded by the board."
        )
    elif plan["provider"] == "Himalayas":
        notes.append(
            "The remote feed reports last update dates. Eligibility includes worldwide roles and may have timezone restrictions."
        )
    else:
        notes.append(
            "Adzuna creation dates and location matching. Only non-predicted amounts are used, assumed annual in local currency. Descriptions may be truncated."
        )
    notes.extend(
        [
            "Each unique ad counts once. These are sampled postings, not a market total or a measure of candidate supply.",
            "Pay uses one midpoint per complete range in the selected currency, without FX conversion. The middle 50% uses inclusive quartiles.",
        ]
    )
    if any(r["pay"]["period"] in {"hourly", "weekly", "monthly", "fortnightly"} for r in rows):
        notes.append(
            "Annual equivalents use 2,080 hours, 52 weeks, 26 fortnights or 12 months. Contractor benefits may differ."
        )
    weak = (
        short
        or any(r["error"] for r in state["rounds"])
        or any("failed twice" in note for note in notes)
    )
    ads = "ad" if n == 1 else "ads"
    employers = "employer" if len(firms) == 1 else "employers"
    place = "the United States" if req["location"] == "United States" else req["location"]
    area = f"{req['role']} in {place}"
    scope = f" over {plan['days']} days"
    if n:
        line = f"{n} matching {ads} across {len(firms)} named {employers}{scope}. The last seven days account for {len(recent)} of them."
    else:
        line = "No matching ads were verified. Check provider access, title variants and geography before drawing conclusions."
    insights = [insight("Demand", line, ids, rows, weak)]
    if firms:
        top = firms[0]["count"]
        tied = [f for f in firms if f["count"] == top]
        if len(tied) == len(firms) and len(firms) > 1:
            employer = (
                f"All {len(firms)} employers have {top} ad{'s' if top != 1 else ''} each, including "
                + ", ".join(f["name"] for f in firms[:3])
                + "."
            )
        else:
            employer = ", ".join(f["name"] for f in tied[:3]) + (
                f" leads with {top} {'ad' if top == 1 else 'ads'}."
                if len(tied) == 1
                else f" lead with {top} ads each."
            )
        insights.append(
            insight("Employers", employer, [i for f in tied for i in f["ids"]], rows, weak)
        )
    if n:
        insights.append(
            insight(
                "Disclosure",
                f"Pay disclosed in {len(observed)} of {n} {ads} ({pay['disclosure_pct']:g}%). Comparable ranges in {len(paid)}.",
                ids,
                rows,
                weak,
            )
        )
    band = None
    pay_text = (
        f"No comparable annual pay in {currency}. Confirm budget directly with the hiring manager."
    )
    if paid:
        pay_text = f"Median annual midpoint {currency} {money(pay['median'])}."
        if len(paid) >= 2:
            pay_text += f" The middle 50% spans {money(pay['q1'])}–{money(pay['q3'])}."
        if len(paid) >= 5 and len(paid) >= n * 0.25:
            band = {"low": pay["q1"], "high": pay["q3"], "currency": currency, "period": "annual"}
        else:
            pay_text += " Too little coverage for a recommended band."
    insights.append(insight("Compensation", pay_text, paid, rows, weak or len(paid) < n / 2))
    for skill in skills[:3]:
        insights.append(
            insight(
                "Skills",
                f"{skill['count']} of {n} {ads} {'mentions' if n == 1 else 'mention'} {skill['name']}.",
                skill["ids"],
                rows,
                weak,
            )
        )
    lead = [s["name"] for s in skills[:3] if s["count"] >= 2]
    headline = f"For {area}, Scout found {n} matching {ads} from {len(firms)} named {employers}."
    if n:
        headline += (
            " Lead with " + " and ".join(lead[:2]) + "."
            if lead
            else " Validate the skill requirements before publishing."
        )
        if band:
            headline += f" The median annual midpoint is {currency} {money(pay['median'])}."
        else:
            headline += " There is too little comparable pay to propose a band."
    else:
        headline += " The search is inconclusive. Check access and scope before making an offer."
    action = (
        "Validate the range against level and contract type before publishing."
        if band
        else "Confirm an internal budget before advertising a range."
    )
    if band and any(r["pay"]["period"] == "hourly" for r in rows):
        action = "Separate contractor rates from base salaries before setting a permanent offer."
    elif band and not req["level"] and any("senior" in r["title"].lower() for r in rows):
        action = "This band mixes levels. Set seniority first and rerun before pricing the offer."
    return {
        "summary": headline,
        "insights": insights,
        "recommendations": {
            "title": req["role"],
            "salary_band": band,
            "skills": lead,
            "action": action,
        },
        "hiring_outlook": outlook(n, len(recent), len(firms), weak),
        "demand": {"count": n, "recent_ids": recent, "employers": firms},
        "compensation": pay,
        "skills": skills,
        "run_notes": {
            "as_of": state["as_of"],
            "original": state["original"],
            "request": req,
            "questions": state["answers"],
            "plan": plan,
            "rounds": state["rounds"],
            "postings_analysed": len(state["readings"]),
            "assumptions": notes,
        },
        "evidence": rows,
    }


def safe(value):
    return re.sub(r"([\\`*_{}\[\]<>|])", r"\\\1", " ".join(str(value).split()))


def markdown(brief):
    run = brief["run_notes"]
    req = run["request"]
    rec = brief["recommendations"]
    band = rec["salary_band"]
    forecast = brief["hiring_outlook"]
    price = (
        f"{band['currency']} {money(band['low'])}–{money(band['high'])} per year"
        if band
        else "Withheld"
    )
    lines = [
        f"# {safe(req['role'])} · {safe(req['location'])}",
        f"{run['as_of']} · {req['work']} · {run['plan']['provider']} · {req['mode']}",
        safe(brief["summary"]),
        f"**{forecast['label']}** — {safe(forecast['reason'])}",
        "## Suggested job ad",
        f"**{safe(rec['title'])}** · {price}",
        "Lead skills — " + (safe(", ".join(rec["skills"])) or "Insufficient repeated mentions"),
        rec["action"],
        "## Findings",
    ]
    for item in brief["insights"]:
        lines.append(
            f"- **{item['topic']}** — {safe(item['text'])} _{item['confidence']} · n={item['n']}_"
        )
    lines += [
        "## Search record",
        f"{run['postings_analysed']} screened · {brief['demand']['count']} matched · {run['plan']['days']} days · target {run['plan']['target']} · {safe(', '.join(run['plan']['titles']))}",
    ]
    if not run["questions"]:
        lines.append("No clarification needed.")
    for q in run["questions"]:
        lines.append(f"- {safe(q['question'])} → {safe(q['answer'])}")
    for r in run["rounds"]:
        lines.append(
            f"- Pass {r['number']} ({r['days']} days) — {r['received']} returned, {r['duplicates']} duplicates, {r['accepted']} new matches. {safe(r['error'])}"
        )
    lines.extend("- " + safe(note) for note in run["assumptions"])
    if brief["evidence"]:
        lines += [
            "## Source ledger",
            "The JSON links each finding to these IDs. Amounts below are as observed.",
            "| ID | Employer and posting | Date | Pay | Skills |\n|---|---|---|---|---|",
        ]
        for row in brief["evidence"]:
            pay = row["pay"]
            salary = (
                f"{pay['currency'] or '?'} {money(pay['low']) if pay['low'] else '?'}–{money(pay['high']) if pay['high'] else '?'} {pay['period'] or '?'}"
                if pay["disclosed"]
                else "—"
            )
            if pay["excluded"] and pay["disclosed"]:
                salary += f" ({pay['excluded']})"
            url = quote(row["url"], safe=":/?=&%+@,;#")
            source = (
                "[Adzuna](https://www.adzuna.co.uk/) · "
                if run["plan"]["provider"] == "Adzuna"
                else ""
            )
            lines.append(
                f"| {row['id']} | {source}[{safe(row['employer'])} · {safe(row['title'])}]({url}) | {row['date']} | {safe(salary)} | {safe(', '.join(row['skills']))} |"
            )
    return "\n\n".join(s.rstrip() for s in lines).replace("|\n\n| ", "|\n| ") + "\n"
