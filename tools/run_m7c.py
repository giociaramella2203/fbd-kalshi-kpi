"""M7c: selling long shots on Kalshi KPI ladders (docs/preregistration_28nov_longshot.md). Secondary, exploratory.

    python tools/run_m7c.py

Universe = the strikes of the M4 reliability table (T-1 snapshot, last traded price, Kalshi's settled result).
Primary: sell one "yes" on every strike priced <= 10c; mirror: buy one "yes" on every strike priced >= 90c.
Fee per contract = 0.07 x P x (1 - P) (robustness: rounded up to the next cent). Intervals: week-block bootstrap.
Writes reports/tables/m7c_longshot.csv.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi.io import INTERIM, RAW, ROOT

PROC, TAB = ROOT / "data" / "processed", ROOT / "reports" / "tables"
events = pd.read_parquet(INTERIM / "events.parquet").set_index("event_ticker")
week = events.release_ts.dt.tz_convert("America/New_York").dt.strftime("%G-W%V")
dens = pd.read_parquet(PROC / "density.parquet")
q = dens[(dens.method == "dkw") & (dens.snapshot == "T-1")].set_index("event_ticker").quality_ok
st = pd.read_parquet(PROC / "strikes_at_snapshot.parquet")
st = st[st.snapshot == "T-1"]
mk = pd.concat([pd.read_parquet(f, columns=["ticker", "result"]) for f in sorted((RAW / "kalshi" / "company").glob("markets_part*.parquet"))])
mk = mk[mk.result.isin(["yes", "no"])].drop_duplicates("ticker").set_index("ticker").result.eq("yes").astype(float)
r = st.join(mk.rename("y"), on="ticker").dropna(subset=["y"])
r["quality_ok"] = r.event_ticker.map(q).fillna(False).astype(bool)
r["week"] = r.event_ticker.map(week)
r["firm"] = r.event_ticker.map(events.firm)
r["P"] = r.price_last.astype(float)

# check: the universe is the M4 reliability universe
rel = pd.read_csv(TAB / "m4_reliability.csv")
n_main = int(rel[(rel["sample"] == "main") & (rel.price_bin == "all")].n_strikes.iloc[0])
assert int(r.quality_ok.sum()) == n_main, (int(r.quality_ok.sum()), n_main)


def fee(p, rounded):
    f = 0.07 * p * (1 - p)
    return np.ceil(f * 100 - 1e-9) / 100 if rounded else f


def week_boot(t, col, n=9999, seed=20598):
    g = t.groupby("week")[col].agg(["sum", "count"])
    s, c = g["sum"].values, g["count"].values
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(g), (n, len(g)))
    return np.percentile(s[pick].sum(1) / c[pick].sum(1), [2.5, 97.5])


rows = []
for side, mask_fn, sign in (("sell yes at <= 10c (primary)", lambda t: t.P <= 0.10, -1), ("buy yes at >= 90c (mirror)", lambda t: t.P >= 0.90, +1)):
    for sample, base in (("main", r[r.quality_ok]), ("full", r)):
        for rounded in (False, True):
            t = base[mask_fn(base)].copy()
            t["gross"] = sign * (t.y - t.P)                     # sell yes: P - y ; buy yes: y - P
            t["net"] = t.gross - fee(t.P, rounded)
            t["capital"] = np.where(sign < 0, 1 - t.P, t.P)
            t["ret"] = t.net / t.capital
            ok = t.event_ticker.nunique() >= 10 and t.week.nunique() >= 5
            gci = week_boot(t, "gross") if ok else [np.nan, np.nan]
            nci = week_boot(t, "net") if ok else [np.nan, np.nan]
            rows.append(dict(rule=side, sample=sample, fee=("rounded up to the cent" if rounded else "0.07 P (1-P)"),
                             n_contracts=len(t), n_events=t.event_ticker.nunique(), n_firms=t.firm.nunique(), n_weeks=t.week.nunique(),
                             mean_price=t.P.mean(), share_yes=t.y.mean(), mean_gross=t.gross.mean(), gross_ci95=f"{gci[0]:.4f} to {gci[1]:.4f}",
                             mean_fee=(t.gross - t.net).mean(), mean_net=t.net.mean(), net_ci95=f"{nci[0]:.4f} to {nci[1]:.4f}",
                             mean_return_on_capital=t.ret.mean(), total_net_per_contract_sum=t.net.sum(),
                             verdict=("" if not ok else ("profitable after fees" if (nci[0] > 0) else "no reliable profit")) if sample == "main" else "n/a (rule is on the main sample)",
                             status="secondary, exploratory (idea from the M4 reliability table)" + ("" if ok else "; descriptive only (< 10 events or < 5 weeks)")))
out = pd.DataFrame(rows)
out.to_csv(TAB / "m7c_longshot.csv", index=False)
pd.set_option("display.width", 250)
print(out.drop(columns=["status"]).round(4).to_string())
