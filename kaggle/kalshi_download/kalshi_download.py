"""
Kalshi downloader, meant to run as a Kaggle kernel (Kalshi is blocked from Italy).

MODE = "company"  -> all company KPI / earnings ladder events: market metadata (incl. contract
                     rules text) + candlesticks for every strike.
MODE = "pretrain" -> non-company ladder events (economics, financials, climate, crypto) for the
                     CNN pre-training pool. Economics is taken in full; other categories are
                     sampled with an equal cap per series, at random within a series (fixed seed).
                     Split into shards so each Kaggle run stays under the time limit.

MODE = "company_new"  -> A3 (docs/preregistration_17nov.md): as "company", but only events whose last market closes
                     on or after SETTLED_AFTER (UTC date). Same output files and columns as "company".
MODE = "company_open" -> A4: OPEN company KPI ladders: every strike with last trade, bid, ask, volume, open
                     interest and close time at the snapshot (column snapshot_utc), plus hourly candles up to
                     the snapshot. Extra output: snapshot.json.

Do not edit MODE / SHARD by hand: `python push.py company` or `python push.py pretrain <shard>`
writes them and pushes to one Kaggle kernel per run (fbd-kalshi-company, fbd-kalshi-pretrain-0..3).

Candle interval: company markets are always hourly (so the last price before a release can be
taken exactly). Pre-train markets: daily if open >= 30 days, hourly if >= 6 hours, else 1 minute.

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
import random
import time
from datetime import datetime, timezone

import pandas as pd
import requests

# ------------------------------------------------------------------ CONFIG (edit before pushing)
MODE = "company"            # "company", "company_new", "company_open", "pretrain", "extra_count" or "extra"   (set by push.py)
SETTLED_AFTER = None        # company_new: "YYYY-MM-DD" (UTC); events whose last market closes on or after it (set by push.py)
SHARD, N_SHARDS = 0, 1      # pretrain: 4 shards, one kernel each (set by push.py)
EXTRA_SERIES = []           # extra modes: [(series_ticker, bucket)] of the daily climate / financials series (set by push.py)
SEED = 20598                # fixed seed for the pre-train sample
KEEP_PER_SERIES = 100       # pretrain: at most this many (randomly chosen) events kept per sampled series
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


def already_downloaded():
    """Event tickers already in the attached dataset (extra modes download only what is missing)."""
    import glob
    files = glob.glob("/kaggle/input/**/markets_part*.parquet", recursive=True)
    return set(pd.concat(pd.read_parquet(f, columns=["event_ticker"]) for f in files).event_ticker) if files else set()


def in_shard(event_ticker):
    h = int(hashlib.md5(event_ticker.encode()).hexdigest(), 16)
    return h % N_SHARDS == SHARD


def shuffled(series_ticker, events):
    """Events of one series in a random order that is the same in every run and every shard."""
    events = sorted(events)
    random.Random(f"{SEED}:{series_ticker}").shuffle(events)
    return events


def series_cap(n_per_series, cap):
    """Largest equal per-series cap c such that sum(min(n, c)) <= cap (None = no cap)."""
    if cap is None:
        return None
    c = 0
    while c < max(n_per_series, default=0) and sum(min(n, c + 1) for n in n_per_series) <= cap:
        c += 1
    return c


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


def open_markets(series_ticker):
    """Markets of a series that are still open (A4 live snapshot)."""
    out = paginate("/markets", {"series_ticker": series_ticker, "status": "open"}, "markets")
    for m in out:
        m["_source"] = "live"
    return out


def closes_after(ms, date):
    """True if the last market of an event closes on or after `date` (UTC calendar date)."""
    c = [pd.Timestamp(m["close_time"]) for m in ms if m.get("close_time")]
    return bool(c) and max(c) >= pd.Timestamp(date, tz="UTC")


def to_ts(x):
    if not x:
        return None
    return int(pd.Timestamp(x).timestamp())


def flat(d, pre=""):
    """Flatten nested candle dicts: {"price": {"close": 5}} -> {"price_close": 5}."""
    out = {}
    for k, v in d.items():
        if isinstance(v, dict):
            out.update(flat(v, f"{pre}{k}_"))
        else:
            out[f"{pre}{k}"] = v
    return out


def candle_interval(life_s, company):
    """Minutes per candle. Company: always hourly. Pre-train: daily / hourly / 1-minute by lifetime."""
    if company:
        return 60
    return 1440 if life_s >= 30 * 86400 else (60 if life_s >= 6 * 3600 else 1)


def candles(series_ticker, m, company):
    """Candlesticks for one market."""
    o, c = to_ts(m.get("open_time")), to_ts(m.get("close_time"))
    if not o or not c or c <= o:
        return []
    interval = candle_interval(c - o, company)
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
                k = flat(k)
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
QUOTE_FIELDS = ["yes_bid", "yes_ask", "yes_bid_dollars", "yes_ask_dollars", "no_bid", "no_ask", "no_bid_dollars",
                "no_ask_dollars", "volume_24h", "volume_24h_fp", "liquidity", "liquidity_dollars"]   # company_open only


def main():
    extra = MODE.startswith("extra")
    series = [] if extra else paginate("/series", {}, "series")
    have = already_downloaded() if extra else set()
    if extra:
        chosen = [dict(ticker=t, _bucket=b) for t, b in EXTRA_SERIES]
        print(f"{MODE}: {len(chosen)} series, {len(have)} events already in the dataset")
    elif MODE.startswith("company"):
        chosen = [dict(s, _bucket="company") for s in series if is_company_series(s)]
    else:
        chosen = []
        for s in series:
            b = pretrain_bucket(s)
            if b:
                chosen.append(dict(s, _bucket=b))
    os.makedirs(OUT, exist_ok=True)
    pd.DataFrame(chosen).to_csv(f"{OUT}/series_{MODE}_shard{SHARD}.csv", index=False)
    if not extra:
        print(f"{MODE}: {len(chosen)} series selected out of {len(series)}")

    # 1) list settled ladder events per series (pretrain: keep a random subset per sampled series)
    counts = []
    kept = []  # (series_ticker, bucket, [[markets of event 1], [markets of event 2], ...] in random order)
    for s in chosen:
        if out_of_time():
            break
        mk = open_markets(s["ticker"]) if MODE == "company_open" else settled_markets(s["ticker"], max_pages=20 if MODE == "pretrain" else None)
        by_event = {}
        for m in mk:
            by_event.setdefault(m.get("event_ticker"), []).append(m)
        ladders = [e for e, ms in by_event.items() if e and len(ms) >= LADDER_MIN_STRIKES]
        if MODE == "company_new":
            ladders = [e for e in ladders if closes_after(by_event[e], SETTLED_AFTER)]
        counts.append(dict(series_ticker=s["ticker"], bucket=s["_bucket"], events_listed=len(ladders), events_already=sum(e in have for e in ladders),
                           events_remaining=sum(e not in have for e in ladders), markets_remaining=sum(len(by_event[e]) for e in ladders if e not in have)))
        ladders = [e for e in ladders if e not in have]
        if not ladders:
            continue
        order = shuffled(s["ticker"], ladders)
        if MODE == "pretrain" and PRETRAIN_SAMPLE_PER_CATEGORY.get(s["_bucket"]) is not None:
            order = order[:KEEP_PER_SERIES]
        kept.append((s["ticker"], s["_bucket"], [by_event[e] for e in order]))

    if MODE == "extra_count":                      # listing run: metadata only, no candles
        pd.DataFrame(counts).to_csv(f"{OUT}/extra_counts.csv", index=False)
        t = pd.DataFrame(counts).groupby("bucket")[["events_listed", "events_already", "events_remaining", "markets_remaining"]].sum()
        print(t.to_string())
        print(f"shards of 90,000 markets: {-(-int(t.markets_remaining.sum()) // 90000)}")
        return

    # 2) equal cap per series within each bucket, then keep this shard's events
    per_bucket_count, todo = {}, []
    for bucket in sorted({b for _, b, _ in kept}):
        rows = [(st, evs) for st, b, evs in kept if b == bucket]
        cap = PRETRAIN_SAMPLE_PER_CATEGORY.get(bucket) if MODE == "pretrain" else None
        c = series_cap([len(evs) for _, evs in rows], cap)
        print(f"{bucket}: {len(rows)} series with ladders, per-series cap {c}")
        for st, evs in rows:
            for ms in (evs if c is None else evs[:c]):
                if MODE in ("pretrain", "extra") and not in_shard(ms[0]["event_ticker"]):
                    continue
                per_bucket_count[bucket] = per_bucket_count.get(bucket, 0) + 1
                todo.extend((st, bucket, m) for m in ms)
    print(f"markets to download: {len(todo)}; events per bucket (this shard): {per_bucket_count}")

    snap = datetime.now(timezone.utc)                       # company_open: the snapshot time of every quote
    fields = MARKET_FIELDS + QUOTE_FIELDS if MODE == "company_open" else MARKET_FIELDS
    mrows, crows, part, done, no_candles = [], [], 0, 0, 0
    for st, bucket, m in todo:
        if out_of_time():
            break
        rec = {k: m.get(k) for k in fields}
        rec.update(series_ticker=st, bucket=bucket)
        if MODE == "company_open":
            rec["snapshot_utc"] = snap.isoformat()
            m = dict(m, close_time=snap.isoformat())         # candles up to the snapshot, not to the future close
        mrows.append(rec)
        got = candles(st, m, company=MODE.startswith("company"))
        no_candles += not got
        crows.extend(got)
        done += 1
        if done % FLUSH_EVERY == 0:
            pd.DataFrame(mrows).to_parquet(f"{OUT}/markets_part{part:03d}.parquet", index=False)
            pd.DataFrame(crows).to_parquet(f"{OUT}/candles_part{part:03d}.parquet", index=False)
            mrows, crows, part = [], [], part + 1
            print(f"  {done}/{len(todo)} markets, {(time.time() - T0) / 60:.0f} min")
    if mrows:
        pd.DataFrame(mrows).to_parquet(f"{OUT}/markets_part{part:03d}.parquet", index=False)
        pd.DataFrame(crows).to_parquet(f"{OUT}/candles_part{part:03d}.parquet", index=False)

    if MODE == "company_open":
        json.dump({"snapshot_utc": snap.isoformat(), "markets": done}, open(f"{OUT}/snapshot.json", "w"), indent=2)
    left = [m.get("ticker") for _, _, m in todo[done:]]
    json.dump({"mode": MODE, "shard": SHARD, "n_shards": N_SHARDS,
               "finished_utc": datetime.now(timezone.utc).isoformat(),
               "seed": SEED, "markets_done": done, "markets_left": len(left), "left_tickers": left,
               "markets_without_candles": no_candles,
               "hours": round((time.time() - T0) / 3600, 2), "events_per_bucket": per_bucket_count},
              open(f"{OUT}/progress.json", "w"), indent=2)
    print(f"done: {done} markets ({no_candles} without candles), {len(left)} left, {(time.time() - T0) / 3600:.2f} h")


if __name__ == "__main__":
    main()
