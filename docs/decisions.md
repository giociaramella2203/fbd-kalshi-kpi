# Decisions log

One entry per milestone: what was done, choices and why, open issues, and the sanity check a human should look at.

## M0 – setup (14 Nov 2026)
- Starter pack created. Methodology in docs/methodology.md. Feasibility checks (11–12 Nov): ~350 settled company KPI ladder events; ≥50k non-company ladder events; Coinbase API ≈ 90% of reported spot volume; NYC ≈ 7% of Lyft rides.

## M0 – plan approved (14 Nov 2026)
- `docs/plan.md` approved. Owners: Giovanni (Kalshi data, density, accuracy, nowcasts), John (other data, event table, event study, trading rule), Ion (CNN from day 1).
- Decisions (details in plan.md section 0):
  - D1 hourly candles for all company markets; pre-training hourly below 30 days of lifetime, daily otherwise. *Why:* a daily candle cannot isolate the last price before an after-close release, and short markets would give too few image columns.
  - D2 pre-training sample stratified by series (equal cap per series, random within series, seed 20598). *Why:* the old first-come cap would have taken only the first few series of each category.
  - D3 one Kaggle kernel per run (`fbd-kalshi-company`, `fbd-kalshi-pretrain-0..3`). *Why:* shards on one kernel would overwrite each other's output.
  - D4 CNN label snapshot before the measured period starts, not mid-lifetime. *Why:* once the outcome is being observed the distribution collapses and the label carries no uncertainty.
  - D5 KPI history first from Kalshi's own earlier settlements, manual gap-filling, benchmarks only for firms with ≥ 4 prior quarters.
  - D6 no per-firm Fair–Shiller regressions (too few quarters); EPS-surprise control tried as robustness; standalone KPI releases reported separately.
  - D7 density → image-builder interface fixed (plan.md section 3a).
  - D8 EDGAR contact string from `SEC_USER_AGENT` in `.env` (git-ignored).
- D4 scope confirmed by Giovanni (14 Nov): last candle before the release for discretely released outcomes (CPI, claims, company KPIs); "before the measured period starts" only for continuously observed ones (weather, price ranges).

## M1 – data (started 14 Nov 2026, in progress)
- Downloader changes (`kaggle/kalshi_download/kalshi_download.py`): `candle_interval` (D1), `series_cap` + `shuffled` (D2), `markets_without_candles` counter in `progress.json`, faster candle flattening. New `push.py` writes MODE/SHARD and the kernel id, so the script is no longer edited by hand (D3). Offline tests in `tests/test_kalshi_download.py` (6 pass).
- Known limit kept: pre-training listing still reads at most 20 pages (20,000 markets) per series, so the very largest series are sampled from the part the API returns first.
- Company run `giociara22/fbd-kalshi-company` (v1) finished 14 Nov in 1.08 h, output in `data/raw/kalshi/company/` (git-ignored). Log lines: "company: 636 series selected out of 16442", "331 series with ladders", "markets to download: 9228; events per bucket: {'company': 847}", "done: 9228 markets (79 without candles), 0 left".
  - Row counts: 9,228 markets (all `finalized`; 4,863 live + 4,365 historical endpoint), 847 events, 331 series, **3,978,347 hourly candles** (35 columns, all `period_interval` = 60). Median 9 strikes per event.
  - 79 markets without candles belong to 8 events; all have zero volume, so nothing is lost.
  - Strike types: 8,590 `greater`, 108 `greater_or_equal`, 238 `custom`, 182 `structured`, 110 missing. All real KPI ladders are "above" ladders (`floor_strike`, no `cap_strike`), so the bucket-ladder case (F4) does not arise for company events.
  - **847 events are not 847 KPI events.** The series filter also catches GPU prices, SpaceX launches, acquisition announcements, credit-card-spend and point-of-sale series. Events that are clean "above" ladders (>= 3 strikes, numeric floors): 784. With a KPI-like title: **297 events in 145 series** (273 traded >= 1,000 contracts), matching the ~350 events / ~150 firms from the feasibility check. The exact classification is M2 (`firm_map.csv`, hand-checked); these counts are a first estimate by title keywords.
  - **D5 check.** `expiration_value` holds the realized KPI as *text* for most KPI events, with units ("386,810", "14.4B", "312 billion", "89.1%", "1.483e+08"), and Yes/No or empty for non-KPI series. 233 of the 297 KPI-like events parse as plain numbers; most of the rest (Coinbase volume, Meta DAP, Spotify) carry unit words and need a unit-aware parser in `events.py`. So D5 is workable but needs that parser and a cross-check against the settlement bracket.
  - **Thin trading.** `price_close` is empty in 97.8% of hourly candles (no trade that hour), `yes_bid_close` in 45.6%. The last-trade-with-carry-forward design is therefore essential, and staleness will be large for many strikes. `volume` / `open_interest` / `last_price` are empty (use `volume_fp`, `last_price_dollars`).
  - **Few firms have >= 4 prior quarters (D5 restriction).** Among KPI-like events only 19 series (97 events) have >= 4 events: Tesla deliveries 9, Coinbase volume 8, Tesla production 8, Meta DAP 6, NYT subscribers 6, then 5-per-series for Meta KPI, Robinhood, SoFi, Spotify. The benchmark comparison will be on a small subset; this was flagged as a risk (plan.md) and is now measured.
- TLC (`tools/download_tlc.py`): reads only the `hvfhs_license_num` column of each monthly file by HTTP range requests; no trip files stored. Output `data/raw/tlc/hvfhv_monthly_counts.csv`: **227 rows = 92 months (2019-02 to 2026-09) x licenses HV0002/3/4/5**, no gaps, no duplicates. Check: Lyft (HV0005) Jan 2025 = 5,049,211, matching the 5.05M in the feasibility check. HV0003 (Uber) Sep 2026 = 15.4M, HV0005 = 5.6M.
  - **Publication dates: TODO.** The file's HTTP `Last-Modified` is stored but is not a publication date (a 2019 file shows June 2022; TLC re-uploaded old months). Until a real archive of first-publication dates is found, `altdata.py` will use a conservative rule (month m available from the end of month m+2), to be checked against Wayback snapshots. The latest file, 2026-09, was online on 14 Nov, i.e. a lag of about 1.5 months, so the m+2 rule is conservative.
  - CloudFront blocks bursts with a 403 ("too much traffic") and also returns 403 (not 404) for a month that does not exist yet (2026-10). The script now retries with backoff and treats a persistent 403 as "not published".
- Coinbase (`tools/download_coinbase.py`): public Exchange API, daily candles for every USD-quoted product since 2023-01-01. Output `data/raw/coinbase/daily_usd_candles.csv`: **413,775 rows, 491 products (404 online, 87 delisted), 2023-01-01 to 2026-11-13**, no duplicate product-days; 6 USD products returned no candles. `usd_vol_approx = volume x close` (the daily candle has no VWAP, so this is approximate). Quarterly sum for Q3 2025: **$266bn**, against $264bn in the feasibility check and $295bn reported by Coinbase (about 90%).
  - Caveats: the current 2026-Q4 row set is partial (quarter in progress). USD-quoted only; USDC/USDT-quoted pairs are not included, in line with the feasibility check. Whether delisted products should count toward the ratio to reported volume is a modelling choice for M5.
- Machine issue: Avast's HTTPS scanning re-signs all TLS traffic, and Python's `certifi` list does not contain Avast's root, so every `requests` call failed with CERTIFICATE_VERIFY_FAILED. Workaround used (verification stays on): a CA bundle = certifi + Windows certificate store, passed via `REQUESTS_CA_BUNDLE`. Permanent fix (14 Nov): `pip install pip-system-certs` on this machine, which makes `requests` use the Windows store; the temporary bundle is no longer used. Checked with verification on: Kaggle, PyPI, SEC and Coinbase all connect. Teammates without Avast do not need it.
- Open issues: pre-train shards not pushed yet (waiting for the go-ahead after this report); stock prices wait for the ticker list from M2's `firm_map.csv`; raw data is git-ignored, so John and Ion re-run `tools/download_tlc.py` / `tools/download_coinbase.py` (about 10 minutes each) or pull the Kaggle output themselves. `KAGGLE_USERNAME=giociara22` and `SEC_USER_AGENT` are set.
- Sanity check for the human: open the kernel log on Kaggle and read the lines "company: N series selected", "markets to download" and "done: N markets (M without candles)". Expect roughly 350 events × 8 strikes ≈ 2,800 markets and M close to 0.

## M1 – pre-training shards pushed, notes for M3/M4 (14 Nov 2026)
- Pushed `giociara22/fbd-kalshi-pretrain-0..3` (v1, one kernel per shard, `push.py pretrain <n>`). Kaggle accepted all four at once; all were RUNNING right after the push. Output will go to `data/raw/kalshi/pretrain_<n>/`.
- **Runtime estimate (made before pushing).** The market counts cannot be known locally (the listing runs inside the kernel, and Kalshi is blocked here), so the estimate uses the methodology census (economics 5,573 events in full; caps 3,000 financials, 3,000 climate, 1,500 crypto: about 13,000 events) at 8–12 strikes per event, i.e. 105k–157k markets, 26k–39k per shard. The company run took 0.42 s per market; pre-training markets are shorter-lived, so 0.25–0.5 s is assumed, plus 0.5–1 h for each shard to list all series. Result: about 2.5–6.5 h per shard; worst case about 8 h if economics ladders average 20 strikes. **No shard is expected to exceed the 11 h budget.** If one does, it stops by itself and `progress.json` lists the markets left, so nothing is lost; a second run would take those.
- To check when the kernels finish: the log line "markets to download: N; events per bucket", `markets_without_candles` and the per-category counts in `progress.json`, against the estimate above.
- **Density (M3), D9:** headline = DKW last trade with carry-forward; robustness = bid/ask midpoint when the spread is ≤ 10c, else last trade; staleness (hours since last trade per strike) reported at each snapshot. Written into plan.md (section 0, the `density.py` functions, the `survival` and `density` schemas, the density tests).
- **Benchmarks (M4), D10:** calibration, PIT and event-study tests use all KPI events; the benchmark comparison is a secondary table restricted to firms with ≥ 4 prior quarters, with prior values from Kalshi settlements plus manual entries from the 50-event verification. Written into plan.md (section 0, `benchmarks.py`, F7).

### How to re-create the TLC and Coinbase data locally (John, Ion)
Raw data is git-ignored, so each of you builds your own copy. No API keys and no Kalshi access are needed.
```
pip install -r requirements.txt            # now includes fsspec and aiohttp (used by the TLC script)
python tools/download_coinbase.py          # ~10 min -> data/raw/coinbase/daily_usd_candles.csv, products.csv
python tools/download_tlc.py               # ~15-30 min -> data/raw/tlc/hvfhv_monthly_counts.csv
```
- Run both from the repository root. Both print progress; the Coinbase log stays quiet for the first minutes.
- The TLC script reads only one column of each ~500 MB monthly file over HTTP and saves nothing else. It is **resumable**: re-running skips months already in the CSV. CloudFront sometimes answers 403 ("too much traffic"); the script then waits and retries by itself (30 s, 60 s, 120 s), and a month that does not exist yet also answers 403, after which it stops with "not available". That is normal at the end of the series.
- Expected results (check yours against these): TLC **227 rows, 92 months, 2019-02 to 2026-09** (more months if you run it later), Lyft (HV0005) January 2025 = 5,049,211 trips. Coinbase **413,775 rows, 491 USD products, 2023-01-01 to 2026-11-13** (more rows if run later), Q3 2025 USD volume about $266bn.
- If Python reports `CERTIFICATE_VERIFY_FAILED` (antivirus that re-signs HTTPS, as Avast did on Giovanni's machine): `pip install pip-system-certs`, no other change needed.
- Not to be done by hand: the TLC `pub_date` column stays `TODO`; John owns finding real publication dates (or confirming the "available from the end of month m+2" rule).
- **Kalshi data is different:** it cannot be downloaded from Italy, and the kernels are private to Giovanni's Kaggle account. Giovanni shares `data/raw/kalshi/` with the team (a shared drive is fine; it is about 27 MB for the company run) until the team agrees on another channel. Open item.

## M2 – event table (15 Nov 2026)
Code: `src/kpi/events.py` (+ `src/kpi/io.py`), run with `PYTHONPATH=src python -m kpi.events`. Tests: `tests/test_events.py` (59 tests pass in total). Outputs: `data/interim/events.parquet` (338 rows), `data/interim/kpi_history.parquet` (295 rows), `reports/tables/excluded_events.csv` (509 rows), `reports/tables/events_to_verify.csv` (50 rows). Hand-edited inputs, tracked in git: `data/reference/firm_map.csv`, `release_overrides.csv`, `kpi_history_manual.csv`.

**1. Classification rule.** A company-KPI event is a ladder on a number the company itself reports. An event is kept if (a) its contract rule reads "If [firm] reports Above [number] [kpi] in [period]" (the 2025–26 Kalshi template), or (b) it belongs to one of nine older hand-written KPI series (KXTESLA, KXTESLAPROD, KXCBVOLUME, KXMETADAP, KXNETFLIXSUBS, KXNYTSUBS, KXRHGOLD, KXSOFIMEMBERS, KXSPOTIFYSUBS); and it has at least 3 distinct numeric strikes.
- Kept: **338 KPI events, 153 series, 135 firms** (25 closed in 2024, 33 in 2025, 280 in 2026). 312 traded at least 1,000 contracts.
- Excluded: **509 events** — 264 third-party alt-data indices (Carbon Arc credit-card spend, foot traffic, app downloads, point-of-sale, ad spend: not reported by the company), 182 GPU / memory / token prices, 34 corporate actions and people (acquisitions, IPOs, CEOs, index changes, FDA), 16 SpaceX launch counts, 9 billionaire net worth, 4 other.
- The sample is very recent: 83% of events closed in 2026. Any "2024–2026" claim on slides should say so.

**2. Fields and the settlement parser.**
- Firm and stock ticker come from `data/reference/firm_map.csv`. 147 of 153 tickers were checked automatically against the SEC company list (name match). 5 Canadian firms have no US listing and carry their Toronto ticker (`listing = TSX`: Air Canada, Aritzia, Canadian Tire, Dollarama, Loblaw). **1 is unresolved: Paramount Skydance (`PSKY` is not in the SEC list; the SEC lists "Skydance Corp", SKYD). A human must settle it.**
- `parse_value` reads "386,810", "14.4B", "312 billion", "$393.1 billion", "89.1%", "1.483e+08". It returns nothing, with a flag, for Yes/No (18 events), empty (9), bracket statements such as "Above 920 million" (13) and anything else (1: "4.6+ GW").
- The parsed value is then checked against the bracket implied by which strikes settled yes/no. Kalshi often writes strikes and settlement in different units (strikes "300" meaning billions, value "185 billion"). The value is moved by a power of 1000 only if exactly one power puts it inside the bracket (34 events); otherwise it is left empty (2 events, both Kalshi data errors: a user count stored on the Meta headcount ladder, and a Sea Ltd ladder with a mistyped strike).
- **Result: 295 of 338 events have a settlement value; 43 are empty and flagged.** Only the bracket (`realized_lo`, `realized_hi`) is known for those until a human fills `realized_filing`.
- Units: `strike_mult` is read from the contract text (rule says "4.1 billion", strike is 4.1, so 1e9). `strikes × strike_mult`, `realized_kalshi`, `realized_lo/hi` are all in contract units, so values are comparable across the events and series of one firm and KPI. **M3 must multiply strikes by `strike_mult`.**
- Duplicate strikes (the same threshold listed as two markets, 3 events) are collapsed to the more traded market; `strike_tickers` lists the market used for each strike. One Uber event has twin markets that settled differently (flagged).
- `fiscal_period` is the period as Kalshi labels it ("2026Q3", "FY2026"). `period_end` is not filled because fiscal calendars differ by firm (TODO if needed).
- `good_news_sign` = +1 by default; empty for 13 events on headcount/employees, where the sign is a judgement call for the team.

**3. Release time, day 0, snapshots.**
- Source: SEC EDGAR submissions API, `acceptanceDateTime`, which is true UTC (checked on the Tesla Q3 2025 deliveries 8-K: 13:04Z = 09:04 ET; the release was at 09:00 ET). Choice of filing: the earnings 8-K (item 2.02) accepted in the 72 h before the Kalshi market closed; else the first one in the 10 days after the close; else other 8-K / 6-K / 10-Q / 10-K by the same logic.
- **323 of 338 events have a release time** (286 from 8-K, 32 from 6-K, 5 from 10-Q/10-K); 188 after the close, 127 before the open, 8 intraday. **15 have none** (TODO): the 7 Toronto-listed events, Paramount Skydance, and 7 events with no filing near the close (Boeing 3, DoorDash, Disney, Ford, Philip Morris).
- Kalshi leaves most markets open until shortly after the number is out (median 1.9 h from filing to market close), so the market close is an upper bound on the release time and a useful cross-check.
- Flags that mean "the filing time may not be the release time". These need a human look before the event study uses them:
  - `filing_after_market_close` (33): the market closed before the filing. Either a scheduled close before the release (2024 Tesla markets closed at quarter end) or the filing lags the press release. Example found: Tesla Q1 2024 deliveries were out on the morning of 2 April, the 8-K was accepted at 16:47 ET, so the computed day 0 (3 April) is one day late.
  - `snap_looks_resolved` (15): at the snapshot every traded strike was already at 0.03 or below, or 0.97 or above, i.e. the market seems to have known the number before our release time. Includes Rivian and Boeing deliveries, Ferrari and Petrobras (6-K filers), Schwab (monthly report), Shopify, Grab. Some are false alarms (a result far outside the ladder), but **M3 must not use these snapshots until checked.** This detector only catches fully resolved ladders; it does not prove the others are clean.
  - `intraday_acceptance_may_lag_release` (8), `not_an_earnings_8k` (44), `several_candidate_filings` (10), `later_10q_10k_before_close` (85: a 10-Q/10-K also arrived before the market closed, so the KPI may have come with it rather than with the 8-K; this makes our release time early, never late).
  - `release_type = standalone_or_check` (41 events: Tesla 21, Boeing 4, Urban Outfitters 3, Ford, Petrobras, Rivian, Toll and others) marks KPIs that are likely released outside the earnings release.
- Day 0 = release date if before 16:00 ET on a trading day, else the next trading day. Trading days come from NYSE holiday rules written in `events.py` (plus the 9 Jan 2025 closure), **not yet from SPY prices** (yfinance returned nothing for SPY on 14 Nov). TODO: cross-check when prices are downloaded.
- Snapshots: information cut-off = min(release time, market close). `snap_ts` = end of the last hourly candle strictly before the cut-off (as requested); `snap_7d_ts` = `snap_ts` minus 7 days; `snap_safe_ts` = last 16:00 ET strictly before the cut-off. **Recommendation: use `snap_safe_ts` as the headline until the release times are verified**, because a filing that lags the press release past the hour boundary would put post-release trades into `snap_ts`.
- Manual corrections go into `data/reference/release_overrides.csv` (event_ticker, release_ts_et, source_url, note); they replace the EDGAR time at the next run.

**4. KPI history.** `kpi_history.parquet`: one row per stock ticker × KPI × fiscal period from Kalshi settlements (295 rows), keyed by ticker because Kalshi spells firm names differently across series. Rows from `kpi_history_manual.csv` win over Kalshi rows and disagreements are marked `conflict`. `n_prior_periods` in the event table counts earlier periods with a value. **Only 35 events in 6 firms have 4 or more prior periods (Coinbase, Robinhood, Meta, NYT, Spotify, Tesla)**; 208 events have none. The benchmark comparison (D10) will be a 6-firm table unless history is added by hand.

**5. Definition checks** (`definition_flag`): Uber trips include Delivery (4 events), Lyft rides include bikes/scooters and possibly FREENOW (3), Coinbase volume is spot only while the contract says "total volume" (10), Tesla deliveries/production are a standalone release (21). `wording_changed` (156 events) marks firm × KPI pairs whose contract text is not identical across periods. Most are harmless template differences, but it also marks KPIs that moved between Kalshi series (Tesla, Coinbase, Meta, Uber, Spotify) and should be read for the top-50 events. Not merged on purpose: Philip Morris ZYN shipments (cans vs pouches) and Petrobras production (two wordings).

**Other findings.**
- **Correction to the M1 note:** "97.8% of hourly candles have no trade" was wrong. Markets served by the Kalshi historical endpoint use different field names (`price_close`, `volume`) from live ones (`price_close_dollars`, `volume_fp`), and only the second set had been read. With both (`io.read_candles`), 17 of 338 events have no trade before the snapshot and the median event has 152 traded strike-hours. Trading is still thin, but far less than reported.
- Memory: the market table is small; candles are read one part file at a time and only the price column.

**Open issues.** (1) Humans: verify the 50 events in `reports/tables/events_to_verify.csv` (38 have a Kalshi value to confirm, 12 need the value from the filing; 3 have no release time; 3 are flagged `snap_looks_resolved`), and fill `verified_value`, `source_url`, `release_time_checked`, `notes`. (2) Settle the Paramount Skydance ticker. (3) Release times for the 15 TODO events and a check of the 33 + 15 flagged ones. (4) `good_news_sign` for headcount KPIs. (5) Stock prices can now be downloaded: the ticker list is `firm_map.csv`.

**Sanity check for the human.** Open `events_to_verify.csv`, take the first row (Tesla Q1 2026 deliveries: 358,023, released 2 Apr 2026 09:07 ET, day 0 = 2 Apr) and compare with the Tesla press release.

## M2 follow-up – decisions on snapshots, tickers, signs, prices (15 Nov 2026)
Decisions by Giovanni, recorded as D11–D14 in plan.md section 0. Code and table updated; M3 not started.

- **D11 Snapshots.** Headline snapshot = 16:00 ET close on the trading day before the release *date* (`snap_headline_ts`), with `snap_7d_ts` 7 days earlier. *Why:* "the last 16:00 before the release time" is not safe when the SEC filing lags the press release. Tesla Q1 2024: press release in the morning of 2 April, 8-K accepted at 16:47 ET; the old rule gave 2 April 16:00 (after the release), the new rule gives 1 April 16:00. The precise snapshot (`snap_precise_ts`, last hourly candle before the release time) is robustness only and only for events with `release_verified = True`; **no event is verified yet**, since verification happens through `release_overrides.csv`.
  - `snap_excluded` marks the 15 events whose ladder already looked resolved; they are out of both snapshots until checked. Re-running the check at the headline snapshot still flags 5 of them (Boeing and Rivian deliveries, and the 2024-Q4 SoFi, Spotify and Netflix markets), so for those the number was probably public at least a trading day before our release date, or the result was far outside the ladder.
  - Counts now: 323 events have a headline snapshot, **308 are usable** (323 minus the 15 excluded). 3 of the 323 have no trade before the headline snapshot and 20 have fewer than 3 traded strikes; the median event has 126 traded strike-hours before it. For 12 events the headline snapshot is after the Kalshi market had already closed (prices are simply carried forward) and for 1 it is before the market opened.
  - Still wrong until a human overrides it: day 0 for events where the filing lags the release (Tesla Q1 2024 shows 3 April, should be 2 April). The 33 `filing_after_market_close` events are the list to check.
- **D12 Paramount Skydance.** Checked against Yahoo price data on 15 Nov: `PSKY` returns only 16 scattered daily prices (29 Jul – 16 Oct 2026) and nothing around the event (May 2026); `SKYD` ("Skydance Corporation", the name and ticker in the SEC list) has a continuous history to 13 Nov 2026. Which of the two is the listed stock of the firm in the Kalshi contract could not be established, so, as decided, the event stays in density / calibration and is dropped from the event study (`event_study_ok = False`; noted in `firm_map.csv`).
- **D13 Headcount KPIs.** `good_news_sign` stays empty for the 13 headcount / employee events. They are used only in unsigned tests (calibration, PIT, absolute CAR on implied dispersion). Event-study sample: 323 events with a verified ticker and a day 0, 308 after the snapshot exclusion, **295 with a sign** for signed-surprise regressions.
- **D14 Stock prices.**
  - **Correction:** yfinance did not fail because of Yahoo. It uses its own HTTP library (curl), which ignores the `pip-system-certs` fix and rejects Avast's re-signed certificates. With `CURL_CA_BUNDLE` pointing to a certificate bundle that includes the Windows store, yfinance returns full histories (SPY: 367 daily rows from June 2025 to 13 Nov 2026). The price download needs that variable set on this machine.
  - **Stooq cannot be the scripted fallback as planned:** its CSV download now answers scripts with a "this site requires JavaScript to verify your browser" page. We do not work around a site's bot check. Open choice for the fallback before M6: (a) a free-key API such as Tiingo or Alpha Vantage (needs a key in `.env`), or (b) CSVs downloaded by hand from Stooq in a browser into `data/raw/prices/manual/`. Whichever is chosen, the downloader retries with backoff and writes a `source` column per ticker.
  - TODO when prices are in: replace the rule-based NYSE calendar in `events.py::trading_days` by a check against SPY's dates.
- Sanity check for the human: in `data/interim/events.parquet`, row `TESLA-24-Q1` has `snap_headline_ts` = 2024-04-01 16:00 ET, before the true release on the morning of 2 April.

## M1 prices + M2 follow-up 2 (15 Nov 2026)
- **Prices (D14).** `tools/download_prices.py`: Yahoo via yfinance for the 135 firm tickers in `firm_map.csv` plus SPY, from 2023-01-01. **122,142 daily rows, all 136 tickers from Yahoo** (`reports/tables/price_sources.csv` records source, rows and dates per ticker); most tickers have 971 sessions to 13 Nov 2026 and no gaps against SPY's dates.
  - Short histories that are real (recent listings): KLAR (from Sep 2025), NP (Oct 2025), STUB (Sep 2025), SPCX (Jun 2026). These fail the 100-day market-model minimum for early events.
  - **Unusable: ROKU (Yahoo returns only 2 rows, Nov 2026, whatever the request) and PSKY (15 scattered rows).** ROKU's 2 events have no stock prices until the Tiingo fallback runs; PSKY is out of the event study anyway (D12, confirmed).
  - The 5 Toronto tickers come from Yahoo in Canadian dollars; they have no release time yet, so they are not in the event study for now.
  - Fama-French daily factors: `data/raw/ff/ff3_daily.csv`, 939 rows, 3 Jan 2023 – **30 Sep 2026** (Ken French's library lags by about two months). The FF robustness check can only cover events with windows ending by 30 Sep 2026; the market-model headline is unaffected.
  - Trading calendar: the rule-based NYSE calendar in `events.py` matches SPY's price dates on all 971 sessions, so the earlier TODO is closed.
- **Certificates.** The bundle (certifi + Windows certificate store) is saved at `%USERPROFILE%\.certs\ca-bundle.pem`, outside the repo. `tools/download_prices.py` uses it automatically if it exists. To make it permanent for every program that uses curl: `setx CURL_CA_BUNDLE "%USERPROFILE%\.certs\ca-bundle.pem"` (then open a new terminal). If Avast's certificate is renewed the bundle must be rebuilt.
- **Tiingo.** Code is in place (fallback + cross-check of adjusted closes on 20 tickers, written to `reports/tables/price_crosscheck.csv`), but **it has not run: `TIINGO_API_KEY` is not in `.env` yet.** Free-tier limits as stated on Tiingo's product page and repeated by third-party reviews (read through a web search on 15 Nov, not on a logged-in account): 50 requests per hour, 1,000 per day, 500 unique symbols per month. One request returns a ticker's full daily history, so the cross-check (20 requests) and the fallback (ROKU, PSKY) fit in one run; a full second copy of all 136 tickers would fit the daily and monthly limits but take about three hours because of the hourly limit. The script stops at 45 Tiingo requests per run. Tiingo's free plan is for internal use, which is our case.
- **Wrong release dates (D15).** The 5 events still resolved at the headline snapshot (Boeing Jul 2026 deliveries, Rivian Aug 2026 deliveries, and the 2024-Q4 Netflix, SoFi and Spotify markets) stay excluded and were added to `reports/tables/events_to_verify.csv` (now **54 rows**) with the note "find the actual KPI press release". Re-running the build no longer overwrites what a human typed in that file (`verified_value`, `source_url`, `release_time_checked`, `notes` are carried over; tested).
- **Volume hint (D15).** `likely_day0_by_volume` for the 33 `filing_after_market_close` events = whichever of {filing date, previous trading day} has the larger volume relative to the mean of the 20 sessions before both. Stored with both ratios and, for context, the ratio on the computed day 0 (`abvol_day0`). All 33 have a hint.
  - Reading it: 16 of the 33 filings came after 16:00 ET, so their computed day 0 is the *next* session, which is not one of the two candidates; for those, compare `abvol_filing_day` with `abvol_day0`. In 9 of the 16 the filing day has more volume than the next session, which suggests the press release was out earlier that day (Tesla Q1 2024: 1.23 vs 0.87, matching the known morning release; also Sea Ltd, Schwab, Robinhood Q3 2025, Netflix Q4 2024, UiPath). Of the 17 before-open or intraday filings, 3 have more volume on the previous day (Urban Outfitters twice, Palantir marginally).
  - It is a hint, not evidence: volume is noisy, earnings days have high volume before the release too, and nothing in the analysis reads this column.
- Tests: 61 pass.
- Open issues: (1) fill `TIINGO_API_KEY`, then re-run `python tools/download_prices.py` for the cross-check and ROKU; (2) the 54-event human check; (3) release-time overrides for the 12 events where the volume hint disagrees with the computed day 0; (4) pre-training shards: status not checked since 14 Nov.
- Sanity check for the human: `reports/tables/price_sources.csv` should show 136 rows, all `yahoo`, and SPY with 971 rows.

## 14 Nov 2026 — Tiingo run (D16)
- `TIINGO_API_KEY` now in `.env`; `tools/download_prices.py` re-run. The fallback now triggers when Yahoo returns fewer than 100 rows (ROKU came back with 2, which the old "empty only" rule missed); Tiingo replaces Yahoo only if it has more rows.
- **ROKU filled from Tiingo:** 966 rows, 3 Jan 2023 – 6 Nov 2026. PSKY stays on Yahoo (15 rows; Tiingo did not return more), still out of the event study (D12). Prices: 123,106 rows, 135 Yahoo + 1 Tiingo.
- **Adjusted-close cross-check (20 tickers, `reports/tables/price_crosscheck.csv`):** return correlation ≥ 0.999999 everywhere, no day with a return difference above 10 bp, largest close difference 0.053% (AAL). **No ticker exceeds the 0.5% threshold**, so Yahoo is accepted as primary.
- Pre-training shards 0–3: all four still `RUNNING` at the check on 14 Nov; nothing pulled yet. The Kaggle dataset (`giociara22/fbd-kalshi-data`) is **not created yet**: it should be built from finished shards only.

## 15 Nov 2026 — Kaggle dataset with the Kalshi downloads (D17)
- **Created** private dataset `giociara22/fbd-kalshi-data` (status `ready`), version 1 = `company/` only (all `markets_part*`, `candles_part*` parquet files and the run log; 27 MB on disk, 19 MB zipped). Pretrain shards were still `RUNNING` on 15 Nov (all four), so they are not in yet.
- **Adding the shards later** (me): when a shard finishes, `kaggle kernels output giociara22/fbd-kalshi-pretrain-<n> -p data/raw/kalshi/pretrain_<n>`, then copy the shards to a staging folder as `pretrain/pretrain_<n>/`, together with `company/` and a `dataset-metadata.json` (same content as v1), and run `kaggle datasets version -p <staging> -m "add pretrain shard <n>" -r zip`. Each version must contain the full file set (a version replaces the previous one).
- **John and Ion — download to your machine** (no Kalshi access needed, this is Kaggle):
  1. Ask Giovanni to add your Kaggle username as a collaborator on the dataset (it is private; Dataset page → Settings → Sharing). Without that, you get a 403/404.
  2. Once per machine: `pip install kaggle`, put your API token at `~/.kaggle/kaggle.json`.
  3. `kaggle datasets download giociara22/fbd-kalshi-data -p data/raw/kalshi --unzip` → gives `data/raw/kalshi/company/` (and `pretrain/pretrain_<n>/` once added). Re-run with `--force` after a new version.
- **Ion — attach it to a Kaggle GPU notebook:** new Notebook → right panel Settings → Accelerator = GPU (T4 or P100) → "Add Input" (top of the right panel) → Datasets → "Your Datasets" (or search `fbd-kalshi-data`) → "+" . The files then appear read-only under `/kaggle/input/`; run `!ls /kaggle/input` once to see the exact folder (usually `/kaggle/input/fbd-kalshi-data/company/`; the path format has changed on Kaggle before, so check rather than hard-code). Read with `pd.read_parquet`. The notebook owner must be Giovanni or a collaborator on the dataset. Internet can stay off, so the notebook cannot reach Kalshi.
- Not tested by me: the collaborator step and the notebook attach (I have no second account); the steps above are standard Kaggle UI, to be confirmed by Ion the first time.
- Open: add the four pretrain shards as version 2 when finished, and report row counts per category (task from 14 Nov).

## 15 Nov 2026 — Pre-training shards pulled, dataset v2 (D18)
- All four kernels `COMPLETE`. Pulled to `data/raw/kalshi/pretrain_<n>/`; counts by `tools/pretrain_counts.py` (one part file at a time, ticker column only) → `reports/tables/pretrain_counts.csv`. The market counts in the files equal `markets_done` in each `progress.json`, and the no-candle counts equal `markets_without_candles`.

| shard | markets_done | markets_left | no candles | % | hours | est. (2.5–6.5 h) |
|---|---|---|---|---|---|---|
| 0 | 99,252 | 0 | 5,650 | 5.7% | 7.35 | above range |
| 1 | 84,492 | 0 | 4,462 | 5.3% | 6.36 | within (top) |
| 2 | 90,442 | 0 | 4,845 | 5.4% | 6.77 | above range |
| 3 | 92,461 | 0 | 4,221 | 4.6% | 6.91 | above range |

- **Flags.** `markets_left` = 0 in every shard. **All four shards exceed the 2% no-candle threshold (4.6–5.7%)**; almost all of it is `financials` (3,666–5,022 per shard, about 16–18% of financials markets), while climate, crypto and economics are at 0.4–1.5%. Not investigated further: likely short-lived markets with no trades (M3/M4 should drop them or check). All shards are also above my market estimate (26k–39k per shard, actual 84k–99k, because strikes per event are about 111 for crypto, 32 for financials, 15 for economics and 7 for climate, against the 8–12 assumed) and three of four ran above the 6.5 h upper estimate, though all stayed under the 11 h budget (worst case 8 h held).
- **Events / markets / candles (all shards):**

| category | events | markets | candles |
|---|---|---|---|
| economics | 5,742 | 85,396 | 2,879,163 |
| financials | 2,993 | 95,043 | 2,973,992 |
| climate | 2,961 | 20,951 | 888,164 |
| crypto | 1,487 | 165,257 | 2,219,390 |
| total | 13,183 | 366,647 | 8,960,709 |

  Per-shard rows are in `pretrain_counts.csv`. Economics (5,742, census 5,573) is taken in full; financials, climate and crypto are at their caps (3,000 / 3,000 / 1,500): financials 2,993, climate 2,961, crypto 1,487.
- **Empty file.** `pretrain_3/candles_part157.parquet` has 0 rows and no columns (schema-less); it breaks `pd.read_parquet(columns=...)`. `tools/pretrain_counts.py` skips empty parts; `io.py` readers must do the same. Not deleted.
- **Kaggle dataset** `giociara22/fbd-kalshi-data`: **version 2** = `company/` (41 files) + `pretrain/pretrain_0..3/` (1,480 files; 1,521 in total), status `ready`; listing checked file by file. Private as before. John and Ion: `kaggle datasets download giociara22/fbd-kalshi-data -p data/raw/kalshi --unzip --force`.
- Sanity check for the human: `pretrain_counts.csv` totals (13,183 events, 366,647 markets) against the sum of `markets_done` over the four `progress.json` files (366,647).
- **D18 follow-up: markets without candles (diagnosis, nothing re-downloaded).** `tools/pretrain_missing_candles.py` → `reports/tables/pretrain_missing_candles.csv` (by category, interval, source, series, shard).
  - **None of the 19,178 markets without candles had volume > 0** (`volume_fp`; 131,957 of 366,647 markets have volume). Every one is a strike that never traded, so the API returns no candles for it; this is not a download failure and there is no pattern among volume-positive markets to chase. The 19,178 matches the sum of `markets_without_candles`. The logs only print progress and totals (no per-market lines, no errors), so the cause is read from the data, not the log. Caveat: `candles()` in the downloader treats an empty answer as success, so it could not tell "no trades" from a silent API gap; the volume check is what rules out the second.
  - Where they sit: financials 16,931 (17.8% of its markets; the rest of the categories 0.5–1.4%). Two series are almost entirely empty: `KXEURUSDH` (6,255 of 6,300) and `KXUSDJPYH` (5,955 of 6,300), i.e. hourly FX ladders with very many untraded strikes; then `KXNKY` (50%), the daily FX series `KXUSDBRLAD/INRAD/NOKAD` (~50%) and `KXTEMPBOSH` (88%). By interval: 60-minute 9.4%, 1-minute 1.5%, daily 0.7%, no valid open/close time 3.3% (125 markets).
  - **Central strikes** (the strike(s) around the realised value: the `yes` strike for bucket ladders, the last-yes/first-no pair for threshold ladders; the realised value is a proxy for the implied median): events losing at least one central strike = climate 7 of 2,650, crypto 12 of 1,376, economics 82 of 5,374 (1.5%), **financials 234 of 2,546 (9.2%)**; 223 of those 234 lose all their central strikes (the event is effectively untraded). Total 335 events of 11,946 (2.8%), none of them with volume at any central strike.
  - Consequence: for the CNN these are untraded ladders, not lost data. Drop events with no traded central strike (or with fewer than 3 traded strikes) at image-building time. Financials loses the most (hourly FX series); it should be reported when the ablation economics → +financials → +weather is described. Re-downloading would not help.

## 15 Nov 2026 — Event filters for the CNN image builder (D19, v2)
For Ion's image builder, applied to the 13,183 pre-training events. `tools/pretrain_filters.py` → `reports/tables/pretrain_events_keep.csv` (one row per event: `reason` = keep / drop_series / no_traded_central, the central strike and its price) and `reports/tables/pretrain_filter_counts.csv`.
- **Why v1 was replaced.** The first version defined the central region around the *realised* value. That conditions the sample on the outcome and would drop exactly the tail surprises the CNN has to learn from. v2 uses only information available at the label snapshot.
1. **Drop series `KXEURUSDH` and `KXUSDJPYH` entirely** (hourly FX ladders; 99% and 95% of strikes never traded).
2. **Central region** = the strike whose last price at the label snapshot is closest to 0.50 (bucket ladders: the highest-priced bucket), plus one neighbour on each side. **Drop events with no strike priced at the snapshot**, i.e. no traded strike in the central region (the central strike is chosen among priced strikes, so this is the same as "no trade before the snapshot").
3. Order: series first, then the central filter.
- **Snapshot proxy (to be replaced).** `data/interim/pretrain_series.csv` (measured-period rule per series, plan F5/D4) does not exist yet, so the label snapshot is approximated: economics = last candle before close (release-type); other categories = close − 24 h if the event's lifetime is ≥ 24 h (daily measured period), else close − 1 h (hourly). Price = last candle close (`price_close` or `price_close_dollars`) at or before the snapshot. Re-run once Ion has filled `pretrain_series.csv`.

| category | events | removed: 2 FX series | removed: no traded central | kept | % removed |
|---|---|---|---|---|---|
| economics | 5,742 | 0 | 209 | 5,533 | 3.6 |
| financials | 2,993 | 126 | 1,234 | 1,633 | 45.4 |
| climate | 2,961 | 0 | 486 | 2,475 | 16.4 |
| crypto | 1,487 | 0 | 1,219 | 268 | 82.0 |
| total | 13,183 | 126 | 3,148 | 9,909 | 24.8 |

- **Reading it.** The removal is concentrated in events with lifetime < 24 h (hourly markets that open shortly before the measured hour): crypto 1,054 of 1,056 short events have no price at close − 1 h, financials 667 of 1,069, climate 386 of 395. This is plan F5's warning: under D4 the hourly pools (crypto in particular) are close to unusable (268 events left, none of them near an hour-level market), and should be reported as such rather than relabelled. Long-lived events lose little (climate 100 of 2,566, economics 30 of 2,323 daily-or-longer).
- Median price of the central strike among kept events is 0.47–0.49 (climate, economics, financials) and 0.22 for crypto (many crypto ladders have all strikes far from 0.5 at the snapshot).
- **Correction to the D18 follow-up.** The "125 markets with no valid open/close time (3.3%)" came from reading timestamps with `errors="coerce"` and a format inferred from the first row, which turned fractional-second timestamps into NaT. With `format="ISO8601"` it is 80 markets (financials, all without volume). The other D18 numbers are unchanged (daily 0.7%, 1-minute 1.5%, 60-minute 9.4%).

## 15 Nov 2026 — D20 (Kaggle-only for pre-training candles) and D19 v3
- **D20.** Anything that loads the pre-training candles (about 9 million rows) runs as a Kaggle kernel that reads the dataset `giociara22/fbd-kalshi-data`, not on this machine. Reason: memory (a local job was already stopped once for low memory) and the local candle files are the same data as the dataset. Local code may read the small markets tables and the kernel outputs. First user: `kaggle/pretrain_filter/` (`push.py`, kernel `giociara22/fbd-kalshi-pretrain-filter`, internet off). The D18 diagnosis scripts (`tools/pretrain_counts.py`, `tools/pretrain_missing_candles.py`) were run locally before this rule; they are kept as the record, and any re-run goes to a kernel. Rule added to CLAUDE.md.
- **D19 v3** (replaces v2; the local `tools/pretrain_filters.py` is deleted, the filter now lives in `kaggle/pretrain_filter/pretrain_filter.py`).
  1. **Drop series with Kalshi `frequency` hourly or fifteen_min in crypto and financials** (from the `series_*.csv` the downloader saved). Daily financials stay. The 2 FX series of v1/v2 are included in this. Dropped: 15 crypto series (all `KX…`BTC/ETH/SOL/XRP/DOGE/HYPE/BNB range and above/below, plus `KXCRYPTOLEAD15M`) and 12 financials (`KX{2,5,7,10,30}YRRATEH`, `KXDJI`, `KXINXU`, `KXNASDAQ100U`, `KXNKY`, `KXEURUSDH`, `KXUSDJPYH`, `INXI`); list in `reports/tables/pretrain_dropped_series.csv`. Note this removes hourly above/below series too, not only range series (there is no hourly range financials series other than these, and `frequency` does not separate the two); say if the above/below ones should stay.
  2. **Drop events with no strike priced at the label snapshot** (central region as in v2: price closest to 0.50, highest-priced bucket for bucket ladders, ±1 neighbour; realised value never used).
  3. **Snapshot proxy is PROVISIONAL** until `data/interim/pretrain_series.csv` defines per-series snapshots (economics: last candle before close; others close − 24 h if lifetime ≥ 24 h, else close − 1 h). Re-run the kernel when it exists.

| category | events | removed: hourly series | removed: no traded central | kept | % removed |
|---|---|---|---|---|---|
| economics | 5,742 | 0 | 209 | 5,533 | 3.6 |
| financials | 2,993 | 694 | 799 | 1,500 | 49.9 |
| climate | 2,961 | 0 | 486 | 2,475 | 16.4 |
| crypto | 1,487 | 1,084 | 149 | 254 | 82.9 |
| total | 13,183 | 1,778 | 1,643 | 9,762 | 26.0 |

- Crypto is left with 254 events (daily Shiba, monthly, annual and one-off series): too few to be a pre-training stage of its own; treat the ablation as economics, +financials (daily), +climate.
- Outputs: `reports/tables/pretrain_events_keep.csv`, `pretrain_filter_counts.csv`, `pretrain_dropped_series.csv` (pulled from the kernel output).
- **Confirmed by Giovanni (15 Nov), final for D19.** (1) Hourly above/below financials series stay dropped together with the hourly range series: both have the live-observed-outcome problem (the outcome is being realised while the market trades, plan F5). (2) Crypto is dropped as a pre-training stage (254 events left). (3) **CNN ablation = economics → + daily financials → + climate** (5,533 → +1,500 → +2,475 events under the provisional snapshot proxy). This replaces "economics → +financials → +weather" in CLAUDE.md M8.

## 15 Nov 2026 — Verification pre-fill of `events_to_verify.csv`
- **What was added** (helper columns only; `verified_value`, `source_url`, `release_time_checked`, `notes` and Kalshi's `realized_kalshi` are untouched): `cand_source_url` (EDGAR exhibit URL), `cand_value` (as printed in the filing), `cand_quote` (verbatim text around it, cut from the fetched filing; a value is only written if it occurs inside its own quote), `cand_release_time` (EDGAR acceptance time in ET) with `cand_release_source`, and `cand_flags`. Kalshi's value is never copied into a candidate. Rows are sorted hard cases first (7: `filing_after_market_close`, `snap_looks_resolved`, "find the actual KPI press release").
- **Result: 44 of 54 rows have a candidate.** Empty on purpose: 3 Boeing rows (`manual: Boeing website`), Canadian Tire (`manual: SEDAR+`), and 6 where the figure was not found in the fetched text: Coinbase Q4'25 volume, PMI ZYN US shipments (two events; the release gives only global ZYN shipments), First Solar MW sold, Palantir customer count, SoFi new members (not stated; 754,708 can be derived from the member table, written in the flag as derived, not as a candidate).
- **Caveats the human must read.** (1) `cand_release_time` is the SEC acceptance time, not the earliest public time: a wire / IR timestamp was not checked for any row, so a press release can be earlier than the filing. (2) Units are as printed (thousands for UAL, Hims, Match, Schwab, Southwest; millions for Lyft, Spotify, AXP, Costco, Netflix, Carnival; $B for Coinbase). (3) Rounded figures are flagged (Robinhood, Uber 3.6 bn, Roblox "nearly 34 billion", DoorDash). (4) Definition flags: Coinbase Q4'24 = spot (Consumer + Institutional) 439 $B, Q2'26 total incl. derivatives 1,299.7 vs spot 146.4; AAL has two load-factor tables (83.4 and 82.4); Airbnb now reports "Nights and Seats Booked".
- **Wrong release dates corrected by content.** Rivian Q2 deliveries: filing accepted 2 Jul 2026 08:29 ET (event table said 6 Jul 17:04); Netflix Q4'24: 21 Jan 2025 16:02 ET (table 27 Jan); Spotify Q4'24 6-K 4 Feb 2025 06:10 ET (matches). SoFi's and Boeing's timing remain open. These are candidates for `release_overrides.csv` once checked.
- Code: `tools/fetch_release_docs.py` (streams each filing document to a cache folder one at a time) and `tools/prefill_verification.py` (explicit anchor per event, so every quote is checkable). Sanity check: Tesla Q1 2026 row, quote "Total 408,386 358,023", acceptance 2026-04-02 09:07:13 EDT.

## M3 – density extraction (15 Nov 2026)
`src/kpi/density.py` (tests written first: `tests/test_density.py`, 15 tests; `tests/test_io.py`). 76 tests pass. Output `data/processed/density.parquet` (git-ignored) and `reports/figures/density_examples_headline.png` (`tools/plot_density_examples.py`).

**What it does.** Per event and snapshot: last traded price per strike at or before the snapshot, carried forward (`carry_forward`) → survival points → DKW repair outward from the mode → bin masses with tail bins one grid step wide (plan 6.3) → median by linear interpolation, mean / SD / skew from bin midpoints, quantiles. Five methods per event-snapshot: `dkw` (headline), `dkw_mid` (D9: midpoint of the latest two-sided quote if its spread is ≤ 10c, else the last trade), `isotonic`, `lognormal`, `skewnormal`. Staleness per strike = hours since that strike's last trade (summarised as `median_stale_hours`, `max_stale_hours`, `n_stale_24h`). No realised-value column anywhere in the table.

**Choices.**
- **Snapshots (D11):** `headline` = `snap_headline_ts`, `7d` = `snap_7d_ts`. The plan's T−1/T−3/T−7 labels are replaced by these two. `snap_excluded` events are out.
- **Candle boundary.** A candle's timestamp is the *end* of its hour, so a candle with ts = snapshot only holds trades up to the snapshot and **is used** (`ts <= snapshot`, same as `events.candle_checks`). Interface 3a in plan.md says "no candle with ts >= as_of_ts"; the code uses `>` instead, otherwise the 15:00–16:00 hour before the close would be thrown away. Ion: same convention in `survival_path`.
- **Units.** Strikes × `strike_mult` before anything else, so all moments are in contract units (31 events in the table have a multiplier, 16 in millions and 15 in billions; 28 of them are among the 300 with a headline density).
- **Mode for the DKW repair** = the bin with the largest raw mass (tails included). Already-monotone ladders are returned unchanged (tested).
- **Bucket ladders** (for pre-training, on Kaggle): prices normalised to sum 1, an unpriced bucket counts as 0, then cumulated; tested to give the same S as the equivalent above ladder. An "above" ladder may contain "less than" strikes (flipped to 1 − price). Ladder size is not limited (tested at 150 strikes). `io.read_candles` returns an empty frame for an empty part file and reads parts that have only one generation of field names.
- **Parametric fits** are fitted to the raw (unrepaired) points. Lognormal needs positive strikes; `mu_log`, `sigma_log` are written on every row of the event-snapshot.
- Interface 3a delivered: `survival_path`, `snapshot_stats`, `cdf_at` (CDF piecewise-linear inside the ladder, rescaled lognormal tails outside, clipped to [0.005, 0.995]). `survival.parquet` (plan 4.3) is **not** written yet; it was not in this request.

**Numbers (headline snapshot, `dkw`).**
- **300 of the 308 usable events have a density**; 8 have fewer than 2 priced strikes at the snapshot and are skipped. At the 7-day snapshot 274 have one (34 skipped). Table: 2,870 rows = (300 + 274) × 5 methods.
- Strikes used per event: median 7 (2 to 25). **47% of events need at least one monotonicity repair** (mean 1.3 strikes).
- **Staleness is large:** the median event's typical strike last traded 27 hours before the snapshot, and its stalest strike 12 days before; the median event has 3 strikes older than 24 h.
- The median is bracketed by the ladder (S crosses 0.5 inside it) in 89% of events; for the other 11% the median sits in a tail bin and depends on the tail-width convention.
- Methods agree on the median: `dkw_mid` differs from `dkw` in 264 events but by 0.08% at the median event; lognormal by 0.12%; isotonic differs in 49 events. 11 events use only 2 strikes and 34 have more than half the mass in one tail bin.
- Sanity check only (not an accuracy result, since it uses Kalshi's unverified settlement values): median absolute log gap between the implied median and `realized_kalshi` is 1.3% over 267 events with a positive value; 12 events are off by more than 50%, almost all growth-rate KPIs near zero where a log gap means little.

**Open issues.** (1) Lognormal cannot be fitted to 17 headline events (28 event-snapshots; all are growth-rate ladders with strikes ≤ 0): those rows are NaN and `mu_log`/`sigma_log` are missing, so CRPS-type scores in M4 need a normal alternative for them. (2) Events with 2 strikes (and those with most mass in a tail) have a density but a weak one: M4 should filter on `n_strikes_used`, `median_bracketed` and staleness, and report how many survive. (3) `survival.parquet` and Le recalibration rows (`recalibrated=True`) not produced. (4) The skew-normal fit with 3–4 strikes is barely identified.

**Sanity check for the human.** In the figure, Tesla Q1 2026: 12 strikes, no repair, implied median 363.1k deliveries at 16:00 ET on 1 April 2026. In `density.parquet`, row `KXTESLA-26-Q1` / headline / dkw: median 363,103, SD 20,553.

## 15 Nov 2026 — D21: snapshot convention, T-3, normal fit, quality filter
Decided by Giovanni after M3; code, tests and `density.parquet` updated.
1. **Candles ending at or before the snapshot are used** (`ts <= snapshot`; ts is the candle end). plan.md interface 3a and the `carry_forward` text are corrected; the image builder uses the same rule.
2. **T-3 snapshot added**: 16:00 ET three trading days before the release date (two sessions before the headline). Snapshots in `density.parquet` are now labelled `T-1` (= the D11 headline snapshot), `T-3`, `T-7` (= headline minus 7 days), for an accuracy-by-horizon profile.
3. **Normal fit where a lognormal is impossible** (strikes ≤ 0, i.e. growth rates). The method row is now called `parametric`, with `fit_family` = lognormal or normal and `mu_log/sigma_log` or `mu_norm/sigma_norm`. At T-1: 283 lognormal, 17 normal, none missing.
4. **Quality filter for the main sample** (`quality_ok`): at least 3 priced strikes, the median inside the ladder, and both strikes around the median traded within 72 hours of the snapshot (`central_stale_hours`). The full sample is the robustness check.

| snapshot | events with a density | ≥ 3 priced strikes | median inside ladder | central strikes traded ≤ 72 h | **main sample** |
|---|---|---|---|---|---|
| T-1 | 300 | 289 | 266 | 204 | **204** |
| T-3 | 292 | 279 | 257 | 168 | 167 |
| T-7 | 274 | 264 | 241 | 136 | 135 |

The freshness rule is the one that binds: it removes about a third of the events at T-1 and half at T-7. `data/processed/strikes_at_snapshot.parquet` (new) holds the per-strike prices at each snapshot.

## M4 – benchmarks, accuracy, calibration (15 Nov 2026, PROVISIONAL)
**All numbers below use Kalshi's settlement values; none is human-verified yet** (`human_verified` = 0 in every table). They will be re-run after the 54-event check with `python tools/run_m4.py`. Code: `src/kpi/benchmarks.py`, `src/kpi/evaluation.py`, tests in `tests/test_evaluation.py` (88 tests pass in total). Outputs: `data/processed/forecasts.parquet`, `reports/tables/m4_*.csv`, `reports/figures/m4_*.png`.

**Choices.**
- **Errors.** Level KPIs: log error ln(A) − ln(F). Percent KPIs (growth rates, margins, load factors; 49 events): A − F in percentage points, reported separately, because a log error near zero is meaningless. The crowd's point forecast is the DKW median.
- **Benchmarks (D10, secondary table).** Random walk = previous period; seasonal growth = A(t−4) × A(t−1) / A(t−5). Only values released before the snapshot are used (asserted on every row). **Guidance is not built: there is no guidance data.** The D10 sample (≥ 4 prior periods known at the snapshot) is very small, so the table also shows "any prior period" rows, which are not the D10 sample.
- **Scaled errors (MASE-style):** absolute error divided by the firm's own mean absolute one-period change over the periods known at the snapshot (needs at least 2 changes).
- **Tests.** HLN-corrected Diebold–Mariano on d = loss(crowd) − loss(benchmark); the block panel test averages d within the calendar quarter of the release and runs a t-test on the block means (Qu–Timmermann–Zhu); win rate with an exact binomial test; geometric mean across firms of MAE ratios.
- **PIT:** crowd CDF (piecewise-linear inside the ladder, fitted tails outside, clipped to [0.005, 0.995]) at the realised value, 5 bins; intervals from a bootstrap by release week. **Reliability:** every priced strike at T-1 is a binary forecast, outcome = Kalshi's yes/no result; intervals from a bootstrap by event.
- Not done in this pass: `predictive_sigma` for benchmarks, RPS / log score, Mincer–Zarnowitz, revision (CG) tests, model confidence set.

**Results at T-1 (provisional).**
- **Crowd accuracy.** Level KPIs: median absolute log error **0.9%** in the main sample (150 events, 77 firms; mean 2.5%) and 1.0% in the full sample (228 events). Percent KPIs: median absolute error 0.77 points (31 events) and 0.99 points in the full sample (39).
- **Against the random walk.** D10 sample, main: 12 events in 3 firms; crowd mean absolute log error 3.1% against 19.1%; the crowd is closer in 12 of 12; DM-HLN p = 0.003, block test p = 0.011 (6 blocks); geometric mean of firm MAE ratios 0.19. With any prior period (57 events, 31 firms): 2.6% against 12.9%, crowd closer in 91%, block test p = 0.004 (9 blocks). Scaled error of the crowd 0.16–0.29 against about 1.1–1.4 for the random walk.
- **Against seasonal growth** (needs five prior quarters: only 10 events in 3 firms, main sample): 3.3% against 11.5%, crowd closer in 8 of 10 (binomial p = 0.11), DM-HLN p = 0.03, block test p = 0.03 (5 blocks). Too small to lean on.
- **Accuracy by horizon** (same events at all three snapshots): level KPIs, main sample (74 events): median absolute log error 0.86% at T-7, 0.67% at T-3, 0.73% at T-1. T-7 is worse than T-1 by the DM test (p = 0.046) but not by the block test (p = 0.55); T-3 and T-1 are indistinguishable. Full sample (210 events): 1.00%, 0.87%, 0.97%, same pattern. So most of the information is already in the price a week before; the last week adds little. Percent KPIs have 12 main-sample events in 2 calendar blocks: no inference.
- **PIT.** Main sample (182 events, 44 release weeks): bin shares 16 / 19 / 24 / 20 / 21%, every interval contains 20%, chi-square p = 0.65; mean PIT 0.52. Full sample (268 events): p = 0.91. No sign of over- or under-confidence at this resolution. 1% of realised values fall below the ladder's clip and 4% above.
- **Reliability.** Main sample: 1,745 strikes in 201 events, Brier 0.088, calibration slope 1.04 (95% interval 1.01–1.07). Prices of 0–20c resolve yes slightly less often than priced (2% at a mean price of 4c, 8% at 14c), and prices of 60–90c slightly more often. That is the favourite–longshot pattern (cheap contracts over-priced), but it is small.

**Caveats.** (1) Nothing is verified; 12 events with gaps above 50% in M3's check are still in. (2) The benchmark comparison rests on 3–5 firms (Tesla, Coinbase, Robinhood and a few more) and on Kalshi settlements as history; Tesla's 2025Q4 value is missing from the history, which breaks the chain for 2026 Tesla events. (3) Block tests for percent KPIs have 1–2 blocks and are not usable. (4) DM p-values treat events as independent; the block test is the one to quote. (5) The 72-hour rule halves the T-7 sample, so the horizon profile compares 74 events, not 150.

**Sanity check for the human.** `reports/tables/m4_benchmarks.csv`, first row: 12 events, crowd MAE 0.031, random-walk MAE 0.191. `reports/figures/m4_reliability.png`: the points should sit close to the diagonal.

## M5 – alt-data nowcasts and encompassing (15 Nov 2026)
Code: `src/kpi/altdata.py` (real-time information sets, ratio nowcast), `fair_shiller` / `chong_hendry` in `src/kpi/evaluation.py`, tests in `tests/test_altdata.py` (92 tests pass in total). Run: `python tools/run_m5.py`. Outputs: `reports/tables/m5_{coinbase_definitions,nowcast_vs_crowd,summary,encompassing}.csv`, `reports/figures/m5_errors_by_quarter.png`. Coinbase, Lyft and Uber are done; Tesla is not (no alt-data source).

**Targets.** The values the firms reported, not Kalshi's settlement strings: `data/reference/altdata_reported.csv` (64 rows; every row has an EDGAR URL and the verbatim text containing the number, asserted when the file is built). Rebuild: `python tools/fetch_earnings_releases.py <cache dir>` then `python tools/build_altdata_reported.py <cache dir>`. Release time = EDGAR acceptance of that quarter's own earnings 8-K.

**Choices.**
- **Nowcast** = signal of the quarter × mean(reported / signal) over the last 4 previous quarters (at least 2). Only reported values released before the snapshot enter the ratio (tested).
- **Snapshot** = the T-1 snapshot of the Kalshi event; the crowd forecast is the DKW median at T-1. Quarters without a Kalshi event get 20:00 UTC on the day before the release and are context rows only.
- **Coinbase signal:** USD notional of the Exchange daily candles, days strictly before the snapshot's UTC date; always the full quarter.
- **TLC signal:** month m counts as public from the end of month m+2 (conservative). At the snapshot **2 of the 3 months** of the quarter are known (1 of 3 in two Uber quarters); the ratio is estimated on the same months of past quarters. A full-quarter version is in the table as `nowcast_full_quarter_hindsight` and is **not real time**.
- **Coinbase definition (rule 4).** To Q3'25 the target is Consumer + Institutional spot volume as first printed in the shareholder letters; Kalshi settled on exactly that (5 of 5 quarters with a settlement value, plus one with no value). From Q4'25 the letter's table is not machine-readable and the 2026 decks split spot into crypto spot and stablecoin trading. Kalshi's settlements for Q4'25 (271) and Q1'26 (202) equal **crypto spot + stablecoin trading** (271.2, 202.3), not crypto spot alone and not the total including derivatives (8 times larger). That sum continues the target and the three quarters are flagged `definition_break`; in the two overlap quarters it is 2.6% and 3.5% above the first-reported figure, so the series is not exactly continuous.
- **Encompassing.** Fair–Shiller in log growth over the last reported value, firm intercepts, HC3; Chong–Hendry weight on the crowd, HC3 and an iid bootstrap over quarters. With 3 firms and 17 quarters the pooled p-values are **descriptive only** (rule 7); the per-firm rows and MAEs are the result. Lyft (3 quarters) and Uber (4) are too short for a regression.

**Results (mean absolute log error, Kalshi quarters).**

| firm | quarters | nowcast | crowd | 50/50 | random walk | crowd closer |
|---|---|---|---|---|---|---|
| Coinbase, clean definition | 7 | 1.9% | 4.4% | 1.9% | 41.8% | 2 of 7 |
| Coinbase, all | 10 | 2.0% | 5.2% | 2.4% | 35.8% | 3 of 10 |
| Lyft | 3 | 5.2% | 1.6% | 3.4% | 5.7% | 1 of 3 |
| Uber | 4 | 7.4% | 1.2% | 3.1% | 5.1% | 4 of 4 |

- **Coinbase: the exchange data are as good as the crowd or better.** The coverage ratio is stable (1.12–1.15). The crowd's mean error is driven by two quarters, 2024Q3 (−24%) and 2026Q1 (−17%); without them the two are equal (1.5% nowcast, 1.4% crowd), and the medians over all 10 are 1.4% and 1.7%. Only 5 of the 10 crowd densities pass the M3 quality filter (2024Q3 does not, 2026Q1 does). Chong–Hendry weight on the crowd, Coinbase only: 0.18 (bootstrap 0.17 to 0.78).
- **Lyft and Uber: NYC trips add nothing to the crowd.** The Uber nowcast is too low in all 14 quarters with a nowcast (mean +8.9%): NYC is a shrinking share of a KPI that includes Delivery, so the ratio drifts up (79 → 125) and a trailing mean lags it. It is worse than the random walk. Lyft over 12 quarters: 7.8% against 4.3% for the random walk; 2026Q3 is off by 12% even with the full quarter in hindsight. Chong–Hendry weight on the crowd for Uber: 0.87 (4 quarters).
- **Pooled** (clean definitions, 14 quarters, 3 firms): crowd 2.9%, nowcast 4.2%, 50/50 2.6%; Chong–Hendry weight on the crowd 0.45 (se 0.46; bootstrap 0.23 to 0.96): neither forecast encompasses the other, and nothing is significant.

**Open issues.**
1. **Possible small look-ahead in the Coinbase target for Q4'25 and Q1'26.** Their crypto-spot and stablecoin values are read from the Q2'26 and Q3'26 decks (the first prints are not readable) but dated at their own release. They enter the coverage ratio and the random walk of the 2026Q1 and 2026Q2 nowcasts. The two decks agree with each other and with Kalshi's settlements to rounding (271 / 202), so any restatement is below 0.2%. TODO (human): read the two first prints from the PDFs.
2. Uber 2025Q4: Kalshi settled at 3,800 against 3,751 reported (flag `kalshi_rounded`, 1.3%); the reported value is the target. Three events have no Kalshi settlement value (Coinbase 2025Q3, Lyft 2026Q1, Uber 2026Q1).
3. Lyft rides definition (bikes/scooters, FREENOW) is not checked against the contract rules beyond the flag column.
4. The crowd side is unverified until the 54-event check (same caveat as M4).
5. The earnings-release cache (146 text files) is outside the repo; re-fetch it to rebuild the CSV.

**Sanity check for the human.** `reports/tables/m5_coinbase_definitions.csv`: rows 2025Q4 and 2026Q1, `kalshi_settlement_bn` 271 and 202 next to `crypto_spot_plus_stablecoin_bn` 271.2 and 202.3. `reports/figures/m5_errors_by_quarter.png`: Coinbase lines overlap except in 2024Q3 and 2026Q1; the Uber nowcast line is always above zero.

## M5 follow-up (15 Nov 2026)
- **Earnings-release cache** now lives in `data/raw/earnings_releases/` (146 files, git-ignored). `tools/fetch_earnings_releases.py` and `tools/build_altdata_reported.py` use it by default; rebuilding `altdata_reported.csv` from it gives the identical file.
- **Definition-break column.** `m5_nowcast_vs_crowd.csv` has `definition_break_period` (Coinbase, 2025Q4 onwards) and `crowd_miss_over_10pct`; `m5_summary.csv` counts both. Coinbase has two crowd misses above 10%: 2024Q3 (clean definition, but the density fails the quality filter) and **2026Q1, which is inside the definition-break period**: the crowd may have been pricing a different series, so it is not evidence of a forecasting error. On clean quarters there is one miss in seven.
- The bootstrap interval of the Chong–Hendry weight is now only reported with at least 6 quarters (Uber's 4-quarter interval is dropped). Giovanni reads the two Coinbase first prints from the PDFs (open issue 1 of M5).

## M6 – event study (15 Nov 2026, PROVISIONAL)
**Nothing is human-verified**: realised values are Kalshi's settlements and release times are EDGAR acceptance times. Re-run with `python tools/run_m6.py` after the 54-event check. Code: `src/kpi/eventstudy.py`, tests in `tests/test_eventstudy.py` (101 tests pass in total). Outputs: `data/processed/eventstudy.parquet`, `reports/tables/m6_{sample_counts,abs_ar_by_day,car_tests,regressions}.csv`, `reports/figures/m6_car_on_surprise.png`.

**Choices.**
- **Abnormal returns.** Market model against SPY on trading days [−250, −30], at least 100 days; simple returns from adjusted closes on SPY's trading dates (a price missing for one day is carried forward, for the Toronto listings). CAR = sum of abnormal returns. Windows [0,+1], [−10,−2], [+2,+20]; [−1,+1] and [−30,−20] (placebo) as checks.
- **Surprise.** z = good-news sign × Φ⁻¹(PIT), PIT = the crowd's CDF at T-1 evaluated at the realised value (the M4 values, clipped to [0.005, 0.995], so |z| ≤ 2.58). Headcount KPIs have no sign and are out of signed regressions (D13); Paramount is out (D12).
- **Main sample = day 0 confident:** the filing was accepted before the 9:30 ET open, or a human verified the release time (none yet). Full sample = every `event_study_ok` event, as robustness.
- **Standalone KPI releases are reported separately** from releases with earnings (D6). In the main sample they are 21 events from 4 firms, mostly Tesla deliveries and production, which share a day 0 and therefore a CAR.
- **EPS control (F10).** `tools/download_eps.py`: Yahoo `earnings_dates` (estimate and reported EPS), matched to the event within one day of the release date; surprise = (reported − estimate) / close of day −1, winsorised at 1/99%. Coverage is 94% of earnings-day events, above the 70% bar. **Source quality: low.** Yahoo does not document where the estimate comes from or when it was taken; treat as a robustness control.
- **Dispersion.** Implied SD / |median| at T-1 for level KPIs, SD in points / 100 for percent KPIs, in logs because the ratio is very right-skewed (median 2%, maximum 250%). All events, headcount included.
- **Inference.** Week (ISO week of day 0) clusters, CR1 standard errors, p from t with G−1 degrees of freedom; wild cluster bootstrap-t with the null imposed and Rademacher weights (9,999 draws); permutation placebo with 9,999 shuffles of the surprise, within week and unrestricted. All hand-written in numpy (about 60 lines) and checked against statsmodels in the tests, instead of `pyfixest` + `wildboottest`, so the team can explain each step; `wildboottest` is not installed.

**Sample.** Main: 127 events, 105 with a signed surprise and a CAR (46 firms, 85 firm-days, 62 dates, 39 weeks), 71 with the drift window (F9: late-2026 events have no +20 days yet). Full: 323 events, 255 in the signed regressions (114 firms, 55 weeks).

**Results.**
- **Day 0 is placed correctly.** Mean absolute abnormal return by event day: 6.6% on day 0 against about 2% on days −3 to −1 and 2.1–2.6% on days +1 to +3 for pre-open filings; 7.8% against 2.2–2.9% for after-close filings.
- **Announcement, CAR[0,+1] on z.** Main: slope **1.1% per unit of z** (SE 0.7; cluster p 0.12, wild p 0.16, permutation p 0.16 within week), R² 1%. Full: **1.7%** (SE 0.7; cluster p 0.02, wild p 0.09, permutation p 0.005 within week and 0.010 unrestricted), R² 3%. Signed mean CAR (sign of z × CAR): 1.7% main (date-portfolio p 0.011) and 2.3% full (p 0.017). The sign is right and the size is similar in both samples; it is not significant in the main sample.
- **Pre-drift, CAR[−10,−2] on z.** Main 1.3% (cluster p 0.13, wild p 0.17), full 0.4% (p 0.40). In the main sample with earnings only it is 1.8% (cluster p 0.035, wild p 0.056), one of many tests and absent in the full sample: weak evidence at most that prices move towards the surprise beforehand.
- **Post-drift, CAR[+2,+20] on z.** −0.1% main, +0.2% full, p above 0.85: none.
- **Standalone releases.** Main: 3.3% per unit of z (SE 2.6, p 0.23; 21 events, 4 firms, 10 weeks). Full: −0.2% (29 events). Too few to conclude. The within-week permutation is uninformative here (events in the same week share the CAR).
- **EPS control.** Main, same 79 events: slope on z 0.7% without and 0.3% with the EPS surprise (EPS coefficient 4.5, SE 1.9). Full, 217 events: 1.9% with and without (EPS coefficient 0.8, SE 1.1).
- **Checks.** Placebo window [−30,−20]: −0.5% main, +0.5% full, p above 0.4. [−1,+1]: 1.5% main (cluster p 0.03, wild p 0.05), 2.0% full (p 0.01, wild p 0.05). Density quality filter: 1.3% main, 1.9% full. One event per firm-day: 1.0% main, 1.8% full. Fama–French CAR: 0.4% main (65 events), 0.8% full (152), on a smaller sample because the factor file ends on 30 Sep 2026.
- **|CAR[0,+1]| on implied dispersion.** No relation for releases with earnings (slope −0.3 to −0.5 points per log unit, p 0.15–0.6, with or without the stock's own volatility, which does predict |CAR|). Positive for standalone releases: 3.1 points per log unit in the main sample (cluster p 0.05, wild p 0.06; 23 events, 4 firms) and 2.0 in the full (cluster p 0.004, wild p 0.05; 31 events, 9 firms). Plausible (the KPI is the only news that day) but a small sample.

**Not done in this pass.** Surprises against the mechanical benchmarks (z_rw, z_seasonal); CAR[−10,−2] on the change in the crowd median; attention moderators; BMP / Kolari–Pynnönen / GRANK tests; two-way firm × week clustering; quarter-shifted placebo and leave-one-firm-out.

**Open issues.** (1) Everything is unverified; the main sample grows as release times are verified. (2) In the main sample the EPS control halves the KPI slope: with earnings-day releases the KPI surprise cannot be separated from the earnings news, and the EPS source is weak. (3) The Fama–French row is not comparable with the others until the factor file is refreshed (`tools/download_prices.py`). (4) Many firm-days carry more than one event (255 events on 218 firm-days in the full sample: same CAR, different z); week clusters cover it and the one-per-firm-day row agrees. (5) The wild-bootstrap p-values are well above the cluster p-values in the full sample (0.09 against 0.02): quote the bootstrap.

**Sanity check for the human.** `reports/tables/m6_abs_ar_by_day.csv`: `day_+0` should be about three times every other column. `reports/tables/m6_regressions.csv`, first row: n 105, 39 clusters, beta 0.0110, se 0.0070. Figure: a slightly upward line through a wide cloud.

## M6 step 2a – crowd revision T-7 → T-1 (15 Nov 2026, PROVISIONAL)
The test for RQ part 2: do stock prices move with the crowd before the release, and does the crowd's revision predict the surprise? Code in `tools/run_m6.py`; table `reports/tables/m6_crowd_revision.csv`; new columns in `eventstudy.parquet` (`d_median`, `d_median_std`, `d_median_in_sd`, `car_m7_m1`, `car_between_snaps`).

**Choices.**
- **Revision** = change of the DKW implied median from the T-7 to the T-1 snapshot, signed so that + = towards better news: log change for level KPIs, points / 100 for percent KPIs; NaN if a median is ≤ 0 (6 events). **Standardized** = divided by its cross-sectional SD (3.5%), so slopes are per 1 SD. That SD is a full-sample constant: fine for scaling a regression, not usable as a trading threshold.
- **Second version** (`d_median_in_sd`): the change in units of the crowd's own T-7 implied SD.
- **Windows.** CAR[−10,−2] and CAR[−7,−1] as requested, plus the CAR over exactly the trading days between the two snapshots ([−5,−1] for pre-open releases, [−6,−2] for after-close releases, since T-1 is the close before the release date).
- Same inference as M6 (week clusters, wild bootstrap, permutation, 9,999 draws); a Spearman rank correlation is added to every regression row because both revision measures have outliers.
- Sample: 261 events have a median at both snapshots; 14 did not move. Main 106 events (41 weeks), full 260 (56 weeks). Only 43 (main) and 108 (full) pass the density quality filter at both snapshots.

**Results.**
- **Stock prices do not move with the crowd's revision.** Main sample, per 1 SD of revision: CAR[−10,−2] 0.0% (SE 0.4, p 0.95), CAR[−7,−1] −0.2% (p 0.45), between snapshots −0.1% (p 0.81). Full: +0.6% (cluster p 0.07, wild p 0.11), +0.3% (p 0.33), +0.1% (p 0.78). Rank correlations between −0.09 and +0.08. The largest estimate is the full sample with good densities at both snapshots: CAR[−7,−1] 1.7% (SE 1.1, cluster p 0.13, wild p 0.20, rank correlation 0.20; 108 events), not confirmed in the main sample (−0.8%, 43 events).
- **The revision does not predict the surprise in its own direction.** PIT surprise on the standardized revision: +0.03 main (p 0.51), −0.02 full (p 0.67). If anything the sign is negative: rank correlation −0.15 in the full sample, the surprise has the same sign as the revision in 43% of the 219 events where the median moved, and in units of the T-7 SD the slope is −0.40 (cluster p 0.0003, wild p 0.05) full and −0.32 main (wild p 0.24).
- **That negative sign is most likely measurement noise, not over-reaction.** A noisy T-1 median enters the revision with a plus sign and the surprise with a minus sign, which builds in a negative correlation. Consistent with this, the relation vanishes where both densities pass the quality filter (rank correlation −0.01 full, +0.07 main), and the eight largest SD-scaled revisions all fail it.

**Reading for the research question.** With M6: the surprise moves the stock on the announcement (1.1–1.7% per unit of z), there is no clear pre-drift on the surprise, and the stock does not follow the crowd's last-week revision. So there is no evidence here that equity prices incorporate the crowd's information before the release, and no evidence against it either: the test has little power (R² below 1%).

**Implication for M7.** A rule that trades on the direction of the crowd's revision has no support in these results. The only signal with support is the surprise itself, which is not known before the release.

**Sanity check for the human.** `m6_crowd_revision.csv`, first row: n 106, 41 clusters, beta 0.0002. Row "reverse ... revision in units of the T-7 SD", full: beta −0.397.

## M6 step 2b – robustness of the announcement result (15 Nov 2026, PROVISIONAL)
`python tools/run_m6_robustness.py` (after `run_m6.py`). Tables `reports/tables/m6_rob_{clustering,leave_one_firm_out,quarter_shift,bmp_kp}.csv`. New in `eventstudy.py`: `twoway_cluster_se`, `bmp_test` (tested; 103 tests pass). The result being checked: CAR[0,+1] on z, slope 1.1% (main, 105 events) and 1.7% (full, 255 events).

- **Cross-check of the hand-written inference.** `wildboottest` 0.3.2 installed (added to `requirements.txt` as optional), `pyfixest` 0.70.0. Week-clustered SE: identical to pyfixest to five decimals in both samples. Wild cluster bootstrap p: 0.163 (numpy) against 0.163 (wildboottest) main; 0.088 against 0.092 full. The numpy code stays the reported method.
- **Firm × week clustering** (Cameron–Gelbach–Miller). Main: SE 0.62 (week only 0.70, firm only 0.79), p 0.08. Full: SE 0.72 (week 0.72, firm 0.71), p 0.02. pyfixest gives 0.61 and 0.72 (it uses a slightly different small-sample factor). Two-way clustering does not widen the intervals.
- **Leave one firm out.** Main: slope between 0.8% (without Datadog) and 1.5% (without Spotify), p between 0.03 and 0.27. Full: between 1.5% (without Reddit) and 2.0% (without Robinhood), p between 0.001 and 0.04. No single firm drives the result; Tesla and Coinbase are not the extremes.
- **BMP and Kolari–Pynnönen**, mean of sign(z) × CAR[0,+1] on standardised CARs, one event per firm-day. Main (85 firm-days): mean signed CAR 2.1%, BMP t 1.88 (p 0.064), KP t 1.89 (p 0.063). Full (218 firm-days): 2.6%, BMP t 3.44, KP t 3.45 (p 0.0007). The KP adjustment changes nothing because the average correlation is zero: only 36 (main) and 330 (full) pairs of firm-days share a day 0, and their market-model residuals are uncorrelated (−0.02 and 0.00). Our adaptation: pairs on different days count as zero correlation. **The KP formula is the one quoted in methodology.md and has not been checked against the paper (TODO).** The standardisation ignores the estimation-error term.
- **Quarter-shifted placebo** (the same surprises against CAR[0,+1] 63 trading days earlier). Full: −0.2% (SE 0.5, p 0.67): clean. **Main: +0.9% (SE 0.8, cluster p 0.25, wild p 0.29, within-week permutation p 0.045), almost as large as the real slope of 1.1%.** 63 trading days earlier is close to the previous quarter's earnings day, so this is not a pure placebo: if a firm's surprises persist across quarters, the earlier announcement return correlates with today's surprise. It still means the main-sample slope cannot be told apart from a firm-level effect.

**Reading.** The full-sample announcement result survives every check (two-way clustering, each firm dropped, BMP/KP, placebo). The main-sample result has the same sign and a similar size but is not significant (p 0.06–0.27 depending on the test) and fails the quarter-shift placebo. Whether the result holds on confidently-dated events therefore depends on verification enlarging the main sample.

**Sanity check for the human.** `m6_rob_clustering.csv`: `se_week` and `se_week_pyfixest` equal; `p_wild_numpy` and `p_wild_wildboottest` within 0.005. `m6_rob_leave_one_firm_out.csv`: no row of the full sample has a negative beta.

## M7 – trading rule, PRE-SPECIFICATION (15 Nov 2026, written and committed before any rule return is computed)
One rule, no variants, no tuning. Whatever it gives is reported.

**Why this rule.** plan.md 6.9 adopted, before any result existed, a sign rule with threshold 0 on the crowd's median revision. Step 2a tested the idea behind it and found no support: the T-7 → T-1 revision does not predict the surprise in its own direction (rank correlation −0.15 in the full sample, most likely noise in the T-1 median) and stock prices do not move with it. We keep the rule as adopted and do not flip its direction: a contrarian version would be chosen on the same events it is tested on. The rule's mirror image is the same test with the opposite sign, so a two-sided report covers both. **Expectation recorded now: no reliable profit; a mean return near zero, sign uncertain.**

**The rule.**
- **Signal:** the change of the crowd's implied median (DKW) from the T-7 to the T-1 snapshot, signed so that + = towards better news for the firm (column `d_median`). Threshold 0: **long the stock if the signal is positive, short if negative**, no trade if it is exactly zero or missing.
- **Universe:** events with `event_study_ok`, a good-news sign (no headcount KPIs, D13; Paramount out, D12) and a median at both snapshots. **One trade per firm and day 0:** if a firm has several events that day, the one with the largest Kalshi volume (`volume_contracts`) gives the signal.
- **Entry:** at the stock's close on the day of the T-1 snapshot (16:00 ET on the trading day before the release date), when the signal is known. **Exit:** at the close of day +1. So the holding period is days [0,+1] for pre-open releases and [−1,+1] for after-close releases.
- **Return of a trade:** position × (stock return − β × SPY return) over the holding period, simple returns summed over the days, β from the market model on [−250,−30]. No alpha is subtracted: this is the return of the stock hedged with SPY.
- **Costs:** one full bid–ask spread per trade (half at entry, half at exit), spread = mean Corwin–Schultz high–low estimate over the 20 trading days ending on the entry day, negative two-day estimates set to zero. The cost of the SPY hedge, shorting fees and price impact are ignored.
- **Samples:** main = day 0 confident (filing before the open or human-verified); full = all, as robustness. Same definitions as M6.

**What is reported (methodology Step 7), for each sample:** number of trades, distinct weeks and firms; share long; hit rate (share of trades with a positive gross return) with a Clopper–Pearson 95% interval; mean return per trade gross and net of the spread, each with a 95% interval from a week-block bootstrap (9,999 draws); the percentile of the actual mean gross return among 9,999 placebos in which the long/short signs are shuffled across trades. No annualised Sharpe ratio. Not evaluated: trading the Kalshi contracts themselves, and signal (b) of the methodology (alt-data nowcast minus crowd), which has 17 firm-quarters.

**Decision rule for the slides.** The rule "works" only if, in the main sample, the net mean return's bootstrap interval excludes zero and the placebo percentile is above 97.5 or below 2.5. Otherwise it is reported as not profitable.

## M7 – trading rule, RESULT (15 Nov 2026, PROVISIONAL)
Computed once, exactly as pre-specified above (the pre-specification is commit `a53882b`, pushed before `tools/run_m7.py` was written). Code: `corwin_schultz` and `rule_report` in `src/kpi/eventstudy.py` (tested; 105 tests pass). Outputs: `reports/tables/m7_trades.csv` (one row per trade), `reports/tables/m7_rule_report.csv`.

| | main (day 0 confident) | full |
|---|---|---|
| Trades / weeks / firms | 85 / 39 / 46 | 212 / 54 / 112 |
| Share long | 56% | 51% |
| Hit rate (Clopper–Pearson 95%) | 47% (36% to 58%) | 50% (43% to 57%) |
| Mean gross return per trade (week-block bootstrap 95%) | +0.19% (−1.81% to +2.02%) | +0.21% (−1.03% to +1.53%) |
| Mean spread cost (Corwin–Schultz) | 0.76% | 0.85% |
| Mean net return per trade | −0.57% (−2.60% to +1.27%) | −0.64% (−1.85% to +0.67%) |
| Percentile among 9,999 shuffled-sign placebos | 52 | 59 |

**Verdict by the pre-specified decision rule: the rule is not profitable.** The hit rate is a coin flip, the gross return is indistinguishable from zero, the placebo percentile is in the middle of the distribution, and the spread turns the mean negative. The mirror-image (contrarian) rule would earn −0.19% gross before costs, so it does not work either. This matches the expectation recorded before computing and the Step 2a result: the crowd's last-week revision carries no tradable information about the announcement return.

**Notes.** 125 trades are held over [−1,+1] (after-close releases) and 88 over [0,+1]; one full-sample trade is not closed yet (day +1 after the last price date) and is left out. The Corwin–Schultz estimate with negatives set to zero is known to be biased upwards for liquid stocks, so the net figures are conservative; the gross figures already show there is nothing to net. The formula is from prior knowledge and is not checked against the paper (TODO). Not evaluated: trading the Kalshi contracts, the alt-data signal (b), any threshold other than zero.

**Sanity check for the human.** `m7_rule_report.csv`: 85 and 212 trades. In `m7_trades.csv`, `entry_day` is before `day0` in every row (asserted in the script), and `position` has the sign of `signal`.

## M9 review list (things to check before the slides)
- **Kolari–Pynnönen adjusted BMP** (`eventstudy.bmp_test`, M6 step 2b): check the formula t_adj = t_BMP × √((1 − r̄)/(1 + (n − 1) r̄)) and our treatment of pairs on different days against the original paper.
- **Corwin–Schultz spread** (`eventstudy.corwin_schultz`, M7): check the α, β, γ formulas and the handling of negative estimates and overnight gaps against the original paper.
- The two Coinbase first prints (Q4'25, Q1'26) from the PDFs (Giovanni, M5 open issue 1).
- **JKX network details** (`cnn/model.py`, M8): kernel sizes, strides, pooling and filter counts against Jiang, Kelly & Xiu (2023).
- **Gómez-Cram et al. R² 0.036 → 0.058** (M6b-3 comparison row): re-read both numbers, and whether they are plain or adjusted R², in the paper.

## M8 step 1 – label-snapshot rule per series, D19 filter v4 (15 Nov 2026)
`tools/build_pretrain_series.py` → `data/interim/pretrain_series.csv` (git-ignored; committed copy `reports/tables/pretrain_series.csv`, 1,060 series). The filter kernel `kaggle/pretrain_filter/` now reads it (embedded at push time by the new `kaggle/_push.py`, which also lets later kernels carry `src/kpi` modules) and writes each event's snapshot. Outputs pulled to `reports/tables/pretrain_events_keep.csv` and `pretrain_filter_counts.csv` (`pretrain_dropped_series.csv` is replaced by the series table).

**Rules** (the label is the PIT of the outcome under the crowd's distribution at the snapshot, so the snapshot must precede any observation of the outcome):

| rule | pool | snapshot | why |
|---|---|---|---|
| `release` | economics (406 series, 5,742 events) | the market's close | these markets close before the number is published (jobless claims close 5 minutes before the release; daily AAA gas prices close the evening before), like a company KPI |
| `before_local_day` | daily climate (55 series, 2,069 events) | close − 25 hours | checked on the markets tables: daily temperature markets close at about 01:00 local time after the measured day (05:00 UTC for New York, 08:00 UTC for Seattle), so close − 25 h is local midnight before it |
| `before_et_day` | daily financials (23 series, 874 events) | midnight US Eastern at the start of the close date | before the measurement window (the trading day of the index close, FX fix or yield) opens |
| `excluded` | crypto; hourly financials (D19); financials that are not daily (341 series with the hourly ones); climate that is not daily (117 series, 892 events) | – | D19, or the measured period cannot be read from the frequency (plan F5: excluded, not guessed) |

- "Close" is the **earliest** close among the event's strikes (5% of events have strikes closing at different times).
- **`partly_observed` flag**: 6 economics series (292 events, mostly weekly TSA check-ins and daily ERCOT peak demand) whose outcome accumulates while the market trades. They keep the release rule, as instructed for economics; the image builder drops events whose distribution has already collapsed (largest bin above 0.95), and the flag is kept in the image index so the ablation can be re-run without them. **Open question for Ion's QA.**

**Filter result (kernel version 2).**

| pool | events | excluded series | no price at snapshot | kept | kept, closed by 31 Jul 2026 |
|---|---|---|---|---|---|
| economics | 5,742 | 0 | 209 | 5,533 | 1,993 |
| climate | 2,961 | 892 | 151 | 1,918 | 1,062 |
| financials | 2,993 | 2,119 | 534 | 340 | 260 |
| crypto | 1,487 | 1,487 | 0 | 0 | 0 |
| total | 13,183 | 4,498 | 894 | 7,791 | 3,315 |

- **Daily financials shrink to 340** (1,500 under the provisional proxy): most daily FX and index markets open on the day they measure, so nothing trades before the window opens. The financials stage of the ablation will be small.
- **Climate drops from 2,475 to 1,918** because non-daily climate series are now excluded rather than given a guessed 24-hour lead.
- **The downloaded pool is concentrated in Aug–Nov 2026** (4,476 of the 7,791 kept events). Hard rule 2 (splits by time) means the pre-training set must also stop at the company cutoff of 31 Jul 2026, otherwise the network would be trained on markets that traded during the test period. **Pre-training therefore uses the 3,315 events closed by 31 Jul 2026** (validation = the last two months, June–July 2026); the later ones are not used for training.

**Sanity check for the human.** `reports/tables/pretrain_filter_counts.csv`: kept 5,533 / 1,918 / 340. In `pretrain_events_keep.csv`, a `KXHIGHTSEA` row has `snap_ts` exactly 25 hours before `close_ts`.

## M8 – CNN protocol, PRE-SPECIFICATION (15 Nov 2026, committed before the training kernel is run)
Fixed now so that nothing is chosen on the test events. Code: `src/kpi/cnn/{images,model,scores}.py` (tests: `tests/test_cnn_images.py`, `tests/test_cnn_model.py`), kernels `kaggle/cnn_images/` and `kaggle/cnn_train/`.

- **Image** (3 × 16 × 30, `images.py`): columns = 30 equal slices of the market's life from opening to the label snapshot; rows = z from −3 to +3 around the crowd's implied median and SD **at the snapshot**; channels = exceedance probability from `density.survival_path` (on candles first aggregated to the 30 slices), log volume of the slice divided by the image's maximum, staleness mask. Slices before the first trade are zero with the mask on; later slices without a trade carry the last curve forward with the mask on (plan 3a said zero: carrying forward avoids stripes that mean nothing). Dropped: no trade before the snapshot, fewer than 2 strikes or no spread, largest bin above 0.95 (F5), no outcome.
- **Label**: u = crowd CDF at the snapshot evaluated at the outcome (the realised value if it is known and consistent with the strikes' yes/no results, otherwise the midpoint of the CDF over the realised bracket); classes u < 0.25, 0.25–0.75, u > 0.75. The network has a class head (3 logits) and a regression head (u). Company snapshot = T-1 (D11).
- **Cutoff 31 Jul 2026** (plan 6.8; 141 company events closed by it and 182 after, before image-building drops). Nothing closing after it enters any training, **pre-training included** (see M8 step 1).
- **Pre-training**: train = non-company images closed before 1 Jun 2026, validation = June–July 2026; Adam, learning rate 0.001, batch 128, early stopping with patience 5, at most 50 epochs. Ablation: economics → + daily financials → + climate (D19).
- **Fine-tuning**: company events closed by the cutoff, convolutional blocks frozen, heads trained for exactly 30 epochs (no validation split: too few events).
- **Test**: company events closed after the cutoff, used once. **5 seeds**, probabilities averaged.
- **Headline model**: pre-trained on all three pools and fine-tuned. **Baselines**: (1) class frequencies of the company training events (the final distribution alone, plan 6.6); (2) hand-crafted path features (changes of the implied median, SD and skew over the second half and last fifth of the life, late volume share, staleness, tails, lifetime, strikes) in a logistic regression and a gradient-boosting model with 50 trees of depth 2, plus the logistic regression also trained on the pre-training events; (3) the same CNN from scratch on the company training events, 30 epochs.
- **Scores**: log score, Brier, RPS. Differences: HLN-corrected DM on the week means of the loss differential, and a week-block bootstrap interval (9,999 draws).
- **Decision rule**: the extension "works" only if the headline model beats all three baselines on the log score with a bootstrap interval that excludes zero. Otherwise it is reported as not adding information beyond the final distribution.
- **Network**: two blocks (5×3 convolution, batch norm, leaky ReLU, max-pool; 32 and 64 filters), dropout 0.5. Smaller than JKX (who start at 64 filters with millions of images). JKX's exact layer details are not checked against the paper (added to the M9 review list).

## M8 steps 2–3 – CNN, RESULT (16 Nov 2026, PROVISIONAL)
Run once, exactly as pre-specified above (pre-specification = commit `eb17945`, 19:39 on 15 Nov; the training kernel `giociara22/fbd-kalshi-cnn-train` ran at 19:51 on the committed `train.py`, GPU, 5 seeds). Outputs in `reports/tables/cnn/`: `cnn_scores.csv`, `cnn_tests.csv`, `cnn_predictions.csv` (one row per test event, every model's probabilities), `cnn_pretrain_log.csv`, `cnn_samples.csv`; figure `reports/figures/cnn_gradcam.png`.

**Samples.** Company: 127 training events (43 weeks), **166 test events (13 weeks, Aug–Nov 2026)**. Pre-training (closed by 31 Jul 2026): economics 1,135 train / 295 validation; + financials 1,262 / 330; + climate 1,953 / 648 (validation = 9 weeks).

**Test scores on the 166 company events (losses: lower is better).**

| model | log score | Brier | RPS | accuracy |
|---|---|---|---|---|
| baseline 1: class frequencies (final distribution alone) | **1.031** | 0.619 | 0.182 | 52% |
| baseline 2: path features, logistic | 1.181 | 0.667 | 0.192 | 52% |
| baseline 2: path features, gradient boosting | 1.096 | 0.657 | 0.188 | 53% |
| baseline 2: path features, logistic trained also on pre-training events | 1.055 | 0.623 | 0.188 | 52% |
| baseline 3: CNN from scratch, company only | 1.133 | 0.674 | 0.196 | 49% |
| **headline: CNN pre-trained on all pools, fine-tuned** | **1.283** | 0.732 | 0.211 | 46% |
| CNN pre-trained on economics, fine-tuned | 1.161 | 0.682 | 0.200 | 49% |
| CNN pre-trained on economics + financials, fine-tuned | 1.185 | 0.693 | 0.202 | 48% |
| CNN pre-trained on economics, not fine-tuned | 1.015 | 0.606 | 0.180 | 52% |
| CNN pre-trained on economics + financials, not fine-tuned | 1.024 | 0.612 | 0.182 | 52% |
| CNN pre-trained on all pools, not fine-tuned | 1.040 | 0.619 | 0.185 | 52% |

**Verdict by the pre-specified decision rule: the extension does not work.** The headline model is the *worst* of the eleven. Its log score is 0.25 above the class frequencies (week-block bootstrap 95%: +0.17 to +0.33; DM on week means p = 0.04; worse in 12 of 13 weeks), 0.15 above the CNN from scratch (+0.09 to +0.21) and 0.10 above the feature logistic regression (−0.01 to +0.22). It is reported as **not adding information beyond the final distribution**. No baseline beats the class frequencies either: the shape of the belief path does not predict on which side of the crowd's distribution the outcome falls. This agrees with M4 (the crowd is calibrated) and M7.

**What went wrong with the headline model (description, not a fix).** Fine-tuning the heads for 30 epochs on 127 events makes every pre-trained network worse (economics: 1.015 before, 1.161 after), and more pre-training data makes it worse still. The fine-tuned model is over-confident (mean probability of the middle class 0.66 against a frequency of 0.52). The 30 epochs were fixed before training because there is no validation split; they are not changed after seeing the test set.

**Ablation (pre-training validation, June–July 2026, log score minus class frequencies):** economics −0.011 (−0.025 to +0.002), + financials −0.018 (−0.035 to −0.001), + climate −0.018 (−0.039 to +0.001). Early stopping ends after 6 to 11 epochs. So on its own kind of market the network learns very little, and climate adds nothing.

**Secondary, NOT pre-specified as the headline: the networks without fine-tuning.** The economics-only network applied to company events as it is scores 0.016 below the class frequencies (bootstrap −0.040 to +0.002, DM p = 0.045). It is one of three such variants, the interval includes zero, and the gain disappears with more pre-training pools (+0.009 with all three). To be shown as an exploratory row, not as a result.

**Notes.**
- The DM statistic (unweighted mean of 13 week means, one week has a single event) and the bootstrap mean (weighted by events; weeks 44–45 hold 75 of 166 events) can disagree in sign, e.g. pooled feature logistic vs class frequencies: mean +0.024, DM statistic −1.34. Report the bootstrap interval first.
- Grad-CAM (six most confident test calls of the headline model): 5 of 6 are wrong, and the weight sits on single slices with no common pattern. Usable on a slide only as an illustration of a model that learned nothing.
- **Open issue:** the image kernel dropped 47 pre-training events (25 climate, 17 financials, 5 economics, 0 company) with a `ZeroDivisionError` in the image builder (`image_drops.csv`). Not investigated; under 1% of the images and no company event, so the verdict cannot depend on it.
- JKX layer details still unchecked (M9 review list).

**Sanity check for the human.** `cnn_scores.csv`: `n_test` = 166 in every row and the first row's log score is 1.031. In `cnn_predictions.csv`, every `close_ts` is after 31 Jul 2026 and the three `prior_class_frequencies_p*` columns are the same in every row (0.192 / 0.592 / 0.215).

## M8 step 3b – scaled-up EXPLORATORY run, PRE-REGISTRATION (16 Nov 2026, committed before any listing, download or training)
**Status.** The pre-specified result of M8 above (headline = CNN pre-trained on all pools by 31 Jul 2026 and fine-tuned; verdict: does not work) **stays the headline and is not replaced**. Everything below is exploratory, labelled so in every table and on every slide, and is judged by the same rule and the same baselines. Instruction given by the user on 16 Nov 2026. Nothing in this section has been run; the test events have been seen once (the headline run), so the exploratory run is *not* a clean out-of-sample test and cannot overturn the headline.

**(a) Data: remaining daily climate and daily financials ladder events.**
- Series: the 55 daily-climate series (rule `before_local_day`) and 23 daily-financials series (rule `before_et_day`) of `reports/tables/pretrain_series.csv`; no other series (economics is already downloaded in full; crypto and non-daily series stay excluded, D19). All settled ladder events (>= 3 strikes) of these series, **no per-series cap and no random subsampling**, minus the events already in the dataset `giociara22/fbd-kalshi-data` (read from its markets tables by the kernel).
- Step 0, a **listing run** (new kernel mode `extra_count`: market metadata only, no candles) counts remaining events and markets per series. Shards = `ceil(remaining markets / 90,000)`, assigned by md5 of the event ticker as before, one kernel and one slug per shard (`fbd-kalshi-pretrain-x<k>`), time budget 11 h. Same candle intervals as the existing pre-training shards (daily / hourly / 1 minute by lifetime).
- An event of which any market is left undone when a shard stops at the time budget is dropped and counted (`progress.json` lists them), not re-run.
- Outputs pulled to `data/raw/kalshi/pretrain_x<k>/` (never loaded on this machine, hard rule 9), uploaded with the existing folders as a **new version of `giociara22/fbd-kalshi-data`**. The filter kernel (same rules, D19 v4) and the image kernel are re-run on the enlarged dataset. **Per-shard counts (events and markets per bucket, drops) are written to `reports/tables/cnn/extra_shard_counts.csv` and to this file before any training kernel is pushed.**

**(b) Pre-training pool.** All non-company images that survive the existing filter and image builder (economics + daily financials + daily climate), **regardless of close date**; no company event in it; no crypto. A single stage ("all"), no ablation. Validation for early stopping = the **last 10% of these events by close time** (a split by time, hard rule 2); the rest is training. Adam, learning rate 0.001, batch 128, patience 5, at most 50 epochs, 5 seeds. **Caution recorded now:** the pool then contains markets that closed during the company test period (Aug-Nov 2026), so the network may learn market-wide conditions of the test weeks; this is the reason the run is exploratory.

**(c) Two image variants**, both built once by the image kernel (the 3-channel variant is channels 0-2 of the 5-channel image, unchanged from the headline definition):
- *3 channels*: exceedance probability, log volume, staleness mask (as in `images.py`).
- *5 channels*: plus channel 3 = **bid-ask spread**: in each slice, the mean over the ladder's strikes of the last `yes_ask_close - yes_bid_close` seen in the slice (only strikes with both quotes, ask >= bid), carried forward from earlier slices when there is no quote, 0 before the first quote, in dollars (0 to 1), same value in every row; channel 4 = **open interest**: the sum over strikes of the last `open_interest` in the slice, carried forward, `log(1 + x)` divided by the image's maximum, same value in every row. The first convolution takes 5 input channels; nothing else in the network changes.

**(d) Company split, calibration, scores.** Company training/test split unchanged (closed by / after 31 Jul 2026: 127 / 166 events, 5 seeds). **Company validation set = the last 32 of the 127 training events by close time**; the heads are fine-tuned (30 epochs, blocks frozen) on the first 95. **Temperature scaling**: one scalar T > 0 per seed and variant, chosen on the validation set to minimise the log score of softmax(logits / T), then applied to the test logits; probabilities averaged over seeds. For each variant we report zero-shot and fine-tuned, each raw and with temperature scaling (8 models), plus the CNN from scratch on the same 95 events (raw and with temperature scaling) for each variant as a like-for-like baseline. The three headline baselines (class frequencies, hand-crafted features, scratch CNN) are the ones already computed on all 127 events and are **not recomputed**. Scores (log score, Brier, RPS), HLN-DM on week means and the week-block bootstrap (9,999 draws) exactly as in the headline run.
- **Primary exploratory model for each variant**: fine-tuned with temperature scaling. The other rows are secondary. No model is chosen from test results. 8 exploratory models are compared with the baselines, so an isolated p-value near 0.05 is not evidence (multiplicity); the statement made on a slide is the bootstrap interval of the primary models versus the class frequencies, nothing more.
- **Reading rule**: the exploratory extension "would work" only if a primary model beats the class frequencies, the feature models and the scratch CNN on the log score with a bootstrap interval excluding zero. Even then it is reported as exploratory next to the headline, with the leakage caution of (b).

**Reported at the end:** both variants next to the headline in one table, labelled exploratory; per-shard download counts; pre-training validation scores; whether 5 channels differ from 3 channels (paired week-block bootstrap on the test events).

## M6b – three secondary analyses, PRE-REGISTRATION (16 Nov 2026, committed before anything is computed)
Instruction given by the user on 16 Nov 2026. **Full specification: plan.md section 9** (D22); this entry records the hypotheses, the choices and why. Status: **secondary** (M4 and M6 stay the headline), **provisional** until the human verification like M4–M7. Order of work: `ZeroDivisionError` fix in the image builder → M6b → CNN expansion (M8 step 3b). Nothing below has been run; only column names and sample counts were read. We are not blind to M4–M7; what is already known is listed per analysis in plan.md.

**M6b-1 Where is the crowd accurate?** Outcome: absolute error of the T-1 implied median (log error for level KPIs, points for percent KPIs) and PIT calibration per group. Splits: volume (terciles and ln), priced strikes, KPI type (count / currency / percent), standalone vs with earnings, period (2024–25, then 2026 by quarter). Pooled regression of the absolute error on all of them, week clusters, wild bootstrap.
- **H1 (Jame et al. 2016): accuracy improves with volume**, i.e. the coefficient on ln(volume) is negative. "Supported" only if negative in the main sample with wild-bootstrap p < 0.05 and the same sign in the full sample. The other splits are descriptive, no directional hypothesis.
- *Choice:* volume = contracts traded **up to the T-1 snapshot**, not the lifetime `volume_contracts`. *Why:* lifetime volume includes trading after the release, which can respond to the size of the surprise (a reverse channel from the error to the regressor). Lifetime volume is a robustness row.
- *Choice:* headline regression on level KPIs only; percent KPIs separately and pooled with points / 100 as rows. *Why:* log errors and percentage points are different units.

**M6b-2 The final hours before the release.** Implied median at release −24 h, −6 h, −1 h and the last hourly candle before the release; share of the T-24h error closed by the last candle; placebo = the same windows 7 days earlier; test of whether the movement towards the realised value is larger in the final hours than in the placebo (week clusters, wild bootstrap, sign test).
- **H2: the median moves towards the realised value in the final 24 hours more than in the placebo window.**
- *Sample:* only events with a **human-verified** release timestamp (`release_verified`); `snap_looks_resolved` events in separate rows, never pooled. **Today no event is verified (0 of 338; `release_overrides.csv` is empty), so M6b-2 cannot be computed yet.** *Why not EDGAR times as a stand-in:* an acceptance time later than the press release would count post-release trades as "final hours" and produce the result mechanically.
- *Wording fixed now:* if supported, "consistent with information arriving before the official release" and nothing more; no claim about who traded.

**M6b-3 Economic size, comparable to Gómez-Cram et al.** Releases with earnings and an EPS surprise: CAR[0,+1] on the EPS surprise, on z_pit, on both; R² of each and the incremental R² of the crowd surprise over EPS with a week-block bootstrap 95% interval, main and full samples; their 0.036 → 0.058 in the same table.
- No pass/fail hypothesis. Expectation recorded: a small increment in the main sample, larger in the full sample (from the M6 EPS-control rows).
- *Choice:* a permutation p-value is reported next to the bootstrap interval. *Why:* an in-sample incremental R² is never negative, so its bootstrap interval cannot include zero and is not a test.
- *Caveats known now:* the EPS estimate is from Yahoo (unverified, F10); their prediction market is on the EPS beat itself, ours on a KPI, so the comparison is of sizes, not of like with like. The two numbers of the paper are the ones quoted in methodology.md and have not been re-read in the paper (added to the M9 review list).

**Sanity check for the human.** `git log` shows this entry and plan.md section 9 in a commit earlier than `tools/run_m6b.py` and any `reports/tables/m6b_*` file.

## M6b – RESULTS (16 Nov 2026, SECONDARY and PROVISIONAL)
Computed once, as pre-registered above (pre-registration = commit `33dd00d`, pushed before `tools/run_m6b.py` was written). Run: `python tools/run_m6b.py` (about 8 minutes; after `run_m4.py` and `run_m6.py`). New tested helpers in `src/kpi/evaluation.py`: `calibration_summary`, `ratio_bootstrap`, `share_closed`, `final_hours`, `r2`, `incremental_r2`, `incremental_r2_perm_p` (121 tests pass). **Nothing is human-verified** (`human_verified` = 0 in every row): realised values are Kalshi settlements, release times are EDGAR acceptance times, the EPS estimate is from Yahoo. M4 and M6 stay the headline.

**Two departures from the pre-registration, both declared.** (1) *Order of work:* the plan puts the `ZeroDivisionError` fix before M6b; M6b was run first because it reads only company tables and candles, and the fix is still open. (2) *Percent-KPI regression:* no percent event falls in 2024–25, so the period dummies added up to the constant; one dummy is dropped there, which moves the base period and cannot change the coefficient on volume (noted in the table's `note` column).

### M6b-1 Where is the crowd accurate?
Tables `reports/tables/m6b_1_groups.csv` (accuracy and PIT calibration per group) and `m6b_1_regression.csv`; figure `reports/figures/m6b1_accuracy_by_volume.png`. Sample: 267 events with a T-1 error (228 level KPIs, 39 percent), main sample 181 (150 + 31). Volume = contracts traded up to the T-1 snapshot; tercile cut-points 5,546 and 25,464 contracts.

- **H1 (accuracy improves with volume): supported by the pre-registered rule, but only for large misses.** Headline regression, level KPIs, main sample (150 events, 43 weeks): coefficient on ln(volume) **−0.87 log points of absolute error per log unit of volume** (SE 0.36; cluster p 0.020, wild p 0.018), same sign in the full sample (−0.65, SE 0.31, wild p 0.014; 228 events). Robustness rows agree in sign: volume alone −0.71 / −0.61, lifetime volume −0.98 / −0.82, winsorised at the 95th percentile −0.40 / −0.37 (wild p 0.035 / 0.021), all KPI types pooled −0.68 / −0.63. The permutation p within week is weaker (0.12 main, 0.09 full; unrestricted 0.006 and 0.007).
- **The typical error does not depend on volume.** Median absolute log error by tercile, main sample: 0.91% (low, 24 events), 0.82% (middle, 54), 0.96% (high, 72); full: 1.07%, 1.08%, 0.96%. The *mean* falls: 5.8%, 2.4%, 1.5% (main) and 5.6%, 3.0%, 1.5% (full). The rank correlation between error and volume is −0.07 (main) and −0.11 (full). So more volume means fewer very large misses, not a sharper median. **This is the sentence for a slide; "accuracy improves with volume" without that qualification would overstate it.**
- **Calibration by volume (descriptive).** Low-volume tercile, main sample, all KPI types (36 events): SD of z 1.34 and 44% of outcomes inside the central 50% interval (week bootstrap 29–58%); high tercile (81 events): 0.92 and 57% (46–67%). In the full sample the low tercile is 1.13 and 52%. A hint of over-confidence in thinly traded ladders, not a test: no 5-bin chi-square rejects (smallest p 0.12).
- **Percent KPIs alone:** no relation in the main sample (−0.01 points per log unit, p 0.90; 31 events, 14 weeks); −0.29 points in the full sample (wild p 0.10; 39 events). Too few to conclude.
- **Priced strikes: no relation.** Coefficient −0.03 log points per strike (SE 0.13); medians 0.95% (≤ 5 strikes), 0.76% (6–8), 0.97% (≥ 9), main sample.
- **KPI type.** Currency KPIs are 3 events of one firm in the main sample (7 in the full): no statement possible. Percent KPIs: median error 0.77 points, calibration fine (SD of z 1.01).
- **Standalone vs with earnings.** Median 1.9% for standalone releases (25 events, 8 firms) against 0.7% with earnings (125 events), main; 1.4% against 0.95% in the full sample. In the regression the standalone coefficient is +1.0 log points (SE 2.8) main and −0.5 (SE 2.0) full: not distinguishable, and eight firms. Calibration is the same in both groups (SD of z 1.02 and 1.03).
- **Calendar period.** 2024–25: median 2.0% (main, 20 events) and 2.1% (full, 45 events), mean 6.7% and 8.5%. 2026: 0.6% (Q1, 3 events), 0.8% (Q2, 23), 0.55% (Q3, 50), 0.85% (Q4, 54), main. In the full-sample regression the 2026 Q2–Q4 dummies are −6.6 to −7.9 log points (SE 2.4–2.9); in the main sample −4 to −6 (SE about 4.5), not significant. **The 2024–25 events come from 7–8 firms** (the early Kalshi listings), so period and firm cannot be separated: the crowd was less accurate on those firms in those years, and we cannot say which of the two it is.
- **Caveats.** Five splits and six regression variants were looked at; only H1 was a hypothesis. The 12 events with gaps above 50% (M3) are still in and carry the means. Volume is correlated with firm size and period.

**Sanity check for the human.** `m6b_1_regression.csv`, first row: n 150, 43 clusters, beta −0.00872, se 0.00359. `m6b_1_groups.csv`, row main / all events / level: 150 events, median 0.0088 (the M4 number). Figure, left panel: three points at about 1% with a long bar on the low tercile.

### M6b-2 The final hours before the release
**Not computable today: no event has a human-verified release timestamp** (`release_verified` = 0 of 338; `data/reference/release_overrides.csv` is empty). `reports/tables/m6b_2_final_hours.csv` is empty and `m6b_2_summary.csv` holds one row saying so; no figure is written. No number is reported, and EDGAR acceptance times were not used as a stand-in (reason in the pre-registration).
- The code is ready: `evaluation.final_hours` is tested on a synthetic ladder (the median moves only in the final window, the placebo window is flat, a post-release candle is ignored). The table and summary code was also run once on real events with the release times moved **30 days earlier**, only to check that it executes; those numbers describe no final hours and were discarded.
- **To get the result:** enter verified release times in `release_overrides.csv` (the 54-event check), rebuild the event table (`python -m kpi.events`), re-run `tools/run_m6b.py`. Tests need at least 10 events in 5 weeks. The `snap_looks_resolved` events then appear in their own rows.

**Sanity check for the human.** `m6b_2_summary.csv` has a single row with `n_events` 0.

### M6b-3 Economic size, comparable to Gómez-Cram et al.
Table `reports/tables/m6b_3_r2.csv`; figure `reports/figures/m6b3_r2.png`. Releases with earnings that have an EPS surprise, z_pit and CAR[0,+1].

| | events / weeks / firms | R², EPS surprise alone | R², crowd KPI surprise alone | R², both | incremental R² of the crowd (week-block bootstrap 95%) | permutation p (within week / unrestricted) | crowd slope with EPS in (wild p) |
|---|---|---|---|---|---|---|---|
| Ours, main (day 0 confident) | 79 / 30 / 41 | 0.067 | 0.004 | 0.068 | **0.001** (0.000 to 0.034) | 0.70 / 0.77 | 0.3% per unit of z (0.65) |
| Ours, full | 217 / 47 / 102 | 0.002 | 0.031 | 0.033 | **0.031** (0.000 to 0.089) | 0.003 / 0.009 | 1.9% (0.14) |
| Ours, main, one event per firm-day | 68 / 30 / 41 | 0.049 | 0.011 | 0.054 | 0.005 (0.000 to 0.053) | 0.44 / 0.55 | 0.7% (0.43) |
| Ours, full, one event per firm-day | 189 / 47 / 102 | 0.001 | 0.027 | 0.027 | 0.026 (0.000 to 0.076) | 0.011 / 0.029 | 1.8% (0.10) |
| Gómez-Cram et al. (2025), as quoted in methodology.md | – | 0.036 | – | 0.058 | 0.022 | – | – |

- **By the pre-registered reading rule (within-week permutation p in the main sample = 0.70): the crowd KPI surprise's increment over the EPS surprise is not distinguishable from zero.** In the main sample the EPS surprise explains 6.7% of the announcement return and the crowd adds 0.1 points.
- **Full sample: an increment of 0.031, the same order as their 0.022**, with a permutation p of 0.003, but the wild-cluster p of the crowd coefficient is 0.14. The two tests disagree because the permutation treats events as exchangeable while events in a week share returns; the cluster bootstrap is the one to quote (M6, open issue 5). And there the EPS surprise explains almost nothing (R² 0.002), so "over EPS" means little: with after-close filings the Yahoo EPS match or day 0 is probably noisy.
- The bootstrap intervals start at zero by construction (an in-sample increment cannot be negative): they show the size of the uncertainty, not significance.
- **Not like with like:** their market is on the EPS beat itself and their expectation is the analyst consensus; ours is a KPI ladder next to an unverified Yahoo EPS estimate. Their two numbers are the ones quoted in methodology.md and are on the M9 review list. Adjusted R² (both regressors): 0.043 main, 0.024 full.
- As expected at pre-registration (small increment in the main sample, larger in the full sample).

**Sanity check for the human.** `m6b_3_r2.csv`: rows 1 and 3 have n 79 and 217; `beta_crowd_alone` and `beta_crowd_joint` in row 1 are 0.0068 and 0.0034, the two F10 rows of `m6_regressions.csv`. Last row: 0.036, 0.058, increment 0.022.

**Open issues (M6b).** (1) M6b-2 waits for verified release times. (2) Everything else is re-run after the 54-event check. (3) `ZeroDivisionError` fix in the image builder still open, before the CNN expansion. (4) Gómez-Cram numbers to be re-read in the paper.

## M6b-3 follow-up – audit of the Yahoo EPS alignment (16 Nov 2026, PROVISIONAL)
Requested by the user after M6b. Tool: `tools/audit_eps_alignment.py`; tables `reports/tables/m6b_3_eps_alignment.csv` (all 286 earnings-day events) and `m6b_3_eps_alignment_sample20.csv` (20 matched events, random, seed 20598). Compared per event: the Yahoo report date within one day of the release date (the `run_m6.py` rule), its date offset, the hour Yahoo gives (ET), and whether that hour contradicts our release session (Yahoo ≤ 9h for an event we call after-close, ≥ 16h for one we call pre-open; 10–15h says nothing, Yahoo uses placeholders).

**Result: the matching is sound, no fix to the matching.**
- 269 of 286 earnings-day events have a Yahoo row with reported and estimated EPS; **no event has two candidate rows** (every other report of the same ticker is at least 5 days away, normally about 90), so the ±1-day tolerance cannot pick the wrong quarter. 260 match on the same date, 6 at −1 day, 3 at +1 day. The 17 unmatched events have no Yahoo row with an EPS (the August 2026 quarters of HD, LOW, TGT, WMT, FUTU, BULL, SNAP and others, still empty) or are KPI releases that are not the earnings date (Robinhood gold subscribers, Netflix and Palantir 10-K dates, see below).
- **Sample of 20: 19 agree on date and hour; the one exception is Grindr (Yahoo date +1 day after our after-close release).** After-close releases are not worse than the rest: 164 of 171 agree, pre-open 90 of 94, intraday 1 of 4.
- **14 of 269 matches are flagged** (`alignment_ok` = False): 9 with a date offset of ±1 (DraftKings, Grab, Grindr, Klarna, Lemonade, Ferrari ×2) and 10 with Yahoo's hour contradicting our session, 5 of them overlapping. In the second group **our day 0 is probably wrong, not the EPS**: Schwab ×2, Sea ×2 and Spotify (2025Q2) are scheduled pre-market releases that EDGAR accepted at 16:00–17:00, so they are the known `filing_after_market_close` cases (D15). They are in the full sample only.
- **Related, outside the matching (inferred, not checked):** Netflix 2024Q4, Palantir 2025Q4 and Starbucks (Nov 2026 headcount) have a release date 5–15 days after Yahoo's nearest earnings date, which looks like a later filing (probably a 10-K) picked instead of the earnings release. If so their day 0 is wrong; to be checked in the 54-event verification. They cannot be matched and none is in the main sample.

**M6b-3 re-run with a sensitivity row (NOT pre-registered, labelled so in the table):** only events with `alignment_ok`.

| | events | R² EPS alone | R² both | incremental R² of the crowd (bootstrap 95%) | permutation p, within week | wild p of the crowd slope |
|---|---|---|---|---|---|---|
| main, pre-registered | 79 | 0.067 | 0.068 | 0.001 (0.000 to 0.034) | 0.70 | 0.65 |
| **main, aligned only** | 76 | **0.022** | 0.023 | 0.001 (0.000 to 0.037) | 0.72 | 0.70 |
| full, pre-registered | 217 | 0.002 | 0.033 | 0.031 (0.000 to 0.089) | 0.003 | 0.14 |
| **full, aligned only** | 207 | 0.000 | 0.025 | 0.025 (0.000 to 0.085) | 0.007 | 0.20 |

- **The M6b-3 verdict does not change** (main: no increment; full: increment of 0.025–0.031, permutation p small, cluster-bootstrap p 0.14–0.20).
- **But the level of the EPS-alone R² in the main sample is fragile: 0.067 falls to 0.022 when 3 events leave** (DraftKings margin and DraftKings monthly users, which share one CAR of −21.8% and one EPS surprise, and Grab MTU, CAR +14.6%). All three have large CARs and are pre-open per EDGAR but after-close the previous day per Yahoo. The two DraftKings events are one firm-day, counted twice. **Do not put "EPS R² 6.7%" on a slide next to Gómez-Cram's 3.6%**; say that it rests on a handful of events.
- **For the human (add to the 54-event check):** the DraftKings release of Q3 2026 (EDGAR 6 Nov 06:50 ET against Yahoo 5 Nov 16:00 ET) and Grab Q3 2026 (EDGAR 3 Nov 08:13 against Yahoo 2 Nov 19:00 ET): which day was the earnings release?

## M8 – `ZeroDivisionError` in the image builder, FIXED (16 Nov 2026)
- **Cause (reproduced on a synthetic ladder, `tests/test_cnn_images.py::test_zero_spread_at_mid_life_is_not_a_crash`):** `images.path_features` computed `np.log(end["sd"] / half["sd"])` (and the same for the late slice) on the plain Python floats returned by `density.moments`. When an earlier slice of the market has every strike quoted at 0 or 1 (all mass in one tail bin) its implied SD is exactly `0.0`, and a Python float divided by `0.0` raises instead of giving inf, so `event_image` failed and the kernel logged `error_ZeroDivisionError`. The drops are weather and financial ladders and a few economics ones (SOFR, Fed tweets), which fits ladders sitting at 0 or 1 early on.
- **Fix:** `log_ratio(a, b)` in `path_features`: ln(a / b) if both are positive, NaN otherwise. Nothing else changes: images, labels and every other feature are identical, and the baselines already replace non-finite features by the training median (`train.py`). `d_logsd_half` / `d_logsd_late` are NaN for the recovered events.
- **Not yet confirmed on the real 47 events**, because their candles stay on Kaggle (D20). They are confirmed when the image kernel is re-run on the enlarged dataset (step 4): `image_drops.csv` should then have no `error_ZeroDivisionError` row. Any other `error_*` reason is reported there.

## M8 step 3b – extra shards pulled, dataset version 3 (16 Nov 2026)
All three extra shards finished (`fbd-kalshi-pretrain-x0..x2`, kernel status COMPLETE, nothing left undone). Pulled to `data/raw/kalshi/pretrain_x0..x2` (download only; no candle row read, D20); counts by `tools/extra_counts.py` → `reports/tables/cnn/extra_shard_counts.csv` (markets tables, `progress.json`, parquet metadata). Shard 2's first download was cut off by the tool timeout (27 candle files, no markets files); it was deleted and downloaded again, and the three shards were checked complete (markets tables and `progress.json` present).

| shard | climate events | financials events | markets | markets left | markets without candles | candle rows | hours |
|---|---|---|---|---|---|---|---|
| x0 | 5,806 | 1,781 | 63,356 | 0 | 1,965 | 1,563,036 | 6.7 |
| x1 | 5,779 | 1,689 | 61,510 | 0 | 1,990 | 1,536,475 | 4.3 |
| x2 | 5,648 | 1,735 | 61,376 | 0 | 2,041 | 1,515,358 | 5.8 |
| **total** | **17,233** | **5,205** | **186,242** | **0** | **5,996 (3.2%)** | **4,614,869** | |

- **Matches the listing run exactly** (22,438 events, 186,242 markets); no event was dropped for time budget, so the pre-registered rule "an event with any market left undone is dropped" removed nothing. No market appears in two shards (asserted).
- Markets without candles (3.2%) are untraded ladders, as in D18; they leave at the filter and image steps.
- **Dataset `giociara22/fbd-kalshi-data` version 3** (private): `company/` + `pretrain/pretrain_0..3` + `pretrain/pretrain_x0..x2`, 2,278 files (the `-r zip` upload unzips on the server; checked by listing every page). Layout is the one both kernels glob (`pretrain_*`).

## Release overrides for DraftKings and Grab Q3 2026, event table rebuilt, M4/M6/M6b re-run (16 Nov 2026, PROVISIONAL)
**Overrides (human-checked, 16 Nov 2026, `data/reference/release_overrides.csv`, with sources and notes in the file).** DraftKings Q3 2026 (`KXDKNG-26NOVMARGIN`, `KXDKNG-26NOVMUP`): released Thu 2026-11-05 after the close (Benzinga via itiger: "reported Thursday after the market closed"; Fast Company: stock −24% on 2026-11-06), day 0 = 2026-11-06. Grab Q3 2026 (`KXGRAB-26NOVMTU`): released 2026-11-02 about 17:15 ET (press page 2026-11-02T22:15Z, dateline Singapore 2026-11-03; shares +10% premarket 2026-11-03), day 0 = 2026-11-03.
- **Minutes.** DraftKings: only "after the close" is sourced, so **16:05 ET is a placeholder**; Grab: 17:15 from the page timestamp, not confirmed to the minute. Both are flagged in the notes. The minute matters only for hour-level analysis (M6b-2) and the snapshot rule uses the release *date*.
- **What changed.** Rebuilt with `python -m kpi.events`: **only these three events differ** (338 events, all other columns identical). `release_ts_source` = manual, `release_verified` = True, session pre → post. **Day 0 is unchanged** (2026-11-06 and 2026-11-03; EDGAR's early-morning filings had already given the same day 0), so their CARs are unchanged. The headline snapshot moves because the release *date* is earlier: DraftKings T-1 from 5 Nov to 4 Nov 16:00 ET, Grab from 2 Nov to Fri 30 Oct. Consequently the earlier "Yahoo date contradicts our release" alert for these events was Yahoo's after-close date matching the true release, not a day-0 error of ours.
- **Re-run** (density → `run_m4.py` → `run_m6.py` → `audit_eps_alignment.py` → `run_m6b.py`); the committed `events_to_verify.csv` was kept (the rebuild rewrites it without the `cand_*` prefill columns, and was restored). M5 was not re-run and does not use these events. `cnn_company_events.csv` was **not** re-exported: the CNN labels and the pre-registered CNN runs keep their snapshots.
- **Effect on the numbers (all small, same conclusions).** M4 T-1 main sample 150 → 151 level events, median absolute log error 0.9% (0.89%), full sample unchanged (228; 1.0%). M6 announcement, CAR[0,+1] on z, main: slope **1.2%** (was 1.1%), cluster p 0.113, wild p 0.155, n 105; full unchanged at 1.7% (wild p 0.088). Main sample with earnings only: pre-drift CAR[−10,−2] 1.75% (cluster p 0.041, wild p 0.060). M6b-1 volume coefficient, main: −0.84 log points per log unit (was −0.87; wild p 0.018); full unchanged (−0.65, wild p 0.015). The H1 verdict is unchanged.
- **M6b-3 re-run.** Yahoo-alignment flags fall from 14 to 11 of 269 (the three events agree now). Main sample: R² EPS alone **0.067**, crowd alone 0.006, both 0.068, increment 0.002 (bootstrap 0.000 to 0.035), within-week permutation p 0.63; full: 0.002, 0.032, 0.034, increment 0.032 (0.000 to 0.092), permutation p 0.003, wild p of the crowd slope 0.14. **The aligned-only sensitivity of the main sample is now identical to the pre-registered one (79 events), which is the result of the override: the EPS-alone R² of 0.067 does not fall to 0.022, i.e. it was not a misalignment artefact**, but it still rests on a few large events (DraftKings, one CAR of −21.8%, enters twice). The caveat against putting 6.7% next to Gómez-Cram's 3.6% stands for that reason. The M6b-3 verdict is unchanged.
- **M6b-2 now has 3 verified events** (DraftKings ×2 and Grab, 2 weeks): below the 10-event / 5-week minimum, so no test is reported and the rows only describe the three events. The figure the script writes for a non-empty sample was **not kept**: three events, one with a placeholder minute, would mislead. Needs the other verified release times.

## M8 step 3b – filter and image kernels on dataset version 3 (16 Nov 2026)
- **Filter kernel** (`fbd-kalshi-pretrain-filter`, D19 v4 rules unchanged, all `pretrain_*` folders incl. x0–x2): 35,621 pre-training events; kept **26,878** (climate 17,757, economics 5,533, financials 3,588); dropped: excluded series 4,498 (crypto 1,487, non-daily climate and financials), no price at the snapshot 4,245 (climate 1,545, economics 209, financials 2,491). Table: `reports/tables/cnn/pretrain_filter_counts_v3.csv`.
- **Image kernel** (`fbd-kalshi-cnn-images`, 5-channel version, with the `ZeroDivisionError` fix; 32.6 min): **24,154 pre-training images** (climate 17,015, economics 4,482, financials 2,657) and 293 company images (same as the headline run). Tables: `image_counts_v3.csv`, `image_drops_v3.csv`.
- **The `ZeroDivisionError` fix is confirmed on the real data: 0 drops with that reason (it was 47).** Remaining drops, by reason: distribution collapsed 557, fewer than 2 strikes or no spread 716, no trade before the snapshot 1,447, no outcome 18, snapshot not after the open 1 (company); the counts include 3 + 5 + 4 + 2 + 1 company events; all are the pre-specified filters, none is an error.
- Label shares (low / middle / high): climate 28 / 50 / 22%, economics 21 / 61 / 19%, financials 24 / 46 / 30%, company 21 / 56 / 23%.
- **Leakage caution of pre-registration (b), quantified:** 8,152 of the 24,154 pre-training images (34%) belong to markets closed after 31 Jul 2026, i.e. in the company test period. The exploratory run therefore stays exploratory.

## M8 step 3b – smoke test of `train_extra.py` passed, real exploratory run pushed (16 Nov 2026)
- **Smoke test** (`fbd-kalshi-cnn-train-extra-smoke`, `push.py --smoke`: 200 pool images, 1 seed, 1 epoch, 1 fine-tuning epoch; GPU; the old 3-channel image set was padded with two zero channels only in smoke mode). Complete, no error. Checked: pool split 180 train / 20 validation by close time; company 95 fine-tune / 32 temperature-validation / 166 test, **the 166 test events and their labels equal the headline run's** (the script asserts it); 18 models scored (6 headline-run baselines copied, 12 exploratory); `cnnx_tests.csv` 234 rows with no missing value; probabilities sum to 1; one temperature per variant, model and seed (0.44 to 1.05). The scores of the smoke run mean nothing (one epoch) and are discarded.
- **Real run pushed** (`giociara22/fbd-kalshi-cnn-train-extra`, GPU, inputs: the 5-channel image kernel output above, protocol exactly as pre-registered: all 24,154 pre-training images, last 10% by close time as validation, Adam 0.001, batch 128, patience 5, ≤ 50 epochs, 5 seeds, 3- and 5-channel variants, fine-tuning 30 epochs on the first 95 company events, temperature scaling on the last 32). Nothing about the test scores has been looked at.

## Analyst consensus as a secondary forecaster in M4 (16 Nov 2026, SECONDARY, INCOMPLETE)
Requested by the user. **File:** `data/reference/analyst_kpi_consensus.csv`, created by `tools/init_analyst_consensus.py` (rows are only ever appended): one row for each of the 50 highest-volume verification events (the first 50 rows of `events_to_verify.csv`; its last 4 rows are extra events flagged for another reason and are not included), pre-filled `event_ticker, firm, kpi, fiscal_quarter`; to be filled by hand from FactSet: `factset_item_path, snapshot_date` (last FactSet month-end before the release), `mean, n_estimates, low, high, days_before_release, notes`. **One column was added to the requested ones: `unit_multiplier`** (contract units per FactSet unit; 1000 for the Tesla row, which FactSet quotes in thousands), because the mean must be converted to the unit of the Kalshi ladder before an error is computed.
- **Test row** (supplied by the user, FactSet): Tesla 2026Q1 deliveries = `KXTESLA-26-Q1` (which is among the 50), snapshot 2026-03-31, [FactSet value removed], `days_before_release` 2. The FactSet item path was not supplied and is left empty.
- **Code:** `benchmarks.analyst_forecasts` (tested): forecaster `analysts`, `point` = mean × multiplier, rows without a mean ignored. **Look-ahead guard:** the analysts' information is the end of the snapshot date (UTC); the function raises if that is not before the release and before the crowd snapshot it is compared with, or if the file's `days_before_release` disagrees with the release date in the event table. `run_m4.py` adds the rows to `forecasts.parquet` (snapshot T-1) and writes **`reports/tables/m4_analysts.csv`**: for the main and full samples, by KPI type, mean and median absolute error of crowd and analysts, win rate (exact binomial), DM-HLN, block test, geometric mean of firm MAE ratios, median days before release and median number of estimates, with a status column "SECONDARY, INCOMPLETE: k of 50 rows filled". d = loss(crowd) − loss(analysts); tests need at least 3 events (2 blocks), otherwise NaN. The other M4 tables did not change.
- **Not like with like:** the analysts' information date is a month-end (here 2 days before the release, up to a month for other firms), the crowd's is the close before the release day; the table reports the median `days_before_release` next to every comparison. Where FactSet has no consensus for a KPI the row stays empty and the event drops out; the share filled is shown, so the comparison cannot be read as covering all events.
- **State today: 1 of 50 rows filled (the Tesla test row)**, so no test is computed. The single event: crowd absolute log error 1.4%, analysts 6.2% (crowd closer). **One event says nothing; it only shows that the pipeline runs.** Label every use "secondary" until the file is complete; whatever the final table shows is reported, including a crowd that is worse than the analysts.
