"""EPS estimate and reported EPS per earnings date from Yahoo (yfinance `earnings_dates`), for the F10
EPS-surprise control in the event study. Free and UNVERIFIED: Yahoo does not say where the estimate comes
from or when it was taken, so this is a robustness control only.

    python tools/download_eps.py

Output (git-ignored): data/raw/eps/yahoo_earnings_dates.csv   ticker, earnings_ts, eps_estimate, eps_reported
"""
import os
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = Path.home() / ".certs" / "ca-bundle.pem"       # same antivirus workaround as download_prices.py
if BUNDLE.exists():
    os.environ.setdefault("CURL_CA_BUNDLE", str(BUNDLE))
import yfinance as yf  # noqa: E402

events = pd.read_parquet(ROOT / "data" / "interim" / "events.parquet")
tickers = sorted(events.stock_ticker[events.event_study_ok & (events.stock_ticker != "")].dropna().unique())
out, failed = [], []
for tk in tickers:
    try:
        d = yf.Ticker(tk).get_earnings_dates(limit=20)       # about 5 years of quarters
        d = d.reset_index().set_axis(["earnings_ts", "eps_estimate", "eps_reported", "surprise_pct"], axis=1)
        out.append(d.assign(ticker=tk)[["ticker", "earnings_ts", "eps_estimate", "eps_reported"]])
    except Exception as e:                                    # no data for this ticker: logged, not fatal
        failed.append(f"{tk} ({type(e).__name__})")
    time.sleep(0.3)
dest = ROOT / "data" / "raw" / "eps"
dest.mkdir(parents=True, exist_ok=True)
pd.concat(out).to_csv(dest / "yahoo_earnings_dates.csv", index=False)
print(f"{len(out)} of {len(tickers)} tickers, {sum(len(x) for x in out)} rows; failed: {', '.join(failed) or 'none'}")
