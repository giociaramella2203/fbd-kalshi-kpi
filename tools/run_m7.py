"""M7: the one pre-specified trading rule (docs/decisions.md, "M7 - trading rule, PRE-SPECIFICATION"). PROVISIONAL.

    python tools/run_m7.py            (after tools/run_m6.py)

Rule: long the stock if the crowd's implied median rose from T-7 to T-1 (in the good-news direction), short if it
fell; enter at the close of the T-1 snapshot day, exit at the close of day +1; return = position x (stock - beta x SPY);
cost = one Corwin-Schultz spread (with the overnight-gap adjustment). Nothing here may be tuned: change the pre-specification first.
Writes reports/tables/m7_trades.csv and reports/tables/m7_rule_report.csv.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi import eventstudy as es
from kpi.io import INTERIM, RAW, ROOT

TAB = ROOT / "reports" / "tables"
prices = pd.read_parquet(RAW / "prices" / "daily.parquet")
events = pd.read_parquet(INTERIM / "events.parquet").set_index("event_ticker")
t = pd.read_parquet(ROOT / "data" / "processed" / "eventstudy.parquet")

# universe: a signed revision that is not zero; one trade per firm and day 0 (the event with the largest Kalshi volume)
t = t[t.d_median.notna() & (t.d_median != 0) & t.beta.notna()].copy()
t = es.one_trade_per_firm_day(t, t.event_ticker.map(events.volume_contracts))
trades = es.rule_trades(t.assign(signal=t.d_median), events, prices)     # entry, exit, hedge, cost: kpi.eventstudy.rule_trades
trades.to_csv(TAB / "m7_trades.csv", index=False)

report = pd.DataFrame([dict(sample=name, n_firms=s.dropna(subset=["hedged"]).stock_ticker.nunique(), not_yet_closed=int(s.hedged.isna().sum()),
                            **es.rule_report(s))
                       for name, s in (("main (day 0 confident)", trades[trades.day0_confident]), ("full", trades))])
report.to_csv(TAB / "m7_rule_report.csv", index=False)
pd.set_option("display.width", 200)
print(report.round(4).T.to_string())
print(trades.holding_days.value_counts().to_dict())
