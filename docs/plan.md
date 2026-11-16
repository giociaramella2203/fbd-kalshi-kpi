# Implementation plan (M0, written 14 Nov 2026)

Scope: milestones 1–9 of `CLAUDE.md`, following `docs/methodology.md`. No code has been written yet.
Deadlines: results freeze **Tue 1 Dec**, slides final **Fri 4 Dec**, presentation 7–8 Dec, submission Fri 11 Dec.

**Status: approved by the team on 14 Nov 2026** with the decisions in section 0, which override anything
older in this file. M1 started the same day.

Guiding principle: one headline path per question, robustness only where a referee would ask. Everything
in the "Cut list" (section 8) is deliberately not built unless the headline path is finished early.

---

## 0. Decisions taken at approval (14 Nov 2026)

| # | Decision | Where it lands |
|---|---|---|
| D1 | Hourly candles for **all** company markets. Pre-training: hourly when lifetime < 30 days, daily otherwise (1-minute below 6 hours, unchanged). | `kalshi_download.py::candle_interval` — done |
| D2 | Pre-training sample stratified by series: equal cap per series, random within series, fixed seed (20598). | `kalshi_download.py::series_cap`, `shuffled` — done |
| D3 | One Kaggle kernel per run: `fbd-kalshi-company`, `fbd-kalshi-pretrain-0..3`. | `kaggle/kalshi_download/push.py` — done |
| D4 | The CNN label snapshot is taken **before the measured period starts** (evening before for daily weather, before the hour for hourly markets), not mid-lifetime. | F5 below, `cnn/images.py` |
| D5 | `kpi_history` is built first from Kalshi's own earlier settled events of the same series (`expiration_value`), gaps filled by hand during verification. Benchmark comparisons only for firms with ≥ 4 prior quarters. | F7 below, `events.py`, `benchmarks.py` |
| D6 | F8 and F10 proposals accepted. Standalone KPI releases are reported separately. | `evaluation.py`, `eventstudy.py` |
| D7 | The `density.py` → image-builder interface is fixed by Tue 17 Nov. | Section 3a (already written down) |
| D8 | EDGAR contact string is read from `SEC_USER_AGENT` in a git-ignored `.env`. | `.env`, `events.py::release_timestamps` |
| D9 | **Density (M3).** Headline = DKW last trade with carry-forward. Robustness = bid/ask midpoint when the spread is ≤ 10c, else last trade. Staleness (hours since the last trade, per strike) is reported at every snapshot. | `density.py::carry_forward`, `survival.parquet`, `density.parquet` |
| D11 | **Snapshots (15 Nov).** Headline = 16:00 ET close on the trading day **before the release date** (`snap_headline_ts`; `snap_7d_ts` is 7 days earlier). The precise snapshot (`snap_precise_ts`, last hourly candle before the release time) is robustness only, and only for events with `release_verified = True`. Events flagged `snap_excluded` (ladder already looked resolved at either snapshot; 15 today) are out of both until a human has checked them. | `events.py::snapshots`, `candle_checks`; M3 reads these columns |
| D12 | **Paramount Skydance (15 Nov).** Ticker could not be confirmed from price data, so the event stays in density / calibration and is dropped from the event study (`event_study_ok = False`). | `firm_map.csv`, `events.py` |
| D13 | **Headcount KPIs (15 Nov).** `good_news_sign` stays empty for the 13 headcount / employee events. They enter only unsigned tests (calibration, PIT, absolute CAR on implied dispersion), never signed-surprise regressions or the trading rule. | `eventstudy.py::surprises` must drop rows with an empty sign |
| D14 | **Stock prices (15 Nov, revised).** yfinance is the primary source (retries with backoff). Tiingo is the second source (`TIINGO_API_KEY` in `.env`): fallback for tickers Yahoo does not return, and a cross-check of adjusted closes on 20 tickers. Stooq is dropped. The source is recorded per ticker in `reports/tables/price_sources.csv`. | `tools/download_prices.py` |
| D15 | **Wrong release dates (15 Nov).** The 5 events still resolved at the headline snapshot are treated as having a wrong release date: they stay excluded and are in `events_to_verify.csv` with the note "find the actual KPI press release". For the 33 `filing_after_market_close` events, `likely_day0_by_volume` (larger abnormal volume of filing date vs previous trading day, against the trailing 20-day mean) is a hint for the human check only; it is never used in the analysis. | `events.py::likely_day0_by_volume`, `write_verification_file` |
| D21 | **Density conventions (15 Nov).** Candles ending at or before the snapshot are used. Snapshots T-1 (headline), T-3, T-7. Normal fit where lognormal is impossible. Main sample = ≥ 3 priced strikes, median inside the ladder, central strikes traded within 72 h; full sample as robustness. | `density.py`, `tools/run_m4.py` |
| D18 | **Pre-training data (15 Nov).** Shards 0–3 pulled; Kaggle dataset `fbd-kalshi-data` v2 = `company/` + `pretrain/pretrain_<n>/`. No-candle rate 4.6–5.7% (financials), see decisions.md. | `tools/pretrain_counts.py` |
| D22 | **M6b (16 Nov).** Three **secondary** analyses, pre-registered in section 9 before anything is computed. M4 / M6 stay the headline. Order of work: `ZeroDivisionError` fix in the image builder → M6b → CNN expansion (M8 step 3b). | Section 9, `tools/run_m6b.py`, `reports/tables/m6b_*` |
| D10 | **Benchmarks (M4).** Calibration, PIT and event-study tests use **all** KPI events. The benchmark comparison is a **secondary table** restricted to firms with ≥ 4 prior quarters; prior values come from Kalshi settlements plus manual entries made during the 50-event verification. | `benchmarks.py`, `evaluation.py`, `eventstudy.py` |

---

## 1. Owners

Proposed split (swap freely, but keep one name per milestone). The CNN has a dedicated owner from day 1,
as the professor's feedback makes it a core deliverable.

| Person | Owns | Reviews (must be able to present it) |
|---|---|---|
| **Giovanni** | M1 Kalshi downloads (company + pre-train), M3 density, M4 benchmarks/accuracy, M5 nowcasts + encompassing, repo integration | M8 CNN |
| **John** | M1 prices / TLC / Coinbase downloads, M2 event table, M6 event study, M7 trading rule | M3–M5 |
| **Ion** | **M8 CNN end to end** (image builder, labels, model, baselines, Kaggle GPU runs, Grad-CAM), QA of the pre-training pool | M6–M7 |
| All three | M2 human verification (50 events split 17/17/16), M9 slides, rehearsals | |

Rule for the 20% Q&A grade: every milestone's `decisions.md` entry is written by the owner and read back
by the reviewer, who re-runs the sanity check. At rehearsal each person presents one slide they did not build.

---

## 2. Pipeline and files

```
Kaggle kernels ─► data/raw/kalshi/{company,pretrain_s*}/   markets_part*.parquet, candles_part*.parquet
local downloads ─► data/raw/{prices,ff,tlc,coinbase,edgar}/
io.py        ─► data/interim/markets.parquet, candles.parquet
events.py    ─► data/interim/events.parquet, kpi_history.parquet
density.py   ─► data/interim/survival.parquet (daily path)  +  data/processed/density.parquet
benchmarks.py, altdata.py ─► data/processed/forecasts.parquet
evaluation.py ─► reports/tables/*.csv, reports/figures/*.png
eventstudy.py ─► data/processed/eventstudy.parquet, trades.csv, reports/
cnn/         ─► data/processed/cnn/{images_*.npy, image_index.parquet}, reports/
```

No `scripts/` folder: each module has a `main()` under `if __name__ == "__main__"`, run as
`python -m kpi.density` etc. Full rebuild = run the modules in the order above.

---

## 3. Modules and functions (`src/kpi/`)

### `io.py` (Giovanni)
- `load_markets(raw_dir) -> DataFrame`: concat parts, unify legacy cents / `*_dollars` / `*_fp` fields into one price in [0,1] and one volume column, parse times to UTC.
- `load_candles(raw_dir) -> DataFrame`: same unification for candle fields; one row per ticker × period end.
- `load_prices(tickers) -> DataFrame` (long: date, ticker, adj_close, high, low, volume), `load_ff_factors()`.
- `trading_days() -> DatetimeIndex`: taken from SPY's own price index (no calendar dependency).
- `read_table(name)`, `write_table(df, name)`: parquet in `data/interim|processed`, logs row count.
- `env(key)`: reads `KEY=value` lines from `.env` (five lines of stdlib; no new dependency). Used for `SEC_USER_AGENT`.

### `events.py` (John)
- `build_ladders(markets) -> DataFrame`: group strikes into events; classify `ladder_type` ("above" vs "bucket") from `strike_type`/`floor_strike`/`cap_strike`.
- `parse_kpi(title, rules_text) -> (firm, kpi, unit, fiscal_period)`: regex + a hand-edited `data/interim/firm_map.csv` (series_ticker → firm, stock_ticker, kpi, good_news_sign). The CSV is the source of truth; the regex only proposes.
- `realized_from_settlement(event_markets) -> (value, lo, hi)`: Kalshi `expiration_value` plus the bracket implied by which strikes settled yes/no.
- `release_timestamps(firm_map) -> DataFrame`: SEC EDGAR 8-K `acceptanceDateTime` (free, to the second) as default source; manual override column. Sends `SEC_USER_AGENT` from `.env` and stops with a clear message if it is empty.
- `build_kpi_history(events) -> DataFrame`: one row per firm × KPI × period from the settled Kalshi events themselves (D5); manual rows are merged from `data/interim/kpi_history_manual.csv`.
- `day0(release_ts, trading_days) -> date`: release day if before 16:00 ET on a trading day, else next trading day.
- `snapshot_times(release_ts) -> dict`: T−1/T−3/T−7 (definition in 6.1).
- `liquidity_flags(events, candles)`; `definition_flags(events)` (Uber delivery, Lyft bikes/FREENOW, Coinbase spot-only, changed wording between quarters of the same series).
- `build_events()`; `export_to_verify(n=50)` → `reports/tables/events_to_verify.csv`.

### `density.py` (Giovanni)
- `carry_forward(candles, as_of_ts, price_rule="last") -> DataFrame`: per strike, the last price in candles ending at or before `as_of_ts` (D21) and `stale_hours` = hours since that strike's last **trade** (D9). `price_rule="last"` is the headline: last trade price (`price_close`, carried forward over empty hours). `price_rule="mid"` is the robustness rule: the last hourly bid/ask midpoint if both quotes exist and the spread is ≤ 0.10, else the last trade. Staleness is always measured from the last trade, under either rule. The hourly candles have no trade in 97.8% of hours, so the carry-forward is the normal case, not the exception.
- `to_survival(strikes, prices, ladder_type) -> (x, s)`: "above" ladders pass through; "bucket" ladders are normalized to sum 1 and cumulated.
- `repair_dkw(x, s) -> s`: monotone outward from the mode.
- `repair_isotonic(x, s, w=None) -> s`: `IsotonicRegression(increasing=False)`.
- `bins(x, s) -> (edges, mass)`: tail bins one grid-width wide (6.3).
- `moments(edges, mass) -> dict`: median (linear interpolation of S at 0.5), mean, sd, skew, mode, quantiles.
- `fit_parametric(x, s, family="lognormal"|"skewnormal", w=None) -> params, rmse`.
- `cdf(x, s, fit) -> callable`: piecewise-linear inside the ladder, parametric tails outside; clipped to [0.005, 0.995].
- `recalibrate_le(p, theta)`: robustness only.
- `survival_path(event) -> DataFrame`: repaired S per day from open to snapshot (feeds CG tests, event study, CNN).
- `build_density()`.

### 3a. Interface between `density.py` and the CNN image builder (D7)

Ion codes against this from day 1 using synthetic frames; Giovanni delivers the real functions by Tue 17 Nov.
The functions take plain DataFrames for **one event**, so they work for every pool, not only company events.

```
density.survival_path(markets_ev, candles_ev, as_of_ts) -> DataFrame
    in : markets_ev  one row per strike  (ticker, strike_type, floor_strike, cap_strike)
         candles_ev  one row per ticker x candle  (ticker, ts, price_last, volume)
         as_of_ts    snapshot timestamp (UTC); candles ending at or before as_of_ts are read (ts is the candle END), none with ts > as_of_ts (D21)
    out: long frame, one row per candle period x strike, sorted by (ts, strike)
         ts      timestamp[ns, UTC]  candle end
         strike  float64             outcome level x_j
         s       float64             repaired Pr(outcome > x_j), in [0,1], non-increasing in strike within a ts
         stale   bool                True if that strike did not trade in that period (price carried forward)
         stale_hours float32         hours since that strike's last trade (NaN if it never traded before ts)
         volume  float64             contracts traded at that strike in that period (0 if none)

density.snapshot_stats(path) -> (m: float, s: float)
    implied median and SD from the last ts in `path`; s > 0, else the event is dropped

density.cdf_at(path, x) -> float
    crowd CDF at outcome level x from the last ts in `path` (piecewise-linear inside the ladder,
    lognormal tails outside, clipped to [0.005, 0.995]); used for the PIT label

cnn.images.build_image(path, m, s, lifetime_start_ts, K=16, T=30) -> float32[3, K, T]
    columns: T equal slices of [lifetime_start_ts, last ts]; rows: z = (x - m)/s on a grid from -3 to +3
    channel 0 exceedance probability, 1 log volume, 2 staleness mask; empty slices are zero with mask 1
```

### `benchmarks.py` (Giovanni)
Scope (D10): the benchmark comparison is a **secondary table**. Calibration and PIT (M4), the event study and the trading rule (M6–M7) run on **all** KPI events that pass the liquidity filter; they need only the crowd's own distribution and the realized value, not a benchmark. Only forecast-accuracy comparisons against random walk / seasonal growth / guidance (and the panel block test on them) use firms with ≥ 4 prior quarters. Both samples are reported with their size. Prior values: Kalshi settlements (`expiration_value`, parsed with units) plus manual entries made during the 50-event verification (`kpi_history_manual.csv`).
- `random_walk(hist, event)`, `seasonal_growth(hist, event)` (A₍t−4₎ × A₍t−1₎/A₍t−5₎), `guidance_mid(hist, event)`.
- `predictive_sigma(hist, forecaster, as_of)`: SD of that forecaster's past log errors for the firm, expanding window, pooled fallback when < 4 past errors.
- `build_benchmarks()`: appends to `forecasts.parquet`; asserts `info_ts < snapshot_ts` on every row. Firms with fewer than 4 prior quarters in `kpi_history` get no benchmark rows (D5), and the count of excluded events is reported.

### `altdata.py` (Giovanni; John supplies the downloads)
- `coinbase_quarterly(daily, as_of)`: USD-pair spot notional summed over the quarter, using days ≤ `as_of`.
- `tlc_available(monthly, as_of)`: only months whose publication date ≤ `as_of`.
- `ratio_nowcast(signal, reported_hist, as_of, window=4)`: reported = signal × trailing mean ratio, ratio estimated on past quarters only. Used for Coinbase (ratio ≈ 1/0.9) and Lyft/Uber (share ≈ 7%, YoY-growth form, partial-quarter variants "1 month known" / "2 months known" / "full quarter").
- `build_altdata_forecasts()`.

### `evaluation.py` (Giovanni)
- Point: `log_errors`, `mase_scaled`, `geo_mean_ratio`, `win_rate` (+ exact binomial).
- Tests: `dm_hln(d, h=1)` (hand-written, ~15 lines), `qtz_block_test(d, blocks)`, `mincer_zarnowitz`, `cg_revision` (on the daily median path).
- Density: `pit`, `rps`, `log_score(floor=0.01)`, `brier_by_strike`, `reliability_curve` with `event_bootstrap`.
- Encompassing: `fair_shiller`, `chong_hendry`, `combo_weight_ci` (bootstrap).
- `block_bootstrap(values, blocks, stat, n=9999, seed)`: one generic resampler reused by M4, M7 and M8.

### `eventstudy.py` (John)
- `market_model(ret, mkt, day0, est=(-250,-30), min_days=100) -> alpha, beta, resid_sd`.
- `car(ret, mkt, params, day0, window)`; `ff_car(...)` robustness.
- `surprises(events, density, forecasts)`: z_pit, standardized, log (winsorized 1/99).
- `car_tests(cars, dates)`: plain t and date-portfolio t.
- `surprise_regression(df, y, x, controls)`: `pyfixest` with week clustering (+ firm×week two-way), `wildboottest` by week, permutation of surprises within week (9,999 draws; hand-rolled if `ritest` lacks strata).
- `placebos(df)`: CAR[−30,−20]; surprise shifted one quarter; leave-one-firm-out.
- `corwin_schultz(high, low)`; `trading_rule(df, signal, threshold)`; `rule_report(trades)` (Clopper–Pearson, week-block bootstrap, shuffled-signal percentile).

### `cnn/` (Ion)
- `images.py`: `build_image(survival_path, m, s, K=16, T=30) -> float32[3,16,30]`; `pit_label(cdf, realized_lo, realized_hi) -> u, label`; `build_pool(pool)`.
- `model.py`: `BeliefCNN` (JKX-style, 2–3 conv blocks; exact kernel/stride to be checked against the paper before coding).
- `train.py`: `time_split`, `pretrain`, `finetune(freeze_conv=True)`, `predict`, seeds ensemble.
- `baselines.py`: `handcrafted_features` → logistic + small GBM; `prior_only` (class frequencies from the training period); from-scratch CNN is `train.py` with no pre-trained weights.
- `evaluate.py`: log score / Brier / RPS on the test split, differences with week-block bootstrap CIs; `gradcam`.
- Kaggle: `kaggle/cnn_train/` (GPU kernel; images uploaded as a private Kaggle dataset, `src/kpi/cnn` attached the same way). Local CPU fallback is realistic: ~13k images of 3×16×30.

---

## 4. Data schemas

Timestamps are `timestamp[ns, UTC]`; ET is derived only for day-0 logic. Strings are `string`, flags `bool`.

### 4.1 `events.parquet` — one row per settled company event

> **As built (M2, 15 Nov):** the table below was the plan. The file now also has `strike_tickers`, `strike_mult`
> (strikes x `strike_mult` are in contract units), `expiration_value_raw`, `realized_scale_k`, `filing_form`,
> `filing_items`, `filing_pick`, `hours_release_to_close`, `info_cutoff_ts`, `snap_headline_ts`, `snap_7d_ts`,
> `snap_precise_ts` (replacing `snap_t1/t3/t7`, see D11), `release_verified`, the candle checks at the headline
> snapshot (`last_trade_before_snap_ts`, `n_strikes_traded_before_snap`, `n_trade_hours_before_snap`),
> `headline_looks_resolved`, `precise_looks_resolved`, `snap_excluded`, `event_study_ok`, `n_prior_periods`,
> `flags` and `listing`. `period_end`,
> `realized`, `realized_consistent` and `passes_liquidity` are not built yet. `firm_map.csv` lives in
> `data/reference/` (tracked in git), not `data/interim/`. Details: `decisions.md`, M2.

| Column | Type | Notes |
|---|---|---|
| event_ticker | string | primary key |
| series_ticker, firm, stock_ticker | string | stock_ticker null if unlisted / no US line |
| kpi, unit, fiscal_period | string | e.g. `rides`, `millions`, `2025Q3` |
| period_end | date | |
| ladder_type | string | `above` / `bucket` |
| n_strikes | int16 | |
| strikes | list<float64> | in KPI units |
| rules_text | string | `rules_primary` + `rules_secondary`, verbatim |
| open_ts, close_ts | timestamp | market open / close |
| volume_contracts | float64 | summed over strikes |
| realized_kalshi | float64 | `expiration_value`; null if absent |
| realized_lo, realized_hi | float64 | bracket implied by strike settlements |
| realized_filing | float64 | from the company release; null + TODO if not found |
| realized | float64 | value used (filing if present, else Kalshi) |
| realized_source_url | string | |
| realized_consistent | bool | filing value inside [lo, hi] |
| definition_flag | string | null, `uber_delivery`, `lyft_bikes`, `lyft_freenow`, `wording_changed`, … |
| release_ts | timestamp | |
| release_ts_source | string | `edgar_8k` / `manual` / `TODO` |
| release_type | string | `with_earnings` / `standalone` |
| release_session | string | `pre` / `intraday` / `post` |
| day0 | date | |
| good_news_sign | int8 | +1 / −1 |
| snap_t1_ts, snap_t3_ts, snap_t7_ts | timestamp | |
| passes_liquidity | bool | |
| verified_by | string | initials for the top-50 check, else null |
| notes | string | |

### 4.2 `kpi_history.parquet` — one row per firm × KPI × fiscal period (new table, see flag F7)

`firm, kpi, fiscal_period` (string) · `period_end` (date) · `value` (float64, as first reported) ·
`source` (string: `kalshi_settlement` / `manual`) · `release_ts` (timestamp) · `source_url` (string) ·
`guidance_low, guidance_high` (float64, nullable) ·
`guidance_ts` (timestamp, nullable).

### 4.3 `survival.parquet` — daily belief path, one row per event × day × strike

`event_ticker` (string) · `ts` (timestamp, candle end) · `strike` (float64) · `price_last` (float64, 0–1) ·
`stale_hours` (float32, hours since last trade) · `volume` (float64) · `yes_bid, yes_ask` (float64, nullable) ·
`price_mid` (float64, nullable; set when both quotes exist and spread ≤ 0.10) ·
`s_raw, s_dkw, s_iso, s_dkw_mid` (float64; `s_dkw_mid` = DKW repair of the D9 midpoint-rule prices).

### 4.4 `density.parquet` — one row per event × snapshot × method

Strictly ex-ante: **no realized-value columns**, so look-ahead is impossible by construction.

| Column | Type | Notes |
|---|---|---|
| event_ticker | string | |
| snapshot | string | `T-1`, `T-3`, `T-7` |
| snapshot_ts | timestamp | |
| method | string | `dkw` (headline, last trade), `dkw_mid` (D9 robustness: midpoint if spread ≤ 10c), `isotonic`, `lognormal`, `skewnormal` |
| recalibrated | bool | Le correction applied |
| median, mean, sd, skew, mode | float64 | KPI units |
| q05, q10, q25, q75, q90, q95 | float64 | |
| mu_log, sigma_log | float64 | lognormal summary used for CRPS-type scores |
| n_strikes_used, n_violations | int16 | n_violations = monotonicity repairs |
| median_stale_hours, max_stale_hours | float32 | hours since last trade per strike at the snapshot, summarised over the strikes used (D9); the per-strike values are in `survival.parquet` |
| n_stale_24h | int16 | strikes whose last trade is more than 24 hours old at the snapshot |
| tail_mass_low, tail_mass_high | float64 | mass outside the ladder |
| median_bracketed | bool | 0.5 lies inside the ladder |
| fit_rmse | float64 | parametric methods only |

### 4.5 `forecasts.parquet` — one row per event × snapshot × forecaster

| Column | Type | Notes |
|---|---|---|
| event_ticker, snapshot | string | |
| forecaster | string | `crowd_dkw`, `crowd_lognormal`, `rw`, `seasonal`, `guidance`, `alt_coinbase`, `alt_tlc_1m`, `alt_tlc_full`, `combo_5050` |
| info_ts | timestamp | latest information used; test asserts `info_ts < snapshot_ts` |
| point | float64 | median forecast, KPI units |
| mu_log, sigma_log | float64 | predictive distribution |
| a_prev | float64 | last reported KPI known at snapshot |
| g_hat | float64 | ln(point / a_prev) |
| realized, g | float64 | joined at evaluation time |
| log_err, abs_log_err | float64 | |
| pit, rps, log_score | float64 | |

### 4.6 `eventstudy.parquet` — one row per event with a stock ticker

| Column | Type | Notes |
|---|---|---|
| event_ticker, stock_ticker | string | |
| day0 | date | |
| week | string | ISO week, the cluster |
| n_est_days | int16 | |
| alpha, beta, resid_sd | float64 | market model |
| car_m10_m2, car_0_1, car_m1_1, car_2_20, car_m30_m20 | float64 | last one is the placebo window |
| car_ff_0_1 | float64 | FF robustness |
| z_pit, s_std, s_log | float64 | crowd surprises, signed so + = good news |
| z_rw, z_seasonal | float64 | same surprise vs benchmarks |
| implied_sd_rel | float64 | sd / median at T−1 |
| d_median_m10_m2 | float64 | log change of crowd median |
| n_same_day | int16 | |
| friday | bool | |
| release_type | string | |
| eps_surprise | float64 | nullable; only if F10 works |
| cnn_pred | float64 | nullable; out-of-sample events only |

### 4.7 CNN

`images_<pool>.npy` float32 `[N, 3, 16, 30]` and `image_index.parquet`: `event_ticker` · `pool`
(`company`/`economics`/`financials`/`climate`/`crypto`) · `close_ts`, `snapshot_ts` (timestamp) ·
`lifetime_h` (float32) · `u, u_lo, u_hi` (float32) · `label` (int8: 0/1/2) · `split` (string) ·
`n_strikes, n_cols_valid` (int16).

---

## 5. Tests (`tests/`, pytest, all on synthetic or hand-checked inputs)

| File | What it pins down |
|---|---|
| `test_io.py` | cents and `*_dollars` inputs give the same [0,1] price; UTC parsing; duplicate tickers dropped |
| `test_events.py` | day 0: 07:00 ET → same day, 16:05 ET → next trading day, Friday post-close → Monday, holiday skipped; snapshot strictly before release; realized bracket from yes/no settlements; a filing value outside the bracket sets `realized_consistent=False` |
| `test_density.py` | **Lyft worked example** (S = .83/.34/.08 at 240/245/250 → mean 243.75, median 243.37, SD 4.15); Coinbase example (median ≈ 208.9); ladder sampled from a known lognormal recovers median within half a grid step and the fit recovers (μ, σ); non-monotone input → repaired output monotone and unchanged where already monotone; stale strike carried forward with correct `stale_hours`; midpoint rule used only when the spread is ≤ 0.10, last trade otherwise; bucket ladder ≡ equivalent above ladder; masses sum to 1; CDF clipped; price observed *after* `as_of_ts` is never used |
| `test_benchmarks.py` | hand-computed RW / seasonal on a 6-quarter toy series; a value released after the snapshot is not used; `info_ts < snapshot_ts` |
| `test_altdata.py` | TLC month published after the snapshot is excluded; ratio uses past quarters only (changing a future quarter does not change the nowcast); perfect-proportional toy data → zero error |
| `test_evaluation.py` | DM-HLN on a hand-computed vector; DM size ≈ nominal under equal accuracy (simulation); PIT uniform under a calibrated simulation and U-shaped under an overconfident one; RPS = 0 for a perfect forecast; Fair–Shiller recovers planted (b_c, b_a); bootstrap reproducible with seed |
| `test_eventstudy.py` | planted +3% jump on day 0 recovered in CAR[0,+1] and absent from CAR[−10,−2]; market-model β recovered; < 100 estimation days → NaN; permutation p ≈ uniform under the null; Clopper–Pearson vs known values |
| `test_cnn_images.py` | image shape/dtype; channel 1 non-increasing down the rows and within [0,1]; shifting or rescaling the KPI units leaves the image unchanged; adding data after the snapshot leaves the image unchanged; short-lived market padded + masked; label from PIT bracket |
| `test_cnn_train.py` | time split has no overlap and `max(train close_ts) < min(test close_ts)`; model forward pass on a random batch; overfits 32 images (sanity) |

---

## 6. Methodology flags

### Things I think are wrong or will break

**F1. (Resolved, D1.) Daily candles cannot give a clean "last price before the release".** `kalshi_download.py:148` picks
daily candles for any market open ≥ 3 days. If the daily candle boundary is not 16:00 ET (unconfirmed), the
candle covering an after-close release day contains post-release trades, and the only safe choice is the
previous day's candle, up to 24 h stale. *Fix before the first push:* download **hourly** candles for company
markets (≈ 2,800 markets, one call each, minutes of runtime) and take the last trade before the cut-off in 6.1.

**F2. (Resolved, D2 and D3.) The pre-training sample is not stratified.** `kalshi_download.py:206-210` fills each category cap
first-come, in series order, so "3,000 climate events" would be the first few cities only, and
`max_pages=20` truncates the biggest series from one end in time. *Fix:* cap per series (cap ÷ number of
series in the bucket), choosing events by hash order. Two smaller points: there is no resume from
`progress.json` (use more shards rather than build one), and parallel shards pushed to a single kernel slug
probably overwrite each other's output (`kaggle kernels output` returns the latest version only; to verify)
— use one slug per shard.

**F3. (Resolved, D1.) Short pre-training markets get too few columns.** A 5-day market yields 5 daily candles for a 30-column
image. With the lifetime-normalized axis the downloader should use hourly candles whenever lifetime < 30 days.
Same one-line change as F1.

**F4. Not every ladder is "above X".** The methodology assumes survival points throughout. Weather and
index-range series (most of the pre-training pool) are typically mutually exclusive buckets, where prices
are bin masses that need normalizing and cumulating, not differencing. `to_survival()` handles both; the
share of each type gets logged after the first download.

**F5. The pre-training label is degenerate for continuously observed outcomes.** A daily-high or
index-range market stays open while the outcome is being realized, so by the last candle the distribution
has collapsed and u = F(realized) carries no uncertainty. Company events are the opposite (snapshot before
any reveal). *Decision D4 (replaces the earlier mid-lifetime proposal):* the snapshot is the last candle **before the
measured period starts** — the evening before for a daily high/low, before the hour for an hourly range. The
image then covers market open → snapshot. How this is implemented:
- Each pre-training series gets a row in `data/interim/pretrain_series.csv` with its measured-period rule
  (`daily_local_day`, `hourly`, `weekly`, `release`), filled from the series frequency and rules text.
  Ion fills and checks it during pool QA (Mon 16 Nov). A series whose period cannot be determined is excluded,
  not guessed.
- Release-type series (CPI, payrolls: the period is over but the number is unpublished, exactly like a
  company KPI) keep the last candle before the release. Confirmed by Giovanni on 14 Nov: "before the
  measured period starts" applies only to continuously observed outcomes (weather, price ranges).
- Events with no trade before the measured period starts are dropped, and the count per pool is logged.
  If that removes most of a pool (e.g. hourly markets that only open at the start of the hour), the pool is
  reported as unusable rather than relabelled.
- Events whose largest bin mass at the snapshot exceeds 0.95 are still dropped.

**F6. PIT surprises blow up at the edges.** With ~8 strikes, a realized value outside the ladder gives
u = 0 or 1 and z = Φ⁻¹(u) = ±∞; inside the ladder u depends on within-bin interpolation. *Proposal:*
piecewise-linear CDF inside the ladder, lognormal-fit tails outside, clip u to [0.005, 0.995], and report
how many events are clipped. PIT uniformity tests must be read with this coarseness in mind (bin the
histogram at 4–5 bins, not 10).

**F7. Benchmarks need KPI history that nothing in the plan collects.** Random walk needs A₍t−1₎, seasonal
growth needs A₍t−4₎ and A₍t−5₎, and predictive SDs need several past errors — for ~150 firms, with no free
KPI database. This is the largest hidden workload. *Decision D5:* (i) `kpi_history.parquet` is built first from Kalshi's own earlier settled events of the same
series (`expiration_value`, cross-checked against the settlement bracket); (ii) gaps are filled by hand
during verification, recording the prior-quarter and year-ago values printed in the same release;
(iii) benchmark comparisons are restricted to firms with ≥ 4 prior quarters, and the size of that subset is
reported. Checked on the company download (14 Nov): `expiration_value` holds the realized KPI as text with units for most KPI events (233 of 297 KPI-like events parse as plain numbers; the rest mostly carry words such as "billion"), so a unit-aware parser is needed; 19 series (97 events) have ≥ 4 events. Per D10 this restricts only the benchmark comparison, not the rest of the analysis.
Guidance is collected only for the alt-data firms and the top-50 events.

**F8. (Proposal accepted, D6.) Per-firm Fair–Shiller regressions are not estimable.** A firm has perhaps 4–8 Kalshi quarters; a
regression with an intercept and two slopes on that is noise. *Proposal:* per firm, report errors side by
side, the 50/50 combination vs each component, and the Chong–Hendry weight λ with a bootstrap interval
(expected to be wide, said openly); run the Fair–Shiller regression only pooled with firm intercepts, as
descriptive. Multiple snapshots of one event are not independent observations and are never pooled.

**F9. The drift window truncates the sample.** CAR[+2,+20] needs 20 trading days after day 0, so events
released after roughly 30 Oct 2026 cannot be in the drift regressions at the 1 Dec freeze. Announcement
tests keep everything through the freeze; the drift sample size is reported separately.

**F10. (Proposal accepted, D6.) The KPI surprise is confounded with the earnings surprise.** Most KPIs are released with earnings, so
CAR[0,+1] also reflects EPS, revenue and guidance news, which correlate with the KPI. The methodology only
addresses this for Tesla. *Proposal:* (i) report standalone-release events separately; (ii) try yfinance
`earnings_dates` (reported EPS, estimate, surprise %) as a free EPS-surprise control — coverage and accuracy
unverified, so it enters only as a robustness column if at least ~70% of events are covered.

### Ambiguities, with the reading I will adopt unless told otherwise

**6.1 Snapshot definition (settled by D11).** KICKOFF says "close−1d", the methodology says "last daily close strictly before
the release". Adopted: T−1 = 16:00 ET on the last trading day strictly before `day0`; T−3 and T−7 are 2 and
6 trading days earlier. If a market closed earlier than that, use its last trade and record it. If a market
is still open after `release_ts`, nothing after the cut-off is ever read.

**6.2 Which repair is the headline.** Methodology says DKW mode-outward is the baseline and isotonic the
upgrade; `CLAUDE.md` M3 says "DKW-style bins + isotonic repair". Adopted: DKW mode-outward is the headline
(citable), isotonic and lognormal are reported next to it. DKW's "ties go to the mode" rule is not needed
for above-ladders (a tie is simply a zero-mass bin) and is skipped.

**6.3 Tail midpoint.** The text says "one grid-width beyond the outermost strike", the Lyft example uses half
a grid-width (237.5 for a 240 strike on a 5-wide grid). Adopted: the example's convention — tail bin one
grid-width wide, midpoint half a width out. The mean and SD depend on this; the median does not.

**6.4 Liquidity filter units.** "$1,000 event volume" (Whelan) vs "1,000 contracts" (census). Adopted:
contracts × average price ≥ $1,000 if prices allow, else ≥ 1,000 contracts. The 20c spread filter needs
bid/ask in the candles, which is unconfirmed until the first download.

**6.5 CNN time axis.** Step 8a says "last 30 trading days", the adjustments paragraph says "30 equal slices
of the lifetime". Adopted: lifetime-normalized (open → snapshot) for every pool including company events,
with lifetime in hours as a scalar input.

**6.6 CNN "final-day distribution" baseline.** By construction this is the constant class-frequency
forecast (≈ 25/50/25 if calibrated). It is implemented as exactly that, with frequencies taken from the
training period.

**6.7 "DM tests clustered by week" (Step 8e).** DM is a time-series test, not a clustered one. Adopted:
week-block bootstrap of score differences for the CNN comparison; HLN-DM only for per-firm series.

**6.8 CNN test cutoff.** "For example 31 July 2026". The cutoff is fixed after counting events per month
and **before** any model sees company data, targeting ≥ 100 test events; it is written into `decisions.md`.

**6.9 Trading-rule threshold.** "Fix in advance, or choose on 2024–25". Adopted: sign rule with threshold 0
on signal (a), the crowd's median revision over [−10,−2]; signal (b) reported for alt-data firms only.

### Housekeeping

- `requirements.txt` uses `>=`; `CLAUDE.md` says pin. Pin with the versions installed at M1. Add `wildboottest` (needed by `pyfixest`) and `fsspec`/`aiohttp` if TLC is read remotely.
- TLC files are ~0.5 GB per month. Read only the `hvfhs_license_num` column remotely with pyarrow, or count on Kaggle; never store trip files. Publication dates: if no archive of first-publication dates is found, use a fixed conservative rule (month m available at the end of month m+2), checked against a few Wayback snapshots, and mark it TODO.
- SEC EDGAR requires a contact address in the User-Agent: `SEC_USER_AGENT` in `.env` (git-ignored, D8). Filled in.
- This machine's antivirus (Avast) re-signs HTTPS traffic, so Python's bundled certificate list rejects every site. Fixed on this machine with `pip install pip-system-certs` (see `decisions.md`, M1).
- Several methodology citations are marked "unverified" or "prior knowledge" (including the KP-adjusted BMP formula and the JKX architecture details). Anything that reaches a slide is re-opened by a human first.

---

## 7. Schedule

Checkpoints are 20-minute calls. Kaggle runs go in the background from day 1.

### Week 1 — data and foundations (14–20 Nov)

| Day | Giovanni | John | Ion (CNN) |
|---|---|---|---|
| Sat 14 | Kaggle setup; downloader fixes F1–F3; push **company** run (done: `giociara22/fbd-kalshi-company`) | Stock-price and FF download; Coinbase daily candles | Read JKX + Step 8; write image/label spec incl. F5 choice |
| Sun 15 | Pull company output; inspect fields (bid/ask, candle boundary, `expiration_value`); push **pre-train shards** (economics first) | TLC monthly counts by licence; publication-date rule | `test_cnn_images.py` + `images.py` on synthetic ladders |
| Mon 16 | `io.py` + tests; `test_density.py` | `events.py`: ladders, `firm_map.csv`, KPI parsing | QA pre-train outputs as shards land (ladder types, lifetimes, label coverage); fill `pretrain_series.csv` (D4); `model.py` |
| Tue 17 | `density.py`: carry-forward, survival, DKW, isotonic, moments; **interface 3a delivered** | Release timestamps (EDGAR), day 0, realized from settlement; export top-50 CSV | Hand-crafted-feature baselines; `time_split` + tests |
| Wed 18 | Parametric fit, CDF, `survival.parquet`, `density.parquet`, 6-event figure → **M3** | Human verification (all three, 17/17/16) incl. prior-quarter and year-ago values (F7) | Build economics-pool images with Giovanni's `density.py`; fix CNN test cutoff (6.8) |
| Thu 19 | `kpi_history` from Kalshi settlements + manual gaps (D5); `benchmarks.py` + tests | Resolve mismatches, definition flags, liquidity flags → **M2** | First pre-training run on economics (Kaggle GPU or local CPU) |
| Fri 20 | **Checkpoint 1:** M1–M3 done; row counts in `decisions.md`; confirm sample size, filters, cutoff | | Remaining pre-train shards pulled |

### Week 2 — results (21–27 Nov)

| Day | Giovanni | John | Ion (CNN) |
|---|---|---|---|
| Sat 21 | `evaluation.py` point metrics, DM-HLN, block test + tests | `eventstudy.py`: market model, CARs + tests | Pre-training ablation: economics → +financials → +weather |
| Sun 22 | buffer | buffer | buffer (Kaggle runs continue) |
| Mon 23 | PIT, RPS, reliability, MZ, CG; tables and figures → **M4** | CAR table; surprise construction; main regression | Fine-tune on pre-cutoff company events; from-scratch CNN baseline |
| Tue 24 | Coinbase ratio nowcast, real-time | Week clustering, wild bootstrap, permutation, placebos | **Test set evaluated once**: CNN vs 3 baselines, bootstrap CIs |
| Wed 25 | Lyft/Uber share nowcasts with TLC lag variants | Dispersion and pre-drift regressions → **M6** | 5-seed ensemble; Grad-CAM |
| Thu 26 | Encompassing tables per firm → **M5** | **Commit the trading rule to `decisions.md`, then compute it** | Hand `cnn_pred` to John for the event-study add-on |
| Fri 27 | **Checkpoint 2:** all results in `reports/`; M7 done; CNN v1 → **M8** draft; decide what goes on slides | | |

### Week 3 — robustness, review, slides (28 Nov – 4 Dec)

| Day | All |
|---|---|
| Sat 28 | Robustness only: Le recalibration, isotonic/lognormal vs DKW, liquidity filter (G); FF model, leave-one-firm-out, EPS control if F10 works (J); CNN figures, ablation table (I) |
| Sun 29 | buffer |
| Mon 30 | Cross-review as a skeptical referee: Giovanni → CNN, John → density/accuracy/encompassing, Ion → event study/trading. Look-ahead, day 0, definitions, untraceable numbers. Fix critical items |
| Tue 1 Dec | **Results freeze.** Full rebuild from raw on a clean clone; `pytest -q` green; every slide number mapped to a file in `reports/` |
| Wed 2 | Slides v1; list of the 10 hardest Q&A questions with answers |
| Thu 3 | Timed rehearsal 1; each person presents a slide they did not build |
| Fri 4 | Slides final; rehearsal 2; `decisions.md` complete; tag the commit |

5–6 Dec: slack. 7–8 Dec: presentation. 9–11 Dec: write-up from the slide material, submit.

### Queue added 16 Nov (D22)

1. Fix the `ZeroDivisionError` in the image builder (47 pre-training events dropped, decisions.md M8 steps 2–3).
2. **M6b** secondary analyses (section 9), pre-registration committed first.
3. CNN expansion (M8 step 3b: download shards, images, exploratory training).

M6b reads only company tables and the company hourly candles; it does not depend on the image builder.

### Slides (~10, CNN gets 3)

1. Question and positioning vs Gómez-Cram et al. · 2. Data and the event table · 3. Ladder → distribution
(Lyft example) · 4. Accuracy vs benchmarks · 5. Calibration (PIT, reliability) · 6. Crowd vs alt data
(encompassing) · 7. Event study, with the trading rule as one panel · **8. CNN: belief-path images and
Kalshi-wide pre-training · 9. CNN: ablation and the three baselines, out of sample · 10. CNN: Grad-CAM and
whether stock prices reflect it**, then conclusions.

### Risks that move the schedule

| Risk | Trigger | Response |
|---|---|---|
| Kaggle kernel cannot reach Kalshi or fields differ | Sun 15 | Colab fallback the same day; this blocks everything |
| Far fewer than ~350 usable events after filters | Fri 20 | Relax liquidity filter, report both |
| Few firms reach 4 prior quarters (D5) | Thu 19 | Report the benchmark subset as is; fill history by hand for the highest-volume firms first |
| D4 leaves a pre-training pool nearly empty | Mon 16 | Drop that pool from the ablation and say so |
| Release timestamps missing for non-US filers | Tue 17 | Manual for top 50, drop the rest from the event study, keep them in accuracy tests |
| CNN test set < 100 events | Wed 18 | Earlier cutoff; say so; report CIs |
| CNN does not beat baselines | Tue 24 | Report it as is (methodology: a negative result supports the sufficiency of the final price); keep 3 slides |

---

## 8. Cut list (not built unless the headline path is done by Fri 27 Nov)

Model Confidence Set · pooled "characteristic" growth benchmark · PyMC priors, `midasml`, `DynamicFactorMQ`,
`UnobservedComponents` share model (the trailing-ratio model answers the same question) · Tesla registration
bridge · Citi Bike component · PCHIP + parametric-tail interpolation and the many-strike Gómez-Cram
location-scale fit · BMP / Kolari–Pynnönen / GRANK statistics (date-portfolio t-test, week clustering, wild
bootstrap and permutation already cover date clustering, per rule 7) · attention moderators · entropy ·
CORP reliability (plain binned diagram with an event bootstrap instead) · second CNN head on abnormal
returns · packages `dieboldmariano`, `scoringrules`, `event-study-toolkit` (each replaced by a short tested
function).

---

## 9. M6b – three secondary analyses (PRE-REGISTERED 16 Nov 2026, before anything is computed)

**Status.** Secondary. The M4 (accuracy, calibration) and M6 (event study) results stay the headline; nothing
here replaces them, and every table, figure and slide line from this section is labelled "secondary".
**Provisional until the human verification**, like M4–M7 (realised values = Kalshi settlements, release
times = EDGAR acceptance). Code: `tools/run_m6b.py`, helpers in `src/kpi/evaluation.py` with tests.
Outputs: `reports/tables/m6b_*.csv`, one figure per analysis in `reports/figures/m6b*_*.png`, one results
entry per analysis in `decisions.md`. Written after M4–M7 were computed, so we are **not blind** to the
headline results; what we already know is stated under each analysis. Nothing below has been run.

> **Results (16 Nov, after the pre-registration commit `33dd00d`):** `decisions.md`, "M6b – RESULTS". M6b-1 and
> M6b-3 are computed; M6b-2 waits for human-verified release times (none yet). The text below is the
> pre-registration and is not edited.

Common conventions (unchanged from M4 / M6): crowd point forecast = DKW implied median, last trade carried
forward; error = ln(A) − ln(F) for level KPIs, A − F in percentage points for percent KPIs; week = ISO week
of the release (ET); week-clustered CR1 standard errors, wild cluster bootstrap with the null imposed and
permutation tests with 9,999 draws, seed 20598 (`eventstudy.surprise_regression`); week-block bootstrap
with 9,999 draws (`evaluation.block_bootstrap`). No test is reported with fewer than 10 events or 5 weeks
(descriptive rows only). No variable is added, dropped or redefined after seeing results; anything extra is
labelled "not pre-registered".

### M6b-1 Where is the crowd accurate?

- **Outcome.** Absolute error of the T-1 implied median (`forecasts.parquet`, `crowd_dkw`, snapshot T-1):
  absolute log error for level KPIs, absolute error in points for percent KPIs. Calibration per group from
  the M4 PIT values (`m4_pit_values.csv`): number of events, mean PIT, share of PITs in [0.25, 0.75]
  (50% if calibrated) with a week-block bootstrap interval, SD of z = Φ⁻¹(PIT) (1 if calibrated, above 1 =
  over-confident), and the 5-bin chi-square p-value where the group has at least 25 events.
- **Samples.** Main = D21 quality filter at T-1; full = every event with a density and a realised value.
  Level and percent KPIs are never averaged together in the group tables (different units).
- **Splits** (one group table per split, main and full):
  1. *Kalshi volume*: contracts traded **up to the T-1 snapshot**, summed over the event's strikes (hourly
     candles ending at or before the snapshot). Not the lifetime volume `volume_contracts`, which includes
     trading after the release and could react to the size of the surprise; lifetime volume is a robustness
     row. Terciles with cut-points from the full sample, and continuous as ln(volume).
  2. *Number of priced strikes* at T-1 (`n_strikes_used`): groups ≤ 5, 6–8, ≥ 9, and continuous.
  3. *KPI type*: count / currency (`unit` = USD) / percent.
  4. *Release*: standalone vs with earnings (`release_type`; standalone is still "standalone_or_check").
  5. *Calendar period* of the release: 2024–25 (one group), then 2026 Q1, Q2, Q3, Q4.
- **Pooled regression** (headline: level KPIs, main sample):
  abs error = a + b₁·ln(volume to T-1) + b₂·priced strikes + b₃·standalone + b₄·currency + period dummies
  (base 2024–25) + e, week clusters, wild bootstrap and permutation p on b₁. Rows also for: the full sample;
  percent KPIs alone (in points, no currency dummy; only if it is estimable); all KPI types pooled with
  percent errors divided by 100 and a percent dummy (the M6 convention); ln(volume) alone (no controls, with
  the Spearman rank correlation); lifetime volume in place of volume to T-1; abs error winsorised at the
  95th percentile (the error distribution has a long right tail).
- **Hypothesis H1 (Jame, Johnston, Markov & Wolfe 2016: crowd value rises with the number of contributors):
  accuracy improves with volume, b₁ < 0.** Reading rule: "supported" only if b₁ < 0 in the main sample with
  a two-sided wild-bootstrap p below 0.05 and the same sign in the full sample; otherwise "not supported".
  The other four splits have **no directional hypothesis** and are descriptive (five splits, so an isolated
  p-value near 0.05 among them is not evidence).
- **Already known:** M4 pooled accuracy and PIT (median abs log error 0.9% main, calibrated); M5 showed two
  large Coinbase misses. No split by volume, strikes, type, release or period has been looked at.
- **Outputs.** `m6b_1_groups.csv` (accuracy and calibration per group), `m6b_1_regression.csv`,
  `reports/figures/m6b1_accuracy_by_volume.png`.

### M6b-2 The final hours before the release

- **Sample.** Only events whose release timestamp is **human-verified** (`release_verified` = True, i.e. a
  manual entry in `data/reference/release_overrides.csv`), with a realised value. EDGAR acceptance times are
  not used here: an acceptance that lags the press release would put post-release trades in the "final
  hours" and manufacture the result. **At pre-registration no event is verified (0 of 338)**, so this
  analysis is computed when verification delivers timestamps; until then the tables state n = 0 and no
  number is reported. Events flagged `snap_looks_resolved` (`snap_excluded`, 15 today) are computed with
  the same code and reported in **separate rows, never pooled** with the rest.
- **Measurement.** From the hourly candles (candle `ts` = end of the hour; a candle is used if `ts` ≤ the
  cut-off, D21), the DKW implied median at four cut-offs: release − 24 h, − 6 h, − 1 h, and the release
  time itself ("last candle before the release"). Error at each cut-off against the realised value, as in
  M4. An event needs a density (≥ 2 priced strikes) at − 24 h and at the last candle. Main = D21 quality
  filter at release − 24 h; full = all.
- **Reported.** Mean and median absolute error at the four cut-offs; **share of the T-24h error closed by
  the last candle** = 1 − Σ|e_last| / Σ|e_−24h| (ratio of sums, level and percent KPIs separately, week-block
  bootstrap interval) and the median of the per-event shares 1 − |e_last| / |e_−24h| (events with
  |e_−24h| > 0); share of events whose median did not change at all in the 24 hours (no trade).
- **Placebo.** The same four cut-offs shifted back by exactly 7 days (release − 7 d − 24 h … release − 7 d),
  errors against the same realised value.
- **Test.** Per event, movement towards the realised value M = |e_−24h| − |e_last| (percent KPIs in
  points / 100 so that the types can be pooled, the M6 convention); D = M(final 24 h) − M(placebo window).
  H0: mean D = 0, from a regression of D on a constant with week clusters, wild bootstrap (sign flips by
  week); plus the share of events with D > 0 among D ≠ 0 with an exact binomial test. The − 6 h and − 1 h
  windows are reported the same way as secondary rows.
- **Hypothesis H2: the median moves towards the realised value in the final 24 hours more than in the
  placebo window (mean D > 0).** Reading rule: "supported" only if mean D > 0 with a two-sided
  wild-bootstrap p below 0.05 in the verified sample excluding the `snap_looks_resolved` events.
- **Wording, fixed now.** If supported, outputs and slides say only: "consistent with information arriving
  before the official release". No statement about who traded, and no use of the words "insider" or "leak".
  If not supported: "no evidence that the crowd's median moves towards the outcome in the final hours".
- **Already known:** the M4 horizon profile (T-7 / T-3 / T-1 errors are similar). Nothing inside the last 24 h.
- **Outputs.** `m6b_2_final_hours.csv` (one row per event and window), `m6b_2_summary.csv`,
  `reports/figures/m6b2_final_hours.png` (written only when the sample is not empty).

### M6b-3 Economic size, comparable to Gómez-Cram et al.

- **Sample.** `eventstudy.parquet`: releases with earnings that have an EPS surprise (Yahoo, winsorised
  1/99, **unverified source**, F10), a signed crowd surprise z_pit and CAR[0,+1]. Main = day 0 confident;
  full = all (79 and 217 events at pre-registration, from the M6 counts). Unit = event, as in M6;
  robustness = one event per firm and day 0 (the one with the largest Kalshi volume, as in M7).
- **Regressions** (OLS, week clusters): CAR[0,+1] on (1) the EPS surprise alone, (2) z_pit alone, (3) both.
- **Reported.** Coefficients with week-clustered SE and wild-bootstrap p; R² and adjusted R² of each;
  **incremental R² = R²(3) − R²(1)** with a week-block bootstrap 95% percentile interval (9,999 draws), and
  the ratio R²(3) / R²(1). An in-sample incremental R² cannot be negative, so the bootstrap interval cannot
  contain zero by construction; the test of "adds something" is therefore the permutation p-value (z_pit
  shuffled across events, within week and unrestricted, 9,999 draws: share of shuffles with an incremental
  R² at least as large) next to the wild p of z_pit in (3).
- **Comparison row.** Gómez-Cram, Guo, Jensen & Kung (2025), as quoted in `methodology.md`: R² 0.036 with
  the analyst surprise alone, 0.058 with the prediction-market surprise added (increment 0.022). Printed
  next to ours in the table with the differences stated: their market is on the EPS beat itself and their
  expectation is the analyst consensus; ours is a KPI ladder and the EPS estimate is from Yahoo. The two
  numbers are taken from methodology.md and are re-opened in the paper before they reach a slide (M9 list).
- **No pass/fail hypothesis**; this is a size. Reading rule: we say the crowd KPI surprise "adds explanatory
  power beyond the EPS surprise" only if the within-week permutation p is below 0.05 in the main sample;
  otherwise the increment is reported as not distinguishable from zero.
- **Already known (M6):** R² of z_pit alone on all releases is about 1% (main) and 3% (full); with the EPS
  control the slope on z falls from 0.7% to 0.3% in the main sample and stays at 1.9% in the full sample.
  So we expect a small increment in the main sample and a larger one in the full sample. The R² values of
  the three regressions on this sample have not been computed.
- **Outputs.** `m6b_3_r2.csv`, `reports/figures/m6b3_r2.png`.
