"""A3 (docs/preregistration_17nov.md): frozen-code out-of-sample accuracy of the crowd's T-1 median.

    python tools/run_oos.py                                   final run (planned 3-4 Dec 2026)
    python tools/run_oos.py --dry-run                         dry run (about 26 Nov): writes reports/tables/oos_dryrun.csv only
    python tools/run_oos.py --raw data/raw/kalshi/company --cutoff "2026-11-05 18:00" --out <scratch>.csv --check-m4
                                                              reproduction check on old events (fake cutoff)

Input: a `company_new` download (kaggle/kalshi_download/push.py company_new 2026-11-17) in --raw (default
data/raw/kalshi/company_new). Only events whose release is strictly after --cutoff (ET; default 2026-11-17 18:00, the
time after the tag frozen-2026-11-17) are scored.

Every estimation step calls the frozen functions unchanged: kpi.events (classify, one_event, add_release, candle_checks,
suspect_release) for the event rows, kpi.density.build_density for the densities, kpi.evaluation.forecast_error for the
errors, kpi.density.fit_main / cdf for the PIT, as tools/run_m4.py does. The glue below repeats the order of
kpi.events.build_events (which reads the in-sample download and cannot be pointed at another folder); it makes no choice
of its own. Realised value = Kalshi's settlement (no verified fills for new events). Sample = the M4 main sample: level
KPIs, not snap_excluded, a realised value, DKW density at T-1 with quality_ok (D21).

Output (one file): one 'summary' row with the A3 quantities and the verdict ("consistent with 0.95%" if 0.95% lies inside
the week-block bootstrap 95% interval of the median; fewer than 5 weeks: "descriptive (fewer than 5 weeks)" with no verdict,
fewer than 10 events: "descriptive (fewer than 10 events)" and no interval; decisions.md, 17 Nov), then one 'event' row per
scored event with its error, PIT value and whether the realised value is inside the crowd's central 80% interval
(q10 to q90 of the DKW density). A second, descriptive summary row (NOT pre-registered; decisions.md, 29 Nov) does the
same for percent KPIs that pass the same filters, error in points, no verdict. Events skipped by the frozen rules are listed as 'skipped' rows with the reason.
"""
import argparse
import sys
from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi import density as dn
from kpi import evaluation as ev
from kpi import events as evt
from kpi import prereg as pr
from kpi.io import REFERENCE, ROOT, env

ap = argparse.ArgumentParser()
ap.add_argument("--raw", default=str(ROOT / "data" / "raw" / "kalshi" / "company_new"))
ap.add_argument("--cutoff", default="2026-11-17 18:00", help="ET wall clock; only releases strictly after it are scored")
ap.add_argument("--out", default=None)
ap.add_argument("--dry-run", action="store_true", help="write reports/tables/oos_dryrun.csv, labelled 'dry run, not the result'")
ap.add_argument("--check-m4", action="store_true", help="compare errors and PIT with the in-sample M4 tables (reproduction check)")
a = ap.parse_args()
RAWDIR = Path(a.raw)
out = Path(a.out) if a.out else ROOT / "reports" / "tables" / ("oos_dryrun.csv" if a.dry_run else "oos_accuracy.csv")
label = "DRY RUN, NOT THE RESULT" if a.dry_run else ("reproduction check (fake cutoff), not a result" if a.check_m4 else "A3 FINAL (pre-registered)")
work = ROOT / "data" / "processed" / "oos"
work.mkdir(parents=True, exist_ok=True)

# ----------------------------------------------------------------------------- event rows (order of kpi.events.build_events)
m = evt.load_markets(RAWDIR)
fm = pd.read_csv(REFERENCE / "firm_map.csv", dtype={"cik": "Int64"}, keep_default_na=False, na_values={"cik": [""]}).set_index("series_ticker")
first = m.groupby("event_ticker").agg(series_ticker=("series_ticker", "first"), rule=("rules_primary", "first"))
cls = [evt.classify(s, r) for s, r in zip(first.series_ticker, first.rule)]
first["klass"] = [c[0] for c in cls]
kpi_ev = first.index[first.klass == "kpi"]
skipped = [dict(event_ticker=e, reason="series not in data/reference/firm_map.csv (needs a human row; frozen rules)")
           for e in kpi_ev if first.series_ticker[e] not in fm.index]
rows = [evt.one_event(e, g, fm.loc[g.series_ticker.iloc[0]]) for e, g in m[m.event_ticker.isin(kpi_ev)].groupby("event_ticker")
        if g.series_ticker.iloc[0] in fm.index]
e = pd.DataFrame(rows)
skipped += [dict(event_ticker=x, reason="not a numeric ladder of 3+ strikes") for x in e.event_ticker[~e._ladder_ok]]
e = e[e._ladder_ok].drop(columns="_ladder_ok").reset_index(drop=True)
series_mult = e.groupby("series_ticker").strike_mult.agg(lambda v: v.dropna().unique())
for i in e.index[e.strike_mult.isna()]:          # unreadable rule: the series' multiplier if unambiguous (as build_events)
    u = series_mult[e.series_ticker[i]]
    e.loc[i, "strike_mult"] = u[0] if len(u) == 1 else np.nan
for c in ("realized_ladder_units", "realized_lo", "realized_hi"):
    e[c] = pd.to_numeric(e[c], errors="coerce")
e["realized_kalshi"] = e.pop("realized_ladder_units") * e.strike_mult
op = REFERENCE / "release_overrides.csv"
# plumbing: data/raw/edgar is the in-sample cache (written before the tag) and never sees newer filings; the frozen
# edgar_filings fetches into its own folder for this run (same function, only the cache location differs)
evt.edgar_filings = partial(evt.edgar_filings, cache=work / f"edgar_{pd.Timestamp.now():%Y%m%d}")
e = evt.add_release(e, env("SEC_USER_AGENT"), pd.read_csv(op).set_index("event_ticker"))
keep = pr.after_cutoff(e.release_ts, a.cutoff)
skipped += [dict(event_ticker=x, reason=f"release not after {a.cutoff} ET (or no release time)") for x in e.event_ticker[~keep]]
e = e[keep].reset_index(drop=True)
if e.empty:
    sys.exit("no event released after the cutoff")
head, prec = evt.candle_checks(e, m, "snap_headline_ts", RAWDIR), evt.candle_checks(e, m, "snap_precise_ts", RAWDIR)
e["release_suspect"] = evt.suspect_release(e)
e["snap_excluded"] = head.all_extreme.values | prec.all_extreme.values | e.release_suspect
e["realized"] = e.realized_kalshi
skipped += [dict(event_ticker=x, reason="snap_excluded (ladder looked resolved, or release time suspect)") for x in e.event_ticker[e.snap_excluded]]

# ----------------------------------------------------------------------------- densities (frozen build_density) and the M4 main sample
tickers = [t for ts in e[~e.snap_excluded].strike_tickers for t in ts]
dens, _ = dn.build_density(events=e, candles=dn.company_candles(tickers, RAWDIR), out=work / "density_oos.parquet")
st = pd.read_parquet(work / "strikes_at_snapshot.parquet")
d1 = dens[(dens.method == "dkw") & (dens.snapshot == "T-1")].set_index("event_ticker")
x = e.set_index("event_ticker").join(d1[["median", "q10", "q90", "quality_ok"]], how="inner")
x["percent"] = x.unit == "percent"
x["week"] = x.release_ts.dt.tz_convert("America/New_York").dt.strftime("%G-W%V")
x["err"] = ev.forecast_error(x.realized, x["median"], x.percent)
x["abs_err"] = x.err.abs()
x["inside_central_80"] = (x.realized >= x.q10) & (x.realized <= x.q90)
pit = {}
for tk, g in st[st.snapshot == "T-1"].groupby("event_ticker"):        # as tools/run_m4.py
    if tk in x.index and pd.notna(x.realized[tk]) and len(g) >= 2:
        family, fit, _ = dn.fit_main(g.strike.values, g.price_last.values)
        pit[tk] = dn.cdf(g.strike.values, g.s_dkw.values, fit, family or "lognormal")(x.realized[tk])
x["pit"] = pd.Series(pit)
main = x[x.quality_ok.fillna(False).astype(bool) & ~x.percent & x.abs_err.notna()]
# decisions.md, 29 Nov (NOT pre-registered, added before any out-of-sample error was seen): percent KPIs that pass the same
# filters get a separate descriptive row, error in points from the frozen forecast_error, as M4 reports them separately
pct = x[x.quality_ok.fillna(False).astype(bool) & x.percent & x.abs_err.notna()]
pct_label = "percent KPIs, not pre-registered, descriptive"
skipped += [dict(event_ticker=t, reason="outside the M4 main sample (percent KPI, no realised value, or density quality filter)")
            for t in x.index.difference(main.index).difference(pct.index)]

s = pr.oos_summary(main.abs_err, main.week, main.inside_central_80)
summary = dict(row_type="summary", label=label, cutoff_et=a.cutoff, n_firms=main.stock_ticker.nunique(), **s,
               pit_values=";".join(f"{v:.3f}" for v in main.pit.dropna().sort_values()))
sp = pr.oos_summary(pct.abs_err, pct.week, pct.inside_central_80)     # errors in points; 0.95% does not apply: no verdict
sp.update(in_sample_median=np.nan, verdict="descriptive (not pre-registered; error in points)")
summary_pct = dict(row_type="summary", label=pct_label, cutoff_et=a.cutoff, n_firms=pct.stock_ticker.nunique(), **sp,
                   pit_values=";".join(f"{v:.3f}" for v in pct.pit.dropna().sort_values()))
cols = ["event_ticker", "firm", "stock_ticker", "kpi", "release_ts", "week", "realized", "median", "q10", "q90",
        "err", "abs_err", "inside_central_80", "pit"]
ev_rows = main.reset_index()[cols].assign(row_type="event", label=label)
pct_rows = pct.reset_index()[cols].assign(row_type="event", label=pct_label)
out.parent.mkdir(parents=True, exist_ok=True)
pd.concat([pd.DataFrame([summary, summary_pct]), ev_rows, pct_rows, pd.DataFrame(skipped).assign(row_type="skipped", label=label)],
          ignore_index=True).to_csv(out, index=False)
print(pd.DataFrame([summary, summary_pct]).T.to_string())
print(f"written: {out}")

if a.check_m4:      # the same events in the in-sample M4 tables must give the same numbers
    fc = pd.read_parquet(ROOT / "data" / "processed" / "forecasts.parquet")
    m4 = fc[(fc.forecaster == "crowd_dkw") & (fc.snapshot == "T-1")].set_index("event_ticker")
    pv = pd.read_csv(ROOT / "reports" / "tables" / "m4_pit_values.csv").set_index("event_ticker").pit
    c = pd.concat([main, pct])[["percent", "abs_err", "pit"]].join(m4[["abs_err", "quality_ok"]].rename(columns={"abs_err": "m4_abs_err"})).join(pv.rename("m4_pit"))
    print(c.to_string())
    for k, t in c.groupby("percent"):
        print("percent KPIs" if k else "level KPIs", f"({len(t)} events): max |abs_err - M4|:", float((t.abs_err - t.m4_abs_err).abs().max()),
              "| max |pit - M4|:", float((t.pit - t.m4_pit).abs().max()), "| events missing in M4:", int(t.m4_abs_err.isna().sum()))
