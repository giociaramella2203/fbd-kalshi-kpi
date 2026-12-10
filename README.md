# Do prediction markets know the quarter?

Bocconi 20598 *Finance with Big Data*, final group project (presentation 7-8 Dec 2026, submission 11 Dec 2026).

**The question.** Kalshi lists multi-strike markets on the numbers companies are about to report (Tesla deliveries, Uber trips,
Spotify subscribers...), which gives a full probability distribution for the number the day before the release. Is that
distribution accurate and calibrated, does it carry information beyond free alternative data and analyst consensus, and do stock
prices react to its surprise at the announcement (not before)?

Method in one line: DKW-repaired implied distributions from the last trades (after Diercks, Katz & Wright 2026), accuracy and PIT
calibration, a CAR event study on the PIT surprise (extending Gomez-Cram, Guo, Jensen & Kung 2025), a pre-specified trading rule, and a
CNN on belief-path images (in the style of Jiang, Kelly & Xiu 2023). Full methodology: `docs/methodology.md`.

## Headline results

Run of 17 Nov 2026. Every number is in `reports/slides_material/results_summary.md` with its source file; the table below is the
short version. "Main" = main sample (quality filter for accuracy; day 0 confident for the event study). Realised values and release
times of 54 events were checked against filings **by Claude, a human spot-check is pending**; all other realised values are Kalshi
settlements and all other release times are EDGAR filing times.

| Question | Result | Source file |
|---|---|---|
| Sample | 338 company KPI ladders, 135 firms; 305 with a distribution at T-1; main sample 211 | `reports/tables/m4_sample_counts.csv` |
| Accuracy at T-1 | median absolute log error **0.95%** (main, 160 events, 79 firms); 1.03% (full, 237 events) | `reports/tables/m4_crowd_accuracy.csv` |
| vs. random walk (any prior quarter) | crowd 2.5% vs 12.7% mean absolute error, closer in 92% of 62 events (33 firms) | `reports/tables/m4_benchmarks.csv` |
| Calibration | PIT chi-square p 0.75 (main), 0.89 (full); reliability slope **1.05** (1.01 to 1.08) | `reports/tables/m4_pit.csv`, `m4_reliability.csv` |
| Crowd vs analysts (A1, pre-registered, secondary) | crowd closer in 57 of 80 events (p 0.0002), 2.6% vs 4.8%; DM p 0.038 but week-block p 0.051, so the pre-registered verdict is "no detectable difference" | `reports/tables/m4_analysts.csv` (row "A1 HEADLINE") |
| Stock reaction to the crowd's surprise | CAR[0,+1] +1.33% per unit of surprise (main, 128 events, wild-bootstrap p 0.12); +1.73% full (p 0.08); pre-drift 0.42% (p 0.57), post-drift 0.48% (p 0.62) | `reports/tables/m6_regressions.csv` |
| Trading rule (pre-specified) | 107 trades, hit rate 48% (38-58%), gross +0.09%, net **-0.77%** (-2.07 to +0.73%) | `reports/tables/m7_rule_report.csv` |
| Alt data (Coinbase, Uber, Lyft) | nowcast beats the crowd for Coinbase (1.9% vs 4.4%) but not for Uber (7.4% vs 1.2%) or Lyft (5.2% vs 1.6%); 3 firms. Free data cover about 90% of Coinbase's volume but only NYC for Uber and Lyft (about 7% of Lyft's rides), scaled to the company total by its past share; for Uber this is worse than a random walk (5.1%). Why this design: `src/kpi/altdata.py` | `reports/tables/m5_summary.csv` |
| Accuracy rises with volume (H1, pre-registered) | -0.80 points per log unit (main, p 0.015); full sample p 0.17 | `reports/tables/m6b_1_regression.csv` |
| Final 24 hours (H2, pre-registered) | no movement towards the outcome (p 0.46, 37 events) | `reports/tables/m6b_2_summary.csv` |
| CNN on belief-path images | no model beats the class frequencies on 166 test events: log score 1.016 (frequencies), 1.223 (pre-specified CNN), 1.062 / 1.071 (exploratory) | `reports/tables/cnn/cnn_scores.csv`, `cnnx_scores.csv`, `cnnx_tests.csv` |

**Reading in one paragraph.** The crowd's median is accurate (about 1% off), its distribution is calibrated, stock prices react to its
surprise at the announcement with wide intervals and show nothing before it, and neither the trading rule nor the CNN adds anything.
The analyst comparison is suggestive but small, concentrated in Tesla, and secondary.

**Pre-registered additions of 17 Nov.** The expanded analyst comparison (A1) and the FactSet EPS control (A2) are in the tables above
(FactSet values collected by Claude, human spot-check pending). Still to come: a frozen-code out-of-sample test on events released after 17 Nov (A3, descriptive only: the window is shorter than 5 weeks), and one live
forecast (A4). Details: `docs/preregistration_17nov.md`, `docs/oos_runbook.md`.

A 10-minute tour with figures: `notebooks/walkthrough.ipynb` (loads the tables and figures above, computes nothing).

## Data and licences

- **FactSet analyst and EPS consensus data are licensed** (Bocconi academic access) and are **not included** in this repository,
  in its current files or in its history. The files removed are the raw FactSet exports and everything built from them per event
  (`data/reference/factset_*`, `eps_factset.csv`, `analyst_kpi_consensus.csv`, `reports/tables/m4_analysts_events.csv`,
  `reports/tables/verify/factset_batch2_spotcheck.csv`); `reports/tables/m7b_trades.csv` is kept without its `consensus` and
  `surprise_vs_consensus` columns.
- The A1, A2 and M7b tables in `reports/tables` (`m4_analysts.csv`, `m6b_3_analysts.csv`, `m6b_3_r2.csv`, `m7b_rule_report.csv`) are
  **aggregate results**, with no per-event FactSet value.
- **Reproducing them needs your own FactSet access**: the code that reads the exports is kept (`tools/build_analyst_consensus.py`,
  `tools/build_eps_factset.py`); how the exports were collected is described in `docs/decisions.md`. Without FactSet, `--eps yahoo` runs
  the EPS steps on free Yahoo estimates.
- **Kalshi data come from Kalshi's public API** (downloaded by the Kaggle kernels in `kaggle/`). Prices, TLC, Coinbase and EDGAR data
  are free public sources, downloaded by `tools/reproduce_all.py --with-downloads`.

## Reproduce

Raw data are not in the repository (`data/raw`, `data/interim`, `data/processed` are git-ignored). Python 3.12.

1. **Install and keys.** `pip install -r requirements.txt` (versions are lower bounds, not pinned). Create `.env` with
   `SEC_USER_AGENT=<a contact string>` (required by SEC EDGAR); `TIINGO_API_KEY` is optional (second price source).
2. **Kaggle (needed for everything Kalshi; Kalshi is blocked from Italy, so these run as Kaggle kernels).** A phone-verified Kaggle
   account, `~/.kaggle/kaggle.json`, `KAGGLE_USERNAME` set, then:
   ```
   python kaggle/kalshi_download/push.py company            # -> <user>/fbd-kalshi-company (hours)
   kaggle kernels status <user>/fbd-kalshi-company          # until complete
   kaggle kernels output <user>/fbd-kalshi-company -p data/raw/kalshi/company
   ```
   The CNN tables additionally need the pre-training pool (`push.py pretrain 0..3`, `extra`) and the GPU kernels in `kaggle/cnn_images`,
   `kaggle/cnn_train`, `kaggle/cnn_train_extra`; their outputs are copied to `reports/tables/cnn/` (and `data/interim/cnn`). The order
   and the numbers of each run are logged in `docs/decisions.md` (entries "M8"). The committed CNN tables are those kernel outputs.
3. **One command for everything else.**
   ```
   python tools/reproduce_all.py --with-downloads     # free non-Kalshi data (prices, Yahoo EPS, TLC, Coinbase, EDGAR), then every table and figure
   python tools/reproduce_all.py                      # only the local steps, if data/raw is already in place
   python tools/reproduce_all.py --dry-run            # list the steps and what each needs
   ```
   Order: event table (`kpi.events`) -> density (`kpi.density`) -> analyst consensus -> M4 -> M5 -> M6 -> M6 robustness -> M7 -> EPS audit -> M6b ->
   slide figures. Seeds are fixed (20598); a re-run of M7 on the committed inputs reproduced the committed table exactly. The whole chain
   was not timed end to end (M7 alone takes about 3 minutes). EPS: FactSet by default since the pre-registered A2 run (`--eps yahoo`
   gives the earlier Yahoo version).
4. **Tests.** `pytest -q`.

| Step | Needs Kaggle? |
|---|---|
| Kalshi company events and candles; pre-training pool | yes |
| CNN images, filter, training (headline and exploratory) | yes (GPU) |
| Prices, Fama-French, EPS (Yahoo), TLC, Coinbase, EDGAR | no (internet) |
| Event table, density, M4-M7, M6b, slide figures, notebook | no |

## Repository map

```
README.md                  this file
CLAUDE.md                  rules for the project (hard rules, conventions); KICKOFF.md = how it was run with Claude Code
docs/methodology.md        methodology and reading list;  docs/plan.md  plan, schemas, M6b pre-registration (section 9)
docs/decisions.md          log of every choice and why, with the sanity check for each milestone
docs/review_m9.md          referee-style review of the project (limitations below come from it)
docs/preregistration_17nov.md   pre-registration of A1-A4 (frozen by tag);  docs/oos_runbook.md  steps for the out-of-sample run
src/kpi/                   io, events (event table), density, benchmarks, altdata, evaluation, eventstudy, prereg, cnn/
tools/                     downloads, run_m4 ... run_m7, run_m6b, run_oos, live_forecast, reproduce_all, figure scripts
kaggle/                    Kaggle kernels: kalshi_download, pretrain_filter, cnn_images, cnn_train, cnn_train_extra
tests/                     pytest, on synthetic or hand-checked inputs
data/reference/            small hand-checked inputs that ARE committed: release overrides, verified values, firm map (FactSet files not included: see "Data and licences")
reports/tables, figures    every table and figure;  reports/slides_material/  results_summary.md, outline.md, qa.md, slide figures
notebooks/walkthrough.ipynb   read-only tour of the results
```

## Pre-registrations and the frozen tag

What was written down before the data it covers existed (each is an entry in `docs/decisions.md` or a file, committed first):

- M7 trading rule: "M7 - trading rule, PRE-SPECIFICATION" (15 Nov).
- M8 CNN protocol: "M8 - CNN protocol, PRE-SPECIFICATION" (15 Nov), and the exploratory scale-up, "M8 step 3b ... PRE-REGISTRATION" (16 Nov).
- M6b (volume, final hours, size against Gomez-Cram et al.): `docs/plan.md` section 9 and "M6b ... PRE-REGISTRATION" (16 Nov).
- **17 Nov additions A1-A4** (expanded analyst comparison, FactSet EPS, frozen-code out-of-sample test, live forecast):
  `docs/preregistration_17nov.md`, committed as `9095c27` and frozen by the annotated tag **`frozen-2026-11-17`**. The code at that tag
  scores the new events; the later rules for A3 and A4 (descriptive only; labelling of any other market) are in `docs/decisions.md`
  ("A3 and A4 reporting rules", 17 Nov).
- Not pre-registered, and labelled as such wherever they appear: the analyst comparison of 16 Nov, the "FactSet within 1 day" rows, the
  seven verified realised values, the `release_suspect` exclusion, the five day-0 corrections of 17 Nov. See `docs/review_m9.md` I6.

## Known limitations

From `docs/review_m9.md` (read it for the evidence); the first four matter most.

1. **"Verified" means checked by Claude, not by a human** (I1): 54 events against filings, 49 of the 54 release times are EDGAR acceptance times
   of the filing that contains the KPI, minutes for some events are placeholders. About 265 further events rest on unchecked EDGAR dates (I2);
   four wrong day-0s found in the checked set were corrected on 17 Nov, and a thinly traded ladder with an undetected release could still pass the
   "ladder looks resolved" guard.
2. **Small, concentrated samples** (I7): 80 analyst events in 37 firms (11 Tesla; FactSet values collected by Claude, spot-check pending), 13 events in 3 firms for the multi-period benchmarks, 17 firm-quarters in 3 firms
   for alt data, 23 standalone releases in 4 firms.
3. **Many specifications, few pre-specified** (I5, I6): about 50 regressions in `m6_regressions.csv`; the within-week permutation p and the wild
   bootstrap p disagree in the full sample (quote the wild bootstrap); the analyst comparison and several rows were added after seeing results.
4. **Censored medians in the full sample** (I3): 26 of 237 level events have more than half of the mass beyond the last strike and are scored as
   errors; none is in the main sample, so slides use the main sample and medians.
5. Definitions are checked against the contract text only by flag for Uber, Lyft, Airbnb; Coinbase from 2025Q4 settles on spot + stablecoin trading (I4).
6. Weak sources (I8): EPS estimates were Yahoo's and undocumented (FactSet since the A2 run of 17 Nov; Yahoo kept as a robustness row); the 0.036 / 0.058 R-squared of
   Gomez-Cram et al. were re-read in the paper on 17 Nov (Table 3) and are correct.
7. The CNN is **not a replication** of Jiang, Kelly & Xiu (I9: smaller, different pooling and initialisation, time split); 34% of the exploratory run's
   pre-training images come from the test period (I11); some of its files have no producing script in the repository (kernel outputs).
8. The trading rule enters at the price that defines its signal (16:00 ET candle, I12); sample selection drops ladders that are already extreme at the
   snapshot (I13); the TLC publication lag is an assumption (I14).
9. `requirements.txt` has lower bounds, not pins; raw data are not in the repository.
