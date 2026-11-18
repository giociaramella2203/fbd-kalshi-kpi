"""Tests for kpi.eventstudy on simulated prices and regressions with known answers."""
import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm

from kpi import eventstudy as es


def simulated(n=400, beta=1.3, jump=0.03, seed=1):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2024-01-01", periods=n)
    mkt = pd.DataFrame({"SPY": rng.normal(0, 0.01, n)}, index=dates)
    ret = pd.Series(0.0002 + beta * mkt.SPY.values + rng.normal(0, 0.002, n), index=dates)
    day0 = dates[300]
    ret.iloc[300] += jump                                        # planted announcement return
    return ret, mkt, day0


def test_planted_jump_is_in_the_announcement_window_only():
    ret, mkt, day0 = simulated()
    m = es.fit_model(ret, mkt, day0)
    assert m["beta"][0] == pytest.approx(1.3, abs=0.05) and m["n_est_days"] == 221      # days -250 .. -30
    assert es.car(ret, mkt, m, day0, (0, 1)) == pytest.approx(0.03, abs=0.008)
    assert abs(es.car(ret, mkt, m, day0, (-10, -2))) < 0.02
    assert abs(es.car(ret, mkt, m, day0, (2, 20))) < 0.03
    ret2 = ret.copy(); ret2.iloc[300:] += 0.5                    # the model never sees day 0 or later
    assert es.fit_model(ret2, mkt, day0)["alpha"] == m["alpha"]


def test_too_little_data_gives_nan():
    ret, mkt, day0 = simulated()
    assert es.fit_model(ret, mkt, ret.index[120]) is None                      # 91 estimation days
    assert es.fit_model(ret, mkt, pd.Timestamp("2024-01-06")) is None          # a Saturday
    assert np.isnan(es.car(ret, mkt, None, day0, (0, 1)))
    m = es.fit_model(ret, mkt, day0)
    assert np.isnan(es.car(ret, mkt, m, ret.index[-5], (2, 20)))               # window runs past the data
    hole = ret.copy(); hole.iloc[301] = np.nan
    assert np.isnan(es.car(hole, mkt, m, day0, (0, 1)))


def test_daily_returns_carry_one_missing_day():
    d = pd.bdate_range("2024-01-01", periods=5)
    p = pd.DataFrame({"date": list(d) * 2, "ticker": ["SPY"] * 5 + ["X"] * 5,
                      "adj_close": [100, 101, 102, 103, 104, 10, np.nan, 11, np.nan, np.nan]})
    r = es.daily_returns(p)
    assert r.X.iloc[1] == 0 and r.X.iloc[2] == pytest.approx(0.1) and np.isnan(r.X.iloc[4])


def test_pit_surprise_sign_and_headcount():
    z = es.pit_surprise(np.array([0.5, 0.975, 0.975, 0.9]), np.array([1, 1, -1, np.nan]))
    assert z[0] == 0 and z[1] == pytest.approx(1.96, abs=0.01) and z[2] == pytest.approx(-1.96, abs=0.01) and np.isnan(z[3])


def panel(n=120, weeks=30, b=0.0, seed=0):
    rng = np.random.default_rng(seed)
    week = rng.integers(0, weeks, n)
    x = rng.normal(0, 1, n)
    y = b * x + rng.normal(0, 1, weeks)[week] * 0.5 + rng.normal(0, 1, n)      # common week shock
    return pd.DataFrame({"y": y, "x": x, "week": week})


def test_cluster_ols_matches_statsmodels():
    t = panel(b=0.4)
    X = sm.add_constant(t[["x"]]).values
    b, se = es.cluster_ols(t.y.values, X, t.week.values)
    ref = sm.OLS(t.y.values, X).fit(cov_type="cluster", cov_kwds={"groups": t.week.values})
    assert b == pytest.approx(ref.params) and se == pytest.approx(ref.bse)


def test_planted_effect_is_found_and_null_is_not():
    r = es.surprise_regression(panel(b=0.6, seed=3), "y", "x", n=499)
    assert r["beta"] == pytest.approx(0.6, abs=0.25) and r["p_wild"] < 0.02 and r["p_perm_all"] < 0.02 and r["n_clusters"] <= 30
    assert es.surprise_regression(panel(n=8), "y", "x", n=99)["n"] == 8        # too small: no estimate, no crash


def test_p_values_are_roughly_uniform_under_the_null():
    wild, perm = [], []
    for s in range(120):
        t = panel(seed=100 + s)
        X = np.column_stack([np.ones(len(t)), t.x.values])
        wild.append(es.wild_cluster_p(t.y.values, X, t.week.values, n=199, seed=s))
        perm.append(es.permutation_p(t.y.values, X, t.week.values, n=199, seed=s))
    for p in (np.array(wild), np.array(perm)):
        assert 0.4 < p.mean() < 0.6 and (p < 0.10).mean() < 0.20


def test_permutation_within_week_keeps_weeks_intact():
    t = panel(n=40, weeks=40)
    t["week"] = np.arange(40)                                    # every event alone in its week: nothing can move
    X = np.column_stack([np.ones(40), t.x.values])
    assert es.permutation_p(t.y.values, X, t.week.values, n=50) == 1.0


def test_date_portfolio_counts_a_date_once():
    r = es.car_tests([0.02, 0.02, 0.02, -0.01, 0.01], ["a", "a", "a", "b", "c"])
    assert r["n"] == 5 and r["n_dates"] == 3 and r["mean_date_portfolio"] == pytest.approx(0.02 / 3)


def test_bmp_and_kolari_pynnonen():
    s = np.array([1.0, 2.0, 3.0, 2.0])                           # mean 2, sd 0.8165, n 4 -> t = 2 / (0.8165 / 2)
    r = es.bmp_test(s)
    assert r["t_bmp"] == pytest.approx(4.899, abs=0.001) and r["t_kp"] == r["t_bmp"]
    assert es.bmp_test(s, r_bar=0.2)["t_kp"] == pytest.approx(4.899 * np.sqrt(0.8 / 1.6), abs=0.001)   # correlation shrinks t


def test_twoway_equals_oneway_when_both_groupings_coincide():
    t = panel(b=0.4)
    X = np.column_stack([np.ones(len(t)), t.x.values])
    b, se2 = es.twoway_cluster_se(t.y.values, X, t.week.values, t.week.values)
    assert se2 == pytest.approx(es.cluster_ols(t.y.values, X, t.week.values)[1])


def test_corwin_schultz_recovers_a_pure_spread():
    high, low = np.full(21, 100 * 1.005), np.full(21, 100 * 0.995)     # no volatility: the range is the 1% spread
    assert es.corwin_schultz(high, low) == pytest.approx(0.01, abs=0.0002)
    assert es.corwin_schultz(np.full(21, 100.0), np.full(21, 100.0)) == 0


def test_rule_report_on_known_trades():
    rng = np.random.default_rng(2)
    pos = rng.choice([-1.0, 1.0], 80)
    t = pd.DataFrame({"position": pos, "hedged": pos * 0.02 + rng.normal(0, 0.01, 80), "cost": 0.005, "week": rng.integers(0, 20, 80)})
    r = es.rule_report(t, n=499)
    assert r["n_trades"] == 80 and r["hit_rate"] > 0.9 and r["hit_ci_low"] < r["hit_rate"] < r["hit_ci_high"]
    assert r["mean_gross"] == pytest.approx(0.02, abs=0.005) and r["mean_net"] == pytest.approx(r["mean_gross"] - 0.005)
    assert r["gross_ci_low"] > 0 and r["placebo_percentile"] > 99
    ci = stats_ci = es.stats.binomtest(8, 10).proportion_ci(0.95, method="exact")                 # Clopper-Pearson, known value
    assert ci.low == pytest.approx(0.4439, abs=0.001) and ci.high == pytest.approx(0.9748, abs=0.001)
    noise = t.assign(hedged=rng.normal(0, 0.01, 80))
    assert 1 < es.rule_report(noise, n=499)["placebo_percentile"] < 99


def test_corwin_schultz_overnight_gap_adjustment():
    # one pair of days: day 1 range 99-101, close 100. Day 2 (109.5-110.5) opens 9.5 above the close: the gap is removed from
    # day 2 (shifted down by low - previous close), so the pair is evaluated as if day 2 were 100-101 (a positive spread)
    adjusted = es.corwin_schultz([101, 110.5], [99, 109.5], [100, 110])
    assert adjusted == pytest.approx(es.corwin_schultz([101, 101], [99, 100])) and adjusted > 0.004
    assert es.corwin_schultz([101, 110.5], [99, 109.5]) == 0          # without the adjustment the gap swamps the spread
    # a gap down: day 2 (89.5-90.5) is raised by previous close - high = 9.5 to 99-100
    assert es.corwin_schultz([101, 90.5], [99, 89.5], [100, 90]) == pytest.approx(es.corwin_schultz([101, 100], [99, 99]))
    # a day whose range contains the previous close is not touched
    assert es.corwin_schultz([101, 100.8], [99, 100], [100, 100.4]) == pytest.approx(es.corwin_schultz([101, 100.8], [99, 100]))


def test_kp_average_correlation_weights_adjacent_days_by_half():
    x = np.random.default_rng(0).normal(size=300)
    noise = np.random.default_rng(1).normal(size=300)
    resid = pd.DataFrame({"a": x, "b": x, "c": x, "d": noise})     # a, b on day 5; c on day 6 (adjacent); d on day 20 (far)
    r = es.kp_average_correlation(resid, [5, 5, 6, 20])
    assert r["pairs_same_day"] == 1 and r["pairs_adjacent_day"] == 2
    assert r["r_bar"] == pytest.approx((1 * 1.0 + 0.5 * 1.0 + 0.5 * 1.0) / 6)    # n = 4 events, 6 pairs; the far event counts 0


def test_gap_signal_level_and_percent():
    # level KPI, good news = higher: crowd 110 vs consensus 100 -> ln(1.1); bad-news KPI flips the sign
    assert es.gap_signal([110.0], [100.0], [1.0], [False])[0] == pytest.approx(np.log(1.1))
    assert es.gap_signal([110.0], [100.0], [-1.0], [False])[0] == pytest.approx(-np.log(1.1))
    # percent KPI: (crowd - consensus) / 100 in percentage points
    assert es.gap_signal([12.5], [10.0], [1.0], [True])[0] == pytest.approx(0.025)
    g = es.gap_signal([110.0, 12.5, 0.0], [100.0, 10.0, 5.0], [1.0, -1.0, 1.0], [False, True, False])
    assert g[1] == pytest.approx(-0.025) and np.isnan(g[2])                     # non-positive level -> NaN (no trade)


def test_one_trade_per_firm_day_keeps_the_largest_volume():
    t = pd.DataFrame({"event_ticker": ["A1", "A2", "B1", "A3"], "stock_ticker": ["A", "A", "B", "A"],
                      "day0": pd.to_datetime(["2026-01-05", "2026-01-05", "2026-01-05", "2026-01-06"])})
    out = es.one_trade_per_firm_day(t, pd.Series([10, 50, 1, 3]))
    assert sorted(out.event_ticker) == ["A2", "A3", "B1"]
