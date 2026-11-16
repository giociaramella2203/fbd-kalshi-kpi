"""M7: the one pre-specified trading rule (docs/decisions.md, "M7 - trading rule, PRE-SPECIFICATION"). PROVISIONAL.

    python tools/run_m7.py            (after tools/run_m6.py)

Rule: long the stock if the crowd's implied median rose from T-7 to T-1 (in the good-news direction), short if it
fell; enter at the close of the T-1 snapshot day, exit at the close of day +1; return = position x (stock - beta x SPY);
cost = one Corwin-Schultz spread (with the overnight-gap adjustment). Nothing here may be tuned: change the pre-specification first.
Writes reports/tables/m7_trades.csv and reports/tables/m7_rule_report.csv.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi import eventstudy as es
from kpi.io import INTERIM, RAW, ROOT

TAB = ROOT / "reports" / "tables"
prices = pd.read_parquet(RAW / "prices" / "daily.parquet")
ret = es.daily_returns(prices)
spy = ret[["SPY"]]
high = prices.pivot(index="date", columns="ticker", values="high").reindex(ret.index)
low = prices.pivot(index="date", columns="ticker", values="low").reindex(ret.index)
close = prices.pivot(index="date", columns="ticker", values="close").reindex(ret.index)      # raw close, for the overnight-gap adjustment of the spread
events = pd.read_parquet(INTERIM / "events.parquet").set_index("event_ticker")
t = pd.read_parquet(ROOT / "data" / "processed" / "eventstudy.parquet")

# universe: a signed revision that is not zero; one trade per firm and day 0 (the event with the largest Kalshi volume)
t = t[t.d_median.notna() & (t.d_median != 0) & t.beta.notna()].copy()
t["kalshi_volume"] = t.event_ticker.map(events.volume_contracts)
t = t.sort_values("kalshi_volume").drop_duplicates(["stock_ticker", "day0"], keep="last")

rows = []
for e in t.itertuples():
    snap_day = events.snap_headline_ts[e.event_ticker].tz_convert("America/New_York").tz_localize(None).normalize()
    i0, entry = ret.index.get_indexer([e.day0])[0], ret.index.get_indexer([snap_day])[0]
    assert 0 <= entry < i0, e.event_ticker                               # the signal is known before day 0
    hedge = dict(alpha=0.0, beta=np.array([e.beta]))                     # stock minus beta x SPY, no alpha
    hedged = es.car(ret[e.stock_ticker], spy, hedge, e.day0, (entry + 1 - i0, 1))
    h, l, c = (x[e.stock_ticker].iloc[entry - 19:entry + 1] for x in (high, low, close))
    rows.append(dict(event_ticker=e.event_ticker, stock_ticker=e.stock_ticker, day0=e.day0, week=e.week, entry_day=ret.index[entry],
                     holding_days=f"[{entry + 1 - i0},+1]", day0_confident=e.day0_confident, signal=e.d_median, position=np.sign(e.d_median),
                     hedged=hedged, cost=es.corwin_schultz(h, l, c)))
trades = pd.DataFrame(rows)
trades["gross"] = trades.position * trades.hedged
trades["net"] = trades.gross - trades.cost
trades.to_csv(TAB / "m7_trades.csv", index=False)

report = pd.DataFrame([dict(sample=name, n_firms=s.dropna(subset=["hedged"]).stock_ticker.nunique(), not_yet_closed=int(s.hedged.isna().sum()),
                            **es.rule_report(s))
                       for name, s in (("main (day 0 confident)", trades[trades.day0_confident]), ("full", trades))])
report.to_csv(TAB / "m7_rule_report.csv", index=False)
pd.set_option("display.width", 200)
print(report.round(4).T.to_string())
print(trades.holding_days.value_counts().to_dict())
