"""M7b: the crowd-vs-analysts gap rule (docs/preregistration_18nov_gaprule.md, tag prereg-gaprule-2026-11-18).
SECONDARY, EXPLORATORY: the idea was formed after the A1 accuracy comparison, before any return conditioned on the gap.

    python tools/run_m7b.py            (after tools/run_m4.py and tools/run_m6.py)

Same code path as M7 (kpi.eventstudy.rule_trades: entry at the T-1 snapshot close, exit at the day +1 close, beta hedge,
Corwin-Schultz cost; kpi.eventstudy.rule_report). Only the signal and universe differ:
g = good-news sign x (ln crowd T-1 DKW median - ln FactSet consensus) for level KPIs, sign x (crowd - consensus) / 100 for
percent KPIs; long if g > 0, short if g < 0. Universe: event_study_ok, a good-news sign, a crowd T-1 median, a headline-sample
consensus strictly before the release date; one trade per firm and day 0 (largest Kalshi volume). Nothing here may be tuned.
Writes reports/tables/m7b_trades.csv and reports/tables/m7b_rule_report.csv.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi import benchmarks as bm
from kpi import eventstudy as es
from kpi.evaluation import forecast_error
from kpi.io import INTERIM, RAW, ROOT

TAB = ROOT / "reports" / "tables"
prices = pd.read_parquet(RAW / "prices" / "daily.parquet")
events = pd.read_parquet(INTERIM / "events.parquet")
ev = events.set_index("event_ticker")
t = pd.read_parquet(ROOT / "data" / "processed" / "eventstudy.parquet")          # the event_study_ok events
dens = pd.read_parquet(ROOT / "data" / "processed" / "density.parquet")
crowd = dens[(dens.method == "dkw") & (dens.snapshot == "T-1")].set_index("event_ticker")
consensus = pd.read_csv(ROOT / "data" / "reference" / "analyst_kpi_consensus.csv")
# consensus x unit multiplier; bm.analyst_forecasts raises if a FactSet snapshot is not strictly before the release date
an = bm.analyst_forecasts(consensus, events, crowd.reset_index()[["event_ticker", "snapshot", "snapshot_ts"]]).set_index("event_ticker")
an = an[an.headline_sample.astype(bool)]

t = t.assign(crowd=t.event_ticker.map(crowd["median"]), consensus=t.event_ticker.map(an.point), sign=t.event_ticker.map(ev.good_news_sign),
             percent=t.event_ticker.map(ev.unit).eq("percent"), realized=t.event_ticker.map(ev.realized))
t = t[t.sign.notna() & t.crowd.notna() & t.consensus.notna() & t.beta.notna()].copy()
t["signal"] = es.gap_signal(t.crowd, t.consensus, t.sign, t.percent)
t = t[t.signal.notna() & (t.signal != 0)]
t = es.one_trade_per_firm_day(t, t.event_ticker.map(ev.volume_contracts))
trades = es.rule_trades(t, ev, prices)
extra = t.set_index("event_ticker")[["kpi", "sign", "percent", "crowd", "consensus", "realized", "car_0_1"]]
trades = trades.join(extra, on="event_ticker")
# link 1: the good-news-signed KPI surprise relative to the consensus (actual vs consensus)
trades["surprise_vs_consensus"] = es.gap_signal(trades.realized, trades.consensus, trades.sign, trades.percent)
trades["direction_right"] = np.sign(trades.signal) == np.sign(trades.surprise_vs_consensus)
trades.to_csv(TAB / "m7b_trades.csv", index=False)


def report(name, s):
    s = s.dropna(subset=["position", "hedged", "cost"])
    r = dict(sample=name, label="secondary, exploratory (idea formed after A1)", n_firms=s.stock_ticker.nunique(), **es.rule_report(s))
    l1 = s.dropna(subset=["surprise_vs_consensus"])
    k = int(l1.direction_right.sum())
    r.update(link1_n=len(l1), link1_share_right=k / len(l1) if len(l1) else np.nan,
             link1_binom_p=stats.binomtest(k, len(l1)).pvalue if len(l1) else np.nan)
    l2 = es.surprise_regression(s, "car_0_1", "signal")
    r.update({f"link2_{c}": l2[c] for c in ("n", "n_clusters", "beta", "se", "p_cluster", "p_wild", "r2", "spearman")})
    testable = r["n_trades"] >= 10 and r["n_weeks"] >= 5
    if not testable:      # plan.md section 9: descriptive only
        for c in ("hit_ci_low", "hit_ci_high", "gross_ci_low", "gross_ci_high", "net_ci_low", "net_ci_high", "placebo_percentile", "link1_binom_p"):
            r[c] = np.nan
        r["verdict"] = "descriptive only (below 10 trades or 5 weeks)"
    elif name.startswith("main"):
        works = (r["net_ci_low"] > 0 or r["net_ci_high"] < 0) and (r["placebo_percentile"] > 97.5 or r["placebo_percentile"] < 2.5)
        r["verdict"] = "works" if works else "not profitable"
    else:
        r["verdict"] = "n/a (the decision rule is on the main sample)"
    return r


rep = pd.DataFrame([report("main (day 0 confident)", trades[trades.day0_confident]), report("full", trades)])
rep.to_csv(TAB / "m7b_rule_report.csv", index=False)
pd.set_option("display.width", 200)
print(rep.round(4).T.to_string())
print(trades.holding_days.value_counts().to_dict())
