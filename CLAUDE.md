# Project: Do prediction markets know the quarter?

Bocconi 20598 *Finance with Big Data*, final group project. Presentation 7–8 Dec 2026 (20 min, ~10 slides + 10 min Q&A), submission Fri 11 Dec 2026. Grading: 40% presentation, 40% project quality, 20% Q&A, so **every team member must be able to explain every result and choice**. Write code that a student can read in one sitting.

Full methodology, reading list and pitfalls: `docs/methodology.md`. **Read it before planning any milestone.** This file is the short version and the rules.

## Research question

Do prediction markets contain information about company KPIs beyond free public alternative data, and do equity prices incorporate this information before the announcement?

Positioning: we extend Gómez-Cram, Guo, Jensen & Kung (2025), who study single-threshold Polymarket EPS-beat markets, to Kalshi's multi-strike company-KPI ladders, using the density method of Diercks, Katz & Wright (FEDS 2026-010). Extension: a CNN on "belief-path images" (after Jiang, Kelly & Xiu 2023), pre-trained on Kalshi's non-company ladder markets.

## Data we know exists (feasibility checked 11–12 Nov 2026)

- **Kalshi company KPI ladders:** ~350 settled company events, ~150 firms, 2024–2026, median 8 strikes, median ~24k contracts traded. Daily candlesticks available (live endpoint, and `/historical/...` for older markets).
- **Kalshi non-company ladders (CNN pre-training):** ≥50k settled ladder events (weather 29k, crypto 7.7k, financials 7.6k, economics 5.6k incl. CPI, jobless claims, TSA check-ins).
- **NYC TLC HVFHV trip records:** monthly parquet since Feb 2019, ~2-month publication lag. `hvfhs_license_num`: HV0003 = Uber, HV0005 = Lyft. NYC ≈ 7% of Lyft rides (Jan 2025: 5.05M NYC vs 218.4M Q1 total).
- **Coinbase Exchange public API:** daily candles; USD pairs summed ≈ 90% of Coinbase's reported spot trading volume (Q3 2025: $264bn vs $295bn).
- **Stock prices:** free daily prices (yfinance or Stooq). Fama–French factors from Kenneth French's library.
- **Not available free:** analyst KPI consensus (benchmarks are statistical forecasts and company guidance).

## Hard rules

1. **Kalshi is blocked in Italy** (ADM blacklist since 27 Jul 2026). Never call the Kalshi API from the local machine. All Kalshi downloads run as **Kaggle kernels** via `kaggle/kalshi_download/` (see "Kaggle workflow"). Colab is the manual fallback.
2. **No look-ahead.** Every forecast is built only from information published before its snapshot timestamp. TLC data enters only from its publication date, not the month it describes. Model shares/ratios are estimated on past quarters only. Train/test splits for any ML are **by time**, never random.
3. **Recompute everything from raw prices.** Never use Kalshi's editorial forecast numbers (their Coinbase "$296B" is inconsistent with their own ladder).
4. **Definitions before regressions.** Store the contract rules text for every event and check the realized value matches what the contract settles on. Known traps: Uber "Trips" include Delivery orders; Lyft "Rides" include bikes/scooters and possibly FREENOW from Q3 2025; Coinbase volume is spot only.
5. **Day 0 from timestamps.** KPI releases are often outside market hours, and some KPIs (Tesla deliveries) are released separately from earnings.
6. **Lead with the median** of implied distributions; tails are distorted by the favorite-longshot bias.
7. **Inference:** cluster by week/date (event-date clustering), wild-cluster bootstrap and permutation/placebo tests; with ≤ 4 firms in the alt-data subsample, report per-firm results and effect sizes, not a pooled p-value.
8. **Never invent data, citations or results.** If a number cannot be computed or verified, say so in the output and leave a TODO.
9. **Pre-training candles (about 9 million rows) are never loaded on this machine (D20).** Anything that reads them runs as a Kaggle kernel on the dataset `<user>/fbd-kalshi-data`; locally only the markets tables and kernel outputs.
10. Ask the user before: deleting data, changing the research question, paying for anything, or pushing to a shared remote branch other than your own.

## Repository layout

```
docs/           methodology.md (the plan), decisions.md (log of choices + why)
kaggle/         Kaggle kernels for anything that must reach Kalshi
tools/          feasibility_check.py (original checks)
src/kpi/        importable code: io.py, events.py, density.py, benchmarks.py,
                altdata.py, evaluation.py, eventstudy.py, cnn/
tests/          pytest tests (synthetic ladders with known answers, etc.)
notebooks/      only for exploration and figures; logic lives in src/
data/raw/       untouched downloads (git-ignored)
data/interim/   cleaned tables (git-ignored)
data/processed/ final analysis tables (git-ignored, but small CSV summaries may be committed)
reports/        figures/, tables/, slides material
```

## Conventions

- Python 3.11, `pandas`, `pyarrow`, `numpy`, `scipy`, `scikit-learn`, `statsmodels`, `pyfixest`, `matplotlib`; `torch` only for the CNN. Pin versions in `requirements.txt`.
- Store tables as parquet; small summaries as CSV.
- Every module in `src/kpi/` has at least one test. Run `pytest -q` before declaring a milestone done.
- Every milestone ends with a short entry in `docs/decisions.md`: what was done, choices made and why, open issues, and the sanity check the human should look at.
- Figures go to `reports/figures/` with descriptive names; tables to `reports/tables/`.

## Kaggle workflow (for Kalshi data)

Prereqs (human, once): Kaggle account **phone-verified** (needed for internet in kernels); API token at `~/.kaggle/kaggle.json`; `pip install kaggle`; `KAGGLE_USERNAME` set in the environment (`kernel-metadata.json` is only a template).

One kernel per run; `push.py` fills in MODE / SHARD and the kernel id (never edit them by hand). Needs `KAGGLE_USERNAME` set.

```
python kaggle/kalshi_download/push.py company          # -> <user>/fbd-kalshi-company
python kaggle/kalshi_download/push.py pretrain 0       # -> <user>/fbd-kalshi-pretrain-0   (shards 0..3)
kaggle kernels status <user>/fbd-kalshi-company        # poll until complete
kaggle kernels output <user>/fbd-kalshi-company -p data/raw/kalshi/company
kaggle kernels output <user>/fbd-kalshi-pretrain-0 -p data/raw/kalshi/pretrain_0
```

Kaggle kernels run up to ~12 h in the background; the downloader stops itself before its time budget and writes a `progress.json` listing what is left.

## Milestones and acceptance checks

| # | Milestone | Done when |
|---|---|---|
| 1 | Data: Kalshi company events + candles (Kaggle), stock prices, TLC monthly counts, Coinbase daily volume | Raw files in `data/raw/`, row counts logged in decisions.md |
| 2 | Event table | One row per company event: firm, ticker, KPI, contract rules text, realized value + source URL, release timestamp, day 0, snapshot times. **Human verifies the 50 highest-volume events.** |
| 3 | Density extraction (`density.py`) | Tests pass on synthetic ladders; DKW-style bins + isotonic repair + parametric fit; median/mean/SD/quantiles per event per snapshot; plot of 6 example events |
| 4 | Benchmarks + accuracy/calibration | Benchmark forecasts (random walk, seasonal growth, guidance where available); log-error tables; PIT histogram; reliability diagram; HLN-corrected DM tests |
| 5 | Alt-data nowcasts + encompassing (Coinbase first, then Lyft, Uber, Tesla if data) | Real-time information sets respected; Fair–Shiller / Chong–Hendry tables per firm |
| 6 | Event study | CARs [0,+1], pre-drift [−10,−2], post-drift [+2,+20]; regressions on PIT surprise and implied dispersion; week-clustered SEs, wild bootstrap, permutation placebo |
| 7 | Trading rule | Pre-specified rule, hit rate with exact CI, week-block bootstrap, net of spread estimate |
| 8 | CNN extension (Kaggle GPU) | Image builder with tests; pre-train (economics → +daily financials → +climate ablation, D19; no crypto stage); fine-tune; beats or fails vs 3 baselines out of sample, reported honestly |
| 9 | Slides + write-up | ~10 slides; every number traceable to a file in `reports/` |
