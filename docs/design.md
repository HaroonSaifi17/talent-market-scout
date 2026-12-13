# Why Scout checks relevance before counting

A search for a data engineer can return ads for people who work *with* one. Counting those results before checking the job would let a noisy first page end the search. Scout makes the stop decision after it has read the postings.

## One graph, two decisions

An explicit LangGraph state holds the original request, corrections, plan, search history and evidence. A model proposes equivalent titles and selects page depth through a bound tool. The tool fixes the provider, country and search budget in Python. Each pass removes duplicates and sends batches of 16 new ads to the model. Only verified IDs and literal skill mentions can enter the brief. If the sample is short, the graph widens the window by 30 days and tries again, at most twice. A provider outage stops the loop so a rate limit cannot trigger another search.

## Pausing safely

When “Designer” could mean different jobs, the graph asks for a discipline. The interrupt lives in its own node because LangGraph restarts that node on resume. SQLite saves the pending question. A reply uses the same thread ID and returns to assessment, so “not sure” prompts again. An optional second pause lets the operator edit titles, dates and target before any jobs API call. A separate Store remembers currency across live searches.

## From evidence to advice

In the historical engineering example, six of eight ads disclose pay. One quotes only a floor. The five complete ranges yield a median annual midpoint of USD 126,000. Counting the floor as a fixed offer would move the median. Python pools individual observations across batches and computes inclusive quartiles. Pydantic checks the figures and evidence references before either export.

## Where it fails

A job board reveals advertised demand. It cannot establish applicant supply or time to hire. The outlook is a demand proxy, especially weak in small samples. Reposts can survive deduplication, a remote listing may restrict time zones, and snippets can hide pay or qualifications. Annualized hourly rates omit differences in benefits. A hand-selected snapshot demonstrates the arithmetic but cannot establish market prevalence.

## Next experiment

Label a stratified set of job ads with two recruiters. Measure relevance precision, skill recall and pay exclusions by role and source. Then compare the outlook against actual time to a qualified shortlist before using it to recommend a hiring timeline.
