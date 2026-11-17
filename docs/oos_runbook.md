# Runbook: frozen-code out-of-sample test (A3) and live forecast (A4)

Pre-registration: `docs/preregistration_17nov.md`, tag `frozen-2026-11-17`. Rules that hold at every step:

- Score new events **only** with the code at the tag plus the two scripts allowed by A3 (`kaggle/kalshi_download` in mode
  `company_new`, and `tools/run_oos.py`). Before each run: `git diff frozen-2026-11-17 -- src/` must show no change to an
  existing function (new modules such as `src/kpi/prereg.py` are allowed).
- If a frozen function fails on a new event (a bug, not a choice): log the fix in `decisions.md` and report the event both ways.
- Only events released **after 2026-11-17 18:00 ET** count (`--cutoff`, the default).
- New firms: a series that is not in `data/reference/firm_map.csv` is skipped by the frozen rules and listed as a `skipped`
  row. In the FINAL run, add such firms by hand before scoring (stock ticker and KPI name only, no result looked at) and
  list them in the decisions entry of the run.
- Release times: the frozen rule is the EDGAR filing time, with `data/reference/release_overrides.csv` on top. Overrides for
  new events may be added only from public sources, before looking at any error, and are logged.

## Dry run, about 26 Nov 2026 (checks the plumbing, NOT the result)

1. Download what has settled since the tag (Kaggle; Kalshi is blocked from Italy):
   ```
   python kaggle/kalshi_download/push.py company_new 2026-11-17
   kaggle kernels status <user>/fbd-kalshi-company-new           # until complete (about 1 h)
   kaggle kernels output <user>/fbd-kalshi-company-new -p data/raw/kalshi/company_new
   ```
2. Run: `python tools/run_oos.py --dry-run` (writes only `reports/tables/oos_dryrun.csv`, every row labelled
   "DRY RUN, NOT THE RESULT").
3. Check, without reading the errors as a result:
   - it finishes without an exception;
   - the `skipped` rows: every reason is one of the frozen rules (no firm-map row, not a ladder, released before the
     cutoff, snap_excluded, outside the main sample); new series that need a firm-map row;
   - the `event` rows: release_ts, realised value, median, q10, q90 and pit all filled; no event released before the cutoff;
   - `data/processed/oos/density_oos.parquet` has T-1 rows for the scored events.
4. Fix only plumbing (paths, missing columns, firm-map rows, public release times). Log what was done in `decisions.md`.
   Do not commit `oos_dryrun.csv` as a result; if it is committed, it keeps its label.

## Final run, 3-4 Dec 2026

1. Fresh download, same command as the dry run (the kernel returns the latest output only), into a clean
   `data/raw/kalshi/company_new` (delete the dry-run files first; ask before deleting).
2. `python tools/run_oos.py` -> `reports/tables/oos_accuracy.csv` ("A3 FINAL (pre-registered)").
3. Report exactly the summary row: n events / firms / weeks, median and mean absolute log error, the week-block bootstrap
   95% interval of the median, share inside the central 80% interval (expected 80%), the PIT values, and the verdict
   ("consistent with 0.95%" if 0.95% is inside the interval). The window 17 Nov - 4 Dec spans at most 3 ISO weeks, so the
   script prints "descriptive (fewer than 5 weeks)" and **no verdict**: report n, the median and mean absolute log error with
   the bootstrap interval, the share inside the central 80% interval and the PIT values, nothing else. The event study on
   these events is descriptive only.
4. Commit the table and a `decisions.md` entry (old in-sample 0.95% against the new number), then update the slides.

## Live forecast (A4), 3-4 Dec 2026, only when the team says so

1. `python kaggle/kalshi_download/push.py company_open`, then
   `kaggle kernels output <user>/fbd-kalshi-company-open -p data/raw/kalshi/company_open`.
2. `python tools/live_forecast.py`: the rule picks the open ladder with the highest volume among those closing after
   11 Dec 2026 (expected: Tesla Q4 2026 deliveries). Writes `reports/live_forecast/<event>_<snapshot>.json`, the raw
   snapshot (`_markets.csv`, `_candles.csv`) and a figure.
3. Commit these files before the talk; quote the commit SHA on the slide. After the release: absolute log error and PIT
   value of that one event (one event says nothing about accuracy; the slide says so).

## Reproduction check (already done, 17 Nov)

`python tools/run_oos.py --raw data/raw/kalshi/company --cutoff "2026-11-03 18:00" --out <scratch>.csv --check-m4` scores
the in-sample events released after a fake cutoff with the same script and compares with M4: see `decisions.md`.
