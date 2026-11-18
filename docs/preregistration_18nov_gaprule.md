# Pre-registration, 18 Nov 2026: M7b, the crowd-vs-analysts gap rule

**Status.** Written and committed **before any return of this rule is computed**; the commit is tagged
`prereg-gaprule-2026-11-18`. Secondary and exploratory: the idea was formed **after** seeing the A1 accuracy
comparison (we know the crowd's median was closer than the FactSet consensus in 57 of 80 headline events), but
**before** looking at any stock return conditioned on the gap. Labelled this way on every table and slide line.
Same conventions as M7 (`docs/decisions.md`, "M7 - trading rule, PRE-SPECIFICATION") unless stated. This text is not
edited after the tag; results go to `docs/decisions.md`.

**Idea.** If the market's expectation is anchored on the analyst consensus and the crowd knows better, the gap
between the two says which way the KPI surprise relative to analysts will go before the release.

## The rule (one rule, no variants, no tuning)
- **Signal:** g = good-news sign x (ln(crowd T-1 DKW median) - ln(FactSet consensus x unit multiplier)) for level
  KPIs; good-news sign x (crowd median - consensus) / 100 for percent KPIs. Crowd median: the M4 T-1 snapshot.
  Consensus: `data/reference/analyst_kpi_consensus.csv`.
- **Threshold 0:** long the stock if g > 0, short if g < 0, no trade if g = 0 or missing.
- **Universe:** events with `event_study_ok`, a good-news sign (no headcount KPIs), a crowd T-1 median, and a
  consensus in the headline-by-note sample (`headline_sample` True: definition notes excluded) whose snapshot is
  strictly before the release date. **One trade per firm and day 0:** if a firm has several such events that day,
  the one with the largest Kalshi volume gives the signal.
- **Entry, exit, return, costs:** exactly as M7: enter at the close of the T-1 snapshot day, exit at the close of
  day +1; return = position x (stock return - beta x SPY return), beta from [-250,-30]; cost = one full
  Corwin-Schultz spread with the overnight-gap adjustment, as in the current `run_m7.py`.
- **Samples:** main = day 0 confident; full = all. As M7.

## Reported (both samples)
1. Number of trades, distinct weeks and firms; share long.
2. Hit rate with a Clopper-Pearson 95% interval; mean gross and net return per trade with week-block bootstrap 95%
   intervals (9,999 draws); percentile of the mean gross return among 9,999 shuffled-sign placebos (seed 20598).
3. **Link 1, direction:** share of trades where sign(g) equals the sign of the good-news-signed KPI surprise
   relative to the consensus (actual vs consensus), with an exact binomial p.
4. **Link 2, price:** CAR[0,+1] on g (one row per trade), week-clustered SEs and wild cluster bootstrap p.
Minimum of 10 trades and 5 weeks for any test (plan.md section 9); otherwise descriptive only.

**Decision rule (as M7).** The rule "works" only if, in the main sample, the net mean return's bootstrap interval
excludes zero and the placebo percentile is above 97.5 or below 2.5. Otherwise "not profitable".

**Expectation recorded now:** link 1 holds more often than not (direction right in more than half of the trades);
link 2 is weak (the analysts' KPI surprise explained almost nothing of CAR[0,+1] in M6b-3), so the net mean return
is near zero after costs. Small sample: roughly 40-60 trades expected.

**Not evaluated:** any threshold other than 0, other holding periods, options or volatility trades, the
out-of-sample events (no FactSet consensus collected for them).
