"""Per-shard counts of the M8 step 3b extra downloads (pretrain_x0..x2): events and markets per bucket from the
markets tables, candle rows from parquet metadata (no candle row is read, D20), progress.json for the rest.
    python tools/extra_counts.py     -> reports/tables/cnn/extra_shard_counts.csv
"""
import glob
import json

import pandas as pd
import pyarrow.parquet as pq

rows, tot = [], {"markets_done": 0, "markets_left": 0, "markets_without_candles": 0}
seen = set()
for n in range(3):
    d = f"data/raw/kalshi/pretrain_x{n}"
    m = pd.concat(pd.read_parquet(f, columns=["ticker", "event_ticker", "bucket"]) for f in sorted(glob.glob(d + "/markets_part*.parquet"))).drop_duplicates("ticker")
    p = json.load(open(d + "/progress.json"))
    rows_candles = sum(pq.ParquetFile(f).metadata.num_rows for f in glob.glob(d + "/candles_part*.parquet"))
    for b, x in m.groupby("bucket"):
        rows.append(dict(shard=n, bucket=b, events=x.event_ticker.nunique(), markets=len(x)))
    rows.append(dict(shard=n, bucket="ALL", events=m.event_ticker.nunique(), markets=len(m), markets_done=p["markets_done"], markets_left=p["markets_left"],
                     markets_without_candles=p["markets_without_candles"], candle_rows=rows_candles, hours=p["hours"], events_per_bucket_progress=json.dumps(p["events_per_bucket"])))
    assert not (set(m.ticker) & seen), "a market is in two shards"
    seen |= set(m.ticker)
t = pd.DataFrame(rows)
t.to_csv("reports/tables/cnn/extra_shard_counts.csv", index=False)
pd.set_option("display.width", 250)
print(t.to_string(index=False))
print("TOTAL events per bucket:", t[t.bucket != "ALL"].groupby("bucket").events.sum().to_dict(), "| markets:", int(t[t.bucket == "ALL"].markets.sum()),
      "| left:", int(t.markets_left.sum()), "| candle rows:", int(t.candle_rows.sum()))
