# M9 review: the repository read as a skeptical referee (16 Nov 2026)

Scope: all of `src/kpi/`, `tools/run_m*.py`, the Kaggle training scripts, `reports/` and `docs/decisions.md`.
Three problems were critical and are **fixed** in this commit; everything else is listed, not fixed.
Numbers quoted are from the tables after the fix.

## Critical (fixed)

**C1. Look-ahead through release dates taken from a later filing.** `src/kpi/events.py:253` (`pick_filing`)
accepts a 10-Q / 10-K, or an 8-K filed days after the earnings release, as "the release". The "pre-release"
snapshot (`events.py:224`) then lies after the true release.
- Evidence: `KXLOW-26AUGTXN` was dated 27 Aug 2026 by a 10-Q, eight days after Lowe's earnings release (its
  sibling `KXLOW-26AUGCOMP` is dated 19 Aug). At its "T-1" snapshot one bin held 93% of the mass and the crowd's
  error was 0.0003. Same pattern: `KXPALANTIR-26Q4` (10-K, 15 days late, and in the event-study main sample
  because the filing was pre-open), `KXPATH-26SEPCUST1M` (10-Q), `KXSBUXA-26NOVHEAD` (10-K, 14 days late).
- Fix: `events.suspect_release` (`events.py:559`, used at `:617`, tested): a release from a 10-Q / 10-K, or an
  earnings-day event dated more than one day after the earliest earnings-day event of the same firm and
  fiscal period, is flagged `release_suspect`, added to `snap_excluded` and removed from `event_study_ok`.
  Manual (checked) times are exempt. Four events are flagged.
- Effect of the fix: the main samples do not change (none of the four passed the quality filter or had a
  signed surprise). Full samples: M4 level KPIs 239 to 237 events (median error unchanged at 1.03%);
  event study 266 to 265 (slope 1.71% to 1.72%, wild p 0.081 to 0.082); M7 trades 104 to 103 (main) and
  218 to 216 (full), verdict unchanged; M6b-1 full-sample volume coefficient -0.47 to -0.45 (wild p 0.15 to 0.17).
- Residual risk: see I2.

**C2. Outputs claimed human verification that has not happened.** The column `human_verified` in the M4 and
M6b tables and two figure titles ("human-verified release times") described rows whose verifier is "Claude
(filings + web), spot-check pending". Renamed to `value_checked_spotcheck_pending` (`tools/run_m4.py:35`,
`tools/run_m6b.py`); figure titles now say "54 events checked against filings (spot-check pending)".

**C3. Every event-table rebuild destroyed part of the verification file.** `events.write_verification_file`
(`events.py:536`) rewrote `reports/tables/events_to_verify.csv` without the `cand_*` columns added by
`tools/prefill_verification.py`. Fixed: columns it does not generate are carried over (tested).

## Important (listed, not fixed)

**I1. "Verified" means checked by Claude, not by a human, and mostly against filing times.** All 54 rows of
`reports/tables/verify/events_verified_claude.csv` say "spot-check pending"; 49 of the 54 release times are
EDGAR acceptance times of the filing that contains the KPI, not wire timestamps; the minutes for
DraftKings, Grab, Schwab and Boeing are placeholders or approximate. M6b-2 was pre-registered for "human-verified release
timestamps" (`docs/plan.md` section 9); the computed version (`tools/run_m6b.py:240`) does not meet that
wording and must be presented as provisional.

**I2. About 265 events still rest on unchecked EDGAR dates.** Among the 54 checked events, 4 of the 51 that
had a date had a wrong day 0 (8%). All four had already been excluded by the "ladder looks resolved" guard
(`events.py:463`), which is reassuring, but the guard needs at least 3 traded strikes that are all at
<= 3c or >= 97c; a thinly traded ladder that only partly moved after an undetected release would pass.
Check made: 22 events have one bin with >= 85% of the mass at T-1; their median error is larger (1.9%)
than the rest (1.0%), i.e. no sign of leaked outcomes after C1. Separately, an after-close EDGAR time for a
release that was actually pre-market gives a day 0 one session late; the Yahoo audit suggests 4 such
events still uncorrected (Schwab Oct 2026, Sea x2, Spotify 2025Q2), all in the full sample only.

**I3. In the full sample a censored median is scored as a forecast error.** When more than half of the mass
lies beyond the last strike the DKW median is placed one grid step outside the ladder (`density.py:118`).
Example: Netflix 2024Q4, 87% of the mass above the top strike of 8M, realised 18.9M, scored as an 81% error.
26 of the 237 full-sample level events (2 of 40 percent events) are of this kind
(`m4_crowd_accuracy.csv`, new column `n_median_outside_ladder`); none is in the main sample. Full-sample
means, the M6b-1 full-sample regression and the "all crowd densities" rows of the analyst table are
affected. Slides should use the main sample and medians.

**I4. Definitions.** (a) Coinbase from 2025Q4: Kalshi settles on spot + stablecoin trading
(`tools/run_m5.py:126`); the crowd's 17% miss on `KXCOINBASE-26MAYVOL` is inside the M4 main sample and may
be a definition disagreement, not a forecast error. (b) Uber trips include Delivery orders, Lyft rides
include bikes and scooters, Airbnb's metric was renamed "Nights and Seats Booked"; none is checked against
the contract text beyond the flag. (c) Seven realised values come from the verification file, not from
Kalshi (`tools/build_realized_verified.py:21`), converted to contract units by hand. (d) Analyst items:
7 of 36 FactSet values are excluded by the note rule (`tools/build_analyst_consensus.py:20`); Boeing's
consensus is 12-13 days older than the crowd's snapshot and stays in the "headline" row.

**I5. Inference.**
- Many specifications, few pre-specified. `m6_regressions.csv` holds about 50 regressions; pre-specified are
  the announcement regression, the M7 rule, the M8 comparison, H1 and H2 of M6b. The standalone
  dispersion result (wild p 0.02) and the earlier pre-drift result (now gone) are among many unplanned tests.
- The within-week permutation p and the wild cluster bootstrap p disagree in the full sample (0.003 against
  0.08 for the announcement slope; 0.003 against 0.15 for the M6b-3 increment). The permutation treats events
  as exchangeable; quote the wild bootstrap.
- `evaluation.dm_hln` (`evaluation.py:41`) treats events as independent; `qtz_block_test`
  (`evaluation.py:59`) is meant for at most 14 blocks and is used with up to 20 weeks in `m4_analysts.csv`.
- H1 (accuracy rises with volume) is "supported" by the pre-registered rule only through the main sample
  (wild p 0.015); the full-sample coefficient has p 0.17, and the effect is in the tail, not the median.
- An in-sample incremental R2 cannot be negative; its bootstrap interval is not a test (stated in the table).

**I6. Post-hoc elements, all labelled but easy to forget on a slide.** The analyst comparison and the
analysts' surprise in M6b-3 (added after the pre-registration); the "FactSet snapshot within 1 day" rows
(added after seeing the horizons); the verified fill of 7 realised values; the `release_suspect` exclusion
(C1, a data correction made after seeing results); the aligned-only row of M6b-3.

**I7. Small and concentrated samples.** Analyst comparison: 21 same-day events, 8 of them Tesla; without
Tesla the crowd is closer in 9 of 13 (2.0% against 2.4%). Benchmarks (D10): 13 events in 3 firms.
Alt data: 17 firm-quarters in 3 firms. Standalone releases: 23 events in 4 firms.

**I8. Weak or unread sources.** EPS estimates are Yahoo's, undocumented (`tools/run_m6.py:88`). The
Gomez-Cram numbers 0.036 and 0.058 are copied from `docs/methodology.md`, not re-read in the paper
(`tools/run_m6b.py:301`).

**I9. RESOLVED (16 Nov, second pass): formulas and architecture checked against the papers.**
- *Corwin-Schultz and Kolari-Pynnonen* were checked against the papers: the formulas were correct. Two refinements
  were added and everything re-run: the **overnight-gap adjustment** of Corwin-Schultz (`eventstudy.corwin_schultz`,
  now takes the closes; applied to the second day of each pair against the raw previous close; tested on exact pair
  arithmetic) and the **half weight for pairs whose [0,+1] windows overlap** in the Kolari-Pynnonen average correlation
  (`eventstudy.kp_average_correlation`: same day 0 weight 1, day 0 one trading day apart weight 0.5, others 0).
  Effect: the mean spread cost of the trading rule rises from 0.80% to 0.87% (main), so the net return per trade moves from
  -0.99% to -1.06% (-2.36 to +0.40%); hit rate, gross return and placebo percentile are unchanged and the verdict stays "not
  profitable". The average residual correlation stays at -0.0001 whether or not adjacent-day pairs are counted (97 adjacent
  pairs in the main sample, mean correlation 0.004), so the Kolari-Pynnonen t of the main sample is 2.44 (p 0.017)
  against a BMP t of 2.42.
- *Jiang-Kelly-Xiu.* The details below are those of the paper's appendix as supplied on 16 Nov (the paper could not be
  fetched automatically): 20-day baseline of 3 blocks of 5x3 convolution, batch norm, leaky ReLU (0.01), max-pool 2x1,
  64 / 128 / 256 channels; first layer vertical stride 3 and dilation 2 for 64x60 images; fully connected layer and
  softmax with 50% dropout; Xavier initialisation; Adam, learning rate 1e-5, batch 128; early stopping after 2 epochs;
  random 70 / 30 train / validation split; ensemble of 5. Our `src/kpi/cnn/model.py` against it (docstring updated, TODO closed):

  | | JKX | ours | status |
  |---|---|---|---|
  | kernel, batch norm, leaky ReLU 0.01, dropout 0.5, batch 128, Adam, ensemble of 5 | as listed | same | same |
  | blocks / filters | 3 / 64-128-256 | 2 / 32-64 | deliberate: thousands of images, not millions (pre-registered, not tuned) |
  | stride, dilation | 3 vertical, 2 | none | forced: our images are 16 x 30 |
  | pooling | 2x1 in every block | 2x1, then 2x2 | choice made before the paper was read; halves the 30 time columns |
  | output | one FC layer, softmax | class head + PIT head + log lifetime input | deliberate: the label is a PIT class |
  | initialisation | Xavier | PyTorch default (Kaiming uniform) | **not a deliberate choice**; never tested |
  | learning rate | 1e-5 | 1e-3 | pre-registered, not tuned; 1e-5 would hardly train in at most 50 epochs on thousands of images (reasoning, not tested) |
  | early stopping | 2 epochs | validation loss, patience 5, best weights restored | pre-registered, not tuned |
  | split | random 70 / 30 | **by time** (train before 1 Jun 2026, validation June-July, test after 31 Jul) | deliberate and required (hard rule 2): markets of the same week share shocks, so a random split leaks |

  Conclusion: not a replication. Slides say "a small CNN in the style of JKX" and list the differences when asked (Q&A 13).

**I10. (RESOLVED 17 Nov) CNN inputs were not rebuilt after the date corrections.** `cnn_company_events.csv` had been exported
before the overrides and before C1, so up to 4 company images held post-release prices. Company events were re-exported,
images rebuilt, and both CNN runs re-scored on the same 166 test events (pre-training pools unchanged). Effect, old -> new log
score: class frequencies 1.031 -> 1.016; headline CNN 1.283 -> 1.223 (vs prior +0.252 -> +0.206, interval +0.167/+0.329 -> +0.099/+0.302);
scratch CNN 1.133 -> 1.250; exploratory primary 1.097/1.096 -> 1.062/1.071 (vs prior +0.066/+0.065 -> +0.046/+0.054, intervals now include zero).
No sign flips; no model beats the class frequencies, so the verdict is unchanged. Details: decisions.md, "M8 step 3b - re-run on corrected company images".

**I11. Exploratory CNN run: leakage by design.** 34% of its pre-training images come from markets that
closed inside the company test period (`kaggle/cnn_train_extra/train_extra.py:61`); pre-registered as
exploratory for this reason.

**I12. The trading rule enters at the price that defines its signal.** The signal uses the hourly candle
ending 16:00 ET and the trade is at the 16:00 close of the same day (`tools/run_m7.py:36-40`). Not
implementable to the minute; irrelevant for a rule that earns nothing.

**I13. Sample selection.** `snap_excluded` (15 events) removes ladders that are extreme at the snapshot: a
condition on prices, not on outcomes, but it removes the crowd's most confident forecasts. 36 events have
no realised value at all (Kalshi gives only yes / no and no verified value) and drop out of every accuracy
table. 12 events have no release time.

**I14. Alt data.** The TLC publication rule (month m public from the end of m+2, `src/kpi/altdata.py:37`) is
an assumption; the true publication dates were not recorded (`tools/download_tlc.py:70`). Two Coinbase
values come from later decks (possible small look-ahead, already in decisions.md).

## Minor

- `events.day0` (`events.py:211`): a release at 15:59 ET gets the same session as day 0.
- `tools/run_m6.py:98` winsorises the EPS surprise, and `:100` scales the revision, with full-sample
  quantiles / SD (scaling only).
- `tools/run_m4.py` uses 2,000 bootstrap draws for PIT and reliability, 9,999 elsewhere.
- `requirements.txt` gives lower bounds, not pinned versions (CLAUDE.md asks for pins).
- `docs/plan.md` section 4 (schemas) is out of date; guidance benchmarks were never built
  (`src/kpi/benchmarks.py:7`).
- `tools/pretrain_counts.py:13` reads a column of the pre-training candles locally; it was run before rule 9
  (D20) and should not be run again.
- Files in `reports/tables/cnn/` without a producing script in the repo: `image_counts.csv`,
  `image_counts_v3.csv`, `image_drops_v3.csv`, `pretrain_filter_counts_v3.csv`, `extra_counts_by_series.csv`
  (kernel outputs or one-off summaries of them), `cnnx_kernel_log.txt`.
- `reports/figures/cnn_gradcam.png` comes from the Kaggle kernel at 140 dpi and cannot be redrawn locally.
- `RHGOLD-24-Q1` duplicates `RHGOLD-Q1-24` with a filing 20 days later (no density, so no effect).
- The `events_to_verify.csv` rebuild now lists 52 events (two no longer look resolved); the committed
  54-row file is kept because the verification refers to it.

## Checked and found in order

- No candle after a snapshot is used: candle `ts` is the end of the period (`src/kpi/io.py:40`) and every
  reader filters `ts <= snapshot` (`density.py:42`, `evaluation.py:180`).
- The 10 markets that closed before their headline snapshot closed on a schedule before the release
  (Tesla, Netflix, NYT); their errors are large, not small.
- Every realised value lies inside its own settlement bracket (0 violations in 302 events).
- All good-news signs are +1 or empty (headcount); no KPI where higher is worse is signed +1.
- Benchmarks and nowcasts use only values released before the snapshot (asserted in `benchmarks.py:75`,
  filtered in `altdata.py:67`).
- CNN splits are by time; the feature baselines impute with training medians (`kaggle/cnn_train/train.py:77`).
- Every table in `reports/tables/m*.csv` is written by a script in `tools/`.
