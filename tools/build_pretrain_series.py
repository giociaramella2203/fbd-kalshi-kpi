"""Label-snapshot rule for every pre-training series (plan F5 / D4, D19). Reads only the small markets and
series tables (no candles, D20). Output: data/interim/pretrain_series.csv, one row per series.

    python tools/build_pretrain_series.py

The CNN label is the PIT of the outcome under the crowd's distribution at the SNAPSHOT, so the snapshot must
come before the outcome starts to be observed. Rules (column `rule`):
  release           economics: last candle before the market closes (it closes before the number is released,
                    like a company KPI). Snapshot = close.
  before_local_day  daily climate (temperature highs / lows, rain): the measured day is a local calendar day and
                    these markets close about 1 hour after it ends, so snapshot = close - 25 hours.
  before_et_day     daily financials (index closes, FX fixes, Treasury yields): before the measurement window
                    opens = midnight US Eastern time at the start of the day the market closes.
  excluded          not used: crypto (D19), hourly / 15-minute crypto and financials (D19), financials that are
                    not daily (the D19 ablation uses daily financials only), climate that is not daily (the
                    measured period cannot be read from the series frequency: excluded, not guessed).
`partly_observed` = 1 marks economics series whose outcome accumulates while the market trades (weekly TSA
average, daily peak electricity demand, ...). They keep the release rule but should be read as a caveat; events
whose distribution has already collapsed at the snapshot are dropped later by the image builder.
"""
import glob
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi.io import INTERIM, RAW

PARTLY = re.compile(r"weekly average|average .* for the week|highest|maximum|peak", re.I)

cols = ["ticker", "event_ticker", "series_ticker", "bucket", "rules_primary"]
m = pd.concat(pd.read_parquet(f, columns=cols) for f in sorted(glob.glob(str(RAW / "kalshi" / "pretrain_*" / "markets_part*.parquet")))).drop_duplicates("ticker")
ser = pd.concat(pd.read_csv(p, usecols=["ticker", "frequency", "title"]) for p in glob.glob(str(RAW / "kalshi" / "pretrain_*" / "series_pretrain_shard*.csv")))
ser = ser.drop_duplicates("ticker").set_index("ticker")

g = m.groupby("series_ticker")
t = pd.DataFrame({"bucket": g.bucket.first(), "n_events": g.event_ticker.nunique(), "example_rule": g.rules_primary.first().str.replace(r"\s+", " ", regex=True).str.slice(0, 200)})
t["frequency"], t["title"] = ser.frequency.reindex(t.index), ser.title.reindex(t.index)


def rule(r):
    if r.bucket == "crypto":
        return "excluded", "crypto is not a pre-training stage (D19)"
    if r.bucket == "financials":
        if r.frequency in ("hourly", "fifteen_min"):
            return "excluded", "hourly financials: outcome observed while the market trades (D19)"
        return ("before_et_day", "") if r.frequency == "daily" else ("excluded", "financials that are not daily are outside the D19 ablation")
    if r.bucket == "climate":
        return ("before_local_day", "") if r.frequency == "daily" else ("excluded", "measured period cannot be determined from the frequency")
    return "release", ""


t[["rule", "why_excluded"]] = [rule(r) for r in t.itertuples()]
t["partly_observed"] = ((t.bucket == "economics") & t.example_rule.str.contains(PARTLY, na=False)).astype(int)
out = t.reset_index()[["series_ticker", "bucket", "frequency", "title", "n_events", "rule", "partly_observed", "why_excluded", "example_rule"]]
INTERIM.mkdir(parents=True, exist_ok=True)
out.to_csv(INTERIM / "pretrain_series.csv", index=False)
out.to_csv(INTERIM.parents[1] / "reports" / "tables" / "pretrain_series.csv", index=False)      # committed copy (data/interim is git-ignored)
print(out.groupby(["bucket", "rule"]).agg(series=("n_events", "size"), events=("n_events", "sum")).to_string())
print("economics partly observed:", out[out.partly_observed == 1].n_events.sum(), "events in", int(out.partly_observed.sum()), "series")
print(out[out.partly_observed == 1].sort_values("n_events", ascending=False).head(12)[["series_ticker", "title", "n_events"]].to_string(index=False))
