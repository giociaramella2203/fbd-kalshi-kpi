"""
Kalshi downloader, meant to run as a Kaggle kernel (Kalshi is blocked from Italy).

MODE = "company"  -> all company KPI / earnings ladder events: market metadata (incl. contract
                     rules text) + candlesticks for every strike.
MODE = "pretrain" -> non-company ladder events (economics, financials, climate, crypto) for the
                     CNN pre-training pool. Economics is taken in full; other categories are
                     sampled. Split into shards so each Kaggle run stays under the time limit.

Outputs (in /kaggle/working, or ./out when run locally):
  series.csv               series considered
  markets_part*.parquet    one row per market (strike) with metadata and rules text
  candles_part*.parquet    one row per market x candle period
  progress.json            what was done / what is left, run stats

Only public endpoints are used; no API key. Field names are handled defensively because the
API has both legacy (cents, integer) and newer (*_dollars / *_fp string) fields.
"""

import hashlib
import json
import os
import time
from datetime import datetime, timezone

import pandas as pd
import requests

# ------------------------------------------------------------------ CONFIG (edit before pushing)
MODE = "company"            # "company" or "pretrain"
SHARD, N_SHARDS = 0, 1      # pretrain: e.g. N_SHARDS = 4 and run SHARD = 0,1,2,3 as separate runs
PRETRAIN_SAMPLE_PER_CATEGORY = {  # max ladder events per category in pretrain mode (None = all)
    "economics": None,
    "financials": 3000,
    "climate": 3000,
    "crypto": 1500,
}
TIME_BUDGET_H = 11.0        # stop cleanly before Kaggle's ~12 h limit
SLEEP_S = 0.12              # politeness delay between calls
FLUSH_EVERY = 500           # markets per parquet part
LADDER_MIN_STRIKES = 3
# -----------------------------------------------------------------------------------------------

BASE = "https://api.elections.kalshi.com/trade-api/v2"
OUT = "/kaggle/working" if os.path.isdir("/kaggle/working") else "./out"
os.makedirs(OUT, exist_ok=True)
T0 = time.time()
S = requests.Session()
S.headers.update({"Accept": "application/json", "User-Agent": "bocconi-fbd-research/0.2"})

KPI_WORDS = ["deliver", "production", "produce", "subscriber", "users", "rides", "trips", "bookings",
             "customers", "accounts", "volume", "stores", "units", "shipments", "revenue", "eps",
             "earnings", "kpi", "guidance", "nights", "orders", "members", "comp", "sales"]
NON_COMPANY_WORDS = ["deepseek", "openai", "deepswe", "board member"]
PRETRAIN_CATS = {"econom": "economics", "financ": "financials", "climate": "climate",
                 "weather": "climate", "crypto": "crypto"}


def out_of_time():
    return (time.time() - T0) / 3600 > TIME_BUDGET_H


def get(path, params=None, tries=5):
    url = path if path.startswith("http") else BASE + path
    for i in range(tries):
        try:
            r = S.get(url, params=params, timeout=30)
        except requests.RequestException:
            time.sleep(2 ** i)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(2 ** i)
            continue
        if r.status_code >= 400:
            return None  # e.g. 404: caller tries the other endpoint
        time.sleep(SLEEP_S)
        return r.json()
    return None


def paginate(path, params, key, max_pages=None):
    params, out, cursor, pages = dict(params, limit=1000), [], None, 0
    while True:
        if cursor:
            params["cursor"] = cursor
        data = get(path, params)
        if not data:
            break
        out.extend(data.get(key) or [])
        cursor, pages = data.get("cursor"), pages + 1
        if not cursor or (max_pages and pages >= max_pages):
            break
    return out


def is_company_series(s):
    cat = (s.get("category") or "").lower()
    blob = f"{s.get('title', '')} {' '.join(s.get('tags') or [])}".lower()
    if any(w in blob for w in NON_COMPANY_WORDS):
        return False
    company_cat = any(c in cat for c in ("compan", "financ", "earn", "tech"))
    return company_cat and any(w in blob for w in KPI_WORDS) and "mention" not in blob


def pretrain_bucket(s):
    cat = (s.get("category") or "").lower()
    title = (s.get("title") or "").lower()
    if any(w in title for w in ("kpi", "earnings", "mention")):
        return None
    for k, v in PRETRAIN_CATS.items():
        if k in cat:
            return v
    return None


def in_shard(event_ticker):
    h = int(hashlib.md5(event_ticker.encode()).hexdigest(), 16)
    return h % N_SHARDS == SHARD


def settled_markets(series_ticker, max_pages=None):
    live = paginate("/markets", {"series_ticker": series_ticker, "status": "settled"}, "markets", max_pages)
    hist = paginate("/historical/markets", {"series_ticker": series_ticker}, "markets", max_pages)
    for m in live:
        m["_source"] = "live"
    for m in hist:
        m["_source"] = "historical"
    seen, out = set(), []
    for m in live + hist:
        if m.get("ticker") not in seen:
            seen.add(m.get("ticker"))
            out.append(m)
    return out


def to_ts(x):
    if not x:
        return None
    return int(pd.Timestamp(x).timestamp())


def candles(series_ticker, m):
    """Candlesticks for one market; interval chosen from the market's lifetime."""
    o, c = to_ts(m.get("open_time")), to_ts(m.get("close_time"))
    if not o or not c or c <= o:
        return []
    life = c - o
    interval = 1440 if life >= 3 * 86400 else (60 if life >= 6 * 3600 else 1)
    step = interval * 60 * 4000  # keep each request well under any per-call candle limit
    paths = [f"/series/{series_ticker}/markets/{m['ticker']}/candlesticks",
             f"/historical/markets/{m['ticker']}/candlesticks"]
    if m.get("_source") == "historical":
        paths.reverse()
    for p in paths:
        rows, ok = [], False
        for start in range(o, c + 1, step):
            data = get(p, {"start_ts": start, "end_ts": min(start + step, c + 3600),
                           "period_interval": interval})
            if data is None:
                break
            ok = True
            for k in data.get("candlesticks") or []:
                k = pd.json_normalize(k, sep="_").iloc[0].to_dict()
                k.update(ticker=m["ticker"], period_interval=interval)
                rows.append(k)
        if ok:
            return rows
    return []


MARKET_FIELDS = ["ticker", "event_ticker", "title", "subtitle", "yes_sub_title", "no_sub_title",
                 "status", "result", "open_time", "close_time", "expiration_time",
                 "settlement_value", "settlement_value_dollars", "expiration_value",
                 "strike_type", "floor_strike", "cap_strike", "custom_strike",
                 "volume", "volume_fp", "open_interest", "open_interest_fp",
                 "last_price", "last_price_dollars", "rules_primary", "rules_secondary", "_source"]


def main():
    series = paginate("/series", {}, "series")
    if MODE == "company":
        chosen = [dict(s, _bucket="company") for s in series if is_company_series(s)]
    else:
        chosen = []
        for s in series:
            b = pretrain_bucket(s)
            if b:
                chosen.append(dict(s, _bucket=b))
    pd.DataFrame(chosen).to_csv(f"{OUT}/series_{MODE}_shard{SHARD}.csv", index=False)
    print(f"{MODE}: {len(chosen)} series selected out of {len(series)}")

    # collect settled ladder markets per series
    per_bucket_count, todo = {}, []
    for s in chosen:
        if out_of_time():
            break
        mk = settled_markets(s["ticker"], max_pages=None if MODE == "company" else 20)
        if not mk:
            continue
        ev = pd.Series([m.get("event_ticker") for m in mk]).value_counts()
        ladders = set(ev[ev >= LADDER_MIN_STRIKES].index)
        for e in sorted(ladders):
            if MODE == "pretrain":
                if not in_shard(e):
                    continue
                cap = PRETRAIN_SAMPLE_PER_CATEGORY.get(s["_bucket"])
                n = per_bucket_count.get(s["_bucket"], 0)
                if cap is not None and n >= cap // N_SHARDS:
                    continue
                per_bucket_count[s["_bucket"]] = n + 1
            for m in mk:
                if m.get("event_ticker") == e:
                    todo.append((s["ticker"], s["_bucket"], m))
    print(f"markets to download: {len(todo)}; events per bucket: {per_bucket_count}")

    mrows, crows, part, done = [], [], 0, 0
    for st, bucket, m in todo:
        if out_of_time():
            break
        rec = {k: m.get(k) for k in MARKET_FIELDS}
        rec.update(series_ticker=st, bucket=bucket)
        mrows.append(rec)
        crows.extend(candles(st, m))
        done += 1
        if done % FLUSH_EVERY == 0:
            pd.DataFrame(mrows).to_parquet(f"{OUT}/markets_part{part:03d}.parquet", index=False)
            pd.DataFrame(crows).to_parquet(f"{OUT}/candles_part{part:03d}.parquet", index=False)
            mrows, crows, part = [], [], part + 1
            print(f"  {done}/{len(todo)} markets, {(time.time() - T0) / 60:.0f} min")
    if mrows:
        pd.DataFrame(mrows).to_parquet(f"{OUT}/markets_part{part:03d}.parquet", index=False)
        pd.DataFrame(crows).to_parquet(f"{OUT}/candles_part{part:03d}.parquet", index=False)

    left = [m.get("ticker") for _, _, m in todo[done:]]
    json.dump({"mode": MODE, "shard": SHARD, "n_shards": N_SHARDS,
               "finished_utc": datetime.now(timezone.utc).isoformat(),
               "markets_done": done, "markets_left": len(left), "left_tickers": left,
               "hours": round((time.time() - T0) / 3600, 2), "events_per_bucket": per_bucket_count},
              open(f"{OUT}/progress.json", "w"), indent=2)
    print(f"done: {done} markets, {len(left)} left, {(time.time() - T0) / 3600:.2f} h")


if __name__ == "__main__":
    main()
