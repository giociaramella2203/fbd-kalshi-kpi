# Results on one page: every headline number and its source file

State of the data: 54 events checked against filings by Claude (spot-check by a human pending); all other
realised values are Kalshi settlements and all other release times are EDGAR filing times. Numbers are
from the run of 17 Nov 2026, after the M9 review fix and the five day-0 corrections of 17 Nov; the analyst rows and the EPS rows use the pre-registered A1 / A2 data of 17 Nov (FactSet, collected by Claude, human spot-check of 10 rows pending). Tables are in `reports/tables/`. "Main" = main sample
(quality filter for accuracy; day 0 confident for the event study). p-values for regressions are from the
wild cluster bootstrap by release week unless stated.

| Result | Number | Source file (row) |
|---|---|---|
| **Sample** | | |
| Company KPI ladder events | 338, in 135 firms; 305 with a distribution at T-1; main sample 211 (193 with a realised value) | `m4_sample_counts.csv` (T-1); `data/interim/events.parquet` |
| Release times checked | 57 (45 verified, 12 pending); 12 events with none; 15 excluded as resolved or suspect | `data/reference/release_overrides.csv`; `events.parquet` |
| **Accuracy (M4)** | | |
| Median absolute log error, T-1, level KPIs | **0.95%** main (160 events, 79 firms; mean 2.5%); 1.03% full (237 events) | `m4_crowd_accuracy.csv` |
| Percent KPIs, median absolute error | 0.77 points main (32 events); 0.97 full (40) | `m4_crowd_accuracy.csv` |
| By horizon, same 83 events | 0.92% (T-7), 0.77% (T-3), 0.82% (T-1); T-7 vs T-1: DM p 0.051, block p 0.56 | `m4_accuracy_by_horizon.csv` |
| Against the random walk, any prior quarter | crowd 2.5% vs 12.7%; closer in 92% of 62 events (33 firms); block p 0.001 | `m4_benchmarks.csv` (rw, any prior period, main) |
| Against the random walk, 4+ prior quarters | 2.9% vs 18.9%; 13 of 13 events, 3 firms; DM p 0.002, block p 0.004 | `m4_benchmarks.csv` (rw, D10 main) |
| Against seasonal growth | 3.0% vs 12.6%; 11 events, 3 firms; DM p 0.013, block p 0.025 | `m4_benchmarks.csv` (seasonal, D10 main) |
| **Calibration (M4)** | | |
| PIT uniformity | chi-square p 0.75 (main, 193 events, 46 weeks); 0.89 (full, 278) | `m4_pit.csv` |
| Reliability of strike prices | slope **1.05** (1.01 to 1.08), Brier 0.086, 1,832 strikes in 208 events (main) | `m4_reliability.csv` (row "all") |
| **Alt data (M5)**, mean absolute log error | | |
| Coinbase, clean definition, 7 quarters | nowcast 1.9%, crowd 4.4%, random walk 41.8% | `m5_summary.csv` |
| Uber, 4 quarters / Lyft, 3 quarters | nowcast 7.4% vs crowd 1.2% / 5.2% vs 1.6% | `m5_summary.csv` |
| **Analysts vs crowd (A1, pre-registered 17 Nov, secondary)** | | |
| A1 headline: level KPIs, crowd main sample, FactSet within 1 day | 80 events, 37 firms, 34 weeks; crowd closer in **57 of 80** (p 0.0002); mean abs. log error 2.6% vs 4.8% (medians 0.58% vs 1.06%); mean d -2.3 points (-4.6 to -0.5); DM p 0.038, week-block p 0.051: **verdict "no detectable difference"** (the rule needs both p < 0.05) | `m4_analysts.csv` (row "A1 HEADLINE"); `m4_analysts_events.csv` |
| A1 robustness | new events only 59: 71% closer, DM p 0.12; one vote per firm: 30 of 37 firms (sign test p 0.0002); without Tesla 69: 72%, DM p 0.12; all crowd densities 120: 60%, DM p 0.22; percent KPIs 23: analysts closer on average (+0.24 points, DM p 0.07) | `m4_analysts.csv` (rows "A1 robustness") |
| Before A1 (16 Nov batch, post hoc) | 15 of 21 (p 0.078); 1.9% vs 4.4%; DM p 0.048, week-block p 0.051 | `decisions.md` (A1 result entry) |
| **Event study (M6)** | | |
| CAR[0,+1] per unit of crowd surprise z | **1.33%** main (128 events, 44 weeks; SE 0.76, p 0.12); **1.73%** full (265 events; SE 0.72, p 0.08) | `m6_regressions.csv` (CAR on PIT surprise, all releases, car_0_1) |
| Mean signed CAR[0,+1] | 2.4% main, BMP t 2.37 (p 0.019) and Kolari-Pynnonen-adjusted t 2.39 (p 0.019), 107 firm-days; 2.5% full, t 3.39 / 3.42 | `m6_rob_bmp_kp.csv` |
| Pre-drift CAR[-10,-2] / post-drift CAR[+2,+20], main | 0.42% (p 0.57) / 0.48% (p 0.62) | `m6_regressions.csv` |
| Day 0 placed correctly | mean absolute abnormal return 5.9-8.2% on day 0 (by release session) against about 2% on days -3 to -1 | `m6_abs_ar_by_day.csv` |
| Placebos, main | window [-30,-20]: 0.4% (p 0.49); quarter shift: 0.4% (p 0.61) | `m6_regressions.csv`; `m6_rob_quarter_shift.csv` |
| Each firm dropped | slope 1.1-1.6% (main), 1.5-2.1% (full) | `m6_rob_leave_one_firm_out.csv` |
| Stock return on the crowd's T-7 to T-1 revision | -0.1% per SD (p 0.76, main, CAR[-7,-1]) | `m6_crowd_revision.csv` |
| **Trading rule (M7, pre-specified)** | | |
| Main sample, 107 trades | hit rate 48% (38 to 58%); gross +0.09% (-1.21 to +1.57%); net **-0.77%** (-2.07 to +0.73%); placebo percentile 49; cost = Corwin-Schultz spread with the overnight-gap adjustment (0.86%) | `m7_rule_report.csv` |
| M7b gap rule (secondary, exploratory: idea formed after A1; pre-registered 18 Nov) | long if the crowd's T-1 median is better news than the FactSet consensus, short otherwise: main 62 trades, hit rate 52% (39 to 65%); net **-1.83%** (-4.28 to +0.54%); placebo percentile 12: **not profitable**. Link 1 (gap predicts the sign of the surprise vs consensus) 60% (p 0.16), full 66% of 134 (p 0.0002); link 2 (CAR[0,+1] on the gap) slope -0.05 (wild p 0.30), R2 0.005 | `m7b_rule_report.csv` |
| **Long shots (M7c, pre-registered 28 Nov, exploratory)** | sell yes at <= 10c, main: 567 contracts, 179 events; price 4.1c vs 2.7% resolving yes; net +1.18c per contract (-0.90 to +2.77, week-block): no reliable profit; mirror (buy at >= 90c) +0.80c (-1.07 to +2.61) | `m7c_longshot.csv` |
| **Secondary analyses (M6b, pre-registered)** | | |
| H1: error on ln(volume), level KPIs | -0.80 points per log unit, main (160 events; p 0.015); -0.45 full (p 0.17) | `m6b_1_regression.csv` (HEADLINE rows) |
| Error by volume tercile, main | median 0.95 / 0.73 / 0.99%; mean 5.3 / 2.3 / 1.6% | `m6b_1_groups.csv` |
| H2: final 24 hours vs placebo week | mean difference -0.0029 (p 0.46), 37 events in 20 weeks; share of the error closed -23% (-96 to +13%) | `m6b_2_summary.csv` |
| R² of CAR[0,+1]: EPS alone, + crowd (A2: FactSet EPS) | 0.071 to 0.079, increment 0.008 (permutation p 0.35), main, 105 events; 0.008 to 0.043, increment 0.035 (wild p of the crowd slope 0.11), full, 225 events. Yahoo EPS (robustness): 0.041 to 0.046 main, 0.002 to 0.032 full | `m6b_3_r2.csv` |
| Crowd slope with the FactSet EPS control (A2) | 0.90% per unit of z (p 0.31), main, 105 events (without the control 1.06%, p 0.27); 2.05% (p 0.11), full, 225 events; with Yahoo EPS 0.71% (p 0.41) main | `m6_regressions.csv` (rows F10) |
| Gómez-Cram et al. (2025), Table 3 p. 14 (re-read 17 Nov, `decisions.md`) | 0.036 to 0.058 | `m6b_3_r2.csv` (last row) |
| **CNN (M8)**, log score on 166 company test events, lower is better | | |
| Class frequencies (baseline) | 1.016 | `cnn/cnn_scores.csv` |
| Headline CNN (pre-specified) | **1.223**; +0.206 vs baseline (+0.099 to +0.302) | `cnn/cnn_scores.csv`; `cnn/cnn_tests.csv` |
| Exploratory run, fine-tuned + temperature scaling | 1.062 (3 channels), 1.071 (5 channels); +0.046 (-0.011 to +0.086) and +0.054 (-0.002 to +0.094) vs baseline | `cnn/cnnx_scores.csv`; `cnn/cnnx_tests.csv` |
| Exploratory run, no fine-tuning | 1.019 / 1.011; +0.002 (-0.030 to +0.033) and -0.005 (-0.036 to +0.028) | `cnn/cnnx_tests.csv` |
| 5 vs 3 channels | +0.009 (-0.0004 to +0.019) fine-tuned; -0.007 (-0.016 to +0.005) zero-shot | `cnn/cnnx_tests.csv` |
| Pre-training images | headline: 2,601 closed by the 31 Jul 2026 cut-off (of 6,519 built); exploratory: 24,154 (34% from the test period) | `cnn/image_counts.csv`; `cnn/image_counts_v3.csv` |

Code: `tools/run_m4.py`, `run_m5.py`, `run_m6.py`, `run_m6_robustness.py`, `run_m7.py`, `run_m6b.py`;
CNN tables come from the Kaggle kernels in `kaggle/cnn_train/` and `kaggle/cnn_train_extra/`.
What each number means and its caveats: `docs/decisions.md`; open problems: `docs/review_m9.md`.
