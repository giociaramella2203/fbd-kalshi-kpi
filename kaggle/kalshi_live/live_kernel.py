"""A5 (docs/preregistration_30nov_live.md): live snapshot of open company KPI ladders, and later their settlements.
Runs as a Kaggle kernel (Kalshi is blocked from Italy). Pushed by push.py, which fills in MODE / EVENTS / EMBEDDED.

MODE = "snapshot": snapshot time = start of the run. Lists every open market of the company series (same series filter
    as kaggle/kalshi_download), groups by event and applies the date window. Release proxy = latest close_time of the
    event's open strikes. "unclear" = proxy missing or close times more than 24 h apart. "eligible" =
    snapshot < proxy <= WINDOW_END. For the strikes of eligible events it reads the latest trade and hourly
    candles up to the snapshot.
MODE = "settle": every market (any status) of the events in EVENTS, with result and expiration_value.

The API helpers (get, paginate, is_company_series, candles, field lists) come from kalshi_download.py, embedded unchanged.
The frozen KPI filter (kpi.events.classify, 3+ numeric strikes) is applied locally, in tools/run_live_a5.py.

Outputs (/kaggle/working):
  snapshot: snapshot.json, raw_series.json, raw_open_markets.json, raw_trades.json (API answers as received),
            window_events.csv (every open event with its proxy and window status), live_strikes.csv (tidy, one row per
            strike of a window-eligible event), markets_part000.parquet + candles_part000.parquet (the layout of the
            in-sample downloads, so kpi.events.load_markets and kpi.density.company_candles read them unchanged)
  settle:   raw_settle_markets.json, settle_markets.csv (+ the same rows as markets_part000.parquet), settle.json
"""
import json
import os
import sys
from datetime import datetime, timezone

import pandas as pd

MODE = "snapshot"  # "snapshot" or "settle" (set by push.py)
EVENTS = []  # settle: event tickers (set by push.py)
WINDOW_END = "2026-12-05T04:59:59+00:00"   # Fri 4 Dec 2026 23:59:59 ET (EST = UTC-5)
MAX_CLOSE_SPREAD_H = 24.0

EMBEDDED = {}
for _name, _text in EMBEDDED.items():
    os.makedirs(os.path.dirname("_repo/" + _name), exist_ok=True)
    open("_repo/" + _name, "w", encoding="utf-8").write(_text)
sys.path.insert(0, "_repo/kaggle/kalshi_download")
import kalshi_download as kd  # noqa: E402  (embedded copy; its main() is not run)

OUT = kd.OUT
FAILED = []                 # API calls that returned nothing; candle misses are listed separately (one of two endpoints 404s normally)
_kd_get = kd.get


def get(path, params=None, tries=5):
    r = _kd_get(path, params, tries)
    if r is None and "/candlesticks" not in path:
        FAILED.append(dict(path=path, params=params))
    return r


kd.get = get                # paginate() and candles() call kd.get: every listing / trade failure is counted


def window_status(ms, snap):
    close = [pd.Timestamp(m["close_time"]) for m in ms if m.get("close_time")]
    if len(close) < len(ms) or not close:
        return None, None, "unclear: close_time missing"
    proxy, spread = max(close), (max(close) - min(close)).total_seconds() / 3600
    if spread > MAX_CLOSE_SPREAD_H:
        return proxy, spread, f"unclear: close times {spread:.0f} h apart"
    if snap < proxy <= pd.Timestamp(WINDOW_END):
        return proxy, spread, "eligible"
    return proxy, spread, "outside window"


def snapshot():
    snap = datetime.now(timezone.utc)
    snap_ts = pd.Timestamp(snap)
    print(f"snapshot_utc {snap.isoformat()}  window end {WINDOW_END}")
    series = kd.paginate("/series", {}, "series")
    chosen = [s for s in series if kd.is_company_series(s)]
    print(f"{len(chosen)} company series of {len(series)}")
    raw_markets, by_event, series_of = {}, {}, {}
    for s in chosen:
        ms = kd.paginate("/markets", {"series_ticker": s["ticker"], "status": "open"}, "markets")
        raw_markets[s["ticker"]] = ms
        for m in ms:
            by_event.setdefault(m.get("event_ticker"), []).append(m)
            series_of[m.get("event_ticker")] = s["ticker"]
    rows = []
    for e, ms in sorted(by_event.items()):
        proxy, spread, status = window_status(ms, snap_ts)
        rows.append(dict(event_ticker=e, series_ticker=series_of[e], n_open_strikes=len(ms), release_proxy_utc=proxy,
                         close_spread_h=spread, expected_expiration_time=max((m.get("expected_expiration_time") or "") for m in ms) or None,
                         total_volume=sum(float(m.get("volume_fp") or m.get("volume") or 0) for m in ms), status=status,
                         title=ms[0].get("title")))
    win = pd.DataFrame(rows)
    win.to_csv(f"{OUT}/window_events.csv", index=False)
    eligible = list(win.event_ticker[win.status == "eligible"]) if len(win) else []
    print(f"open events: {len(win)}; by status:\n{win.status.value_counts().to_string() if len(win) else '(none)'}")
    print("WINDOW-ELIGIBLE (frozen KPI filter applied later, locally):")
    print(win[win.status == "eligible"].to_string() if eligible else "(none)")

    mrows, crows, trades, tidy, no_candles = [], [], {}, [], []
    for e in eligible:
        for m in by_event[e]:
            t = kd.get("/markets/trades", {"ticker": m["ticker"], "limit": 1})
            trades[m["ticker"]] = t
            last = ((t or {}).get("trades") or [{}])[0].get("created_time")
            rec = {k: m.get(k) for k in kd.MARKET_FIELDS + kd.QUOTE_FIELDS}
            rec.update(series_ticker=series_of[e], bucket="company", snapshot_utc=snap.isoformat(),
                       expected_expiration_time=m.get("expected_expiration_time"), last_trade_time=last)
            mrows.append(rec)
            got = kd.candles(series_of[e], dict(m, close_time=snap.isoformat()), company=True)
            if not got:
                no_candles.append(m["ticker"])
            crows.extend(got)
            tidy.append(dict(snapshot_utc=snap.isoformat(), event_ticker=e, ticker=m["ticker"], floor_strike=m.get("floor_strike"),
                             strike_type=m.get("strike_type"), last_price_dollars=m.get("last_price_dollars"),
                             yes_bid_dollars=m.get("yes_bid_dollars"), yes_ask_dollars=m.get("yes_ask_dollars"),
                             volume_fp=m.get("volume_fp"), open_interest_fp=m.get("open_interest_fp"), last_trade_time=last,
                             close_time=m.get("close_time"), expected_expiration_time=m.get("expected_expiration_time"),
                             n_candles=len(got)))
    pd.DataFrame(mrows).to_parquet(f"{OUT}/markets_part000.parquet", index=False)
    pd.DataFrame(crows).to_parquet(f"{OUT}/candles_part000.parquet", index=False)
    pd.DataFrame(tidy).to_csv(f"{OUT}/live_strikes.csv", index=False)
    for name, obj in (("raw_series", series), ("raw_open_markets", raw_markets), ("raw_trades", trades)):
        json.dump(obj, open(f"{OUT}/{name}.json", "w"), indent=1)
    json.dump(dict(snapshot_utc=snap.isoformat(), window_end_utc=WINDOW_END, company_series=len(chosen), open_events=len(win),
                   window_eligible=eligible, strikes=len(mrows), candles=len(crows), strikes_without_candles=no_candles, failed_calls=FAILED,
                   finished_utc=datetime.now(timezone.utc).isoformat()), open(f"{OUT}/snapshot.json", "w"), indent=2)
    print(f"done: {len(eligible)} window-eligible events, {len(mrows)} strikes, {len(crows)} candles ({len(no_candles)} strikes without any), {len(FAILED)} failed API calls")


def settle():
    raw, rows = {}, []
    for e in EVENTS:
        ms = kd.paginate("/markets", {"event_ticker": e}, "markets")
        if not ms:
            ms = kd.paginate("/historical/markets", {"event_ticker": e}, "markets")
        raw[e] = ms
        if not ms:
            FAILED.append(dict(path="markets", params=e))
        rows += [{k: m.get(k) for k in kd.MARKET_FIELDS} for m in ms]
    json.dump(raw, open(f"{OUT}/raw_settle_markets.json", "w"), indent=1)
    pd.DataFrame(rows).to_csv(f"{OUT}/settle_markets.csv", index=False)
    pd.DataFrame(rows).to_parquet(f"{OUT}/markets_part000.parquet", index=False)   # read by kpi.events.load_markets
    json.dump(dict(fetched_utc=datetime.now(timezone.utc).isoformat(), events=EVENTS, markets=len(rows), failed_calls=FAILED),
              open(f"{OUT}/settle.json", "w"), indent=2)
    print(f"settle: {len(EVENTS)} events, {len(rows)} markets, {len(FAILED)} failed calls")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    snapshot() if MODE == "snapshot" else settle()
