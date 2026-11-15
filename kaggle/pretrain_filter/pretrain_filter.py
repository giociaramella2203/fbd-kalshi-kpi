"""D19 v3 / D20: event filters for the CNN image builder. RUNS AS A KAGGLE KERNEL (D20), reads the dataset giociara22/fbd-kalshi-data.

Filters, in order (every event gets one `reason`):
  1. drop_series: series whose Kalshi `frequency` is hourly or fifteen_min in crypto and financials (daily financials stay);
  2. no_traded_central: no strike has a price at the label snapshot. Central region = strike whose last price at the
     snapshot is closest to 0.50 (bucket ladders: the highest-priced bucket) +/- 1 neighbour. The realised outcome is never used.
Snapshot proxy (PROVISIONAL until data/interim/pretrain_series.csv defines per-series snapshots, plan F5/D4): economics = last
candle before close (release-type); others = close - 24 h if the event lives >= 24 h, else close - 1 h.
Outputs in /kaggle/working: pretrain_events_keep.csv, pretrain_filter_counts.csv, pretrain_dropped_series.csv.
"""
import glob, os
import numpy as np, pandas as pd, pyarrow.parquet as pq
ROOT = "/kaggle/input"
OUT = "/kaggle/working" if os.path.isdir("/kaggle/working") else "."
DROP_FREQ = {"hourly", "fifteen_min"}; DROP_BUCKETS = {"crypto", "financials"}
dirs = sorted({os.path.dirname(p) for p in glob.glob(f"{ROOT}/**/pretrain_*/markets_part000.parquet", recursive=True)})
assert len(dirs) == 4, dirs
cols = ["ticker","event_ticker","series_ticker","bucket","strike_type","floor_strike","cap_strike","open_time","close_time"]
M, P = [], []
for d in dirs:
    M.append(pd.concat(pd.read_parquet(f, columns=cols) for f in sorted(glob.glob(d + "/markets_part*.parquet"))).drop_duplicates("ticker"))
m = pd.concat(M, ignore_index=True)
ser = pd.concat(pd.read_csv(p, usecols=["ticker", "frequency", "title"]) for d in dirs for p in glob.glob(f"{d}/series_pretrain_shard*.csv")).drop_duplicates("ticker").set_index("ticker")
m["freq"] = m.series_ticker.map(ser.frequency)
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
for d in dirs:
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
ev["freq"] = ev.series_ticker.map(ser.frequency)
ev["reason"] = np.where(ev.bucket.isin(DROP_BUCKETS) & ev.freq.isin(DROP_FREQ), "drop_series", np.where(ev.n_priced_at_snap == 0, "no_traded_central", "keep"))
ev.to_csv(f"{OUT}/pretrain_events_keep.csv", index=False)
g = ev.groupby("bucket")
t = pd.DataFrame({"events": g.size(), "removed_hourly_series": g.apply(lambda x: (x.reason == "drop_series").sum()),
                  "removed_no_traded_central": g.apply(lambda x: (x.reason == "no_traded_central").sum())})
t["kept"] = t.events - t.iloc[:, 1] - t.iloc[:, 2]; t.loc["total"] = t.sum()
t["pct_removed"] = (100 * (t.events - t.kept) / t.events).round(2)
t.reset_index().to_csv(f"{OUT}/pretrain_filter_counts.csv", index=False); print(t.to_string())
print(ev[ev.reason == "keep"].groupby("bucket").center_price.describe().round(3))

d = ev[ev.reason == "drop_series"].groupby(["bucket", "series_ticker"]).size().rename("events").reset_index()
d["title"] = d.series_ticker.map(ser.title); d["frequency"] = d.series_ticker.map(ser.frequency)
d.to_csv(f"{OUT}/pretrain_dropped_series.csv", index=False); print(d.to_string())
