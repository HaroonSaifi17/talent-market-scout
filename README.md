# Scout · Talent market briefs

![Python](https://img.shields.io/badge/Python-3.12%E2%80%933.14-3776ab) ![uv](https://img.shields.io/badge/uv-DE5FE9)

[Explore both briefs](https://haroonsaifi17.github.io/talent-market-scout/) · [Watch the walkthrough · 2m 47s](https://haroonsaifi17.github.io/talent-market-scout/watch.html) · [Read the one-page design note](https://haroonsaifi17.github.io/talent-market-scout/design.pdf)

Scout turns a role and a location into a hiring brief. It asks for missing details, searches job ads, checks relevance and suggests a title, skills and a pay band when the evidence supports one. Select a figure to inspect its sources.

**Why do eight matching ads yield five salary observations?** In the engineering sample, two omit pay and one lists only a starting salary. Click **Pay disclosed** to inspect all six disclosures. Click **Median pay** to see the five ranges behind the $126,000 median.

[![Scout web app with salary ranges by employer and skill counts for a US data engineer](docs/workspace.png)](https://haroonsaifi17.github.io/talent-market-scout/)

The hosted reader lets you explore and export the two historical briefs. New searches run in the local Python app. The [walkthrough](docs/walkthrough.mp4) shows a search in Chromium and the graph in Neovim, edited in Remotion with locally generated Kokoro narration and [English captions](docs/walkthrough.vtt). The design note is available as [PDF](docs/design.pdf) or [text](docs/design.md).

| Historical example | Clarification | Evidence | Outputs |
|---|---|---|---|
| Data Engineer, US remote | [None](samples/clear/questions.json) | Eight ads, six pay disclosures, five complete ranges. | [PDF](samples/clear/brief.pdf) · [Markdown](samples/clear/brief.md) · [JSON](samples/clear/brief.json) |
| Designer, US remote | [Which discipline?](samples/ambiguous/questions.json) | Senior product design. Three passes added two, three and one new match. | [PDF](samples/ambiguous/brief.pdf) · [Markdown](samples/ambiguous/brief.md) · [JSON](samples/ambiguous/brief.json) |

## Run locally

Install [uv](https://docs.astral.sh/uv/getting-started/installation/). On macOS or Linux, the launcher installs the locked dependencies and opens Scout. No credentials are needed for a sample search.

```bash
git clone https://github.com/HaroonSaifi17/talent-market-scout.git
cd talent-market-scout
./start
```

On Windows or for manual startup, run `uv sync --locked --python 3.12` followed by `uv run --locked python -m scout.app --web`. Open [Scout on port 8040](http://127.0.0.1:8040). To use another port, append `--port 8041`.

### Try the review loop

1. Select **New brief** or press **N**. Under **Sample data**, choose **Designer**.
2. Check **Review the plan before fetching ads** and select **Start search**.
3. Refresh while the question is open. Reply with `Senior Product Designer` and inspect the search plan.
4. Approve it, then open **Run notes**. With a target of eight the search stops after three passes at six. Repeat with a target of four and it stops after two passes at five.
5. Select a skill or an employer’s salary range. Check the source links and export the report as JSON, Markdown or a print-ready PDF.

**Sample data** runs the graph against [14 historical observations](samples/README.md) without external requests. It substitutes deterministic title planning, tool arguments and skill matching for the model. Its scope is US remote data engineering and product design. **Live search** uses the configured model and real API calls. A failed live request never switches to sample data.

For a read-only, offline version of both briefs, run `python3 -m scout.portable` with Python 3.12 and open `runs/reader.html`. This command needs no third-party packages.

### Live setup

Copy `.env.example` to `.env` and fill in the relevant values. Restart the app after changes. Keep the file local.

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY` | Required for live planning, tool selection and analysis. Live calls may incur charges. |
| `SCOUT_MODEL` | Defaults to `gpt-4.1-mini`. Choose an available model with tool calling and structured output. |
| `OPENAI_BASE_URL` | Optional compatible service endpoint. Use only a service you trust with your credentials and inputs. |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | Required for local or regional searches. [Get credentials](https://developer.adzuna.com/). |

For **Remote**, enter a country. The [Himalayas search API](https://himalayas.app/docs/remote-jobs-api) supports country eligibility without a jobs API key. Its date is the last update and worldwide matches can qualify. For **Any**, **Hybrid** or **On-site**, enter a city or region and country. The [Adzuna job search API](https://developer.adzuna.com/docs/search) uses the country market and location. Access and permitted uses depend on the [Adzuna terms](https://developer.adzuna.com/docs/terms_of_service). Scout uses listing fields only, with no salary estimation product.

### Terminal

```bash
uv run python -m scout.app --sample clear
uv run python -m scout.app --sample ambiguous --review
uv run python -m scout.app --role "Product Designer" --location "United States" --work Remote --target 12 --review
uv run python -m scout.app --role "Data Analyst" --location "Bengaluru, India" --currency INR
```

The CLI prints a thread ID. Leave at a question with Ctrl+C, then run `uv run python -m scout.app --resume THREAD_ID` in the same directory. Results go to `runs/THREAD_ID/`. The web app keeps its last thread ID in local storage. Both clients store unencrypted checkpoints in `runs/threads.sqlite`. The separate SQLite LangGraph Store in `runs/preferences.sqlite` remembers the last explicitly selected live currency for the local user. Explicit currency wins over memory, then the country default applies. No exchange rates are used.

## How the graph works

```mermaid
flowchart LR
  A[Assess request] -->|Unclear| Q[Clarify · interrupt]
  Q -->|Resume| A
  A -->|Review enabled| P[Edit plan · interrupt]
  P -->|Approve| F[Fetch with tool]
  A -->|Clear| F
  F -->|Send batches| B[Analyse]
  F -->|No new rows| M[Merge]
  B --> M
  M -->|Short and under budget| R[Add 30 days]
  R --> F
  M -->|Enough, exhausted or unavailable| W[Validate brief]
```

- [Graph and checkpoints](scout/graph.py) implement the two routing decisions. A dedicated [interrupt](https://docs.langchain.com/oss/python/langgraph/interrupts) node has no external effects before the pause. `Command(resume=...)` supplies the reply on the same thread. A vague reply returns to assessment.
- [Prompts and tools](scout/reasoning.py) use LangChain structured output for planning and per-ad analysis. The [bound tool](https://docs.langchain.com/oss/python/integrations/chat/openai) accepts one to three approved titles and one to three pages per title. Geography and credentials stay outside the arguments. Malformed tool calls and batches get one repair attempt, then a documented deterministic fallback. An unparseable intake plan stops before fetching.
- [Providers](scout/providers.py) cap a page request at three attempts with a ten-second socket timeout. A long rate-limit delay ends the search. Earlier successes survive. These transport attempts are independent of the three search passes.
- [Market rules](scout/market.py) filter by date and deduplicate first by URL, then by normalized employer, title, location and description together. New rows go to [Send](https://reference.langchain.com/python/langgraph/types/Send) workers in groups of 16 with four concurrent tasks at most. Each worker must return every supplied ID exactly once. Relevance is checked before [deciding to broaden](scout/policy.py).
- [Report math](scout/report.py) pools individual observations. The [Pydantic brief](scout/models.py) checks support counts, evidence references, ranks and pay statistics. `run_notes.postings_analysed` counts unique ads screened across batches. `demand.count` counts the subset that passed relevance checks. The report text is composed from these values so a language model cannot rewrite the numbers.

### State at a glance

| Fields | Meaning |
|---|---|
| `original`, `request`, `as_of` | Initial input, current corrected request and fixed UTC reference date |
| `pending`, `answers` | Questions awaiting a response and the recorded conversation |
| `plan`, `rounds` | Allowed searches and a record of each attempt, including errors and yield |
| `seen`, `jobs` | Fingerprints across attempts and the current new postings |
| `readings`, `notes` | Append-only parallel results and caveats, merged with list addition |
| `evidence`, `brief` | Accepted observations with source IDs and the validated final export |

## Interpreting a brief

**Pay.** Disclosure means at least one positive observed amount. A complete range in the requested currency contributes one annual midpoint. Predicted Adzuna values, inverted ranges, unknown periods, one-sided ranges and flagged conflicts cannot set the band. Annual factors are 2,080 hours, 52 weeks, 26 fortnights or 12 months. The report uses the median and inclusive 25th and 75th percentiles. A suggested band requires at least five comparable observations and 25% coverage, a practical guard against pricing from one or two ads. A low-confidence band is a conversation starter.

**Evidence.** Skills must occur literally in the text or match a known variant. The assignment of confidence is a heuristic. High requires at least 30 supporting ads from eight employers, Medium requires eight from three, and Low covers the rest. The employer minimum reduces the influence of repeated hiring at one company. A shortfall, provider error or analysis fallback lowers confidence by one tier. Pay coverage below half also triggers that discount. The brackets describe support, not statistical confidence intervals.

**Outlook.** Thirty recent ads and ten distinct employers suggest *Hard to fill*. At most two recent ads in a sample with one to three named employers suggests *Favourable*. Other cases are *Competitive*. Fewer than eight ads, incomplete coverage or failed analysis use *Competitive* as a visibly provisional default. Recent means the last seven calendar days including the reference date. These are operational thresholds, not a validated time-to-hire forecast.

## Checks

```bash
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run python -m scout.samples
git diff --exit-code samples
uv run python -m scout.portable
node tests/reader.cjs
```

The graph suite uses actual checkpointing and tool execution with test doubles for external calls. It includes a restart during a pause, correction after a vague reply, plan edits, 217 postings, malformed IDs and cross-user memory isolation. The reader check exercises the JavaScript renderer with DOM sinks in Node. No API keys are needed for these checks.

## Limits

The server listens on loopback and handles one request at a time. It has no multi-user authentication. Live mode sends the hiring request and up to 5,000 characters per ad to the model provider. Avoid confidential details. Larger targets can be expensive. The target is a stopping rule, so a pass can overshoot it. The window can grow by 60 days in total.

The sample is bounded by provider coverage, page limits and search rank. Reposts can survive deduplication, similar ads can collapse, and locations and employer names are imperfect. A remote posting may restrict time zones. Snippets can omit skills or pay. Unknown country defaults fall back to USD for reporting and unrecognized Adzuna currencies are excluded from pay comparisons. Advertised demand alone cannot establish talent supply, actual offers or time to hire.


The web app bundles [DM Sans](scout/static/OFL.txt) under the SIL Open Font License.
