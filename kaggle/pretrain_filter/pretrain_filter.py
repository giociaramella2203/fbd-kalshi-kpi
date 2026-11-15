"""D19 v4 / D20: which pre-training events the CNN image builder may use, and each event's label snapshot.
RUNS AS A KAGGLE KERNEL (D20): it reads the 9 million candles of the dataset <user>/fbd-kalshi-data.

Per-series snapshot rule from data/interim/pretrain_series.csv (embedded by push.py; built by
tools/build_pretrain_series.py):
  release           snapshot = close                    (economics)
  before_local_day  snapshot = close - 25 hours         (daily climate)
  before_et_day     snapshot = midnight US Eastern at the start of the close date   (daily financials)
  excluded          series not used
"close" is the EARLIEST close time among the event's strikes (5% of events have strikes that close at
different times; the earliest is the safe choice).
Every event gets one `reason`: excluded_series, no_price_at_snapshot (no strike has traded at or before the
snapshot; the realised outcome is never used) or keep.
Outputs in /kaggle/working: pretrain_events_keep.csv, pretrain_filter_counts.csv.
"""
EMBEDDED = {}
import glob, io, os
import numpy as np, pandas as pd, pyarrow.parquet as pq

rules = pd.read_csv(io.StringIO(EMBEDDED["data/interim/pretrain_series.csv"])).set_index("series_ticker")
ROOT = "/kaggle/input"
OUT = "/kaggle/working" if os.path.isdir("/kaggle/working") else "."
dirs = sorted({os.path.dirname(p) for p in glob.glob(f"{ROOT}/**/pretrain_*/markets_part000.parquet", recursive=True)})
assert len(dirs) >= 4, dirs      # pretrain_0..3 and, from M8 step 3b, pretrain_x<k>
cols = ["ticker", "event_ticker", "series_ticker", "bucket", "open_time", "close_time"]
m = pd.concat(pd.concat(pd.read_parquet(f, columns=cols) for f in sorted(glob.glob(d + "/markets_part*.parquet"))).drop_duplicates("ticker") for d in dirs)
m = m.drop_duplicates("ticker").reset_index(drop=True)
m["o"] = pd.to_datetime(m.open_time, utc=True, format="ISO8601")
m["c"] = pd.to_datetime(m.close_time, utc=True, format="ISO8601")

g = m.groupby("event_ticker")
ev = pd.DataFrame({"series_ticker": g.series_ticker.first(), "bucket": g.bucket.first(), "n_strikes": g.size(), "open_ts": g.o.min(), "close_ts": g.c.min()})
ev["rule"] = ev.series_ticker.map(rules.rule)
ev["partly_observed"] = ev.series_ticker.map(rules.partly_observed)
et_midnight = ev.close_ts.dt.tz_convert("America/New_York").dt.normalize().dt.tz_convert("UTC")
ev["snap_ts"] = np.select([ev.rule == "release", ev.rule == "before_local_day", ev.rule == "before_et_day"],
                          [ev.close_ts, ev.close_ts - pd.Timedelta(hours=25), et_midnight], default=pd.NaT)
ev["snap_ts"] = pd.to_datetime(ev.snap_ts, utc=True)

# number of strikes with a trade at or before the snapshot, one candle file at a time
EPOCH = pd.Timestamp("1970-01-01", tz="UTC")
snap_s = m.ticker.map(m.set_index("ticker").event_ticker.map((ev.snap_ts - EPOCH).dt.total_seconds()))
snap_s.index = m.ticker
priced = set()
for d in dirs:
    for f in sorted(glob.glob(d + "/candles_part*.parquet")):
        pf = pq.ParquetFile(f)
        if not pf.metadata.num_rows:
            continue
        have = [k for k in ("price_close", "price_close_dollars") if k in pf.schema_arrow.names]      # two generations of field names
        c = pd.read_parquet(f, columns=["ticker", "end_period_ts"] + have)
        p = pd.concat([pd.to_numeric(c[k], errors="coerce") for k in have], axis=1).bfill(axis=1).iloc[:, 0]
        priced.update(c.ticker[p.notna() & (c.end_period_ts <= c.ticker.map(snap_s))].unique())
m["priced"] = m.ticker.isin(priced)
ev["n_priced_at_snap"] = m.groupby("event_ticker").priced.sum()
ev["reason"] = np.where(ev.rule.isin(["excluded"]) | ev.rule.isna(), "excluded_series", np.where(ev.n_priced_at_snap == 0, "no_price_at_snapshot", "keep"))
ev["life_h_to_snap"] = (ev.snap_ts - ev.open_ts).dt.total_seconds() / 3600
ev.reset_index().to_csv(f"{OUT}/pretrain_events_keep.csv", index=False)

t = ev.groupby("bucket").reason.value_counts().unstack(fill_value=0).reindex(columns=["excluded_series", "no_price_at_snapshot", "keep"], fill_value=0)
t.insert(0, "events", t.sum(axis=1))
t.loc["total"] = t.sum()
t["pct_removed"] = (100 * (t.events - t.keep) / t.events).round(1)
t.reset_index().to_csv(f"{OUT}/pretrain_filter_counts.csv", index=False)
print(t.to_string())
k = ev[ev.reason == "keep"]
print(k.groupby("bucket").agg(events=("rule", "size"), partly_observed=("partly_observed", "sum"), median_hours_open_to_snap=("life_h_to_snap", "median"),
                              median_priced=("n_priced_at_snap", "median"), first_close=("close_ts", "min"), last_close=("close_ts", "max")).to_string())
print(k.groupby(["bucket", k.close_ts.dt.strftime("%Y-%m")]).size().unstack(0, fill_value=0).tail(24).to_string())
