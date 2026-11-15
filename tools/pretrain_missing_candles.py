"""Diagnose pretrain markets without candles: volume, category, series, interval, central strikes."""
import glob, numpy as np, pandas as pd, pyarrow.parquet as pq
cols = ["ticker","event_ticker","series_ticker","bucket","status","result","strike_type","floor_strike","cap_strike",
        "volume_fp","open_time","close_time","_source"]
M = []
for n in range(4):
    d = f"data/raw/kalshi/pretrain_{n}"
    m = pd.concat(pd.read_parquet(f, columns=cols) for f in sorted(glob.glob(d + "/markets_part*.parquet"))).drop_duplicates("ticker")
    have = set()
    for f in sorted(glob.glob(d + "/candles_part*.parquet")):
        if pq.ParquetFile(f).metadata.num_rows:
            have |= set(pd.read_parquet(f, columns=["ticker"])["ticker"].unique())
    m["shard"] = n; m["has_candles"] = m.ticker.isin(have); M.append(m)
m = pd.concat(M, ignore_index=True)
o, c = pd.to_datetime(m.open_time, utc=True, format="ISO8601"), pd.to_datetime(m.close_time, utc=True, format="ISO8601")
life = (c - o).dt.total_seconds()
m["interval"] = np.where(life.isna() | (life <= 0), -1, np.where(life >= 30*86400, 1440, np.where(life >= 6*3600, 60, 1)))
m["vol"] = pd.to_numeric(m.volume_fp, errors="coerce").fillna(0)
m["vol_pos"] = m.vol > 0
m["missing"] = ~m.has_candles

def tab(by):
    g = m.groupby(by)
    t = pd.DataFrame({"markets": g.size(), "missing": g.missing.sum(), "missing_vol_pos": g.apply(lambda x: (x.missing & x.vol_pos).sum()),
                      "missing_no_vol": g.apply(lambda x: (x.missing & ~x.vol_pos).sum()), "vol_pos_markets": g.vol_pos.sum()})
    t["pct_missing"] = (100*t.missing/t.markets).round(2)
    t["pct_missing_with_vol"] = (100*t.missing_vol_pos/t.vol_pos_markets.replace(0, np.nan)).round(2)
    t["share_of_missing_with_vol"] = (100*t.missing_vol_pos/t.missing.replace(0, np.nan)).round(1)
    return t.reset_index()

# central strikes: 'between' with result yes, else last yes + first no around the flip (threshold ladders)
m["thr"] = m.floor_strike.fillna(m.cap_strike)
cen = []
for e, x in m.groupby("event_ticker"):
    y = x[x.result == "yes"]
    if len(y) == 0 or len(x) < 3: continue
    if (x.strike_type == "between").mean() > .5: ids = y.ticker
    else:
        x = x.sort_values("thr"); r = (x.result == "yes").values
        if r.all() or not r.any(): continue
        i = np.flatnonzero(r)[-1] if x.strike_type.iloc[0] != "less" else np.flatnonzero(~r)[-1]
        ids = x.ticker.iloc[[i, min(i+1, len(x)-1)]]
    cen += [(t, e) for t in ids]
cen = pd.DataFrame(cen, columns=["ticker","event_ticker"]).merge(m[["ticker","missing","vol_pos","bucket"]], on="ticker")
ev = cen.groupby(["bucket","event_ticker"]).agg(n_central=("ticker","size"), c_missing=("missing","sum"), c_missing_vol=("missing", lambda s: (s & cen.loc[s.index,"vol_pos"]).sum())).reset_index()
ev["lost_any"] = ev.c_missing > 0; ev["lost_all"] = ev.c_missing == ev.n_central; ev["lost_any_with_vol"] = ev.c_missing_vol > 0
evs = ev.groupby("bucket").agg(events_with_central=("event_ticker","size"), lost_any=("lost_any","sum"), lost_all=("lost_all","sum"), lost_any_with_vol=("lost_any_with_vol","sum")).reset_index()
nev = m.groupby("bucket").event_ticker.nunique()
evs["events_total"] = evs.bucket.map(nev); evs["pct_lost_any"] = (100*evs.lost_any/evs.events_with_central).round(2)

by_series = tab(["bucket","series_ticker"]); by_series = by_series.sort_values(["missing_vol_pos","missing"], ascending=False)
out = pd.concat([tab(["bucket"]).assign(level="category"), tab(["interval"]).assign(level="interval"),
                 tab(["bucket","interval"]).assign(level="category x interval"), tab(["_source"]).assign(level="source"),
                 tab(["status"]).assign(level="status"), tab(["shard"]).assign(level="shard"),
                 by_series.head(40).assign(level="series (top 40 by missing)"),
                 evs.assign(level="events losing central strikes")], ignore_index=True)
out.to_csv("reports/tables/pretrain_missing_candles.csv", index=False)
pd.set_option("display.width", 250)
print("total", len(m), "missing", m.missing.sum(), "with vol", (m.missing & m.vol_pos).sum(), "vol_pos total", m.vol_pos.sum())
for l in ["category","interval","category x interval","source","status"]: print(out[out.level==l].dropna(axis=1,how="all").to_string(index=False))
print(by_series.head(15).to_string(index=False)); print(evs.to_string(index=False))
m[m.missing & m.vol_pos].groupby("interval").open_time.agg(["min","max"]).pipe(print)
print(m[m.missing & m.vol_pos].assign(y=lambda d: d.close_time.str[:7]).y.value_counts().head(8))
