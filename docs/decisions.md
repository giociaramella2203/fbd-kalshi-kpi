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

## FactSet analyst consensus: 'analysts' forecaster in M4 and analysts' surprise in M6b-3 (16 Nov 2026, SECONDARY, PROVISIONAL)
**Source.** `data/reference/factset_kpi_consensus_raw.csv` (collected by the user: FactSet Estimate History, daily consensus, last value strictly before the release date, Bocconi academic access, collected 2026-11-16): 54 verification events, 36 with a value, 18 without (no such FactSet item: Tesla production, Meta headcount, Schwab, SoFi, Robinhood Gold, United, AmEx, First Solar, Carnival, Palantir, Philip Morris, Southwest; one with no estimates at the date). It **replaces the manual template**: `data/reference/analyst_kpi_consensus.csv` is now built from it by `tools/build_analyst_consensus.py` (the earlier Tesla test row, snapshot 31 Mar, [FactSet value removed], is gone; the row is snapshot 2026-04-01, [FactSet value removed]).
**Units** (`data/reference/factset_kpi_units.csv`, one reason per row, decided from the item name, the note and the realised scale): thousands (×1,000) for Tesla, Rivian (thousands rounded to integers: 11 and 18 thousand, up to 4.5% rounding error), Netflix net adds, Spotify subscribers, Robinhood funded accounts, DoorDash orders (note: "appear to be thousands"; [FactSet value removed] against the ladder median 953M), Airbnb nights, Match payers, Costco, Hims; millions (×1e6) for Spotify MAU, Uber trips, Lyft rides, Roblox hours; billions (×1e9) for Coinbase volume; ×1 for Carvana (**the label says millions, the values are unit counts**: [FactSet value removed] against 217,385 realised), Ferrari shipments, Boeing, CAVA and Domino's store counts, and percent KPIs (points). **Scale check** (`scale_ratio` = mean × multiplier over the realised value, or the crowd T-1 median where there is none; flag outside [0.67, 1.5]): no factor-of-10^3 error; 4 flags, none a unit error: Netflix 0.52 (a real beat: [FactSet value removed] expected, 18.9M reported; cutoff taken from the candidate release 21 Jan 2025), Cheesecake 0.45 and Canadian Tire (percent KPIs, different definition per the notes), Costco 0.56 (NOT COMPARABLE per the note). One row has no scale reference.
**Samples.** Headline = a value and no note containing NOT COMPARABLE / unreliable / ACCOUNTS / check (regex, case-insensitive): **29 of 36**; robustness = all 36; "excluded only" = the 7 others.
**Look-ahead guard** (`benchmarks.analyst_forecasts`, tested): require snapshot_date strictly before the release's ET date (raises otherwise); the FactSet date may equal the crowd snapshot's calendar date (both are the day before the release); `gap_days_vs_crowd` (crowd snapshot date minus FactSet date) and `days_before_release` are reported. **Rows of events without a release date in the event table (Boeing ×2, Canadian Tire: source TODO) are not used**, since the guard cannot be checked; with the 5 events that have no crowd density at T-1 this makes 8 of the 36 values unusable. **21 comparisons remain** (15 headline); in all of them the FactSet snapshot is one day (median; range 1 to 22 days in the file) before the release date and **the gap to the crowd snapshot date is 0 days**.
**M4 analysts vs crowd** (`reports/tables/m4_analysts.csv`, per event `m4_analysts_events.csv`; log errors; d = crowd loss − analysts loss; blocks = ISO release weeks; tests as in M4):
| sample | events / firms / weeks | mean abs. log error crowd | analysts | crowd closer | DM-HLN p | week-block p | mean d (week bootstrap 95%) |
|---|---|---|---|---|---|---|---|
| **headline** (level KPIs) | 15 / 8 / 12 | 2.1% | 5.4% | 12 of 15 (exact p 0.035) | 0.059 | 0.074 | −3.3 points (−6.6 to −0.7) |
| robustness: all available (level) | 19 / 11 / 15 | 1.9% | 8.0% | 16 of 19 (p 0.004) | 0.069 | 0.086 | −6.1 points (−14.1 to −1.4) |
| excluded only (level) | 4 / 3 / 4 | 0.9% | 17.6% | 4 of 4 (p 0.125) | 0.32 | 0.32 | – |
| percent KPIs, all available | 2 / 2 / 2 | 2.6 pts | 4.7 pts | 2 of 2 | – | – | no inference |
- Medians: 0.6% (crowd) against 3.9% (analysts) in the headline sample; geometric mean of firm MAE ratios 0.27. **Seven of the 15 headline events are Tesla deliveries** (8 firms in total); without Tesla the crowd is closer in 7 of 8 (mean error 2.2% against 3.0%), so the gap is much smaller outside Tesla.
- **Reading, hedged:** the crowd's T-1 median is closer to the realised value than the FactSet consensus one day earlier in most events (12 of 15), the week-block and Diebold–Mariano tests are borderline (p 0.06–0.09), and the sample is small, with one firm contributing half of it. It is a secondary result and does not say the crowd beats analysts in general: the KPIs covered are those FactSet has a consensus for, the realised values are Kalshi settlements (unverified), and the 15 are not a random sample.
**M6b-3 with the analysts' surprise** (`reports/tables/m6b_3_analysts.csv`, **added after the pre-registration, not pre-registered**). Analysts' surprise = good-news sign × ln(A / consensus) (percent KPIs: points / 100); the comparable crowd quantity is the same error of its T-1 median; z_pit as in M6b-3. Sample: earnings-day events with a CAR, an EPS surprise, z_pit and a usable consensus: **13 events, 9 weeks, 11 firms, only 3 with a confident day 0** (the headline-note sample has 7 events in 5 weeks, below the minimum for tests: R² only). All 13: R² of CAR[0,+1] on EPS alone 0.112, crowd z alone 0.000, crowd median error alone 0.002, **analysts' surprise alone 0.057** (slope −0.16 per log unit, wild p 0.29: negative sign, not significant), EPS + analysts 0.152, EPS + crowd z 0.123, all three 0.174; incremental R² of the analysts over EPS 0.041 (within-week permutation p 0.31), of the crowd z over EPS + analysts 0.022 (p 0.67). **Nothing is distinguishable from zero with 13 events**; the point is that the pipeline carries the analysts' surprise next to EPS and the crowd, not a finding.
**Open issues.** (1) FactSet values and units for the 18 events with no value stay empty; the 5 events without a crowd density and the 3 without a release date are not compared. (2) Netflix's cutoff comes from a candidate release; the event table's release date for it is a later filing. (3) Rivian values are rounded to integer thousands. (4) The roles of the Boeing, Rivian-rounding and "release time unknown" notes: by the user's note rule they stay in the headline sample unless they contain NOT COMPARABLE / unreliable / ACCOUNTS / check (the two Boeing rows with a release date are not usable anyway; the Rivian Aug row has no crowd density).

## M8 step 3b – scaled-up EXPLORATORY run, RESULT (16 Nov 2026, EXPLORATORY and PROVISIONAL)
Run once as pre-registered (pre-registration: the "M8 step 3b" entry above; kernel `giociara22/fbd-kalshi-cnn-train-extra` on `train_extra.py` as committed, GPU, 5 seeds, smoke test passed first). **Everything here is exploratory and sits next to the unchanged headline** (M8 steps 2–3: the CNN pre-trained on all pools and fine-tuned, log score 1.283, the worst of the models, verdict "does not work"; its numbers are the same here, copied from `cnn_predictions.csv`). The test events were seen once in the headline run and the pre-training pool contains markets that closed in the test period, so this run cannot overturn the headline. Outputs (pulled, checked, not re-run): `reports/tables/cnn/cnnx_{scores,tests,predictions,pretrain_log,samples,temperatures}.csv`, `cnnx_kernel_log.txt`.
**Checks.** No error in the kernel log; 166 company test events in every model (labels equal to the headline run's, asserted by the script); `cnnx_tests.csv` 234 rows, no missing value. Samples: pre-training 21,739 train (201 weeks) and 2,415 validation (last 10% by close time, 22 Oct to 15 Nov 2026, 4 weeks); company 95 fine-tune, 32 temperature validation, 166 test (13 weeks, 3 Aug to 13 Nov). Early stopping ended after 7 to 22 epochs. **Pre-training validation:** the 5-seed ensembles beat the class frequencies of the pool by −0.035 (3 channels; bootstrap by week −0.052 to −0.018) and −0.034 (5 channels; −0.049 to −0.017) log-score points, i.e. on their own kind of market (weather, finance, economics) the networks learn something small, over only 4 weeks. Temperatures T (above 1 = the raw network was over-confident): zero-shot 0.8–1.2, fine-tuned 0.9–2.6 (mean 1.6 and 1.4), scratch 1.4–2.7.
**Test scores on the 166 company events (log score, lower is better; positive differences = the first model is worse).**
| model | log score | Brier | RPS |
|---|---|---|---|
| baseline: class frequencies | **1.031** | 0.619 | 0.182 |
| baseline: features, logistic / gradient boosting / logistic pooled | 1.181 / 1.096 / 1.055 | 0.667 / 0.657 / 0.623 | 0.192 / 0.188 / 0.189 |
| baseline: scratch CNN, company only (headline run, 127 events) | 1.133 | 0.674 | 0.196 |
| headline CNN (pre-trained on all, fine-tuned) | 1.283 | 0.732 | 0.211 |
| **exploratory PRIMARY: 3 channels, fine-tuned + temperature scaling** | **1.097** | 0.655 | 0.193 |
| **exploratory PRIMARY: 5 channels, fine-tuned + temperature scaling** | **1.096** | 0.657 | 0.194 |
| 3 / 5 channels fine-tuned, raw | 1.198 / 1.137 | 0.700 / 0.677 | 0.204 / 0.199 |
| 3 / 5 channels zero-shot (no fine-tuning), raw | 1.027 / 1.020 | 0.616 / 0.609 | 0.181 / 0.180 |
| 3 / 5 channels scratch on the same 95 events, with temperature scaling | 1.073 / 1.092 | 0.644 / 0.657 | 0.191 / 0.194 |
**Reading rule (pre-registered): the exploratory extension "would work" only if a primary model beats the class frequencies, the feature models and the scratch CNN on the log score with a bootstrap interval excluding zero. It does not.** Primary models, difference in log score (week-block bootstrap 95% interval; DM-HLN p on week means, quoted second because it weights the 13 weeks equally and can disagree in sign with the event-weighted bootstrap):
- **against the class frequencies:** 3 channels **+0.066 (+0.009 to +0.103)**, DM p 0.91; 5 channels **+0.065 (0.000 to +0.108)**, DM p 0.95. **Both are worse**, the 3-channel interval is above zero, the 5-channel one touches it. Worse in 7 (3 ch.) and 8 (5 ch.) of 13 weeks. Brier and RPS agree in sign (3 ch.: +0.037 (+0.001 to +0.058) and +0.011 (−0.001 to +0.018)).
- **against the feature models:** logistic −0.085 (−0.249 to +0.053) and −0.085 (−0.270 to +0.064); gradient boosting +0.001 (−0.104 to +0.077) and +0.001 (−0.123 to +0.086); logistic pooled +0.042 (−0.012 to +0.113) and +0.042 (−0.028 to +0.122). No difference at the 95% level either way.
- **against the scratch CNN of the headline run (127 events, not like-for-like):** −0.037 (−0.092 to −0.002) and −0.037 (−0.109 to +0.003). **Like-for-like** (the same 95 fine-tuning events, both with temperature scaling): +0.023 (−0.027 to +0.063) and +0.004 (−0.031 to +0.034): pre-training does not help the fine-tuned network relative to training from scratch.
- **against the headline CNN:** −0.187 (−0.265 to −0.125) and −0.187 (−0.283 to −0.115), DM p 0.004 and 0.001: **the exploratory fine-tuned model is much better than the headline model**, but only because temperature scaling removes the over-confidence (raw 3 ch.: 1.198; headline 1.283); it is still worse than the class frequencies.
**5 against 3 channels** (paired, same 166 events and weeks): fine-tuned + temperature scaling −0.0002 (−0.027 to +0.022), DM p 0.70; zero-shot with temperature scaling −0.006 (−0.020 to +0.011), p 0.45. **Spread and open interest add nothing detectable.**
**Secondary, not primary: the networks without fine-tuning** are indistinguishable from the class frequencies: 3 channels −0.004 (−0.042 to +0.027), 5 channels −0.010 (−0.050 to +0.028), raw or temperature-scaled; they are 0.15 to 0.16 better than the logistic feature model (interval reaching +0.004 to +0.006) and about 0.11 better than the headline-run scratch CNN (interval below zero), but a tie with the prior is not a gain, and with the leakage caution below it is not evidence of anything. 8 exploratory models were compared with 6 baselines (multiplicity); an isolated interval near zero is not a finding.
**Leakage caution (pre-registration (b)):** 8,152 of the 24,154 pre-training images (34%) belong to markets that closed after 31 Jul 2026, the company test period. The pre-training validation set (22 Oct to 15 Nov) also lies inside it. A network could therefore have seen market-wide conditions of the test weeks; the zero-shot ties above are the models where this would show, and they do not beat the prior.
**Conclusion.** More pre-training data (24,154 images instead of 6,519), the two extra channels and temperature scaling do not change the M8 verdict: **the shape of the belief path does not help to predict on which side of the crowd's distribution the company KPI lands**, beyond the class frequencies. This agrees with M4 (the crowd is calibrated), M6 and M7. The headline stands unchanged; this is reported on the slides as one exploratory row.
**Open issues.** (1) JKX layer details unchecked (M9 list). (2) The `ZeroDivisionError` fix is confirmed (0 drops). (3) The company labels still use the snapshots from before the DraftKings / Grab overrides (3 events); `cnn_company_events.csv` was not re-exported, so headline and exploratory runs use the same labels.
**Sanity check for the human.** `cnnx_scores.csv`: `n_test` 166 in every row, class frequencies 1.031, `x_c3_fine_ts` 1.097, `x_c5_fine_ts` 1.096, `cnn_pre_all_finetuned` 1.283. In `cnnx_tests.csv`, row `x_c3_fine_ts` vs `prior_class_frequencies`, log score: mean_diff 0.0655, ci 0.0088 to 0.1034.


## Verification of the 54 events: release overrides, verified values, everything re-run (16 Nov 2026, PROVISIONAL until the spot-check)
**Input.** `reports/tables/verify/events_verified_claude.csv` (54 events: realised value, release time, source, confidence; **every row says "Claude (filings + web), spot-check pending"**) and the 54 new rows in `data/reference/release_overrides.csv` (57 rows with the 3 earlier human-checked ones). Rule applied as instructed: **high (42) and the 3 human-checked rows = verified; medium (10) and low (2) = verified-pending**, kept in a flag column. Mechanism: a `confidence` column added to the overrides (read from the note, cross-checked with the verification file); `events.py` writes `release_confidence`, `release_verified` (high / human) and `release_verified_pending` (medium / low). The manual time is used for day 0 and the snapshots in both cases; the flag says how far it can be trusted. Test added (124 tests pass).

**Realised values.** New `data/reference/realized_verified.csv` (`tools/build_realized_verified.py`). Where Kalshi has a settlement, the verified value agrees with it in all 42 comparable cases (40 within 0.5% up to a power of 1,000, 2 approximate texts within 2%: Roblox hours, First Solar MW); **no disagreement**. Where Kalshi has none, 7 high-confidence values are used as `realized` (`realized_source` = verified_fill; converted to contract units by hand and checked against the ladder scale): Ferrari shipments 3,436, Tesla 2025Q4 deliveries 418,227, Uber trips 3,643M, Lyft rides 236.9M, DoorDash orders 933M, Airbnb nights 156.2M, Match payers 13,521K. Not used (medium / low confidence or a unit decision pending): Schwab accounts, Coinbase volume 153.9bn (spot 146.4 + stablecoin trading 7.5; the contract appears to settle on this), Palantir customers, Philip Morris x2. `events.realized` = Kalshi, else the verified fill; `realized_verified` marks 42 events (high confidence, agrees or fill). M4, M6b and the analyst table use `realized`; M5 and the CNN labels still use `realized_kalshi`.

**Event table.** 338 events; 57 manual release times (45 verified, 12 pending); **12 events still have no release time** (source TODO; not among the 54). **7 events change day 0:** Boeing Q1 2026 22 Apr to 14 Apr; Boeing Q2, Boeing Q3 and Canadian Tire gain 14 Jul, 13 Oct and 13 Aug (they had none); Rivian Q2 7 Jul to 2 Jul; Schwab 22 Jul to 21 Jul (minute unknown); Netflix 2024Q4 28 Jan to 22 Jan. 6 events change session; `snap_excluded` 15 to 11; `event_study_ok` 323 to 325. **Most verified times are EDGAR acceptance times of the filing that contains the KPI (49 of 54), not wire or IR timestamps**: an acceptance after the press release would put post-release trades into M6b-2. Placeholder minutes: DraftKings 16:05, Grab, Schwab (morning, minute unknown), Boeing 11:00 (Finviz, "ET assumed").

**Re-run:** events, density, consensus, M4, M5 (tables identical), M6, M6 robustness, M7, EPS audit, M6b. **What changed against the provisional numbers (taken after the DraftKings / Grab overrides):**

- **M4 (T-1, level KPIs).** Main sample 151 to 160 events (79 firms), median absolute log error **0.89% to 0.95%** (mean 2.5%); full 228 to 239, **0.98% to 1.03%** (mean 3.3% to 3.6%); percent KPIs main 32 events, 0.77 points; full 40, 0.97 (was 0.99). The added events are those that were excluded before (resolved ladders, wrong dates) plus the 7 verified fills, so errors rise slightly. PIT: main 183 to 193 events, chi-square p 0.70 to 0.75; full 268 to 280, p 0.93 to 0.90: still calibrated. Reliability: calibration slope 1.046 (main, 1,823 strikes) and 1.037 (full, interval 1.003 to 1.068), Brier 0.086 and 0.093. Horizon (same events at T-7 / T-3 / T-1, main, 83 events): 0.92% / 0.77% / 0.82%; T-7 worse than T-1 at DM p 0.051, block p 0.56: same pattern. Benchmarks (D10): random walk 13 events in 3 firms, crowd 2.9% against 18.9%, closer in 13 of 13, DM p 0.002, block p 0.004; seasonal 11 events, 3.0% against 12.6%, DM p 0.013, block p 0.025.
- **M6 event study.** Main sample (day 0 confident = pre-open or verified) 105 to **125 signed events (44 weeks)**. Announcement CAR[0,+1] on z: **1.19% to 1.24%** (SE 0.76; cluster p 0.112, wild p 0.155 to 0.140, within-week permutation p 0.21; R2 1.5%); full unchanged 1.71% (wild p 0.088 to 0.081, n 266). **Pre-drift CAR[-10,-2]: main 1.29% to 0.65% (wild p 0.19 to 0.41); the earnings-only main estimate falls from 1.75% (p 0.041, wild 0.060) to 0.85% (p 0.24, wild 0.30): the weak pre-drift evidence of the provisional run is gone.** Post-drift main -0.11% to +0.48% (p 0.62). Standalone releases main 3.3% to 4.3% (n 23, wild p 0.16). EPS control: slope 0.42% to 0.61% on 97 events (was 79). Checks: placebo [-30,-20] main -0.51% to +0.38% (p 0.55); [-1,+1] 1.57% (wild p 0.050); **quarter-shifted placebo, main: 0.92% (within-week permutation p 0.045) to 0.29% (p 0.48): the earlier doubt about the main-sample slope is gone**; BMP main t 1.88 to **2.42 (p 0.017)** on 105 firm-days, full t 3.45; |CAR| on implied dispersion, standalone main 3.1 to 3.9 points (wild p 0.057 to 0.020). Crowd revision T-7 to T-1: still nothing (main CAR[-7,-1] -0.1%, p 0.70; pre-drift +0.15%, p 0.70).
- **M7 trading rule (pre-specified, unchanged).** Main 85 to 104 trades (60 firms, 45 weeks): hit rate 47% to 46% (36 to 56%), gross **+0.19% to -0.17%** (-1.42 to +1.27%), net -0.57% to **-0.97%** (-2.25 to +0.50%), placebo percentile 52 to 37; full 218 trades, gross -0.02%, net -0.87%. **Verdict unchanged: not profitable.**
- **M6b-1 (H1, accuracy and volume).** Headline regression, level KPIs, main (160 events): -0.84 to **-0.80** per log unit (SE 0.32; wild p 0.015; within-week permutation p 0.059); **full: -0.65 (wild p 0.015) to -0.47 (SE 0.35, wild p 0.154)**. The pre-registered rule (negative in main with wild p < 0.05 and the same sign in full) is **still formally met, but the full-sample estimate is no longer significant**; winsorised at the 95th percentile -0.36 in both samples (wild p 0.031 and 0.027). Medians by tercile 0.95 / 0.82 / 0.96%, means 5.3 / 2.3 / 1.55%: same pattern (fewer large misses, not a sharper median); calibration SD of z 1.02 (main) and 0.99 (full).
- **M6b-2 (final hours), now computed.** Verified (high / human) release times: **37 events in 20 weeks (main), 43 in 22 (full)**; verified-pending (6 events, 5 weeks) and `snap_looks_resolved` (1 and 3 events) are in separate rows, descriptive only. Mean absolute log error of the implied median (main, level, 33 events): 1.72% at release - 24 h, 1.96% at - 6 h, 2.47% at - 1 h, 2.12% at the last candle. **Share of the T-24 h error closed by the last candle: -23% (week-block bootstrap -96% to +13%)**; the median event closes 0%. Movement towards the realised value, final 24 h minus the same window one week earlier: mean D **-0.0029** (SE 0.0033, wild p 0.46; share of events with D > 0: 49%, exact p 1.0), full -0.0023 (wild p 0.76); last 6 h -0.0019 (p 0.61); last 1 h +0.0028 (wild p 0.26; 62% of events positive, p 0.23). **H2 is not supported: no evidence that the crowd's median moves towards the outcome in the final hours.** Caveat: release times are mostly filing acceptance times, so the windows may be shifted by minutes to hours.
- **M6b-3 (economic size).** Main 79 to 97 events (34 weeks): R2 of CAR[0,+1] on EPS alone **0.067 to 0.037**, crowd z alone 0.007, both 0.041, increment **0.004** (bootstrap 0.000 to 0.043; within-week permutation p 0.51); full 217 to 223: 0.002, 0.031, 0.032, increment **0.030** (0.000 to 0.090), permutation p 0.003, wild p of the crowd slope 0.15. Yahoo alignment flags 10 of 270. Verdict unchanged (no increment in main; a Gomez-Cram-sized one in full with a weak cluster-bootstrap p); the EPS-alone R2 is now close to their 0.036. With the analysts' surprise (19 events in 11 weeks, 17 with a confident day 0): R2 analysts alone 0.003, crowd median error 0.074, EPS 0.118; increments about 0.01 (permutation p 0.7); nothing distinguishable from zero.
- **Analysts vs crowd (M4 table; 33 evaluable comparisons, 27 headline; was 21 and 15).** Headline, crowd main sample: 24 level events (14 firms, 16 weeks), mean absolute log error crowd 1.8% against 4.5%, crowd closer in 18 of 24 (exact p 0.023), DM-HLN p 0.017, week-block p 0.020, mean difference -2.7 points (-5.3 to -0.8). **But this includes the three Boeing events, whose FactSet snapshot is the quarter end, 12 to 13 days before the crowd's (the note rule does not exclude them), and Canadian Tire (40 days, percent).** Restricted to a FactSet snapshot within 1 day of the crowd's (new rows): crowd main sample 21 events, 1.9% against 4.4%, closer in 15 of 21 (p 0.078), DM p 0.048, week-block p 0.051, difference -2.5 points (-5.6 to -0.5); **with all crowd densities 23 events, 5.8% against 7.4%, closer in 15 of 23 (p 0.21), DM p 0.23, week-block p 0.34, interval -4.2 to +0.9.** Eight of the 21 are Tesla; without Tesla (13 events) the crowd is closer in 9 and the error is 2.0% against 2.4%. **The earlier reading stands but is weaker: the crowd's median is usually closer than a one-day-old consensus, with p-values around 0.05, and not distinguishable from the analysts when poorly traded ladders are included.** Robustness (all available, crowd main sample): 28 level events, closer in 22 (p 0.004), DM p 0.040.

**Open issues.** (1) All verification rows are "spot-check pending": a human should re-read the 54 rows, in particular the 12 pending ones and the placeholder minutes. (2) 12 events have no release time (not in the 54). (3) Seven realised values come from the verification, not from Kalshi. (4) M6b-2 uses filing acceptance times. (5) `events_to_verify.csv` is overwritten without its `cand_*` columns by every events rebuild; it was restored from git each time.


## M9 – referee review, fixes and slide material (16 Nov 2026)
**Review:** `docs/review_m9.md` (problems by severity with file and line). Three critical problems, all fixed here; 14 important and 10 minor ones are listed there and not fixed.

**Critical 1: look-ahead through release dates taken from a later filing (found in the review).** `pick_filing` can date an event by a 10-Q / 10-K or by a filing days after the earnings release; the "T-1" snapshot is then after the true release. Evidence: `KXLOW-26AUGTXN` (10-Q of 27 Aug, sibling event dated 19 Aug) had 93% of the mass in one bin and an error of 0.0003. **Fix:** `events.suspect_release` (tested): release from a 10-Q / 10-K, or an earnings-day event dated more than one day after the earliest earnings-day event of the same firm and fiscal period, is `release_suspect`, added to `snap_excluded` and dropped from `event_study_ok`; manual times are exempt. Four events: `KXLOW-26AUGTXN`, `KXPALANTIR-26Q4`, `KXPATH-26SEPCUST1M`, `KXSBUXA-26NOVHEAD`. *Why by exclusion:* the true release time is not known without a human check; excluding is the rule-2 default. This is a correction made after seeing results and is labelled so.
- **Effect:** main samples unchanged. Full samples: M4 level KPIs 239 to 237 events (median 1.03% unchanged); event study 266 to 265 (slope 1.71% to 1.72%, wild p 0.081 to 0.082); M7 103 trades main (was 104), net -0.99% (was -0.97%), 216 full; M6b-1 full-sample volume coefficient -0.47 to -0.45 (wild p 0.15 to 0.17), main unchanged (-0.80, p 0.015). `snap_excluded` 11 to 15, `event_study_ok` 325 to 321. Every M4, M6, M7 and M6b table was re-run; the numbers in the entry above this one are superseded where they differ, and the final ones are in `reports/slides_material/results_summary.md`.
- Checks that came out clean: no candle after a snapshot is read; the 10 markets that closed before their snapshot closed on schedule before the release; every realised value lies inside its settlement bracket; near-resolved ladders (22 events with 85% of the mass in one bin) have larger errors than the rest, not smaller.

**Critical 2: outputs said "human-verified".** The column is now `value_checked_spotcheck_pending` and the figure titles say "54 events checked against filings (spot-check pending)": the checker was Claude and the human spot-check has not been done.

**Critical 3: the events rebuild dropped the `cand_*` columns of `events_to_verify.csv`.** `write_verification_file` now keeps columns it does not generate (tested). The committed 54-row file is kept.

**Also changed:** `m4_crowd_accuracy.csv` has `n_median_outside_ladder` (26 of 237 full-sample level events have a censored median; none in the main sample); all figure scripts save at 300 dpi; 126 tests pass.

**Still unverified (review I9):** the Jiang-Kelly-Xiu layer details. The paper could not be read from five public addresses on 16 Nov (404 / 403). Slides say "a small CNN in the style of JKX"; our network is not a replication. Corwin-Schultz and the Kolari-Pynnonen adjustment are also unchecked against the papers. (Review I10, CNN images not rebuilt after the date corrections, was resolved on 17 Nov: see the last M8 entry.)

**Slide material:** `reports/slides_material/`: `outline.md` (12 slides: message as title, one figure or table, 2-3 numbers, speaker note; backup slides), `figures/` (12 figures; 11 at 300 dpi, `cnn_gradcam.png` at 140 dpi from the kernel; two new ones drawn by `tools/make_slide_figures.py` from the tables), `results_summary.md` (every headline number with its source file and row), `qa.md` (15 questions with answers).

**Sanity check for the human.** `results_summary.md`, first accuracy row: 0.95% on 160 events, and the same in `m4_crowd_accuracy.csv` (main, T-1, level). In `data/interim/events.parquet`, `release_suspect` is True for exactly four events.


## M8 step 3b – re-run on corrected company images (17 Nov 2026, closes review I10; EXPLORATORY / PROVISIONAL)
Both runs (headline `train.py`, exploratory `train_extra.py`, kernel `giociara22/fbd-kalshi-cnn-train-extra`, pulled with `kaggle kernels output`) were repeated on company images rebuilt after the release-date overrides; protocol, pools and seeds unchanged, nothing tuned. Company split now 131 train (99 fine-tune + 32 temperature) / 166 test (13 weeks, same test events). The 3 DraftKings / Grab label snapshots are the only open point left from the earlier entry. Pre-training validation: 3 channels −0.035 (−0.051 to −0.017), 5 channels −0.033 (−0.049 to −0.017) against the pool's class frequencies.

**Log score on the 166 test events, old -> new (lower is better).**
| model | old | new |
|---|---|---|
| class frequencies | 1.031 | **1.016** |
| features: logistic / gbm / pooled | 1.181 / 1.096 / 1.055 | 1.171 / 1.070 / 1.048 |
| scratch CNN, company only | 1.133 | 1.250 |
| **headline CNN** (pre-trained on all, fine-tuned) | 1.283 | **1.223** |
| exploratory primary, 3 ch. fine-tuned + temp. scaling | 1.097 | **1.062** |
| exploratory primary, 5 ch. fine-tuned + temp. scaling | 1.096 | **1.071** |
| exploratory 3 / 5 ch. zero-shot, temp. scaling | 1.027 / 1.021 | 1.019 / 1.011 |

**Reading rule (unchanged): a primary model must beat class frequencies, feature models and scratch CNN with a bootstrap interval excluding zero. It does not.** Differences in log score (week-block bootstrap 95%; DM-HLN p):
- **Headline vs class frequencies:** +0.206 (+0.099 to +0.302), p 0.057 (old +0.252, +0.167 to +0.329, p 0.042). Still worse; the bootstrap interval excludes zero, the weekly DM test is now borderline.
- **Exploratory primaries vs class frequencies:** 3 ch. +0.046 (−0.011 to +0.086), p 0.85; 5 ch. +0.054 (−0.002 to +0.094), p 0.97. **Changed: the intervals now include zero (before +0.009 to +0.103 and 0.000 to +0.108).** The point estimates are still worse than the prior, so the statement is "no better than the class frequencies", no longer "worse". Zero-shot: +0.002 (−0.030 to +0.033) and −0.005 (−0.036 to +0.028): ties.
- **vs feature models (3 ch.):** logistic −0.109 (−0.301 to +0.068), gbm −0.008 (−0.135 to +0.091), pooled +0.014 (−0.051 to +0.090): no difference.
- **vs the scratch CNN of the headline run (not like-for-like; it is now 1.250):** −0.187 (−0.322 to −0.030) and −0.179 (−0.313 to −0.022). **Like-for-like** (same 99 events, both temperature-scaled): +0.003 (−0.017 to +0.014) and −0.004 (−0.030 to +0.014): pre-training adds nothing.
- **vs headline CNN:** −0.161 (−0.283 to −0.032), p 0.017, and −0.152 (−0.274 to −0.024), p 0.026: better, mainly because temperature scaling removes over-confidence (raw: 1.184 and 1.154).
- **5 vs 3 channels:** fine-tuned +0.009 (−0.0004 to +0.019), p 0.45; zero-shot −0.007 (−0.016 to +0.005), p 0.91. Spread and open interest add nothing.

**What changed and what did not.** Scores moved by 0.01 to 0.12 (the scratch CNN most, +0.12: 127 -> 131 training events and different images, a single small network, so noisy). The headline CNN is no longer the worst model (the scratch CNN is), and the exploratory intervals now straddle zero. **The verdict is unchanged: no CNN beats the class frequencies; the shape of the belief path adds nothing beyond the final distribution.** The leakage caution (34% of pre-training images from the test period) stands, so the exploratory rows stay exploratory. Slides updated: outline row 11, results_summary, qa, `slide_cnn_scores.png` regenerated.

**Sanity check for the human.** `cnnx_scores.csv`: `prior_class_frequencies` 1.0163, `cnn_pre_all_finetuned` 1.2228, `x_c3_fine_ts` 1.0621, `x_c5_fine_ts` 1.0707. In `cnn_tests.csv`, `cnn_pre_all_finetuned` vs `prior_class_frequencies`, log score: mean_diff 0.2064, ci 0.0985 to 0.3021.

## M8 step 3b – DraftKings / Grab label snapshots: already rebuilt; test set and labels did move (17 Nov 2026, correction of the entries above)
**Nothing needed rebuilding.** The open point "the company labels still use the snapshots from before the DraftKings / Grab overrides" was stale: `cnn_company_events.csv` was re-exported at 18:09 on 16 Nov from the event table that holds the overrides, and the `fbd-kalshi-cnn-images` kernel (run 18:09) embedded that file. Checked on 17 Nov: all 311 snapshots in the CSV equal `snap_headline_ts` in `events.parquet`; DraftKings margin and users 2026-11-04 21:00 UTC (release 5 Nov 16:05 ET placeholder), Grab 2026-10-30 20:00 UTC (release 2 Nov 17:15 ET). Both re-scored runs (headline and exploratory) therefore already use the corrected snapshots, so there is nothing to re-run.
**But "nothing moves" is false, and so is the earlier statement that the 166 test events and labels are the same as before.** Comparing the committed predictions before and after the 16-17 Nov re-run:
- **Labels:** DraftKings margin 1 -> 0 (u 0.256 -> 0.170); Grab 2 -> 1 (u 0.763 -> 0.737); DraftKings users stays 1 (u 0.710 -> 0.680). These are the three override events.
- **Test set:** two events left (`KXLOW-26AUGTXN`, `KXSBUXA-26NOVHEAD`: now `snap_excluded`, their release dates come from a later 10-Q / 10-K, M9 critical 1) and two entered (`KXBA-26OCTDELIV`, `KXCTCQ-26AUGCOMP`: manual release times from the 54-event verification). n stays 166, 164 events are common.
- **Effect of these 5 events on the scores** (log score, all 166 -> the other 161): class frequencies 1.016 -> 1.024; headline CNN 1.223 -> 1.223; exploratory 3 / 5 channels 1.062 -> 1.061, 1.071 -> 1.070. The ordering is the same and no model overtakes the class frequencies. Not re-tested with intervals (no new run was made).
**Consequence for the comparison in the previous entry:** the "old -> new" score changes mix three causes: the rebuilt images (I10), the 3 relabelled override events, and the 2 swapped test events. They are not separable without re-running the old code on the new events; the five events account for at most 0.008 of the score of any model shown. The verdict is unchanged. Open point 3 of the earlier entry is closed.

## 17 Nov 2026 – credibility checks (Claude, from public sources; spot-check pending)
- **Four wrong day 0s fixed (review I2).** Five rows appended to `data/reference/release_overrides.csv`:
  `KXSCHW-26OCTACCTS` (released 15 Oct before the open, not 16 Oct), `KXSE-26AUGQPU` (11 Aug pre-market),
  `KXSE-26NOVGMV` and `KXSE-26NOVQPU` (10 Nov pre-market), `KXSPOTIFYSUBS-25-Q2` (29 Jul 2025 pre-market;
  minute is a placeholder). In each case the EDGAR filing was a later 6-K / 8-K. All five agree with
  `likely_day0_by_volume` where it exists. Post-hoc data corrections, labelled as such; all are full-sample
  events. Needs a re-run of M4, M6, M7, M6b (no code change).
- **Coinbase Q1 2026 (`KXCOINBASE-26MAYVOL`, review I4a): not a definition problem.** Kalshi settled at 202bn,
  equal to crypto spot (192.5) + stablecoin trading (9.8) = 202.3, consistent with the Q4'25 settlement.
  The 17% "miss" comes from the T-1 ladder itself: last trades of 0.65 at 200bn and 0.37 at 205bn (a median
  near 203bn, i.e. right) but 0.58 at 210bn, 0.46 at 220bn and **0.94 at 230bn**, then 0.04 from 250bn.
  The monotone repair keeps the 0.94 and moves the median to 240bn (isotonic 233, parametric 222). At T-3
  the median was 202.5bn. So it is an incoherent ladder (stray last trades), not a definition break. **Kept
  in the sample** (removing it now would be a post-hoc choice); worth one sentence in the Q&A as an example
  of what the median rule cannot repair. Across all events the DKW and bid/ask-mid medians differ by more
  than 5% in 12 of 271.
- **Gómez-Cram, Guo, Jensen & Kung numbers re-read (review I8).** "Financial Prediction Markets: A New
  Measure of Earnings Expectations", version of 7 Mar 2026 (first version 10 Dec 2025), Table 3, p. 14:
  R² of the announcement return on the analyst SUE alone **0.036**, with the prediction-market surprise
  added **0.058**; plain R², not adjusted. Our quoted numbers are correct. Source:
  https://www.hhs.se/contentassets/fa9e2f0927584e4c8ba7b098a98ccf2a/financial_prediction_markets.pdf
- Pre-registration for the four additions: `docs/preregistration_17nov.md` (to be committed and tagged
  `frozen-2026-11-17` before any of its data is collected).

## 17 Nov 2026 – A1 / A2 data collected (FactSet, Claude; after tag `frozen-2026-11-17`)
Collected after the pre-registration commit `9095c27` (tag `frozen-2026-11-17`), as written in
`docs/preregistration_17nov.md`. Nothing has been computed on these data.
- **KPI consensus (A1).** 232 rows appended to `data/reference/factset_kpi_consensus_raw.csv` (now 286): one
  for every event with a crowd density at T-1, a realised value and a release date, not `snap_excluded` or
  `release_suspect`, and not in the 16 Nov file. **131 with a value**; 10 with a matching item but no estimate
  at the date; 91 with no FactSet item matching the contract (e.g. headcounts, Robinhood Gold, Tesla
  production, Southwest fares, Marriott rooms, customers above an ARR threshold). Item chosen from the
  FactSet item list of each firm by matching the contract rules text; period = the latest FactSet fiscal
  period that ends before the release date; value = last daily mean strictly before the release's ET date
  (Estimate History table, the same data as the report page). Rows whose FactSet definition may differ are
  noted "NOT COMPARABLE" (Coinbase Q1'26 volume, Etsy GMS) or "check definition" (generic "Nb of
  Subscribers" items for Klarna, Clear, SoFi, Nu, SpaceX; Lululemon "Domestic" vs Americas; Petrobras
  production with one estimate), so the existing note rule keeps them out of the headline. Three
  fiscal-year events use the annual consensus (Affirm GMV, Starbucks stores; Starbucks annual comparable
  transactions has none). Unit multipliers for the 131 rows appended to `factset_kpi_units.csv` (power of
  1,000 matching the realised scale, as for the first batch; FactSet's AUTO display units differ from the
  label for Coinbase MTU and Carvana units). `tools/build_analyst_consensus.py` runs: 167 rows with a value,
  154 in the headline-by-note sample. **Disclosure:** the target list I worked from printed the realised
  values next to each event; the item choice was made from the contract wording and the FactSet item
  labels only.
- **EPS consensus (A2).** New `data/reference/factset_eps_consensus_raw.csv`: 282 earnings-day events with
  `event_study_ok` (245 firm-days, 117 firms). FactSet EPS daily mean (street basis) strictly before the
  release date (snapshot 1 day before in the median, at most 4 calendar days over weekends), with n, low,
  high, SD, and the FactSet actual on the consensus basis. 10 events have no actual (Carvana x2, Grindr,
  Klarna Q1, MercadoLibre Q3, Nu x2, Shopify Q2); 25 events are noted "check actual basis" (actual far
  outside the consensus range, e.g. Meta Q3'25 1.05 against 6.72, Alphabet and Amazon Q2'26), which points
  to one-off or GAAP items; they stay in the file and are reported as a robustness row.
- **Human spot-check (pre-registered):** 10 random new KPI rows (seed 20598) in
  `reports/tables/verify/factset_batch2_spotcheck.csv`.
- Next: Prompt 2 (code), then Prompt 4 (run A1 / A2 as pre-registered).

## Re-run after the 17 Nov day-0 corrections (17 Nov 2026; commit after tag `frozen-2026-11-17`)
**Step 1.** Pre-registration, prompts file, decisions entry and the five overrides committed as `9095c27`; annotated tag `frozen-2026-11-17` created 2026-11-17 10:45 +0100 and pushed. `docs/preregistration_17nov.md` is not edited.
**Step 2.** `python -m kpi.events` (338 events) compared with the previous table: **exactly five events differ, nothing else**: `KXSCHW-26OCTACCTS` day 0 16 -> 15 Oct 2026; `KXSE-26AUGQPU` 12 -> 11 Aug 2026 (also leaves `snap_excluded`); `KXSE-26NOVGMV` and `KXSE-26NOVQPU` 11 -> 10 Nov 2026; `KXSPOTIFYSUBS-25-Q2` 30 -> 29 Jul 2025. Then density, `run_m4`, `run_m6`, `run_m6_robustness`, `run_m7`, `audit_eps_alignment`, `run_m6b` (unchanged scripts); `events_to_verify.csv` restored from git (the rebuild strips its `cand_*` columns); 128 tests pass. The FactSet batch added to `data/reference` by another process at 10:58 was **not** used by these tables (`m4_analysts.csv`, `m6b_3_analysts.csv` identical to the committed ones) and is left uncommitted here.
**Old -> new, headline numbers** (all results are 'main' unless stated):
| number | old | new |
|---|---|---|
| events with a T-1 distribution / main sample | 304 / 210 | 305 / 211 (193 with a realised value, unchanged) |
| M4 median abs. error, PIT chi-square p, calibration slope | 0.95% (160 events); 0.745 main, 0.894 full; 1.046 (1.012 to 1.079) | unchanged (accuracy and PIT tables identical); slope 1.046 (1.012 to 1.077), 1,832 strikes in 208 events (was 1,823 in 207) |
| M6 CAR[0,+1] per unit of surprise, main | 1.24%, 125 events, SE 0.76, cluster p 0.112, wild p 0.140 | **1.33%, 128 events**, SE 0.76, cluster p 0.089, wild p 0.119 |
| same, full | 1.72%, wild p 0.082 | 1.73%, wild p 0.081 (265 events, unchanged) |
| pre-drift CAR[-10,-2] / post-drift CAR[+2,+20] | 0.65% (wild p 0.41) / 0.48% (p 0.62) | **0.42% (wild p 0.57)** / 0.48% (p 0.62) |
| placebo [-30,-20]; quarter-shifted placebo | 0.38% (p 0.55); 0.29% (wild p 0.71) | 0.44% (p 0.49); 0.39% (p 0.61) |
| mean signed CAR[0,+1], BMP t / KP t (main; full) | 2.4%, 2.42 / 2.44, 105 firm-days; full 2.6%, 3.45 / 3.48 | 2.4%, 2.37 / 2.39, 107 firm-days; full 2.5%, 3.39 / 3.42 |
| leave-one-firm-out slope range, main | 1.0 to 1.5% | 1.1 to 1.6% |
| |CAR| on implied dispersion, main (wild p) | -0.17 points, 0.61 | -0.14 points, 0.67 |
| crowd's last-week revision -> CAR[-7,-1], wild p | 0.71 | 0.76 |
| M7 trades / hit rate / gross / net / placebo percentile | 103 / 46% (36 to 56) / -0.19% / -1.06% (-2.36 to +0.40) / 37 | **107 / 48% (38 to 58) / +0.09% (-1.21 to +1.57) / -0.77% (-2.07 to +0.73) / 49**; full 217 trades, net -0.94% |
| M6b-1, M6b-2 headline rows | unchanged | unchanged; only the 'verified_pending' full row grows from 6 to 9 events |
| M6b-3 R2 of CAR on EPS alone / + crowd / increment (main, perm. p) | 0.037 / 0.041 / 0.004 (0.51), 97 events | 0.041 / 0.046 / 0.005 (0.50), 100 events; full 0.002 / 0.032 / 0.030 (0.003), 223 events |
**Reading.** Nothing changes qualitatively; the five events enter or move inside the main event-study sample (125 -> 128 signed events). Two points of presentation: (1) the trading rule's **gross** return is now slightly positive (+0.09%, interval around zero) and net still negative with an interval that includes zero (-0.77%), so the sentence 'loses money after costs' is a point estimate, not a significant result (outline slide 10 and Q&A updated); (2) the main-sample pre-drift estimate falls further (0.42%, wild p 0.57). Slides: `results_summary.md`, `outline.md`, `qa.md` updated; figures `m4_reliability.png`, `m6_car_on_surprise.png`, `m6b3_r2.png` regenerated by the scripts.
**Sanity check for the human.** `m6_regressions.csv`, first row: n 128, beta 0.0133. `m7_rule_report.csv`, main: n_trades 107, mean_net -0.0077.

## 17 Nov 2026 – Code for the pre-registered additions A1-A4 (Prompt 2; nothing run on the new data)
**Order.** First the data collected after the tag were committed on their own (`fba7a1c`, "A1/A2 FactSet data collected after tag frozen-2026-11-17"). Then the code below. **No existing function in `src/` was changed** (`git diff frozen-2026-11-17 -- src/` shows only the new module `src/kpi/prereg.py`). Nothing was computed on the 17 Nov FactSet rows or on any new Kalshi download.
- **New module `src/kpi/prereg.py`** (tests in `tests/test_prereg.py`, written first): `a1_verdict` (the pre-registered decision rule), `a1_row` (headline quantities; tests and verdict only with >= 10 events in >= 5 weeks), `firm_vote` (mean d within firm, exact two-sided sign test across firms), `factset_eps` (A2 surprise with the look-ahead guard), `after_cutoff` and `oos_summary` (A3), `pick_live_market` (A4 rule).
- **A1.** `data/reference/factset_batch1_events.txt`: the 54 event tickers of `factset_kpi_consensus_raw.csv` at commit `2f99d89`. `tools/run_m4.py` appends six rows to `m4_analysts.csv` **after** the existing rows (which are unchanged): "A1 HEADLINE" (level KPIs, crowd main sample, FactSet within 1 day, note rule: the existing headline definition), robustness 1 new events only, 2 one vote per firm, 3 without Tesla, 4a all crowd densities, 4b percent KPIs; `verdict` column; the script prints the headline verdict. `tools/build_analyst_consensus.py` needed no change (it already handles any number of appended rows: the units table must cover exactly the rows with a value). **Check on the 16 Nov data only** (the committed 16 Nov `analyst_kpi_consensus.csv` restored for the run, then put back): the A1 headline row gives 21 events, 13 firms, 14 weeks, crowd closer in 15 of 21 (p 0.078), DM-HLN p 0.048, week-block p 0.051, i.e. exactly the numbers quoted in the pre-registration, verdict "no detectable difference"; the 13 existing rows are identical to the committed ones. The table was then restored; the A1 rows on the new data are Prompt 4.
- **A2.** `tools/build_eps_factset.py` -> `data/reference/eps_factset.csv` (surprise per share = FactSet actual - consensus mean; the guard raises if a consensus date is not strictly before the release's ET date; events without a release time are dropped; rows noted "check actual basis" are flagged). `run_m6.py --eps-main factset` and `run_m6b.py --eps-main factset`: FactSet is the main EPS surprise (scaled by the close of day -1 and winsorised 1/99, exactly as Yahoo); robustness rows: FactSet without "check actual basis" rows, and Yahoo. **Without the flag both scripts write exactly the committed tables** (re-run on 17 Nov: `m6_regressions.csv`, `m6b_3_r2.csv`, `m6b_3_analysts.csv` unchanged); `eventstudy.parquet` gains the columns `eps_surprise_yahoo`, `eps_surprise_factset`, `eps_factset_check_basis`. Plumbing check of the flag with a **synthetic** `eps_factset.csv` (random numbers, then deleted; not the FactSet file): both scripts run; `m6_regressions.csv` gets the FactSet F10 rows and the robustness rows, `m6b_3_r2.csv` the FactSet rows and the robustness rows, and the Yahoo robustness rows reproduce the committed Yahoo samples (F10 main 100 events, beta 0.0071; M6b-3 main 100, full 223 events). All tables and `eventstudy.parquet` were then restored to the committed (Yahoo) state. The first attempt of this check was stopped by the system for low memory and run again.
- **A3.** (a) Downloader mode `company_new` (`push.py company_new 2026-11-17` -> kernel `fbd-kalshi-company-new`): as `company`, only events whose last market closes on or after the date; same files and columns. (b) `tools/run_oos.py`: event rows built by the frozen `kpi.events` functions in the order of `build_events` (which cannot read another folder), densities by the frozen `build_density`, errors and PIT as `run_m4.py`; sample = M4 main sample (level KPIs, not snap_excluded, realised Kalshi value, DKW T-1 density with quality_ok); only releases strictly after 2026-11-17 18:00 ET; one output file with a summary row (A3 quantities, verdict "consistent with 0.95%" if 0.95% is inside the week-block bootstrap 95% interval of the median), one row per event (error, PIT, inside the central 80%) and the skipped events with the frozen rule that dropped them. Fewer than 10 events **or 5 weeks**: descriptive only (the pre-registration's common conventions; A3 itself names only the 10 events). **Reproduction check** on the in-sample download with a fake cutoff of 2026-11-03 18:00: 16 events, the same 16 as the M4 main sample after that time, **absolute errors and PIT values identical to M4 (maximum difference 0.0)**. Runbook for the dry run (about 26 Nov, `reports/tables/oos_dryrun.csv` only, labelled "DRY RUN, NOT THE RESULT") and the final run (3-4 Dec): `docs/oos_runbook.md`.
- **A4.** (a) Downloader mode `company_open` (`push.py company_open` -> `fbd-kalshi-company-open`): open company ladders, every strike with last trade, bid, ask, volume, open interest, close time and `snapshot_utc`, plus hourly candles up to the snapshot, and `snapshot.json`. (b) `tools/live_forecast.py`: picks the market by the rule (open ladder with the highest volume among those closing after 11 Dec 2026, the proxy for a release after that date), computes the density with the frozen `density_rows` and writes `reports/live_forecast/<event>_<snapshot>.json` (median, q10, q90, P(above each strike), snapshot time, volume), the raw snapshot and a figure. **Not run.** Plumbing check on a fake "open" ladder made from an old event (KXTESLAPROD-26-Q1 at its T-1 time, written to the scratch folder): median 406,111, q10 385,000, q90 417,222, identical to `density.parquet`.
- **Open points.** (1) The A4 rule uses the markets' close time as the proxy for "release expected after 11 Dec": Kalshi KPI markets close at or shortly after the release, so the two agree for the expected Tesla Q4 deliveries market; check the chosen market by hand before publishing. (2) New firms in the OOS download need a `firm_map.csv` row (a data entry, logged), otherwise they are listed as skipped. (3) `pytest -q`: 141 passed.
**Sanity check for the human.** `git diff frozen-2026-11-17 -- src/`: only `src/kpi/prereg.py` is new. `python tools/run_oos.py --raw data/raw/kalshi/company --cutoff "2026-11-03 18:00" --out <scratch>.csv --check-m4` prints "max |abs_err - M4|: 0.0".

## 17 Nov 2026 – A3 and A4 reporting rules fixed before any out-of-sample data exists (user decision)
Written before any new Kalshi download exists; supersedes the "fewer than 10 events: descriptive only" wording of the code entry above.
1. **A3 follows the common rule of `docs/preregistration_17nov.md`: a verdict needs at least 10 events AND 5 ISO weeks.** The window 17 Nov - 4 Dec 2026 spans at most 3 ISO weeks, so A3 is reported as **descriptive only, with no verdict**: n events / firms / weeks, median and mean absolute log error with the week-block bootstrap 95% interval of the median, the share of realised values inside the central 80% interval (expected 80%) and the PIT values. `tools/run_oos.py` (through `kpi.prereg.oos_summary`) now prints "descriptive (fewer than 5 weeks)" in the verdict field instead of "consistent / not consistent with 0.95%" when there are fewer than 5 weeks (the interval is still computed); with fewer than 10 events it prints "descriptive (fewer than 10 events)" and no interval. Tests updated; `docs/oos_runbook.md` updated.
2. **A4: the market is the one the pre-registered rule picks** (open ladder with the highest Kalshi volume among those closing after 11 Dec 2026). If it is not Tesla Q4 deliveries, Tesla may be shown next to it, labelled **"not pre-registered, illustration"**. `tools/live_forecast.py` implements it: the rule's pick is always computed; `--event <ticker>` for any other market writes `<event>_<snapshot>_illustration.*` with that label in the JSON (`label`, `rule_pick`) and in the figure title; the rule's own pick is labelled "pre-registered market (A4 rule)". Checked on fake snapshots made from an old event (both labels).
3. **In the FINAL A3 run, firms missing from `data/reference/firm_map.csv` are added by hand before scoring (stock ticker and KPI name only, with no error or result looked at), and listed in the decisions entry of that run** (the dry run only reports them as `skipped` rows). Runbook updated.

## 17 Nov 2026 – Packaging (Prompt 3): README, `reproduce_all.py`, walkthrough notebook
- **`README.md`** rewritten for a grader with 10 minutes: question in two sentences, headline table (numbers copied from `reports/slides_material/results_summary.md`, each with its source file), how to reproduce, repository map, pre-registrations and the frozen tag, known limitations (from `docs/review_m9.md`; I2's four day-0 errors and I10 are described as corrected). The analyst row is the 16 Nov batch (21 events); A1/A2 on the larger FactSet file are stated as pending.
- **`tools/reproduce_all.py`** (test: `tests/test_reproduce_all.py`): runs the existing scripts in the order realised-verified -> events -> density -> examples -> consensus -> M4 -> M5 -> M6 -> M6 robustness -> M7 -> EPS audit -> M6b -> slide figures (`--eps factset` adds the A2 steps; `--with-downloads` the free non-Kalshi downloads; `--dry-run`, `--only`, `--from`). It stops if `data/raw/kalshi/company` is missing (Kaggle) and restores the committed `events_to_verify.csv` after the event rebuild (review C3). **Checked:** dry run lists all steps, and `--only m7` re-ran the real script through the wrapper and left `reports/` identical to the commit. **Not run end to end** on purpose: the re-run reads the current `data/reference` files (286-row FactSet KPI file), so `m4_analysts.csv` and `m6b_3_analysts.csv` would change; that is the pre-registered A1 re-run (Prompt 4), not part of packaging.
- **`notebooks/walkthrough.ipynb`**: 30 cells, executed, 2.7 MB; every code cell only reads existing CSVs / PNGs (no estimation). Checked against the tables it displays.
- **Sanity check for the human.** `python tools/reproduce_all.py --dry-run` prints 13 local steps (19 with `--with-downloads`); the README headline table matches `results_summary.md` row by row. Full `pytest -q`: 144 passed (111 s).

## 17 Nov 2026 – A1 and A2 RESULT (pre-registered in `docs/preregistration_17nov.md`, tag `frozen-2026-11-17`; SECONDARY, PROVISIONAL until the spot-check)
**Run, exactly as pre-registered.** `tools/build_analyst_consensus.py` (286 rows, 167 with a value, 154 in the headline sample by the note rule; the rebuilt file is identical to the committed one), `tools/build_eps_factset.py` (282 rows, all with a release time, 272 with a surprise, 25 flagged "check actual basis", 0 release-date disagreements; **the look-ahead guard passed on every row**), then `tools/run_m4.py`, `tools/run_m6.py --eps-main factset`, `tools/run_m6b.py --eps-main factset`, `tools/make_slide_figures.py`. No code of the estimation changed. **The human spot-check of 10 random new FactSet rows (`reports/tables/verify/factset_batch2_spotcheck.csv`) has not been done**: every number below is provisional until it is.

### A1: crowd vs FactSet KPI consensus (`m4_analysts.csv`, rows "A1 ..."; per event `m4_analysts_events.csv`)
| row | old (16 Nov batch, post hoc) | new (A1) |
|---|---|---|
| **HEADLINE**: level KPIs, crowd main sample, FactSet within 1 day | 21 events, 13 firms, 14 weeks; crowd closer 15 of 21 (p 0.078); MAE 1.9% vs 4.4%; mean d -2.5 points; DM p 0.048; week-block p 0.051 | **80 events, 37 firms, 34 weeks; crowd closer 57 of 80 (71%, p 0.0002); MAE 2.6% vs 4.8%, medians 0.58% vs 1.06%; mean d -2.3 points (week bootstrap -4.6 to -0.5); DM-HLN p 0.038; week-block p 0.051** |
| verdict (pre-registered rule: both p < 0.05) | (would have been) no detectable difference | **"no detectable difference"** |
| 1. new events only | – | 59 events, 36 firms, 23 weeks; 71% (p 0.0015); mean d -2.2 (-5.1 to -0.05); DM p 0.12, block p 0.22: no detectable difference |
| 2. one vote per firm | – | crowd closer in 30 of 37 firms (81%), exact sign test p 0.0002 |
| 3. without Tesla | 9 of 13 (2.0% vs 2.4%) | 69 events; 72% (p 0.0002); mean d -1.9 (-4.4 to 0.0); DM p 0.12, block p 0.30: no detectable difference |
| 4a. all crowd densities, level | 15 of 23 (p 0.21), 5.8% vs 7.4% | 120 events, 48 firms; 60% (p 0.035); mean d -1.1 (-2.9 to +0.7); DM p 0.22, block p 0.60: no detectable difference |
| 4b. percent KPIs, crowd main sample | 1 event | 23 events; crowd closer in 39%; mean d **+0.24 points** (analysts closer; +0.03 to +0.40); DM p 0.07, block p 0.12: no detectable difference |

**Reading.** On almost four times as many events the picture of the 21-event look holds (the crowd is closer in about 7 of 10 events and in 30 of 37 firms, with about half the analysts' mean error), and the Diebold-Mariano test passes, but the pre-registered rule also needs the week-block test, which is at 0.051, as before. **So the pre-registered verdict is "no detectable difference", and that is what the slides say.** Caveats: (a) `qtz_block_test` is meant for at most 14 blocks (review I5) and is used with 34 weeks here, as pre-registered; (b) the crowd's advantage is in level KPIs; for percent KPIs (comparable sales, margins) the analysts are slightly closer on average, not significantly.
**Not pre-registered sensitivity (reported because it changes the reading, NOT the result).** Three headline events have a FactSet-to-realised scale ratio flag (0.48 to 0.59: `NETFLIXSUBS-24-Q1`, `NETFLIXSUBS-24-Q2`, `KXVZ-26OCTNETADDS`, all net-additions KPIs; the multiplier is the right power of 1,000, so this is a volatile KPI, not a unit error, but Verizon's FactSet item may differ from the contract: analysts' error 73% against the crowd's 3%). Without them: 77 events, mean d -1.0 points (-2.0 to -0.35), DM p 0.013, week-block p 0.027, i.e. the rule would read "crowd more accurate". The exclusion was chosen after seeing the result, so it is not the result.
**Hero figure** `reports/slides_material/figures/crowd_vs_analysts.png` (300 dpi, `tools/make_slide_figures.py`): all 80 headline events (the script asserts n equals the A1 headline row), log axes, 45-degree line, Tesla (11) in orange, n and the verdict in the title; 10 errors below 0.05% are drawn at 0.05% (stated on the figure).

### A2: FactSet EPS instead of Yahoo (`m6_regressions.csv` rows F10; `m6b_3_r2.csv`)
| quantity | old (Yahoo EPS) | new (FactSet EPS, A2) |
|---|---|---|
| events with an EPS surprise, signed main / full | 100 / 223 | 105 / 225 |
| crowd slope on z, same events without the EPS control, main | 0.94% (p 0.32) | 1.06% (p 0.27) |
| crowd slope with the EPS control, main | 0.71% (SE 0.81, wild p 0.41) | **0.90% (SE 0.80, wild p 0.31)** |
| same, full | 1.91% (p 0.15) | **2.05% (p 0.11)** |
| robustness: without "check actual basis" rows, main / full | – | 0.66% (p 0.41, 98 events) / 1.74% (p 0.17, 205 events) |
| M6b-3 R2: EPS alone / + crowd / increment, main | 0.041 / 0.046 / 0.005 (perm. p 0.50), 100 events | **0.071 / 0.079 / 0.008 (0.000 to 0.055; perm. p 0.35)**, 105 events |
| same, full | 0.002 / 0.032 / 0.030 (perm. p 0.0035) | 0.008 / 0.043 / 0.035 (0.000 to 0.101; perm. p 0.0013; wild p of the crowd slope 0.11) |
| robustness without "check actual basis" rows, main / full | – | 0.078 / 0.083 / 0.005 (p 0.40) / full 0.035 / 0.060 / 0.025 (p 0.006) |
| EPS slope alone, main (wild p) | 3.76 (0.048) | 4.79 (0.031) |
**Reading.** FactSet EPS explains more of the announcement return than Yahoo's (main-sample R2 0.071 against 0.041; Gomez-Cram et al. report 0.036 for analyst EPS in their sample), and the crowd's KPI surprise adds about the same small amount on top (0.008, not significant in the main sample; 0.035 in the full sample, where the permutation and wild-bootstrap p disagree as in review I5). The crowd slope with the EPS control is slightly larger than with Yahoo's. No conclusion of M6 changes. Yahoo is kept as robustness rows. M6b-3b (analysts' surprise next to EPS and the crowd, secondary, not pre-registered) now has 139 events instead of 19; its status text was corrected to say the EPS source is FactSet (`run_m6b.py`; the table's status column edited to the same text instead of a re-run).
**Also changed.** `tools/reproduce_all.py` now defaults to `--eps factset` (the committed tables use it); `data/reference/eps_factset.csv` is committed. `results_summary.md`, `outline.md` (slide 7 now uses `crowd_vs_analysts.png`; size comparison; slide 12), `qa.md` (questions 9 and 14), `README.md` and `notebooks/walkthrough.ipynb` updated. Q&A 9 also had stale numbers from before the 17 Nov day-0 re-run (0.6%, 0.004); replaced.
**Sanity check for the human.** `m4_analysts.csv`, row "A1 HEADLINE": n_events 80, mean_d -0.0227, dm_hln_p 0.0379, week_block_p 0.0513, verdict "no detectable difference". `m6b_3_r2.csv`, first row: r2_eps_alone 0.0708. Then do the 10-row spot-check.

## 18 Nov 2026 – M7b – RESULT: crowd-vs-analysts gap rule (SECONDARY, EXPLORATORY: idea formed after A1)
Pre-registered in `docs/preregistration_18nov_gaprule.md` (commit `ec1cf7a`, tag `prereg-gaprule-2026-11-18`, 18 Nov 21:10 CET) before
any return was computed; run once with `tools/run_m7b.py`. **Secondary and exploratory:** the idea came after seeing the A1 accuracy
comparison. Same code path as M7: the M7 trade loop was moved unchanged into `kpi.eventstudy.rule_trades` (plus
`one_trade_per_firm_day`; new `gap_signal`; tests in `tests/test_eventstudy.py`), and `run_m7.py` re-run reproduces
`m7_trades.csv` and `m7_rule_report.csv` byte for byte. Tables: `m7b_trades.csv`, `m7b_rule_report.csv`.

| quantity | main (day 0 confident) | full |
|---|---|---|
| trades / weeks / firms / share long | 62 / 38 / 31 / 63% | 134 / 52 / 61 / 54% |
| hit rate (Clopper-Pearson 95%) | 52% (39 to 65%) | 49% (40 to 57%) |
| mean gross (week bootstrap 95%) | -1.01% (-3.43 to +1.36%) | -0.57% (-2.37 to +1.19%) |
| mean cost / mean net | 0.82% / **-1.83% (-4.28 to +0.54%)** | 0.90% / -1.47% (-3.28 to +0.30%) |
| placebo percentile of the gross mean | 12 | 31 |
| link 1: sign(g) = sign of the KPI surprise vs consensus | 37 of 62 = 60% (binomial p 0.16) | 89 of 134 = 66% (p 0.0002) |
| link 2: CAR[0,+1] on g | slope -0.049 (week SE 0.046; cluster p 0.30, wild p 0.30), R2 0.005 | +0.060 (SE 0.056; p 0.29, wild p 0.38), R2 0.005 |

**Verdict by the pre-registered decision rule: not profitable** (the net interval includes zero and the placebo percentile, 12, is
inside 2.5-97.5). As expected in the pre-registration: the gap points the right way on the KPI surprise more often than not
(significantly in the full sample, 66%), but the stock does not move with it (link 2 is flat, R2 0.5%), so after one spread the
rule loses about 1.5-1.8% per trade. Consistent with M6b-3 (the analysts' KPI surprise explains almost nothing of CAR[0,+1]) and
M7. Holding periods: 59 trades [0,+1], 75 trades [-1,+1] (full).


## M7c - RESULT: selling long shots on KPI ladders (28 Nov 2026; secondary, exploratory)
Pre-registration: `docs/preregistration_28nov_longshot.md`, commit `7a9db66` (made before any profit was computed).
Code: `tools/run_m7c.py`; output `reports/tables/m7c_longshot.csv`. Universe checked to be exactly the M4 reliability
strikes (main: 1,832). Run once (Claude, 28 Nov).

| main sample | sell "yes" at <= 10c (primary) | buy "yes" at >= 90c (mirror) |
|---|---|---|
| contracts / events / firms / weeks | 567 / 179 / 96 / 42 | 475 / 176 / 92 / 44 |
| mean price vs share resolving yes | 4.1c vs 2.7% | 95.8c vs 96.8% |
| gross profit per contract (week-block 95%) | +1.45c (-0.63 to +3.03) | +1.08c (-0.80 to +2.88) |
| fee per contract | 0.27c (rounded up: 1.00c) | 0.28c (rounded up: 1.00c) |
| net profit per contract | +1.18c (-0.90 to +2.77); rounded fee +0.45c | +0.80c (-1.07 to +2.61); rounded fee +0.08c |
| net return on capital at risk | +1.2% | +0.8% |

**Verdict by the pre-registered rule: no reliable profit** (the net interval includes zero on both sides; full sample
the same). The favourite-longshot pattern points the expected way (cheap contracts win less often than priced,
expensive ones a bit more), but the edge is about one cent per contract, is not distinguishable from zero with
week-clustered intervals, and shrinks to almost nothing with per-contract fee rounding. Limits: last traded prices,
not bids, so the gross edge is an upper bound; Kalshi is not accessible from Italy.


## A3 - dry run of the frozen out-of-sample pipeline (28 Nov 2026; checks the plumbing, NOT the result)
Runbook `docs/oos_runbook.md`, section "Dry run". `git diff frozen-2026-11-17 -- src/` only adds code (three new functions
in `eventstudy.py`, new `prereg.py`); no existing function is changed. Download: `push.py company_new 2026-11-17`
(kernel complete, 26 events, 310 markets, none left), then `python tools/run_oos.py --dry-run`. The output
`reports/tables/oos_dryrun.csv` (labelled "DRY RUN, NOT THE RESULT") is not committed, and its errors were not read.

**Plumbing fix (one).** The first run stopped with `TypeError` in `prereg.after_cutoff` because every `release_ts` was NaT
(`no_sec_filing_near_close` for all 15 events with a CIK). Cause: `edgar_filings` caches on disk in `data/raw/edgar`,
and those files were written on 14 Nov, before any of the new filings existed. Fix in `tools/run_oos.py` only:
the frozen `edgar_filings` is called unchanged, with its existing `cache=` argument pointed at a fresh folder for each
run (`data/processed/oos/edgar_<YYYYMMDD>`). The in-sample cache was not touched. No estimation choice was changed.

Checks (structure only): the script finishes; 18 KPI events (8 more events are non-KPI classes, as frozen); 2 scored;
16 skipped, all for frozen reasons: 9 outside the M4 main sample (8 percent KPIs, KXZM density `quality_ok` False),
3 released before the cutoff or with no release time (KXHD, KXKLAR on 17 Nov morning; KXLOB has no SEC registration),
2 snap_excluded (KXFUTU, KXLOW-26NOVTXN), 2 with no firm-map row (**KXDISA, KXZS: add by hand before the final run**,
stock ticker and KPI name only). The scored rows have release_ts, realised value, median, q10, q90 and pit filled; none was
released before the cutoff; `density_oos.parquet` has T-1 DKW rows for all 11 non-excluded events. Open: KXURBN's release
time comes from an 8-K accepted *after* the market closed (flags `filing_after_market_close`, `intraday_acceptance_may_lag_release`);
a public release time can be added to `release_overrides.csv` before the final run, per the runbook.


## A3 - before the final run: percent-KPI row and one firm-map row (29 Nov 2026; no out-of-sample error seen)
**A3 percent-KPI row, NOT pre-registered, added before the final run and before any out-of-sample error was seen:**
percent KPIs in the M4 main sample are scored with the frozen `forecast_error` (absolute error in points), reported as a
separate descriptive row next to the pre-registered level-KPI row, as M4 reports percent KPIs separately. The level-KPI row
stays the A3 headline.

- `tools/run_oos.py`: same filters (`quality_ok`, a realised value) and the same frozen functions; percent KPIs that pass
  them are no longer listed as `skipped` but get their own summary row and event rows, label "percent KPIs, not
  pre-registered, descriptive". `oos_summary` is reused; its in-sample 0.95% and verdict do not apply to points, so that
  row has `in_sample_median` empty and verdict "descriptive (not pre-registered; error in points)". The level row is computed
  exactly as before.
- Check (in-sample reproduction, `--raw data/raw/kalshi/company --cutoff "2026-11-03 18:00" --check-m4`): 16 level events
  and 4 percent events (KXBROS, KXDKNG margin, KXMCD comp, KXMNDY NDR); max |abs_err - M4| = 0 and max |pit - M4| = 0 for both.
- `data/reference/firm_map.csv`: added `KXZS` = Zscaler, Inc., ZS, CIK 1713683 (same firm as the existing `KXZSA`
  row); KPI: customers with ARR of at least $1m. Stock ticker and KPI name only, no result looked at. No row for KXDISA
  (released before the cutoff). No release-time overrides from press releases. The out-of-sample scoring was not run.


## 30 Nov – live forecast (A5)
**Why added.** A4 (Tesla Q4 2026, `docs/preregistration_17nov.md`, unchanged) resolves in January, after the talk. A5
adds crowd forecasts that are published before the release and scored before the talk on 7-8 Dec 2026. The audience
then sees the frozen method used on numbers nobody knew at the snapshot. Descriptive only: a handful of events says
nothing about calibration.

**Order (each step committed before the next).**
1. The rules (`docs/preregistration_30nov_live.md`, tag `prereg-live-2026-11-30`, commit `541127d`, 16:42 UTC) were
   committed **before any live price was seen**: no A5 kernel existed and no open market had been listed. This entry
   and the scoring script were written while the snapshot kernel was running, before any of its output was downloaded.
2. The code was committed in `d670f17` before the run:
   - `kaggle/kalshi_live/live_kernel.py` + `push.py`: the snapshot / settle kernel. It reuses the API helpers of
     `kaggle/kalshi_download/kalshi_download.py`, embedded unchanged, so A4's `company_open` mode is untouched.
   - `tools/run_live_a5.py`: the forecasts.
   - Tested offline on in-sample events (no network): three ladders (Tesla deliveries, AAL load factor in percent,
     Coinbase volume in billions) time-shifted so their T-1 snapshot fell inside the window. Median, q10 and q90
     equal `density.parquet`'s DKW T-1 rows exactly. The window statuses "outside window" and "unclear" and both
     zero-event cases work.

**Choices.**
- **Release proxy:** the latest `close_time` of the event's open strikes. In-sample, close was a median 0.07 days after
  the release, within 1 day in 84%, before it in 6.5%. `expected_expiration_time` is recorded only.
- **Adapter (reformatting only):** `one_event` needs a firm row. For series missing from `firm_map.csv` it is built from
  the rule text. An unreadable strike multiplier becomes 1 (ladder units), flagged.
- **Method:** forecasts use the frozen `density_rows` (DKW).
- **`quality_ok`:** recorded, not a filter.

**Scoring.** `tools/score_live.py`, written and NOT run; it refuses to fetch outcomes before 5 Dec ET.
- It pushes the settle kernel and parses settlements with the frozen `one_event`.
- The human cross-check goes in `data/live/release_check.csv`.
- Offline check on in-sample settled markets: outcomes equal `events.parquet` `realized_kalshi` (358,023; 83.4%;
  $185bn).

**Snapshot attempts:** logged in `data/live/attempts.csv`.

Folder data/live/2026-12-01/ and tag live-forecast-2026-12-01 are named for 1 Dec as planned; the actual snapshot was taken 2026-11-30 16:49:49 UTC. Release-date proxy confirmed: the event's latest market close time (median about 2 h after release in 326 past events).

**A5 snapshot and result (30 Nov 2026).**
- **Snapshot:** one run, complete, 0 failed API calls, so it is final. Attempt 1 in `data/live/attempts.csv`:
  `snapshot_utc` 2026-11-30 16:49:49 UTC.
- **What it found:** 938 company series, 675 open events, 94 inside the window, 18 with an unclear date (FDA,
  mergers, product launches: not KPI ladders).
- **Eligible: zero.** Every one of the 94 window events fails the frozen `classify`:
  - card-spend / point-of-sale indices: `third_party_altdata_index`
  - GPU and memory prices: `gpu_memory_token_price`
  - SpaceX launches: `launch_count`
- **Pre-registered fallback applied:** zero reported, window not extended, nothing substituted.
  `reports/live/live_forecasts.csv` has the header only. `reports/live/live_universe.csv` lists every open event
  with its reason.
- **Check (not a rule change):** the snapshot has 323 open company-KPI ladders, all outside the window. The
  earliest close is 9 Mar 2027 (KXTOLA-26DECDELIV); they are on later quarters. In-sample, close was at most
  3.4 days after the release, so the close-time proxy did not hide a release in the window.
- **Scoring:** nothing to score. `tools/score_live.py` stops with "no forecasts to score". A4 is unaffected.


## A3 FINAL and A4 live forecast (3 Dec 2026; pre-registered, `docs/preregistration_17nov.md`, tag `frozen-2026-11-17`)
Runbook `docs/oos_runbook.md`, "Final run" and "Live forecast (A4)"; the team said go for A4.

**Frozen-code check.** `git diff frozen-2026-11-17 -- src/` only adds code (three new functions in `eventstudy.py`, new
`prereg.py` and `plot_style.py`); no existing function changed. No frozen function failed on a new event, so no fix and no
"both ways" reporting was needed. `pytest -q`: 147 passed.

**Downloads (Kaggle; nothing called Kalshi from this machine).** `push.py company_new 2026-11-17`: complete
2026-12-03 10:02 UTC, 45 events, 569 markets, none left. `push.py company_open`: complete, snapshot
2026-12-03 09:56:33 UTC, 620 events, 7,005 markets, none left. The dry-run files in `data/raw/kalshi/company_new/` and
`reports/tables/oos_dryrun.csv` were deleted first (user approval).

**Reference additions, made before scoring, no result looked at.**
- `firm_map.csv`: `KXFIVE` = Five Below, Inc., FIVE, CIK 1177609 (SEC `company_tickers.json`); KPI: total stores (Q3 2026).
  The only other KPI series without a row, KXDISA, closed 17 Nov 15:01 UTC, before the cutoff (no row, as on 29 Nov).
- Release-time overrides: none added (the frozen EDGAR rule applies to every new event).

**A3 RESULT (level KPIs, the pre-registered row; `reports/tables/oos_accuracy.csv`).** 3 events, 3 firms, 3 ISO weeks
(KXBULL funded accounts, KXURBN total stores, KXGTLB customers > $100k). Median absolute log error of the T-1 median
**0.53%** (in-sample M4: **0.95%**), mean 0.47%. Share of realised values inside the central 80% interval: 3/3 (100%).
PIT values 0.278, 0.488, 0.768. Label: **"descriptive (fewer than 10 events)"**: with fewer than 10 events the frozen
`oos_summary` computes no bootstrap interval and gives no verdict (the runbook expected the "fewer than 5 weeks" label;
the event count binds first). Three events cannot confirm or contradict 0.95%; the slide says so.

**Percent KPIs (not pre-registered, descriptive; error in points).** 4 events, 3 firms, 2 weeks (BBY, TGT x2, WMT):
median absolute error 0.88 pt, mean 0.98 pt, 3/4 inside the central 80%, PIT 0.620, 0.675, 0.756, 0.935.

**Skipped (all frozen rules).** 1 no firm-map row (KXDISA); 3 released before the cutoff or no release time (KXHD,
KXKLAR, KXLOB); 2 snap_excluded (KXFUTU, KXLOW-26NOVTXN); 9 outside the main sample, all because the DKW T-1 density
failed `quality_ok` (KXDKS, KXFIVE, KXLOW comp, KXMDT, KXOKTA, KXSNOWFLAKE, KXWSM, KXZM, KXZS; every one had a realised
value). Unusual: the quality filter removes 9 of the 16 scorable events, a much larger share than in-sample.

**A4 live forecast (`reports/live_forecast/KXBAA-28JANDELIV_20261203T0956Z.*`).** The rule (`pick_live_market`, highest
volume among open KPI ladders closing after 11 Dec 2026) picked **KXBAA-28JANDELIV: Boeing commercial airplane deliveries
in 2026** (not Tesla Q4, as expected after the 30 Nov snapshot). Snapshot 2026-12-03 09:56:33 UTC; Kalshi volume 607,989
contracts; 10 strikes (560 to 700), `quality_ok` True. Crowd **median 631**, q10 610, q90 648. Unusual, reported as is:
the ticker reads `28JAN` and Kalshi's close time is 2028-03-31, while the title is full-year 2026 deliveries; Boeing
usually publishes Q4/full-year deliveries in early-to-mid January, so the evaluation (absolute log error, PIT) is
expected in January 2027. Several strikes' last trades are over a week old (stale_hours up to 343 h; bid/ask in the JSON).
One event says nothing about accuracy.

**Sanity check for the human.** Open the three A3 event rows and check the realised values against the companies'
releases (BULL 5.18m funded accounts, URBN 818 stores, GTLB 1,643 customers > $100k); check that the Boeing figure and the
JSON match the Kalshi page.

## 10 Dec 2026 – M5 alt data: why a city signal for a company total (documentation only; nothing recomputed)

**Question raised before submission.** The Uber and Lyft nowcasts use New York City data to forecast company-wide
numbers. Is that defensible? Decision: **keep the specification as run**, and document the reasoning. Changing the
model now would mean choosing a fix after seeing the errors, which the project's pre-registration practice avoids.

**Why the design is what it is.**
- *Target.* Kalshi settles on the company's reported figure: Uber Trips (worldwide, including Delivery), Lyft Rides
  (mostly US and Canada, including bikes and scooters; possibly FREENOW after 2025, unverified). The nowcast must
  predict that total to be comparable with the crowd.
- *Input.* M5 asks whether FREE data beat the crowd. Sources checked on 10 Dec 2026:
  - NYC TLC high-volume for-hire trip records: monthly, split by company (license number). Used.
  - Chicago Transportation Network Providers trips (data.cityofchicago.org, dataset n26f-ihde): every trip, but the
    24 columns contain no company field, so Uber and Lyft cannot be separated.
  - Massachusetts DPU rideshare data report: published once a year, organised by town.
  - California CPUC TNC annual reports (as used by the San Francisco County Transportation Authority): by company,
    but annual and public years later (trips Sep 2019 – Aug 2020 analysed in a 2023 report).
  - Not used, possible future work: trip data of the bike-share systems Lyft operates (Citi Bike, Divvy and others),
    monthly and company-specific, but only the bike part of Lyft's Rides; whether they are counted in Rides is
    unverified.
- *Method.* nowcast = NYC trips of the quarter x mean(reported / NYC trips) over previous quarters, months used only
  once published (end of month m+2). The standard alt-data logic: the sample gives the movement, the past ratio the
  level (Froot, Kang, Ozik & Sadka 2017).

**What the results say** (`reports/tables/m5_summary.csv`, Kalshi quarters, mean absolute log error):
Coinbase nowcast 1.9% vs crowd 4.4% (coverage about 90%); Uber 7.4% vs crowd 1.2% and random walk 5.1%, too low in
every quarter (signed mean +7.4%); Lyft 5.2% vs crowd 1.6% and random walk 5.7% (all 12 nowcast quarters: 7.8% vs
4.2%). The stable-share assumption fails because NYC's share of the company total drifts down. Free data beat the
crowd only where they cover most of the KPI.

**Changed in this commit:** docstrings of `src/kpi/altdata.py` (module docstring only; no function, so
`git diff frozen-2026-11-17 -- src/` shows no change to an existing function) and `tools/run_m5.py`, one README row,
this entry. No table or figure was recomputed.
