"""Small table of the company events for the Kaggle image builder (the events table itself stays local).
Output: data/interim/cnn_company_events.csv, embedded in the kernel by kaggle/cnn_images/push.py.
Strikes, the realised value and its bracket are in LADDER units (as quoted on Kalshi, before strike_mult),
because the images are unit-free. Snapshot = the T-1 headline snapshot (D11). `snap_excluded` events are left out."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi.io import INTERIM

e = pd.read_parquet(INTERIM / "events.parquet")
e = e[~e.snap_excluded & e.snap_headline_ts.notna()]
out = pd.DataFrame({"event_ticker": e.event_ticker, "stock_ticker": e.stock_ticker, "tickers": e.strike_tickers.map("|".join),
                    "strikes": e.strikes.map(lambda x: "|".join(repr(float(v)) for v in x)), "open_ts": e.open_ts, "snap_ts": e.snap_headline_ts,
                    "close_ts": e.close_ts, "value": e.realized_kalshi / e.strike_mult, "lo": e.realized_lo / e.strike_mult, "hi": e.realized_hi / e.strike_mult})
out.to_csv(INTERIM / "cnn_company_events.csv", index=False)
print(len(out), "events;", int(out.value.notna().sum()), "with a realised value;", int((out.value.isna() & (out.lo.notna() | out.hi.notna())).sum()), "with a bracket only")
