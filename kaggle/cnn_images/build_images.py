"""M8 step 2-3: build the belief-path images, PIT labels and hand-crafted features for the pre-training pools
and the company events. RUNS AS A KAGGLE KERNEL (D20: it reads the pre-training candles).

Inputs : dataset <user>/fbd-kalshi-data (markets and candles), the output of the filter kernel
         (pretrain_events_keep.csv: which events, and the label snapshot of each), and two things embedded
         by push.py: the kpi source modules and data/interim/cnn_company_events.csv.
Outputs: images_<pool>.npy  float32 [N, 5, 16, 30]   (channels 0-2 = the headline image, 3 = spread, 4 = open interest; M8 step 3b)   pool = economics, financials, climate, company
         image_index.csv    one row per image, in the same order as the .npy of its pool
         image_drops.csv    events that could not be used, by pool and reason
All logic is in src/kpi/cnn/images.py (tested locally on synthetic ladders); this file only loops.
"""
EMBEDDED = {}
import os, sys
for _name, _text in EMBEDDED.items():
    os.makedirs(os.path.dirname("_repo/" + _name), exist_ok=True)
    open("_repo/" + _name, "w", encoding="utf-8").write(_text)
sys.path.insert(0, "_repo/src")

import glob, io, time
import numpy as np, pandas as pd
from kpi.io import read_candles
from kpi.cnn import images as im

IN, OUT, T0 = "/kaggle/input", "/kaggle/working", time.time()
MCOLS = ["ticker", "event_ticker", "strike_type", "floor_strike", "cap_strike", "result", "expiration_value"]
images, index, drops = {}, [], []


def folder_candles(folder, tickers):
    """All candles of the wanted tickers in one folder, one part file at a time."""
    parts = [c[c.ticker.isin(tickers)] for c in (read_candles(p, columns=("price_last", "volume", "yes_bid", "yes_ask", "open_interest")) for p in sorted(glob.glob(folder + "/candles_part*.parquet")))]
    return pd.concat(parts, ignore_index=True)


def add(pool, event, meta, markets_ev, candles_ev, value, bracket):
    try:
        img, info = im.event_image(markets_ev, candles_ev, meta["open_ts"], meta["snap_ts"], value, bracket, quotes=True)
    except Exception as e:                       # one odd ladder must not stop a multi-hour run: it is counted and named
        img, info = None, f"error_{type(e).__name__}"
    if img is None:
        drops.append(dict(pool=pool, event_ticker=event, reason=info))
        return
    images.setdefault(pool, []).append(img)
    index.append(dict(event_ticker=event, pool=pool, row=len(images[pool]) - 1, **meta, **info))


# ----------------------------------------------------------------------------- pre-training pools
keep = pd.read_csv(glob.glob(f"{IN}/**/pretrain_events_keep.csv", recursive=True)[0])
for col in ("open_ts", "close_ts", "snap_ts"):                 # some timestamps have fractional seconds: parse explicitly
    keep[col] = pd.to_datetime(keep[col], utc=True, format="ISO8601")
keep = keep[keep.reason == "keep"].set_index("event_ticker")
print(keep.bucket.value_counts().to_dict(), flush=True)
for folder in sorted({os.path.dirname(p) for p in glob.glob(f"{IN}/**/pretrain_*/markets_part000.parquet", recursive=True)}):
    m = pd.concat(pd.read_parquet(f, columns=MCOLS) for f in sorted(glob.glob(folder + "/markets_part*.parquet"))).drop_duplicates("ticker")
    m = m[m.event_ticker.isin(keep.index)]
    c = folder_candles(folder, set(m.ticker))
    c["event_ticker"] = c.ticker.map(m.set_index("ticker").event_ticker)
    candles = dict(tuple(c.groupby("event_ticker")))
    for event, markets_ev in m.groupby("event_ticker"):
        k = keep.loc[event]
        if event not in candles:
            drops.append(dict(pool=k.bucket, event_ticker=event, reason="no_trade_before_snapshot"))
            continue
        value = pd.to_numeric(markets_ev.expiration_value, errors="coerce").dropna()
        meta = dict(series_ticker=k.series_ticker, open_ts=k.open_ts, snap_ts=k.snap_ts, close_ts=k.close_ts, partly_observed=int(k.partly_observed))
        add(k.bucket, event, meta, markets_ev, candles[event], value.iloc[0] if len(value) else np.nan, None)
    print(f"{os.path.basename(folder)}: {len(index)} images, {len(drops)} dropped, {(time.time() - T0) / 60:.1f} min", flush=True)

# ----------------------------------------------------------------------------- company events
co = pd.read_csv(io.StringIO(EMBEDDED["data/interim/cnn_company_events.csv"])).set_index("event_ticker")
for col in ("open_ts", "close_ts", "snap_ts"):
    co[col] = pd.to_datetime(co[col], utc=True, format="ISO8601")
folder = os.path.dirname(glob.glob(f"{IN}/**/company/markets_part000.parquet", recursive=True)[0])
c = folder_candles(folder, {t for s in co.tickers for t in s.split("|")})
for event, r in co.iterrows():
    tick = r.tickers.split("|")
    markets_ev = pd.DataFrame({"ticker": tick, "strike_type": "greater", "floor_strike": [float(x) for x in r.strikes.split("|")], "cap_strike": np.nan})
    if np.isfinite(r.value):
        bracket = (r.value, r.value)
    elif np.isfinite(r.lo) or np.isfinite(r.hi):
        bracket = (r.lo if np.isfinite(r.lo) else -np.inf, r.hi if np.isfinite(r.hi) else np.inf)
    else:
        bracket = (np.nan, np.nan)
    meta = dict(series_ticker=r.stock_ticker, open_ts=r.open_ts, snap_ts=r.snap_ts, close_ts=r.close_ts, partly_observed=0)
    add("company", event, meta, markets_ev, c[c.ticker.isin(tick)], r.value, bracket)

# ----------------------------------------------------------------------------- save and summarise
for pool, x in images.items():
    np.save(f"{OUT}/images_{pool}.npy", np.stack(x))
idx, dr = pd.DataFrame(index), pd.DataFrame(drops)
idx.to_csv(f"{OUT}/image_index.csv", index=False)
dr.to_csv(f"{OUT}/image_drops.csv", index=False)
pd.set_option("display.width", 250)
print(dr.groupby(["pool", "reason"]).size().unstack(fill_value=0).to_string())
print(idx.groupby("pool").agg(images=("label", "size"), low=("label", lambda x: (x == 0).mean()), mid=("label", lambda x: (x == 1).mean()), high=("label", lambda x: (x == 2).mean()),
                              mean_u=("u", "mean"), median_cols_valid=("n_cols_valid", "median"), median_strikes=("n_strikes", "median"),
                              median_life_h=("lifetime_h", "median"), first_close=("close_ts", "min"), last_close=("close_ts", "max")).round(3).to_string())
print(f"done in {(time.time() - T0) / 60:.1f} min")
