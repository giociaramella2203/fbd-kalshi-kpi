"""A5 scoring (docs/preregistration_30nov_live.md). NOT to be run before 5 Dec 2026. Descriptive only.

    python tools/score_live.py                       pushes the settle kernel, waits, downloads to data/live/settle_<UTC date>/
    python tools/score_live.py --settle-dir DIR      scores from a settle download already on disk (no Kaggle call)

Outcome = Kalshi's settlement value: the frozen kpi.events.one_event parses expiration_value and puts it on the ladder's
scale (reconcile), times the forecast's own strike multiplier, so it has the units of the forecast median. An event
whose strikes are not all resolved yes/no is "pending" and is scored by a later run.
Cross-check (human): data/live/release_check.csv with event_ticker, release_value (same units as the median),
source_url. Kalshi and the release "agree" if they are within 0.5% (level KPIs) or 0.05 points (percent KPIs). If they
differ, both are reported and the Kalshi value is scored (pre-registered).
Scores: error from the frozen kpi.evaluation.forecast_error (log error, or points for percent KPIs), its absolute
value, and whether the outcome is inside [p10, p90]. Writes reports/live/live_scores.csv and live_scores_summary.md.
"""
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi import evaluation as ev
from kpi import events as evt
from kpi.io import ROOT

LIVE, REP = ROOT / "data" / "live", ROOT / "reports" / "live"
ap = argparse.ArgumentParser()
ap.add_argument("--settle-dir", default=None)
ap.add_argument("--forecasts", default=str(REP / "live_forecasts.csv"), help="only for tests")
ap.add_argument("--snapshot-dir", default=str(LIVE / "2026-12-01"), help="only for tests")
ap.add_argument("--out-dir", default=str(REP), help="only for tests")
a = ap.parse_args()
f = pd.read_csv(a.forecasts)
f = f[f.status == "forecast"].set_index("event_ticker")
if f.empty:
    sys.exit("no forecasts to score (zero eligible events at the snapshot)")

# ----------------------------------------------------------------------------- 1. settlements (Kaggle kernel)
if a.settle_dir:
    settle = Path(a.settle_dir)
else:
    if pd.Timestamp.now(tz="America/New_York") < pd.Timestamp("2026-12-05", tz="America/New_York"):
        sys.exit("pre-registered: outcomes are not looked up before 5 Dec 2026")
    user = os.environ.get("KAGGLE_USERNAME") or sys.exit("set KAGGLE_USERNAME")
    kernel = f"{user}/fbd-kalshi-live-settle"
    settle = LIVE / f"settle_{pd.Timestamp.now(tz='UTC'):%Y-%m-%d}"
    if subprocess.call([sys.executable, str(ROOT / "kaggle" / "kalshi_live" / "push.py"), "settle", *f.index]):
        sys.exit("push failed")
    while True:                                   # poll the kernel (a few minutes)
        time.sleep(30)
        s = subprocess.run(["kaggle", "kernels", "status", kernel], capture_output=True, text=True).stdout.lower()
        print(s.strip())
        if "complete" in s:
            break
        if "error" in s or "cancel" in s:
            sys.exit(f"settle kernel failed: {s}")
    settle.mkdir(parents=True, exist_ok=True)
    subprocess.check_call(["kaggle", "kernels", "output", kernel, "-p", str(settle)])

# ----------------------------------------------------------------------------- 2. outcomes (frozen one_event)
m = evt.load_markets(settle)
series = pd.read_csv(Path(a.snapshot_dir) / "window_events.csv").set_index("event_ticker").series_ticker
stub = pd.Series(dict(firm="", stock_ticker="", listing="", cik=pd.NA))   # one_event needs a firm row; not used here
check_path = LIVE / "release_check.csv"
check = pd.read_csv(check_path).set_index("event_ticker") if check_path.exists() else pd.DataFrame(columns=["release_value", "source_url"])
rows = []
for e, r in f.iterrows():
    g = m[m.event_ticker == e].assign(series_ticker=series[e])
    pct = r.unit == "percent"
    out = dict(event_ticker=e, company=r.company, kpi=r.kpi, unit=r.unit, headline=r.headline, median=r["median"], p10=r.p10, p90=r.p90)
    resolved = len(g) and g.result.isin(["yes", "no"]).all()
    realized = evt.one_event(e, g, stub)["realized_ladder_units"] if resolved else None
    if realized is None or pd.isna(realized):
        rows.append(dict(out, status="pending" if not resolved else "settled, value not parsed"))
        continue
    a_val = float(realized) * r.strike_mult
    err = float(ev.forecast_error(a_val, r["median"], pct))
    rel = check.release_value.get(e, np.nan)
    if pd.isna(rel):
        agree = "cross-check pending"
    else:
        gap = abs(float(ev.forecast_error(rel, a_val, pct)))
        agree = "agrees" if gap <= (0.05 if pct else 0.005) else "DIFFERS (Kalshi value scored)"
    rows.append(dict(out, status="scored", outcome_kalshi=a_val, release_value=rel, release_source=check.source_url.get(e, ""),
                     release_check=agree, error=err, abs_error=abs(err), error_units="points" if pct else "log",
                     inside_80=bool(r.p10 <= a_val <= r.p90)))
s = pd.DataFrame(rows)
out = Path(a.out_dir)
out.mkdir(parents=True, exist_ok=True)
s.to_csv(out / "live_scores.csv", index=False)

# ----------------------------------------------------------------------------- 3. one-paragraph summary
sc = s[s.status == "scored"] if "status" in s else s.iloc[0:0]
parts = [f"A5 live forecasts (pre-registered 30 Nov 2026, tag prereg-live-2026-11-30): {len(f)} forecast(s), {len(sc)} scored, "
         f"{(s.status == 'pending').sum()} pending."]
if len(sc):
    parts.append(f"{int(sc.inside_80.sum())} of {len(sc)} outcomes fell inside the crowd's 80% range ({sc.inside_80.mean():.0%}).")
    for u, t in sc.groupby("error_units"):
        parts.append(f"Median absolute error, {'level KPIs (log error)' if u == 'log' else 'percent KPIs (points)'}: "
                     f"{t.abs_error.median():.4f} over {len(t)} event(s).")
    h = sc[sc.headline]
    if len(h):
        h = h.iloc[0]
        parts.append(f"Headline {h.event_ticker} ({h.company}, {h.kpi}): median {h['median']:,.4g}, 80% range {h.p10:,.4g} to {h.p90:,.4g}, "
                     f"outcome {h.outcome_kalshi:,.4g}, {'inside' if h.inside_80 else 'outside'} the range.")
    parts.append(f"Kalshi value vs company release: {', '.join(f'{k} {v}' for k, v in sc.release_check.value_counts().items())}.")
parts.append("Descriptive only: with this few events the share inside the range says nothing about calibration.")
summary = " ".join(parts)
(out / "live_scores_summary.md").write_text(summary + "\n", encoding="utf-8")
print(s.to_string(index=False))
print("\n" + summary)
