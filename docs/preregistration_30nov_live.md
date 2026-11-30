# Pre-registration, 30 Nov 2026: A5, live forecasts that resolve before the presentation

**Status.** Written and committed **before any live Kalshi price is fetched**: at this commit no kernel for A5
exists and no open market has been listed or priced. This is an addition (A5). The pre-registration A4 in
`docs/preregistration_17nov.md` (Tesla Q4 2026, release in January) is **unchanged**. This text is not edited after
the commit; results go to `docs/decisions.md`. Descriptive only: no test, no verdict.

**Why.** A4 resolves after the talk (7-8 Dec 2026). A5 adds forecasts made in public before the release that are
scored before the talk, so the audience sees the method used live.

**Method code.** The frozen functions of tag `frozen-2026-11-17` (`src/kpi/events.py`, `src/kpi/density.py`,
`src/kpi/evaluation.py`, unchanged since the tag). Every Kalshi call runs in a Kaggle kernel, never on the laptop.

## Universe
1. **Listing (Kaggle kernel).** Series selected with the same company-series filter as our company downloads
   (`is_company_series` in `kaggle/kalshi_download/kalshi_download.py`). Every market of those series with Kalshi
   status `open`, grouped by event.
2. **Frozen event filters.** The event is a company KPI ladder (`kpi.events.classify` returns `"kpi"`). It also has
   at least 3 distinct numeric strikes (`kpi.events.one_event`, `_ladder_ok`, `MIN_STRIKES = 3`). Only strikes open
   at the snapshot count.
3. **Release-date proxy.** The latest `close_time` across the event's open strikes. In our 326 settled in-sample
   events, that close time was a median 0.07 days (about 2 hours) after the true release, within one day after it
   in 84% of events, and before it in 6.5%. Kalshi's `expected_expiration_time` is recorded but not used.
4. **Window.** Eligible if snapshot < proxy ≤ **Fri 4 Dec 2026 23:59 ET** (= 2026-12-05 04:59 UTC).
5. **Unclear date: excluded and listed.** The proxy is missing, or the event's open strikes have close times more
   than 24 hours apart.

The firm-map file is not required, because A5 uses no stock or EDGAR data. The company name comes from
`data/reference/firm_map.csv` when the series is listed there, otherwise from the contract rule ("If <firm> reports ...").

## Snapshot
- **One kernel run:** the first run after this commit. Its snapshot time is the UTC time at which the kernel starts
  listing markets, written to `snapshot.json`. Quotes (last price, bid, ask, volume, last-trade time) are read right
  after it, and hourly candles up to it.
- **Rerun only after a technical failure:** the kernel errors or times out, or API errors leave markets of eligible
  events unfetched. A complete run is final, even with zero eligible events. Every attempt (time, kernel version,
  outcome, reason) is logged in `data/live/attempts.csv` and in `docs/decisions.md`.
- Raw JSON of every API answer and a tidy CSV (one row per strike, with the snapshot time) are saved and committed.

## Forecast per eligible event
- The frozen `kpi.density.density_rows` at the snapshot. Headline method **DKW**: the last trade carried forward
  from hourly candles, repaired with DKW.
- **Crowd median**, plus the 80% range from the **10th to the 90th percentile** of the repaired distribution.
- Also recorded:
  - horizon (days from the snapshot to the release proxy)
  - strikes priced (`n_strikes_used`)
  - total volume (sum of `volume_fp` over the event's strikes, contracts)
  - the D21 `quality_ok` flag (recorded, NOT a filter)
- **Units.** Strikes times the frozen `strike_multiplier`. If the multiplier cannot be read, ladder units are used
  and the event is flagged. The outcome is then put on the same units.
- **No forecast:** fewer than 2 strikes have a trade before the snapshot (`density_rows` returns nothing). Such
  events are listed and not scored.
- **Headline:** the eligible ladder with a forecast and the highest total volume at the snapshot. Ties go to
  the first event ticker in alphabetical order.

Written to `reports/live/live_forecasts.csv`, committed, tagged `live-forecast-2026-12-01`, and never edited after.

## Scoring (descriptive only)
- **Outcome:** Kalshi's settlement value. It is parsed with the frozen `one_event` (`expiration_value`, put on the
  ladder's scale by `reconcile`) and fetched by a Kaggle kernel. A human cross-checks it against the company's
  release (value and URL). If the two disagree, both are reported and the Kalshi value is scored, flagged.
- **Per event:**
  - level KPIs: absolute log error of the median
  - percent KPIs: absolute error in percentage points
  - both use the frozen `kpi.evaluation.forecast_error`
  - whether the outcome lies inside [p10, p90]
- **Across events:** the share of outcomes inside the 80% range, plus the median absolute error per unit type.
  With a handful of events this says nothing about calibration, and the report says so.
- **Timing:** outcomes, press releases and settlements of eligible events are not looked up before **5 Dec 2026**.
  Scoring runs on or after 5 Dec. An event not yet settled is reported as "pending" and scored when it settles.

## Fallback
If zero events are eligible, we report that. The window is **not** extended and no other event is substituted.
