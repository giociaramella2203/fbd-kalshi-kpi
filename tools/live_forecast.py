"""A4 (docs/preregistration_17nov.md): published live forecast for one open company KPI ladder. NOT TO BE RUN before the
team says so (planned 3-4 Dec 2026).

    python kaggle/kalshi_download/push.py company_open        (Kaggle; then)
    kaggle kernels output <user>/fbd-kalshi-company-open -p data/raw/kalshi/company_open
    python tools/live_forecast.py [--raw data/raw/kalshi/company_open] [--event KXTESLA-...]

Market (rule fixed in the pre-registration): among the open company KPI ladders whose markets close after 11 Dec 2026
(the proxy for "release expected after 11 Dec"), the one with the highest Kalshi volume (kpi.prereg.pick_live_market);
--event only to reproduce a run. Density: the frozen kpi.density.density_rows (DKW, last trade carried forward) at the
download's snapshot time. Writes reports/live_forecast/<event>_<snapshot>.json (median, q10, q90, P(above each strike),
snapshot time, volume), the raw snapshot of that event (<...>_markets.csv, <...>_candles.csv) and a figure (<...>.png).
Commit these files before the talk and quote the commit SHA on the slide. One event says nothing about accuracy.
"""
import argparse
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi import density as dn
from kpi import events as evt
from kpi import prereg as pr
from kpi.io import ROOT

ap = argparse.ArgumentParser()
ap.add_argument("--raw", default=str(ROOT / "data" / "raw" / "kalshi" / "company_open"))
ap.add_argument("--event", default=None, help="only to reproduce a published run; the rule picks the market otherwise")
ap.add_argument("--out-dir", default=str(ROOT / "reports" / "live_forecast"), help="only for tests")
a = ap.parse_args()
RAWDIR = Path(a.raw)
snap_ts = pd.Timestamp(json.loads((RAWDIR / "snapshot.json").read_text())["snapshot_utc"])

m = evt.load_markets(RAWDIR)
cls = m.groupby("event_ticker").apply(lambda g: evt.classify(g.series_ticker.iloc[0], g.rules_primary.iloc[0])[0])
m = m[m.event_ticker.isin(cls.index[cls == "kpi"])]
rule_pick = pr.pick_live_market(m, after="2026-12-11")
event = a.event or rule_pick
ILLUSTRATION = event != rule_pick      # decisions.md, 17 Nov: any other market (e.g. Tesla) is shown next to the rule's pick, labelled
LABEL = "not pre-registered, illustration" if ILLUSTRATION else "pre-registered market (A4 rule)"
g = m[m.event_ticker == event]
series = g.series_ticker.iloc[0]

# strikes and unit multiplier as kpi.events.one_event does (rule of the largest strike; twin strikes: the more traded one)
ok = g[g.floor.notna() & ~g.rules_primary.str.contains("||", regex=False)]
big = ok.loc[ok.floor.abs().idxmax()]
mult = evt.strike_multiplier(big.rules_primary, big.floor, legacy=series in evt.LEGACY)
mult = mult if np.isfinite(mult) else 1.0
g = g.sort_values(["floor", "vol"], ascending=[True, False]).drop_duplicates("floor")
g = g[g.floor.notna()]
assert len(g) >= evt.MIN_STRIKES, f"{event}: fewer than {evt.MIN_STRIKES} strikes"
tickers, strikes = list(g.ticker), list(g.floor)
candles = dn.company_candles(tickers, RAWDIR)

rows = dn.density_rows(tickers, strikes, mult, candles, snap_ts)
assert rows, f"{event}: fewer than 2 strikes with a trade before the snapshot"
dkw = next(r for r in rows if r["method"] == "dkw")
st = dn.snapshot_strikes(tickers, strikes, mult, candles, snap_ts)
quotes = g.set_index("ticker")
forecast = dict(
    label=LABEL, rule_pick=rule_pick, event_ticker=event, series_ticker=series, title=g.title.iloc[0], rules=g.rules_primary.iloc[0],
    snapshot_utc=snap_ts.isoformat(), close_time_utc=g.close_time.max().isoformat(), kalshi_volume_contracts=float(g.vol.sum()),
    method="DKW, last trade carried forward (frozen kpi.density.density_rows, tag frozen-2026-11-17)",
    median=dkw["median"], q10=dkw["q10"], q90=dkw["q90"], quality_ok=bool(dkw["quality_ok"]), n_strikes_used=dkw["n_strikes_used"],
    p_above=[dict(strike=float(r.strike), p_above_repaired=float(r.s_dkw), last_trade=float(r.price_last), stale_hours=float(r.stale_hours),
                  yes_bid=quotes.yes_bid_dollars.get(r.ticker), yes_ask=quotes.yes_ask_dollars.get(r.ticker)) for r in st.itertuples()],
    note="One event says nothing about accuracy. Evaluation after the release: absolute log error of the median and the PIT value.")
out = Path(a.out_dir)
out.mkdir(parents=True, exist_ok=True)
stem = out / f"{event}_{snap_ts.strftime('%Y%m%dT%H%MZ')}{'_illustration' if ILLUSTRATION else ''}"
Path(f"{stem}.json").write_text(json.dumps(forecast, indent=2, default=str), encoding="utf-8")
g.drop(columns=["floor", "vol"]).to_csv(f"{stem}_markets.csv", index=False)
candles.to_csv(f"{stem}_candles.csv", index=False)

fig, ax = plt.subplots(figsize=(6.5, 4), facecolor="#fcfcfb")
ax.step(st.strike, st.s_dkw, where="post", color="#2a78d6", lw=2, label="P(above strike), repaired")
ax.scatter(st.strike, st.price_last, color="#52514e", s=14, zorder=3, label="last trade")
for v, lab in ((forecast["q10"], "q10"), (forecast["median"], "median"), (forecast["q90"], "q90")):
    ax.axvline(v, color="#eb6834" if lab == "median" else "#c9c8c2", lw=1.5 if lab == "median" else 1, ls="-" if lab == "median" else "--")
    ax.text(v, 1.02, lab, ha="center", fontsize=8, color="#52514e")
ax.set_ylim(0, 1.08)
ax.set_xlabel("KPI value", fontsize=9)
ax.set_ylabel("probability", fontsize=9)
ax.set_title(f"{event}: crowd forecast at {snap_ts:%d %b %Y %H:%M} UTC (median {forecast['median']:,.0f})\n[{LABEL}]", fontsize=10, loc="left")
ax.legend(frameon=False, fontsize=8)
fig.tight_layout()
fig.savefig(f"{stem}.png", dpi=300)
print(json.dumps({k: forecast[k] for k in ("label", "event_ticker", "snapshot_utc", "median", "q10", "q90", "kalshi_volume_contracts", "quality_ok")}, indent=2, default=str))
print(f"written: {stem}.json / _markets.csv / _candles.csv / .png")
