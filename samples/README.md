# Reading the examples

These dated examples use public [Himalayas](https://himalayas.app/) posting pages and a small, manually curated set of observations. Each row in [observations.json](observations.json) links to its source. Its description field is a compact list of observed skills, not a copy of the job description. Some figures use board-rounded ranges where exact figures were unavailable. Jobs may close and links may expire.

The sample date is 13 December 2026. The examples demonstrate graph behavior and calculation on historical evidence. They are deliberately separate from a live model or API benchmark. The selected ads are not representative of the full market.

| Run | Input | Human decision | Accepted by pass | Pay observations |
|---|---|---|---|---|
| [Clear](clear/brief.md) | Data Engineer, US remote | None | 8 | 6 disclosures, 5 complete ranges |
| [Ambiguous](ambiguous/brief.md) | Designer, US remote | Senior Product Designer | 2 + 3 + 1 | 6 ranges, including one hourly |

In the [Team Velocity listing](https://himalayas.app/companies/team-velocity/jobs/senior-mid-level-data-engineer), USD 120,000 is a starting salary. The sample records a lower bound. In the design example, the [Paradigm listing](https://himalayas.app/companies/paradigm-information-services-inc/jobs/senior-product-designer) quotes USD 60–65 per hour. At 2,080 hours per year that yields a midpoint of USD 130,000.

Run `uv run python -m scout.samples` to regenerate both directories. Each contains a brief in JSON and Markdown plus the questions and answers in a separate JSON file. The accompanying one-page PDFs are prints of the Overview tab. To update them, open the corresponding sample in the app, choose **Export**, then **Print or save PDF** and turn off browser headers and footers. Live searches never silently substitute this dataset.
