"""
Daily stock prices for every firm in data/reference/firm_map.csv plus SPY, and the Fama-French daily factors.

    python tools/download_prices.py

Primary source: Yahoo via yfinance (retries with backoff). Second source: Tiingo (needs TIINGO_API_KEY in
.env; free tier = 50 requests/hour, 1,000/day, 500 symbols/month), used
  (a) as a fallback for tickers Yahoo does not return or returns with < 100 rows, and
  (b) to cross-check adjusted closes on 20 tickers.
Without a key both Tiingo steps are skipped and the log says so.

Output (data/raw is git-ignored):
  data/raw/prices/daily.parquet      date, ticker, open, high, low, close, adj_close, volume, source
  data/raw/ff/ff3_daily.csv          date, mkt_rf, smb, hml, rf   (percent per day, as published)
  reports/tables/price_sources.csv   one row per ticker: source, rows, first and last date   (committed)
  reports/tables/price_crosscheck.csv   Yahoo vs Tiingo on the cross-check tickers            (committed)

On a machine whose antivirus re-signs HTTPS (Avast), yfinance needs CURL_CA_BUNDLE to point to a bundle
that contains the Windows certificate store; ~/.certs/ca-bundle.pem is used automatically if it exists.
"""
import io
import os
import sys
import time
import zipfile
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kpi.io import env  # noqa: E402

BUNDLE = Path.home() / ".certs" / "ca-bundle.pem"
if BUNDLE.exists():
    os.environ.setdefault("CURL_CA_BUNDLE", str(BUNDLE))
import yfinance as yf  # noqa: E402  (after CURL_CA_BUNDLE is set)

START = "2023-01-01"   # earliest event is April 2024; the market model needs 250 trading days before it
N_CROSSCHECK = 20
TIINGO_MAX_REQUESTS = 45  # stay under the free tier's 50 requests per hour
FF_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_daily_CSV.zip"
COLS = ["date", "ticker", "open", "high", "low", "close", "adj_close", "volume", "source"]


def yahoo(ticker, tries=4):
    """Daily bars from Yahoo; empty frame if Yahoo has nothing after `tries` attempts."""
    for i in range(tries):
        try:
            d = yf.Ticker(ticker).history(start=START, auto_adjust=False, actions=False)
            if len(d):
                d = d.reset_index().rename(columns={"Date": "date", "Open": "open", "High": "high", "Low": "low",
                                                    "Close": "close", "Adj Close": "adj_close", "Volume": "volume"})
                d["date"] = pd.to_datetime(d.date).dt.tz_localize(None).dt.normalize()
                return d.assign(ticker=ticker, source="yahoo")[COLS]
        except Exception as e:  # network hiccup or rate limit
            print(f"  {ticker}: {type(e).__name__}, retry {i + 1}", flush=True)
        time.sleep(2 * 2 ** i)
    return pd.DataFrame(columns=COLS)


def tiingo(ticker, key, tries=3):
    """Daily bars from Tiingo (US tickers only); empty frame if unavailable."""
    url = f"https://api.tiingo.com/tiingo/daily/{ticker.replace('.', '-')}/prices"
    for i in range(tries):
        r = requests.get(url, params={"startDate": START, "token": key}, timeout=30)
        if r.status_code == 200:
            d = pd.DataFrame(r.json())
            if not len(d):
                break
            d["date"] = pd.to_datetime(d.date).dt.tz_localize(None).dt.normalize()
            return d.rename(columns={"adjClose": "adj_close"}).assign(ticker=ticker, source="tiingo")[COLS]
        if r.status_code in (429, 500, 502, 503):
            time.sleep(10 * 2 ** i)
            continue
        break  # 404 = unknown ticker, 401 = bad key
    return pd.DataFrame(columns=COLS)


def crosscheck(y, t):
    """Yahoo vs Tiingo for one ticker on common dates: daily returns of the adjusted close."""
    m = y.merge(t, on="date", suffixes=("_y", "_t")).sort_values("date")
    ry, rt = m.adj_close_y.pct_change(), m.adj_close_t.pct_change()
    diff = (ry - rt).abs()
    return dict(ticker=y.ticker.iloc[0], common_days=len(m), corr_returns=round(ry.corr(rt), 6),
                max_abs_return_diff=round(diff.max(), 6), days_diff_over_10bp=int((diff > 0.001).sum()),
                max_abs_close_diff_pct=round(((m.close_y / m.close_t - 1).abs().max()) * 100, 4))


def fama_french():
    z = zipfile.ZipFile(io.BytesIO(requests.get(FF_URL, timeout=60).content))
    lines = z.read(z.namelist()[0]).decode("latin-1").splitlines()
    rows = [l.split(",") for l in lines if l[:8].strip().isdigit() and len(l.split(",")) == 5]
    ff = pd.DataFrame(rows, columns=["date", "mkt_rf", "smb", "hml", "rf"])
    ff["date"] = pd.to_datetime(ff.date.str.strip(), format="%Y%m%d")
    return ff.astype({c: float for c in ["mkt_rf", "smb", "hml", "rf"]})[lambda x: x.date >= START]


def main():
    out, tables = ROOT / "data" / "raw" / "prices", ROOT / "reports" / "tables"
    out.mkdir(parents=True, exist_ok=True)
    (ROOT / "data" / "raw" / "ff").mkdir(parents=True, exist_ok=True)
    fm = pd.read_csv(ROOT / "data" / "reference" / "firm_map.csv", keep_default_na=False)
    tickers = ["SPY"] + sorted(set(fm.stock_ticker) - {""})
    key = env("TIINGO_API_KEY")
    print(f"{len(tickers)} tickers; Tiingo key {'found' if key else 'EMPTY: fallback and cross-check skipped'}")

    frames, tiingo_calls = {}, 0
    for i, t in enumerate(tickers, 1):
        d = yahoo(t)
        if len(d) < 100 and key and tiingo_calls < TIINGO_MAX_REQUESTS:  # Yahoo empty or truncated (ROKU, PSKY)
            td, tiingo_calls = tiingo(t, key), tiingo_calls + 1
            if len(td) > len(d):
                d = td
        frames[t] = d
        if i % 25 == 0:
            print(f"  {i}/{len(tickers)}", flush=True)
        time.sleep(0.3)
    prices = pd.concat(frames.values(), ignore_index=True)
    prices.to_parquet(out / "daily.parquet", index=False)

    src = pd.DataFrame([dict(ticker=t, source=(d.source.iloc[0] if len(d) else "NONE"), rows=len(d),
                             first_date=(d.date.min().date() if len(d) else ""), last_date=(d.date.max().date() if len(d) else ""))
                        for t, d in frames.items()])
    src.to_csv(tables / "price_sources.csv", index=False)
    print(f"prices: {len(prices):,} rows; sources: {src.source.value_counts().to_dict()}")
    print("no data:", src[src.source == "NONE"].ticker.tolist(), "| short history (<300 rows):", src[(src.rows > 0) & (src.rows < 300)].ticker.tolist())

    if key:  # cross-check the adjusted closes of the first 20 US tickers that Yahoo returned
        rows = []
        for t in [t for t in tickers if "." not in t and len(frames[t]) and frames[t].source.iloc[0] == "yahoo"][:N_CROSSCHECK]:
            if tiingo_calls >= TIINGO_MAX_REQUESTS:
                break
            td, tiingo_calls = tiingo(t, key), tiingo_calls + 1
            if len(td):
                rows.append(crosscheck(frames[t], td))
        pd.DataFrame(rows).to_csv(tables / "price_crosscheck.csv", index=False)
        print(pd.DataFrame(rows).to_string(index=False))

    ff = fama_french()
    ff.to_csv(ROOT / "data" / "raw" / "ff" / "ff3_daily.csv", index=False)
    print(f"Fama-French daily factors: {len(ff)} rows, {ff.date.min().date()} .. {ff.date.max().date()}")


if __name__ == "__main__":
    main()
