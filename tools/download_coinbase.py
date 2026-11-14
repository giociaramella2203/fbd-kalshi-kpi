"""
Coinbase Exchange daily candles for every USD-quoted product since 2023-01-01 (public API, no key).

Output: data/raw/coinbase/daily_usd_candles.csv, one row per product x UTC day:
  product_id, date, low, high, open, close, volume (base units), usd_vol_approx (= volume * close)
`usd_vol_approx` is an approximation of USD notional: the daily candle has no VWAP, so intraday
price moves make it slightly off. Products list (with status) -> data/raw/coinbase/products.csv.
Candles are requested in 300-day chunks (API maximum is 300 per call).
"""
import os
import time
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import requests

BASE = "https://api.exchange.coinbase.com"
START = date(2023, 1, 1)
OUT_DIR = "data/raw/coinbase"
S = requests.Session()
S.headers["User-Agent"] = "bocconi-fbd-research/0.2"


def get(path, params=None, tries=6):
    for i in range(tries):
        r = S.get(BASE + path, params=params, timeout=30)
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(2 ** i)
            continue
        if r.status_code == 404:
            return None
        r.raise_for_status()
        time.sleep(0.15)
        return r.json()
    raise RuntimeError(f"gave up on {path} {params}")


def product_candles(pid, end):
    rows, s = [], START
    while s <= end:
        e = min(s + timedelta(days=299), end)
        t0 = datetime(s.year, s.month, s.day, tzinfo=timezone.utc)
        t1 = datetime(e.year, e.month, e.day, tzinfo=timezone.utc) + timedelta(days=1) - timedelta(seconds=1)
        data = get(f"/products/{pid}/candles", {"granularity": 86400, "start": t0.isoformat(), "end": t1.isoformat()})
        rows += data or []
        s = e + timedelta(days=1)
    df = pd.DataFrame(rows, columns=["ts", "low", "high", "open", "close", "volume"])
    df.insert(0, "product_id", pid)
    df.insert(1, "date", pd.to_datetime(df.pop("ts"), unit="s", utc=True).dt.date)
    return df


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    prods = pd.DataFrame(get("/products"))
    prods.to_csv(f"{OUT_DIR}/products.csv", index=False)
    usd = prods[prods.quote_currency == "USD"].id.tolist()
    print(f"{len(prods)} products, {len(usd)} USD-quoted")
    end = datetime.now(timezone.utc).date() - timedelta(days=1)  # last complete UTC day
    parts, empty = [], []
    for i, pid in enumerate(usd, 1):
        df = product_candles(pid, end)
        (parts if len(df) else empty).append(df if len(df) else pid)
        if i % 50 == 0:
            print(f"  {i}/{len(usd)}", flush=True)
    out = pd.concat(parts).drop_duplicates(["product_id", "date"]).sort_values(["product_id", "date"])
    out["usd_vol_approx"] = out.volume * out.close
    out.to_csv(f"{OUT_DIR}/daily_usd_candles.csv", index=False)
    print(f"rows: {len(out):,}; products with data: {out.product_id.nunique()}; no data: {len(empty)}; "
          f"dates {out.date.min()} .. {out.date.max()}")


if __name__ == "__main__":
    main()
