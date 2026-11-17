# Pre-registration, 17 Nov 2026: four additions before the presentation

**Status.** Written and to be committed **before** any of the data below is collected or computed. The
commit that adds this file is tagged `frozen-2026-11-17`; the tag is the evidence. Everything here is
**secondary** to M4 and M6, as in section 9 of `plan.md`, and is labelled "secondary" on every table,
figure and slide line. Common conventions are those of `plan.md` section 9 (errors, weeks, bootstrap and
permutation draws, seed 20598, minimum of 10 events and 5 weeks for any test, descriptive rows otherwise).
No variable is added, dropped or redefined after seeing results; anything extra is labelled
"not pre-registered". This text is not edited after the tag; results go to `decisions.md`.

**What we already know (we are not blind).** On the 21 headline comparisons collected on 16 Nov the
crowd's T-1 median was closer than the FactSet consensus in 15 (p 0.078), 1.9% against 4.4% mean
absolute log error, DM-HLN p 0.048, week-block p 0.051; 8 of the 21 are Tesla. |CAR[0,+1]| on implied
dispersion is already in M6 (no relation for earnings releases; positive for 23 standalone releases); it
is **not** re-tested here.

## A1. Analysts vs crowd on every event FactSet covers

**Question.** Is the crowd's T-1 implied median more accurate than the FactSet KPI consensus?

**Population.** Every event in `events.parquet` with a crowd density at T-1, a realised value and a
release date, and not `snap_excluded` or `release_suspect`. The 54 already in
`factset_kpi_consensus_raw.csv` are kept as they are.

**Collection rule (fixed before looking).** FactSet Estimate History, daily consensus mean, the last value
**strictly before the release's ET date**; also n_estimates, low, high, standard deviation and the date.
The FactSet item is chosen by matching the **contract rules text** (what Kalshi settles on), never by
looking at the realised value or the crowd's forecast. If the item's definition differs from the
contract (scope, units, segment), the row gets a note and goes to the "definition differs" group, which is
excluded from the headline exactly as by the existing note rule in `tools/build_analyst_consensus.py`.
No item, or no estimate at the date: the row is kept with `available = 0`. Rows are only appended.
Collected by Claude in the browser; the human spot-check covers 10 random new rows (seed 20598).

**Headline test (same definitions as the existing headline row of `m4_analysts.csv`).** Level KPIs, crowd
main sample, FactSet snapshot within 1 day of the crowd snapshot. d = |log error crowd| - |log error
analysts|. Reported: n events / firms / weeks; mean and median absolute error of each; mean d with a
week-block bootstrap 95% interval; DM-HLN p; week-block p; crowd win rate with an exact binomial p.
**Decision rule:** "crowd more accurate" if mean d < 0 with week-block p < 0.05 **and** DM-HLN p < 0.05;
"analysts more accurate" if the same holds with mean d > 0; otherwise "no detectable difference".

**Pre-specified robustness rows (all reported, none replaces the headline).**
1. **New events only**: the events not in the 16 Nov file. This is the cleanest test, because the
   hypothesis was formed on the old 21.
2. **One vote per firm**: average d within each firm, then an exact sign test across firms (removes the
   Tesla weight).
3. Without Tesla.
4. All crowd densities (full sample) and percent KPIs, separately.

## A2. FactSet EPS replaces Yahoo EPS

The EPS surprise in M6 (EPS control) and M6b-3 is recomputed with the **FactSet EPS consensus mean, last
daily value strictly before the release's ET date**, and the actual EPS on the same FactSet basis (same
GAAP / adjusted basis as the consensus). Specifications unchanged. The Yahoo version stays as a
robustness row. Collected for every earnings-day event in the M6b-3 sample.

## A3. Frozen-code out-of-sample test

**Freeze.** The code at tag `frozen-2026-11-17` (`src/`, `tools/`) is the code that scores new events.
Only two new scripts are allowed: a downloader run on Kaggle and `tools/run_oos.py`, which calls the
frozen functions and does not change any estimation choice. If a frozen function fails on a new event
(a bug, not a choice), the fix is logged and the event is reported both ways.

**New events.** Company KPI events whose release is **after** 2026-11-17 18:00 ET (after this tag) and that
have settled on Kalshi by the re-download (planned 3-4 Dec 2026). Same filters as the M4 main sample.

**Reported.** Number of events, firms and weeks; median and mean absolute log error of the T-1 implied
median, with a bootstrap 95% interval of the median; share of realised values inside the crowd's central
80% interval (expected 80%); PIT values listed. **Pre-stated expectation:** the median error is close to
the in-sample 0.95%. "Consistent with the in-sample result" if 0.95% lies inside the out-of-sample 95%
interval. With fewer than 10 events: descriptive only. Event study on these events: descriptive only.

## A4. Live forecast for an event after the presentation

**Market (rule fixed now).** The company KPI ladder with the highest Kalshi volume among those still open
at the snapshot whose release is expected after 11 Dec 2026; expected choice: Tesla Q4 2026 deliveries
(release about 2 Jan 2027). **Snapshot:** a Kaggle download a few days before the talk; the density uses
the frozen `density.py` (DKW, last trade carried forward). **Published forecast:** implied median, 10th
and 90th percentiles, P(above each strike), snapshot time, Kalshi volume. The raw snapshot and a JSON
with the forecast are committed (SHA quoted on the slide) before the talk. **Evaluation after the
release:** absolute log error and PIT value. One event says nothing about accuracy; the slide says so.

## Not done, on purpose

No new trading rules, no new CNN variants, no new event-study specifications. The |CAR| on dispersion
result stays as it is in M6 (secondary, unplanned for standalone releases).
