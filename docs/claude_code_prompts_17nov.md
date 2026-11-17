# Claude Code prompts, 17 Nov 2026 (paste one at a time, in order)

## Prompt 1 (Sonnet 5.5): commit, freeze, re-run

```
Read docs/preregistration_17nov.md and the last entry of docs/decisions.md ("17 Nov 2026 – credibility
checks"). Do exactly this, in order:
1. git add docs/preregistration_17nov.md docs/decisions.md docs/claude_code_prompts_17nov.md
   data/reference/release_overrides.csv ; commit with the message "Pre-registration 17 Nov (A1-A4) and
   five day-0 corrections" ; then git tag -a frozen-2026-11-17 -m "Code freeze for the out-of-sample
   test (docs/preregistration_17nov.md)" ; git push origin main --follow-tags. Print the commit hash and
   the tag time. Do NOT edit docs/preregistration_17nov.md, now or later.
2. Rebuild the event table with the five new overrides, check that day0 changed as stated for the five
   events (KXSCHW-26OCTACCTS, KXSE-26AUGQPU, KXSE-26NOVGMV, KXSE-26NOVQPU, KXSPOTIFYSUBS-25-Q2) and nothing
   else changed, then re-run M4, M6, M6 robustness, M7 and M6b exactly as before. Update
   reports/slides_material/results_summary.md, outline.md and qa.md where numbers moved, and add a short
   "Re-run after the 17 Nov day-0 corrections" entry to decisions.md with old -> new for every headline
   number. pytest -q must pass. Commit and push.
```

## Prompt 2 (Fable 5.2): code for the pre-registered additions (do not run on new data yet)

```
First commit, on their own, the data files collected after the tag (data/reference/factset_kpi_consensus_raw.csv,
factset_kpi_units.csv, analyst_kpi_consensus.csv, factset_eps_consensus_raw.csv and the A1/A2 entry in docs/decisions.md)
with the message "A1/A2 FactSet data collected after tag frozen-2026-11-17", and push.
Then read docs/preregistration_17nov.md in full. Implement the code it needs, without changing any existing
estimation function in src/ (the tag frozen-2026-11-17 must keep scoring the same way). Write tests first
where it makes sense; pytest -q must pass. Do not run anything on data that does not exist yet.

A1 (expanded analyst comparison). data/reference/factset_kpi_consensus_raw.csv will grow (rows are only
appended; same columns). Make tools/build_analyst_consensus.py and run_m4.py handle the larger file and add
the pre-specified rows to reports/tables/m4_analysts.csv: (1) "new events only" = events not in the
16 Nov file (store the list of the original 54 event_tickers in data/reference/factset_batch1_events.txt
now, from git history at commit 2f99d89); (2) "one vote per firm" = mean d within firm, exact sign test
across firms; (3) without Tesla; (4) full sample and percent KPIs separately. Keep the existing headline
definition and decision rule exactly as written in the pre-registration, and print the verdict.

A2 (FactSet EPS). A new file data/reference/factset_eps_consensus_raw.csv will arrive with columns:
event_ticker, stock_ticker, company, fiscal_period, release_date, snapshot_date, eps_basis, mean,
n_estimates, low, high, std_dev, actual, actual_basis, note, available, source. Write
tools/build_eps_factset.py that turns it into the EPS surprise used by M6 (EPS control) and M6b-3, with
the same look-ahead guard as benchmarks.analyst_forecasts (snapshot_date strictly before the release ET
date). Add a switch so run_m6.py and run_m6b.py report FactSet EPS as the main EPS rows and the Yahoo
version as robustness rows. Same specifications otherwise.

A3 (frozen out-of-sample test). (a) Add a mode to kaggle/kalshi_download (and push.py) that downloads only
company KPI events settled after a given date, same output format. (b) Write tools/run_oos.py: it builds
the event rows and densities for those events by calling the frozen functions only, applies the M4 main
sample filters, and writes reports/tables/oos_accuracy.csv with exactly the quantities listed in A3
(n events/firms/weeks, median and mean absolute log error with a bootstrap 95% interval of the median,
share inside the central 80% interval, PIT values) and the "consistent with 0.95%" verdict. Only events
whose release is after 2026-11-17 18:00 ET. Fewer than 10 events: descriptive only. Test it on a few old
events with a fake cutoff date to show it reproduces their M4 numbers, then stop.
Also write the steps for a DRY RUN on about 26 Nov (download what has settled, run run_oos.py, check for
crashes and missing fields, write nothing to reports/ except reports/tables/oos_dryrun.csv, which is
labelled 'dry run, not the result') and for the FINAL run on 3-4 Dec, in docs/oos_runbook.md.

A4 (live forecast). (a) Add a Kaggle mode that snapshots OPEN company KPI ladders (all strikes, last trade,
bid, ask, volume, close time). (b) tools/live_forecast.py: pick the market by the rule in A4, compute the
density with the frozen density.py, and write reports/live_forecast/<event>_<snapshot>.json (median,
q10, q90, P(above each strike), snapshot time, volume) plus the raw snapshot, and a small figure.
Do not run it until I say so (planned 3-4 Dec).

Log everything in decisions.md, commit and push.
```

## Prompt 3 (Sonnet 5.5): packaging

```
1. Write README.md for a grader who has 10 minutes: the question in two sentences, the headline results
   table (numbers from reports/slides_material/results_summary.md, each with its file), how to reproduce
   (install, Kaggle steps, one command), the repository map, the pre-registrations and the frozen tag, and
   the known limitations (from docs/review_m9.md). No claim without a source file.
2. Add tools/reproduce_all.py (or a Makefile) that rebuilds every table and figure from data/raw in the
   right order, and say in the README which steps need Kaggle.
3. notebooks/walkthrough.ipynb: a short, read-only tour of the main results that loads the CSVs in
   reports/tables and shows the key figures, with 1-2 plain sentences per result. No new computation.
Commit and push.
```

## Prompt 4 (Fable 5.2): only after the expanded FactSet files are in data/reference

```
Run A1 and A2 of docs/preregistration_17nov.md on the new files exactly as pre-registered, re-run M4, M6
and M6b, and write the results to decisions.md (old -> new), results_summary.md, outline.md and qa.md.
Then draw the hero figure reports/slides_material/figures/crowd_vs_analysts.png: one point per headline
event, x = analysts' absolute log error, y = crowd's, log axes, 45-degree line, Tesla in a separate colour,
n and the verdict in the title. 300 dpi. Commit and push.
```
