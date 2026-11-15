"""M6 robustness for the announcement result, CAR[0,+1] on the PIT surprise z (methodology Step 7). PROVISIONAL.

    python tools/run_m6_robustness.py        (after tools/run_m6.py)

Writes reports/tables/m6_rob_{clustering,leave_one_firm_out,quarter_shift,bmp_kp}.csv
  clustering          week, firm and firm x week standard errors; cross-check of the hand-written numpy
                      inference against pyfixest + wildboottest (skipped if they are not installed)
  leave_one_firm_out  the slope with each firm dropped in turn
  quarter_shift       placebo: the same surprises against the CAR[0,+1] 63 trading days earlier
  bmp_kp              BMP and Kolari-Pynnonen tests of the mean surprise-signed CAR
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi import eventstudy as es
from kpi.io import RAW, ROOT

TAB = ROOT / "reports" / "tables"
SHIFT = 63                                                       # trading days in a quarter
t = pd.read_parquet(ROOT / "data" / "processed" / "eventstudy.parquet")
ret = es.daily_returns(pd.read_parquet(RAW / "prices" / "daily.parquet"))
spy = ret[["SPY"]]
t = t[t.z_pit.notna() & t.car_0_1.notna()].reset_index(drop=True)
SAMPLES = {"main (day 0 confident)": t[t.day0_confident], "full": t}


def design(s):
    return s.car_0_1.values, np.column_stack([np.ones(len(s)), s.z_pit.values])


# ----------------------------------------------------------------------------- clustering and cross-check
rows = []
for name, s in SAMPLES.items():
    y, X = design(s)
    b, se_week = es.cluster_ols(y, X, s.week.values)
    se_firm = es.cluster_ols(y, X, s.stock_ticker.values)[1]
    se_two = es.twoway_cluster_se(y, X, s.stock_ticker.values, s.week.values)[1]
    G = min(s.week.nunique(), s.stock_ticker.nunique())
    row = dict(sample=name, n=len(s), weeks=s.week.nunique(), firms=s.stock_ticker.nunique(), beta=b[1], se_week=se_week[1], se_firm=se_firm[1],
               se_firm_x_week=se_two[1], p_firm_x_week=float(2 * stats.t.sf(abs(b[1] / se_two[1]), G - 1)),
               p_wild_numpy=es.wild_cluster_p(y, X, s.week.values))
    try:                                                          # cross-check against the packages; numpy stays the reported method
        import pyfixest as pf
        d = s.assign(week_id=pd.factorize(s.week)[0], firm_id=pd.factorize(s.stock_ticker)[0])       # the packages want numeric cluster ids
        fit = pf.feols("car_0_1 ~ z_pit", data=d, vcov={"CRV1": "week_id"})
        row["se_week_pyfixest"] = float(fit.se()["z_pit"])
        row["se_firm_x_week_pyfixest"] = float(pf.feols("car_0_1 ~ z_pit", data=d, vcov={"CRV1": "firm_id + week_id"}).se()["z_pit"])
        row["p_wild_wildboottest"] = float(fit.wildboottest(param="z_pit", reps=9999, seed=20598)["Pr(>|t|)"])
    except Exception as e:                                        # not installed, or an API change: say so in the table
        row["crosscheck_error"] = f"{type(e).__name__}: {e}"[:200]
    rows.append(row)
clus = pd.DataFrame(rows)
clus.to_csv(TAB / "m6_rob_clustering.csv", index=False)

# ----------------------------------------------------------------------------- leave one firm out
rows = []
for name, s in SAMPLES.items():
    for firm in sorted(s.stock_ticker.unique()):
        x = s[s.stock_ticker != firm]
        y, X = design(x)
        b, se = es.cluster_ols(y, X, x.week.values)
        rows.append(dict(sample=name, dropped_firm=firm, events_dropped=len(s) - len(x), n=len(x), beta=b[1], se_week=se[1],
                         p_cluster=float(2 * stats.t.sf(abs(b[1] / se[1]), x.week.nunique() - 1))))
loo = pd.DataFrame(rows)
loo.to_csv(TAB / "m6_rob_leave_one_firm_out.csv", index=False)

# ----------------------------------------------------------------------------- quarter-shifted placebo
# The surprise of each event against the stock's CAR[0,+1] 63 trading days before day 0 (model re-estimated there).
# The surprise was not known then and nothing was announced, so the slope should be zero.
shifted = []
for e in t.itertuples():
    i = ret.index.get_indexer([e.day0])[0]
    d = ret.index[i - SHIFT] if i >= SHIFT else pd.NaT
    shifted.append(es.car(ret[e.stock_ticker], spy, es.fit_model(ret[e.stock_ticker], spy, d), d, (0, 1)) if pd.notna(d) else np.nan)
t["car_0_1_quarter_earlier"] = shifted
SAMPLES = {"main (day 0 confident)": t[t.day0_confident], "full": t}
shift = pd.DataFrame([dict(sample=name, **es.surprise_regression(s, "car_0_1_quarter_earlier", "z_pit")) for name, s in SAMPLES.items()])
shift.to_csv(TAB / "m6_rob_quarter_shift.csv", index=False)

# ----------------------------------------------------------------------------- BMP and Kolari-Pynnonen
# Mean of sign(z) x CAR[0,+1], each CAR divided by its own standard deviation (residual SD x sqrt(2 days); the small
# estimation-error correction is ignored). One event per firm-day (largest |z|), because two KPIs of one firm on one day
# share the CAR. r_bar: correlation of the estimation-window residuals for pairs of firms that share day 0 (signed like
# the CARs), zero for pairs on different days, averaged over all pairs. The KP formula is quoted from the methodology
# file and has not been checked against the paper (TODO).
rows = []
for name, s in SAMPLES.items():
    s = s.assign(a=s.z_pit.abs()).sort_values("a").drop_duplicates(["stock_ticker", "day0"], keep="last")
    sign = np.sign(s.z_pit)
    scar = sign * s.car_0_1 / (s.resid_sd * np.sqrt(2))
    total, pairs_same_day = 0.0, 0
    for day0, g in s.groupby("day0"):
        if len(g) < 2:
            continue
        i = ret.index.get_indexer([day0])[0]
        est = slice(max(0, i - 250), i - 29)
        resid = pd.DataFrame({e.Index: np.sign(e.z_pit) * (ret[e.stock_ticker].iloc[est] - e.alpha - e.beta * spy.SPY.iloc[est]) for e in g.itertuples()})
        c = resid.corr().values
        upper = c[np.triu_indices(len(g), 1)]
        total, pairs_same_day = total + np.nansum(upper), pairs_same_day + len(upper)
    n = len(s)
    r_bar = total / (n * (n - 1) / 2)
    rows.append(dict(sample=name, firm_days=n, mean_signed_car=(sign * s.car_0_1).mean(), mean_scar=scar.mean(), pairs_sharing_day0=pairs_same_day,
                     mean_corr_same_day_pairs=total / pairs_same_day if pairs_same_day else np.nan, **es.bmp_test(scar, r_bar)))
bmp = pd.DataFrame(rows).drop(columns="n")
bmp.to_csv(TAB / "m6_rob_bmp_kp.csv", index=False)

pd.set_option("display.width", 280, "display.max_columns", 40)
print(clus.round(5).T.to_string())
g = loo.groupby("sample")
print(pd.DataFrame({"min_beta": g.beta.min(), "dropping": loo.loc[g.beta.idxmin()].set_index("sample").dropped_firm, "max_beta": g.beta.max(),
                    "dropping_": loo.loc[g.beta.idxmax()].set_index("sample").dropped_firm, "max_p": g.p_cluster.max(), "min_p": g.p_cluster.min()}).round(4).to_string())
print(shift.drop(columns=["controls"]).round(4).T.to_string())
print(bmp.round(4).T.to_string())
