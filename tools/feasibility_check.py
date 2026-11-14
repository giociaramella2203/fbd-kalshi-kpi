"""
Feasibility check for the project:
  "Do prediction markets know company KPIs beyond free public data?"

Runs three checks and writes CSVs + a printed summary:
  1. Kalshi census  - how many company KPI / earnings markets exist, how much they trade,
                      and whether daily price history is downloadable.
  2. NYC TLC        - can we count Lyft (HV0005) and Uber (HV0003) trips for one month?
  3. Coinbase       - can we sum Coinbase Exchange USD volume over one quarter?

Usage (Python 3.9+):
    pip install requests pandas pyarrow
    python feasibility_check.py            # runs all three
    python feasibility_check.py kalshi     # only one check (kalshi | tlc | coinbase)

Notes:
  - Uses only public endpoints, no API key. If Kalshi returns 401/403, market data
    needs a login after all -> tell Claude, the script will need a key.
  - The TLC file is large (~0.5 GB for one month). Only one column is read.
  - Written without being able to test against the live APIs (blocked from Claude's
    workspace), so field names are defensive. If something errors, paste the output back.
"""

import sys
import time
import json
from datetime import datetime, timezone

import requests
import pandas as pd

OUT_PREFIX = "feas_"
SESSION = requests.Session()
SESSION.headers.update({"Accept": "application/json", "User-Agent": "bocconi-fbd-feasibility/0.1"})


def get(url, params=None, tries=4):
    for i in range(tries):
        r = SESSION.get(url, params=params, timeout=30)
        if r.status_code == 429:
            time.sleep(2 ** i)
            continue
        if r.status_code >= 400:
            raise RuntimeError(f"{r.status_code} on {r.url}: {r.text[:300]}")
        return r.json()
    raise RuntimeError(f"rate-limited repeatedly on {url}")


# ---------------------------------------------------------------- 1. KALSHI
KALSHI = "https://api.elections.kalshi.com/trade-api/v2"

KPI_WORDS = [
    "deliver", "production", "produce", "subscriber", "users", "rides", "trips", "bookings",
    "customers", "accounts", "volume", "stores", "units", "shipments", "revenue", "eps",
    "earnings", "kpi", "guidance", "gross bookings", "nights", "orders", "members",
]
MENTION_WORDS = ["mention", "say", "said", "word"]


def classify(text):
    t = text.lower()
    if any(w in t for w in MENTION_WORDS):
        return "mention"
    if any(w in t for w in KPI_WORDS):
        return "kpi_or_earnings"
    return "other"


def kalshi_paginate(path, params, key):
    params = dict(params)
    params.setdefault("limit", 1000)
    out, cursor = [], None
    while True:
        if cursor:
            params["cursor"] = cursor
        data = get(f"{KALSHI}{path}", params)
        out.extend(data.get(key, []) or [])
        cursor = data.get("cursor")
        if not cursor:
            break
        time.sleep(0.15)
    return out


def first(m, *keys):
    for k in keys:
        v = m.get(k)
        if v is None or (isinstance(v, str) and v == "") or (isinstance(v, float) and v != v):
            continue
        return v
    return None


RAW_SAMPLE = []


def check_kalshi():
    print("\n=== 1. KALSHI CENSUS ===")
    series = kalshi_paginate("/series", {}, "series")
    print(f"series returned: {len(series)}")
    cats = pd.Series([s.get("category", "?") for s in series]).value_counts()
    print("categories:\n", cats.to_string())

    # keep company-ish series: category name or title suggests companies/earnings/KPIs
    keep = []
    for s in series:
        cat = (s.get("category") or "").lower()
        title = s.get("title") or ""
        tags = " ".join(s.get("tags") or [])
        blob = f"{title} {tags}"
        if ("compan" in cat or "financ" in cat or "earn" in cat or "tech" in cat) and classify(blob) != "other":
            keep.append(s)
    print(f"company KPI / earnings / mention series kept: {len(keep)}")
    pd.DataFrame(keep).to_csv(OUT_PREFIX + "kalshi_series.csv", index=False)

    rows = []
    for i, s in enumerate(keep, 1):
        st = s["ticker"]
        for status in ("settled", "open", "closed"):
            try:
                mkts = kalshi_paginate("/markets", {"series_ticker": st, "status": status}, "markets")
            except RuntimeError as e:
                print(f"  {st} {status}: {e}")
                mkts = []
            for m in mkts:
                if len(RAW_SAMPLE) < 5:
                    RAW_SAMPLE.append(m)
                rows.append({
                    "series": st,
                    "series_title": s.get("title"),
                    "type": classify(f"{s.get('title','')} {m.get('title','')}"),
                    "event": m.get("event_ticker"),
                    "ticker": m.get("ticker"),
                    "title": m.get("title"),
                    "strike_label": m.get("yes_sub_title") or m.get("subtitle"),
                    "status": m.get("status"),
                    "open_time": m.get("open_time"),
                    "close_time": m.get("close_time"),
                    "volume": first(m, "volume_fp", "volume", "volume_24h_fp", "volume_24h"),
                    "open_interest": first(m, "open_interest_fp", "open_interest"),
                    "last_price": first(m, "last_price_dollars", "last_price"),
                    "result": m.get("result"),
                })
        if i % 20 == 0:
            print(f"  ...{i}/{len(keep)} series scanned")

    # older settled markets may have moved to the historical endpoint
    try:
        cutoff = get(f"{KALSHI}/historical/cutoff")
        print("historical cutoff:", json.dumps(cutoff)[:300])
        for s in keep:
            try:
                hist = kalshi_paginate("/historical/markets", {"series_ticker": s["ticker"]}, "markets")
            except RuntimeError:
                hist = []
            for m in hist:
                rows.append({
                    "series": s["ticker"], "series_title": s.get("title"),
                    "type": classify(f"{s.get('title','')} {m.get('title','')}"),
                    "event": m.get("event_ticker"), "ticker": m.get("ticker"),
                    "title": m.get("title"),
                    "strike_label": m.get("yes_sub_title") or m.get("subtitle"),
                    "status": "historical", "open_time": m.get("open_time"),
                    "close_time": m.get("close_time"), "volume": first(m, "volume_fp", "volume", "volume_24h_fp", "volume_24h"),
                    "open_interest": first(m, "open_interest_fp", "open_interest"),
                    "last_price": first(m, "last_price_dollars", "last_price"), "result": m.get("result"),
                })
    except RuntimeError as e:
        print("historical endpoint not usable:", e)

    with open(OUT_PREFIX + "kalshi_raw_sample.json", "w") as f:
        json.dump(RAW_SAMPLE, f, indent=2)
    df = pd.DataFrame(rows).drop_duplicates("ticker")
    df.to_csv(OUT_PREFIX + "kalshi_markets.csv", index=False)
    if df.empty:
        print("NO MARKETS FOUND - the series filter may be wrong; send Claude feas_kalshi_series.csv")
        return

    df["volume"] = pd.to_numeric(df["volume"], errors="coerce").fillna(0)
    print("\n-- markets by type --")
    print(df.groupby("type").agg(markets=("ticker", "count"), events=("event", "nunique"),
                                 total_volume=("volume", "sum"),
                                 median_volume=("volume", "median")).to_string())

    kpi = df[df["type"] == "kpi_or_earnings"]
    ev = (kpi.groupby(["series_title", "event"])
              .agg(strikes=("ticker", "count"), volume=("volume", "sum"),
                   close=("close_time", "max"), status=("status", "first"))
              .reset_index().sort_values("volume", ascending=False))
    ev.to_csv(OUT_PREFIX + "kalshi_kpi_events.csv", index=False)
    print(f"\n-- KPI/earnings EVENTS: {len(ev)} (settled or historical: "
          f"{ev['status'].isin(['settled','historical','finalized']).sum()}) --")
    print(f"events with >= 3 strikes: {(ev['strikes'] >= 3).sum()}")
    print(f"events with total volume >= $5,000 (contracts): {(ev['volume'] >= 5000).sum()}")
    print("top 25 by volume:\n", ev.head(25).to_string(index=False))

    # can we get daily price history? test the 5 most-traded settled KPI markets
    print("\n-- candlestick test (daily prices) --")
    test = kpi.sort_values("volume", ascending=False).head(5)
    now = int(datetime.now(timezone.utc).timestamp())
    for _, m in test.iterrows():
        url = f"{KALSHI}/series/{m['series']}/markets/{m['ticker']}/candlesticks"
        try:
            c = get(url, {"start_ts": now - 365 * 86400, "end_ts": now, "period_interval": 1440})
            n = len(c.get("candlesticks", []))
            print(f"  {m['ticker']}: {n} daily candles")
        except RuntimeError:
            try:
                c = get(f"{KALSHI}/historical/markets/{m['ticker']}/candlesticks",
                        {"start_ts": now - 365 * 86400, "end_ts": now, "period_interval": 1440})
                print(f"  {m['ticker']} (historical): {len(c.get('candlesticks', []))} daily candles")
            except RuntimeError as e:
                print(f"  {m['ticker']}: candlesticks FAILED -> {e}")


# ---------------------------------------------------------------- 2. NYC TLC
def check_tlc(month="2025-01"):
    print("\n=== 2. NYC TLC (one month of ride-hail trips) ===")
    import pyarrow.parquet as pq
    import io
    url = f"https://d37ci6vzurychx.cloudfront.net/trip-data/fhvhv_tripdata_{month}.parquet"
    print("downloading", url, "(large file, be patient)")
    r = SESSION.get(url, timeout=600)
    if r.status_code != 200:
        print("download failed:", r.status_code, "- check the file link on the TLC trip-record page")
        return
    t = pq.read_table(io.BytesIO(r.content), columns=["hvfhs_license_num"])
    counts = t.to_pandas()["hvfhs_license_num"].value_counts()
    names = {"HV0002": "Juno", "HV0003": "Uber", "HV0004": "Via", "HV0005": "Lyft"}
    print(counts.rename(index=lambda k: f"{k} {names.get(k, '')}").to_string())
    counts.to_csv(OUT_PREFIX + f"tlc_{month}.csv")
    print("NEXT (manual): Lyft reports total rides per quarter in its results. Compare NYC Lyft "
          "trips for 3 months with that figure -> what share of Lyft is NYC, and is it stable?")


# ---------------------------------------------------------------- 3. COINBASE
def check_coinbase(start="2025-07-01", end="2025-09-30"):
    print(f"\n=== 3. COINBASE EXCHANGE USD VOLUME {start} to {end} ===")
    base = "https://api.exchange.coinbase.com"
    prods = get(f"{base}/products")
    usd = [p for p in prods if p.get("quote_currency") == "USD" and not p.get("trading_disabled")]
    print(f"USD-quoted products: {len(usd)}")
    total, rows = 0.0, []
    for i, p in enumerate(usd, 1):
        try:
            c = get(f"{base}/products/{p['id']}/candles",
                    {"granularity": 86400, "start": start + "T00:00:00Z", "end": end + "T23:59:59Z"})
        except RuntimeError:
            continue
        # candle = [time, low, high, open, close, volume]
        notional = sum(float(k[4]) * float(k[5]) for k in c)
        rows.append({"product": p["id"], "usd_volume": notional})
        total += notional
        time.sleep(0.12)
        if i % 50 == 0:
            print(f"  ...{i}/{len(usd)}")
    pd.DataFrame(rows).sort_values("usd_volume", ascending=False).to_csv(OUT_PREFIX + "coinbase_q.csv", index=False)
    print(f"approx Coinbase Exchange USD spot volume: ${total/1e9:,.1f} bn")
    print("NEXT (manual): compare with the trading volume in Coinbase's results for that quarter. "
          "If it is a stable fraction, the public API is a usable proxy.")


# ---------------------------------------------------------------- 4. LADDER POOL FOR CNN PRE-TRAINING
# Counts settled non-company "ladder" events (events with >= 3 strike contracts) per series,
# to see how many images we could pre-train the CNN on. Capped per series to keep run time sane.
PRETRAIN_CATS = ("econom", "financ", "climate", "weather", "crypto")
SKIP_WORDS = ("kpi", "earnings", "mention")
MAX_PAGES_PER_SERIES = 10          # 10 x 1000 markets = up to 10,000 markets per series
LADDER_MIN_STRIKES = 3


def check_ladders():
    print("\n=== 4. KALSHI LADDER POOL (CNN pre-training) ===")
    series = kalshi_paginate("/series", {}, "series")
    pool = []
    for s in series:
        cat = (s.get("category") or "").lower()
        title = (s.get("title") or "").lower()
        if any(c in cat for c in PRETRAIN_CATS) and not any(w in title for w in SKIP_WORDS):
            pool.append(s)
    print(f"candidate series (economics/financials/climate/crypto, excluding company KPI): {len(pool)}")

    def capped(path, params):
        params = dict(params, limit=1000)
        out, cursor, pages = [], None, 0
        while pages < MAX_PAGES_PER_SERIES:
            if cursor:
                params["cursor"] = cursor
            try:
                data = get(f"{KALSHI}{path}", params)
            except RuntimeError:
                break
            out.extend(data.get("markets", []) or [])
            cursor, pages = data.get("cursor"), pages + 1
            if not cursor:
                break
            time.sleep(0.15)
        return out, bool(cursor)

    rows = []
    for i, s in enumerate(pool, 1):
        st = s["ticker"]
        live, more1 = capped("/markets", {"series_ticker": st, "status": "settled"})
        hist, more2 = capped("/historical/markets", {"series_ticker": st})
        mk = pd.DataFrame(live + hist)
        if mk.empty or "event_ticker" not in mk:
            continue
        mk = mk.drop_duplicates("ticker")
        mk["vol"] = pd.to_numeric(mk.apply(lambda r: first(r, "volume_fp", "volume"), axis=1), errors="coerce").fillna(0)
        ev = mk.groupby("event_ticker").agg(strikes=("ticker", "count"), vol=("vol", "sum"))
        lad = ev[ev["strikes"] >= LADDER_MIN_STRIKES]
        rows.append({
            "series": st, "title": s.get("title"), "category": s.get("category"),
            "ladder_events": len(lad), "median_strikes": lad["strikes"].median() if len(lad) else 0,
            "median_event_volume": lad["vol"].median() if len(lad) else 0,
            "events_with_volume_ge_1000": int((lad["vol"] >= 1000).sum()),
            "capped": more1 or more2,
        })
        if i % 25 == 0:
            print(f"  ...{i}/{len(pool)} series scanned")

    df = pd.DataFrame(rows).sort_values("ladder_events", ascending=False)
    df.to_csv(OUT_PREFIX + "ladder_pool.csv", index=False)
    if df.empty:
        print("no ladder series found - send Claude the category list printed above")
        return
    print("\n-- ladder events by category --")
    print(df.groupby("category").agg(series=("series", "count"), ladder_events=("ladder_events", "sum"),
                                     traded_events=("events_with_volume_ge_1000", "sum")).to_string())
    print(f"\nTOTAL settled ladder events: {int(df['ladder_events'].sum()):,} "
          f"(with >= 1,000 contracts traded: {int(df['events_with_volume_ge_1000'].sum()):,})")
    print(f"series hitting the page cap (true count is higher): {int(df['capped'].sum())}")
    print("top 25 series:\n", df.head(25)[["series", "title", "category", "ladder_events",
                                            "median_strikes", "median_event_volume", "capped"]].to_string(index=False))


if __name__ == "__main__":
    which = sys.argv[1:] or ["kalshi", "tlc", "coinbase"]
    for w in which:
        try:
            {"kalshi": check_kalshi, "tlc": check_tlc, "coinbase": check_coinbase,
             "ladders": check_ladders}[w]()
        except Exception as e:  # keep going so one failure doesn't hide the others
            print(f"\n!!! {w} check failed: {type(e).__name__}: {e}")
    print("\nDone. CSVs written with prefix", OUT_PREFIX)
