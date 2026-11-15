"""Per-shard, per-category events / markets / candles of the pre-training downloads (one part file at a time)."""
import glob, json, pandas as pd, pyarrow.parquet as pq
rows = []
for n in range(4):
    d = f"data/raw/kalshi/pretrain_{n}"
    m = pd.concat(pd.read_parquet(f, columns=["ticker", "event_ticker", "bucket"]) for f in sorted(glob.glob(d + "/markets_part*.parquet")))
    m = m.drop_duplicates("ticker")
    cat = m.set_index("ticker")["bucket"]
    nc = pd.Series(0, index=cat.index, dtype="int64")
    for f in sorted(glob.glob(d + "/candles_part*.parquet")):
        if pq.ParquetFile(f).metadata.num_rows == 0:  # empty part file (shard 3, part157) has no columns
            continue
        nc = nc.add(pd.read_parquet(f, columns=["ticker"])["ticker"].value_counts(), fill_value=0)
    nc = nc.reindex(cat.index).fillna(0)
    g = pd.DataFrame({"bucket": cat, "event": m.set_index("ticker")["event_ticker"], "c": nc, "has": nc > 0})
    p = json.load(open(d + "/progress.json"))
    for b, x in g.groupby("bucket"):
        rows.append(dict(shard=n, category=b, events=x.event.nunique(), markets=len(x), candles=int(x.c.sum()), mkts_no_candles=int((~x.has).sum())))
    print(n, "markets in files", len(m), "progress done", p["markets_done"], "no candles", int((~g.has).sum()), p["markets_without_candles"])
t = pd.DataFrame(rows)
t.to_csv("reports/tables/pretrain_counts.csv", index=False)
print(t.to_string()); print(t.groupby("category")[["events","markets","candles"]].sum()); print(t[["events","markets","candles"]].sum())
