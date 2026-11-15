"""D19 (v2): event filters for the CNN image builder, from information available at the label snapshot only.

Snapshot proxy (until data/interim/pretrain_series.csv exists, plan F5/D4): economics = last candle before the
market closes (release-type); other categories = close - 24 h if the event's lifetime >= 24 h (daily measured
period), else close - 1 h (hourly). Price per strike = last candle close at or before the snapshot.
Central region = strike whose price is closest to 0.50 (bucket ladders: the highest-priced bucket) +/- 1 neighbour.
The realised outcome is never used.
"""
import glob, numpy as np, pandas as pd, pyarrow.parquet as pq
DROP_SERIES = {"KXEURUSDH", "KXUSDJPYH"}
cols = ["ticker","event_ticker","series_ticker","bucket","strike_type","floor_strike","cap_strike","open_time","close_time"]
M, P = [], []
for n in range(4):
    d = f"data/raw/kalshi/pretrain_{n}"
    M.append(pd.concat(pd.read_parquet(f, columns=cols) for f in sorted(glob.glob(d + "/markets_part*.parquet"))).drop_duplicates("ticker"))
m = pd.concat(M, ignore_index=True)
EPOCH = pd.Timestamp("1970-01-01", tz="UTC")  # (ts - EPOCH) avoids datetime64 unit differences
m["o"] = (pd.to_datetime(m.open_time, utc=True, format="ISO8601") - EPOCH).dt.total_seconds()
m["c"] = (pd.to_datetime(m.close_time, utc=True, format="ISO8601") - EPOCH).dt.total_seconds()
g = m.groupby("event_ticker")
life = g.c.max() - g.o.min()
ev0 = pd.DataFrame({"close": g.c.max(), "life": life, "bucket": g.bucket.first()})
ev0["lead"] = np.where(ev0.bucket == "economics", 0, np.where(ev0.life >= 24 * 3600, 24 * 3600, 3600))
ev0["snap"] = ev0.close - ev0.lead
m["snap"] = m.event_ticker.map(ev0.snap)
snap = m.set_index("ticker").snap
for n in range(4):
    d = f"data/raw/kalshi/pretrain_{n}"
    for f in sorted(glob.glob(d + "/candles_part*.parquet")):
        if not pq.ParquetFile(f).metadata.num_rows: continue
        have = [k for k in ("price_close", "price_close_dollars") if k in pq.ParquetFile(f).schema_arrow.names]  # old parts lack *_dollars
        c = pd.read_parquet(f, columns=["ticker", "end_period_ts"] + have)
        c["p"] = pd.concat([pd.to_numeric(c[k]) for k in have], axis=1).bfill(axis=1).iloc[:, 0]
        c = c[c.p.notna() & (c.end_period_ts <= c.ticker.map(snap))]
        P.append(c.sort_values("end_period_ts").groupby("ticker").tail(1)[["ticker", "end_period_ts", "p"]])
P = pd.concat(P).sort_values("end_period_ts").groupby("ticker").tail(1).set_index("ticker").p
m["p"] = m.ticker.map(P); m["thr"] = m.floor_strike.fillna(m.cap_strike)
rows = []
for e, x in m.groupby("event_ticker"):
    x = x.sort_values("thr"); p = x.p.values
    r = dict(event_ticker=e, bucket=x.bucket.iloc[0], series_ticker=x.series_ticker.iloc[0], n_strikes=len(x), n_priced_at_snap=int(np.isfinite(p).sum()), center=np.nan, center_price=np.nan)
    if np.isfinite(p).any():
        bucketish = (x.strike_type == "between").mean() > .5
        i = int(np.nanargmax(np.where(np.isfinite(p), p, -1))) if bucketish else int(np.nanargmin(np.where(np.isfinite(p), abs(p - .5), 9)))
        r["center"], r["center_price"] = x.ticker.iloc[i], p[i]
        r["region_priced"] = int(np.isfinite(p[max(i - 1, 0):i + 2]).sum())
    rows.append(r)
ev = pd.DataFrame(rows)
ev["reason"] = np.where(ev.series_ticker.isin(DROP_SERIES), "drop_series", np.where(ev.n_priced_at_snap == 0, "no_traded_central", "keep"))
ev.to_csv("reports/tables/pretrain_events_keep.csv", index=False)
g = ev.groupby("bucket")
t = pd.DataFrame({"events": g.size(), "removed_series_KXEURUSDH_KXUSDJPYH": g.apply(lambda x: (x.reason == "drop_series").sum()),
                  "removed_no_traded_central": g.apply(lambda x: (x.reason == "no_traded_central").sum())})
t["kept"] = t.events - t.iloc[:, 1] - t.iloc[:, 2]; t.loc["total"] = t.sum()
t["pct_removed"] = (100 * (t.events - t.kept) / t.events).round(2)
t.reset_index().to_csv("reports/tables/pretrain_filter_counts.csv", index=False); print(t.to_string())
print(ev[ev.reason == "keep"].groupby("bucket").center_price.describe().round(3))
