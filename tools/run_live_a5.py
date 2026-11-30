"""A5 (docs/preregistration_30nov_live.md): crowd forecasts for the open KPI ladders of the live snapshot.

    python kaggle/kalshi_live/push.py snapshot          (Kaggle; then)
    kaggle kernels output <user>/fbd-kalshi-live-snapshot -p data/live/2026-12-01
    python tools/run_live_a5.py

Eligible = window-eligible in the kernel (snapshot < latest close_time <= Fri 4 Dec 23:59 ET, close times within
24 h) AND the frozen KPI filter (kpi.events.classify == "kpi", kpi.events.one_event: 3+ numeric strikes).
The list is printed before anything is computed. Forecast = the frozen kpi.density.density_rows at the snapshot,
DKW row: median, q10, q90.

Adapter (reformatting only): kpi.events.one_event wants a firm_map row (firm, stock_ticker, listing, cik). For a series
missing from data/reference/firm_map.csv it gets one built from the contract rule ("If <firm> reports ..."), with empty
ticker / listing / cik, which A5 does not use. A strike multiplier the frozen code cannot read is set to 1 (ladder
units) and flagged; scoring puts the outcome on the same units.

Writes reports/live/live_forecasts.csv (one row per eligible event) and reports/live/live_universe.csv (every open
event in the snapshot with the reason it is in or out).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi import density as dn
from kpi import events as evt
from kpi.io import REFERENCE, ROOT

ap = argparse.ArgumentParser()
ap.add_argument("--raw", default=str(ROOT / "data" / "live" / "2026-12-01"))
ap.add_argument("--out-dir", default=str(ROOT / "reports" / "live"), help="only for tests")
a = ap.parse_args()
RAW, OUT = Path(a.raw), Path(a.out_dir)
snap = pd.Timestamp(json.loads((RAW / "snapshot.json").read_text())["snapshot_utc"])
try:
    win = pd.read_csv(RAW / "window_events.csv")
except pd.errors.EmptyDataError:                 # the kernel found no open company event at all
    win = pd.DataFrame(columns=["event_ticker", "series_ticker", "status", "release_proxy_utc", "total_volume", "title"])
fm = pd.read_csv(REFERENCE / "firm_map.csv", dtype={"cik": "Int64"}, keep_default_na=False, na_values={"cik": [""]}).set_index("series_ticker")


def firm_row(series, rule):
    """firm_map row, or one built from the rule text (adapter: reformats the input of the frozen one_event)."""
    if series in fm.index:
        return fm.loc[series]
    hit = evt.KPI_RULE.match(rule or "")
    return pd.Series(dict(firm=hit.group("firm") if hit else series, stock_ticker="", listing="", cik=pd.NA))


# ----------------------------------------------------------------------------- 1. who is eligible (printed first)
universe, events = win.assign(reason=win.status), []
m = evt.load_markets(RAW) if (win.status == "eligible").any() else pd.DataFrame()
for i, w in win[win.status == "eligible"].iterrows():
    g = m[m.event_ticker == w.event_ticker]
    rule = g.rules_primary.iloc[0]
    klass, why = evt.classify(w.series_ticker, rule)
    if klass != "kpi":
        universe.loc[i, "reason"] = f"not a company KPI ladder ({why})"
        continue
    e = evt.one_event(w.event_ticker, g, firm_row(w.series_ticker, rule))
    if not e["_ladder_ok"]:
        universe.loc[i, "reason"] = f"fewer than {evt.MIN_STRIKES} numeric strikes"
        continue
    universe.loc[i, "reason"] = "ELIGIBLE"
    events.append(dict(e, release_proxy_utc=pd.Timestamp(w.release_proxy_utc)))
OUT.mkdir(parents=True, exist_ok=True)
universe.sort_values(["reason", "event_ticker"]).to_csv(OUT / "live_universe.csv", index=False)
print(f"snapshot {snap.isoformat()}: {len(win)} open company events, {(win.status == 'eligible').sum()} in the window, "
      f"{len(events)} ELIGIBLE")
print(universe[universe.status != "outside window"][["event_ticker", "release_proxy_utc", "total_volume", "reason"]].to_string(index=False)
      if len(universe) else "(no open events)")
if not events:
    print("ZERO eligible events (pre-registered fallback: report it, do not extend the window)")

# ----------------------------------------------------------------------------- 2. forecasts (frozen density_rows, DKW)
COLS = ["event_ticker", "company", "kpi", "expected_release_utc", "snapshot_utc", "horizon_days", "n_strikes", "volume",
        "median", "p10", "p90", "headline", "unit", "fiscal_period", "n_strikes_priced", "strike_mult", "flags", "quality_ok", "status"]
rows = []
candles = dn.company_candles([t for e in events for t in e["strike_tickers"]], RAW) if events else None
for e in events:
    mult, flags = e["strike_mult"], []
    if not np.isfinite(mult):
        mult, flags = 1.0, ["strike_mult_unreadable: ladder units"]
    d = dn.density_rows(e["strike_tickers"], e["strikes"], mult, candles[candles.ticker.isin(e["strike_tickers"])], snap)
    dkw = next((r for r in d if r["method"] == "dkw"), None)
    rows.append(dict(event_ticker=e["event_ticker"], company=e["firm"], kpi=e["kpi"], expected_release_utc=e["release_proxy_utc"].isoformat(),
                     snapshot_utc=snap.isoformat(), horizon_days=round((e["release_proxy_utc"] - snap).total_seconds() / 86400, 2),
                     n_strikes=e["n_strikes"], volume=e["volume_contracts"],
                     median=dkw["median"] if dkw else np.nan, p10=dkw["q10"] if dkw else np.nan, p90=dkw["q90"] if dkw else np.nan,
                     headline=False, unit=e["unit"], fiscal_period=e["fiscal_period"],
                     n_strikes_priced=dkw["n_strikes_used"] if dkw else 0, strike_mult=mult, flags=";".join(flags + e["kflags"]),
                     quality_ok=dkw["quality_ok"] if dkw else False,
                     status="forecast" if dkw else "no forecast: fewer than 2 strikes traded before the snapshot"))
f = pd.DataFrame(rows, columns=COLS)
has = f[f.status == "forecast"]
if len(has):                                    # headline: highest total volume; ties -> first ticker alphabetically
    f.loc[has.sort_values(["volume", "event_ticker"], ascending=[False, True]).index[0], "headline"] = True
f.sort_values(["headline", "volume"], ascending=False).to_csv(OUT / "live_forecasts.csv", index=False)
with pd.option_context("display.width", 250, "display.max_columns", 30):
    print(f[COLS[:12]].to_string(index=False) if len(f) else "(no forecasts)")
print(f"written: {OUT / 'live_forecasts.csv'}, {OUT / 'live_universe.csv'}")
