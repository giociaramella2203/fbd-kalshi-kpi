"""D19: event filters for the CNN image builder. Writes the keep-list and per-category removal counts."""
import glob, numpy as np, pandas as pd, pyarrow.parquet as pq
DROP_SERIES = {"KXEURUSDH", "KXUSDJPYH"}
cols = ["ticker","event_ticker","series_ticker","bucket","result","strike_type","floor_strike","cap_strike"]
M = []
for n in range(4):
    d = f"data/raw/kalshi/pretrain_{n}"
    m = pd.concat(pd.read_parquet(f, columns=cols) for f in sorted(glob.glob(d + "/markets_part*.parquet"))).drop_duplicates("ticker")
    have = set()
    for f in sorted(glob.glob(d + "/candles_part*.parquet")):
        if pq.ParquetFile(f).metadata.num_rows: have |= set(pd.read_parquet(f, columns=["ticker"])["ticker"].unique())
    m["traded"] = m.ticker.isin(have)  # no candles <=> never traded (D18 follow-up)
    M.append(m)
m = pd.concat(M, ignore_index=True); m["thr"] = m.floor_strike.fillna(m.cap_strike)
rows = []
for e, x in m.groupby("event_ticker"):
    r = dict(event_ticker=e, bucket=x.bucket.iloc[0], series_ticker=x.series_ticker.iloc[0], n_strikes=len(x), central_known=False, central_traded=np.nan)
    x = x.sort_values("thr"); y = (x.result == "yes").values
    if y.any() and not y.all() or ((x.strike_type == "between").mean() > .5 and y.any()):
        # central region = strikes at the realised value (last yes / first no, or the yes bucket) +/- 1 neighbour
        if (x.strike_type == "between").mean() > .5: idx = np.flatnonzero(y)
        else:
            i = np.flatnonzero(y)[-1] if x.strike_type.iloc[0] != "less" else np.flatnonzero(~y)[-1]
            idx = np.array([i, min(i + 1, len(x) - 1)])
        lo, hi = max(idx.min() - 1, 0), min(idx.max() + 1, len(x) - 1)
        r["central_known"] = True; r["central_traded"] = bool(x.traded.iloc[lo:hi + 1].any())
    rows.append(r)
ev = pd.DataFrame(rows)
ev["reason"] = np.where(ev.series_ticker.isin(DROP_SERIES), "drop_series", np.where(ev.central_traded == False, "no_traded_central", "keep"))
ev.to_csv("reports/tables/pretrain_events_keep.csv", index=False)
g = ev.groupby("bucket")
t = pd.DataFrame({"events": g.size(), "removed_series_KXEURUSDH_KXUSDJPYH": g.apply(lambda x: (x.reason == "drop_series").sum()),
                  "removed_no_traded_central": g.apply(lambda x: (x.reason == "no_traded_central").sum()),
                  "central_unknown_kept": g.apply(lambda x: ((x.reason == "keep") & ~x.central_known).sum())})
t["kept"] = t.events - t.iloc[:, 1] - t.iloc[:, 2]; t.loc["total"] = t.sum()
t["pct_removed"] = (100 * (t.events - t.kept) / t.events).round(2)
t.reset_index().to_csv("reports/tables/pretrain_filter_counts.csv", index=False); print(t.to_string())
