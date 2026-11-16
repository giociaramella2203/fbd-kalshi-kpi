"""Tests for kpi.evaluation and kpi.benchmarks on hand-computed and simulated data."""
import numpy as np
import pandas as pd
import pytest
from scipy import stats

from kpi import benchmarks as b
from kpi import evaluation as ev


# ----------------------------------------------------------------------------- errors
def test_forecast_error_log_and_points():
    e = ev.forecast_error([110.0, 3.5, -5.0, 100.0], [100.0, 3.0, 2.0, 0.0], [False, True, False, False])
    assert e[0] == pytest.approx(np.log(1.1)) and e[1] == pytest.approx(0.5)
    assert np.isnan(e[2]) and np.isnan(e[3])            # logs need positive values
    assert ev.forecast_error([-1.0], [0.5], True)[0] == pytest.approx(-1.5)


def test_geo_mean_ratio_and_win_rate():
    a, c = [1.0, 1.0, 2.0, 2.0], [2.0, 2.0, 1.0, 1.0]
    assert ev.geo_mean_ratio(a, c, ["x", "x", "y", "y"]) == pytest.approx(1.0)   # 0.5 and 2 average to 1 in logs
    assert ev.geo_mean_ratio([1, 1], [4, 4], ["x", "y"]) == pytest.approx(0.25)
    rate, p, n = ev.win_rate([-1, -1, -1, -1, -1, -1, -1, -1, 1, 0])
    assert n == 9 and rate == pytest.approx(8 / 9) and p == pytest.approx(stats.binomtest(8, 9).pvalue)


# ----------------------------------------------------------------------------- DM / block test
def test_dm_hln_hand_computed():
    d = np.array([0.2, -0.1, 0.4, 0.3, -0.2, 0.5, 0.1, 0.0])
    n, dbar = len(d), d.mean()
    dm = dbar / np.sqrt(((d - dbar) ** 2).sum() / n / n)
    stat = dm * np.sqrt((n - 1) / n)                    # HLN factor for h = 1
    s, p, m = ev.dm_hln(d)
    assert s == pytest.approx(stat) and m == n
    assert s == pytest.approx(stats.ttest_1samp(d, 0).statistic)   # for h = 1 it is the one-sample t-test
    assert p == pytest.approx(stats.ttest_1samp(d, 0).pvalue)
    assert np.isnan(ev.dm_hln([0.1, 0.2])[0])
    assert ev.dm_hln(d, h=2)[0] != pytest.approx(stat)


def test_dm_size_under_equal_accuracy():
    rng = np.random.default_rng(1)
    rej = np.mean([ev.dm_hln(rng.normal(size=30))[1] < 0.05 for _ in range(2000)])
    assert 0.03 < rej < 0.07


def test_qtz_block_test():
    d = [1.0, 1.2, 0.8, 2.0, 2.2, 3.0, 2.8, 3.2]
    blocks = ["a", "a", "a", "b", "b", "c", "c", "c"]
    m = np.array([1.0, 2.1, 3.0])
    s, p, k = ev.qtz_block_test(d, blocks)
    assert k == 3 and s == pytest.approx(m.mean() / (m.std(ddof=1) / np.sqrt(3)))
    assert p == pytest.approx(2 * stats.t.sf(abs(s), 2))
    # correlated events inside blocks: the block test must not over-reject, a naive DM does
    rng = np.random.default_rng(2)
    naive, block = [], []
    for _ in range(500):
        shock = np.repeat(rng.normal(size=8), 20)
        dd = shock + 0.3 * rng.normal(size=160)
        naive.append(ev.dm_hln(dd)[1] < 0.05)
        block.append(ev.qtz_block_test(dd, np.repeat(np.arange(8), 20))[1] < 0.05)
    assert np.mean(block) < 0.09 and np.mean(naive) > 0.3


def test_block_bootstrap_reproducible():
    f = pd.DataFrame({"g": np.repeat(np.arange(10), 3), "v": np.arange(30.0)})
    a = ev.block_bootstrap(f, "g", lambda t: t.v.mean(), n=200, seed=7)
    assert a.shape == (200, 1) and np.array_equal(a, ev.block_bootstrap(f, "g", lambda t: t.v.mean(), n=200, seed=7))
    assert abs(a.mean() - 14.5) < 1.0


# ----------------------------------------------------------------------------- calibration
def test_pit_uniform_when_calibrated_and_u_shaped_when_overconfident():
    rng = np.random.default_rng(3)
    z = rng.normal(size=2000)
    counts, p = ev.pit_histogram(stats.norm.cdf(z))
    assert counts.sum() == 2000 and p > 0.01
    counts_over, p_over = ev.pit_histogram(stats.norm.cdf(z / 0.5))   # crowd SD half the true one
    assert p_over < 1e-6 and counts_over[0] > counts_over[2] < counts_over[4]
    assert np.isnan(ev.pit_histogram([0.1, 0.5, 0.9])[1])              # too few to test


def test_reliability_curve_brier_slope():
    rng = np.random.default_rng(4)
    p = rng.uniform(size=20000)
    y = (rng.uniform(size=20000) < p).astype(float)
    r = ev.reliability_curve(p, y)
    assert len(r) == 10 and r.n.sum() == 20000 and np.abs(r.mean_price - r.share_yes).max() < 0.04
    assert ev.calibration_slope(p, y) == pytest.approx(1.0, abs=0.03)
    assert ev.brier([1.0, 0.0], [1, 0]) == 0 and ev.brier([0.5, 0.5], [1, 0]) == 0.25
    y_fl = (rng.uniform(size=20000) < 0.5 + (p - 0.5) * 0.6).astype(float)  # prices too extreme
    assert ev.calibration_slope(p, y_fl) == pytest.approx(0.6, abs=0.04)


# ----------------------------------------------------------------------------- benchmarks
def toy_history():
    """Six quarters of a toy KPI, released one month after each quarter."""
    vals = [100.0, 110.0, 120.0, 130.0, 120.0, 132.0]
    per = ["2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2"]
    rel = pd.to_datetime(["2025-05-01", "2025-08-01", "2025-11-01", "2026-02-01", "2026-05-01", "2026-08-01"], utc=True)
    return pd.DataFrame({"stock_ticker": "TOY", "kpi": "units", "fiscal_period": per, "value": vals, "release_ts": rel,
                         "period_key": [2025.0, 2025.25, 2025.5, 2025.75, 2026.0, 2026.25]})


def test_benchmarks_hand_computed_and_real_time():
    h = toy_history()
    snap = pd.Timestamp("2026-10-30 20:00", tz="UTC")                 # forecasting 2026Q3
    prior = b.prior_values(h, "TOY", "units", 2026.5, snap)
    q = b._q(2026.5)
    assert len(prior) == 6
    assert b.random_walk(prior, q)[0] == 132.0
    f, info = b.seasonal_growth(prior, q)                              # A(t-4)=120, A(t-1)=132, A(t-5)=110
    assert f == pytest.approx(120 * 132 / 110) and info == pd.Timestamp("2026-08-01", tz="UTC")
    assert b.naive_scale(prior) == pytest.approx(np.mean(np.abs(np.diff(np.log(h.value)))))
    # a value released after the snapshot is not used, even though its period is earlier
    early = pd.Timestamp("2026-07-15", tz="UTC")
    prior_early = b.prior_values(h, "TOY", "units", 2026.5, early)
    assert len(prior_early) == 5 and np.isnan(b.random_walk(prior_early, q)[0])   # t-1 not released yet
    h2 = h.copy(); h2.loc[5, "value"] = 999.0                          # changing a later value changes nothing
    assert b.prior_values(h2, "TOY", "units", 2026.5, early).equals(prior_early)
    h3 = h.copy(); h3.loc[4, "release_ts"] = pd.NaT                    # no release time -> never used
    assert len(b.prior_values(h3, "TOY", "units", 2026.5, snap)) == 5


def test_build_benchmarks_rows_and_info_ts():
    h = toy_history()
    events = pd.DataFrame({"event_ticker": ["E1", "E2"], "stock_ticker": "TOY", "kpi": "units", "unit": "count",
                           "fiscal_period": ["2026Q3", "2025Q2"]})
    snaps = pd.DataFrame({"event_ticker": ["E1", "E2"], "snapshot": "T-1",
                          "snapshot_ts": pd.to_datetime(["2026-10-30 20:00", "2025-07-30 20:00"], utc=True)})
    f = b.build_benchmarks(events, h, snaps)
    assert set(zip(f.event_ticker, f.forecaster)) == {("E1", "rw"), ("E1", "seasonal"), ("E2", "rw")}
    j = f.merge(snaps, on=["event_ticker", "snapshot"])
    assert (j.info_ts < j.snapshot_ts).all()
    assert f[(f.event_ticker == "E2")].point.iloc[0] == 100.0 and f[f.event_ticker == "E1"].n_prior.iloc[0] == 6


# ----------------------------------------------------------------------------- M6b helpers
def test_calibration_summary_uniform_and_overconfident():
    s = ev.calibration_summary(np.linspace(0.01, 0.99, 99))
    assert abs(s["mean_pit"] - 0.5) < 1e-9 and abs(s["cover50"] - 0.5) < 0.02 and 0.9 < s["sd_z"] < 1.1
    assert ev.calibration_summary([0.01, 0.99, 0.02, 0.98])["sd_z"] > 2          # outcomes always in the tails


def test_share_closed_and_ratio_bootstrap():
    assert ev.share_closed([0.10, 0.30], [0.05, 0.15]) == pytest.approx(0.5)
    assert ev.share_closed([0.10], [0.20]) == pytest.approx(-1.0)               # the error doubled
    assert np.isnan(ev.share_closed([0.0], [0.1]))
    assert np.allclose(ev.ratio_bootstrap([1, 1, 1, 1], [2, 2, 2, 2], ["a", "a", "b", "c"], n=200), 0.5)


def test_r2_and_incremental():
    rng = np.random.default_rng(0)
    x1, x2, noise = rng.normal(size=400), rng.normal(size=400), rng.normal(size=400)
    y = x1 + x2 + rng.normal(size=400)
    assert ev.r2(y, x1) == pytest.approx(np.corrcoef(y, x1)[0, 1] ** 2)
    assert ev.r2(y, x1, adjusted=True) < ev.r2(y, x1)
    assert 0.25 < ev.incremental_r2(y, x1, x2) < 0.42                           # x2 explains a third of the variance
    assert ev.incremental_r2_perm_p(y, x1, x2, n=199) == pytest.approx(1 / 200)
    assert ev.incremental_r2_perm_p(y, x1, noise, strata=np.arange(400) // 20, n=199) > 0.05


def test_final_hours_moves_only_in_the_final_window():
    # 3 strikes (100, 110, 120); realised 118. Flat prices until 12 hours before the release, then the
    # crowd moves up. The placebo window (a week earlier) is flat, and no candle after the release is used.
    rel = pd.Timestamp("2026-03-10 12:00", tz="UTC")
    rows = []
    for ts, prices in ((rel - pd.Timedelta(days=10), (0.9, 0.5, 0.1)), (rel - pd.Timedelta(hours=12), (0.95, 0.9, 0.3)),
                       (rel + pd.Timedelta(hours=1), (0.0, 0.0, 0.0))):
        rows += [dict(ticker=f"T{i}", ts=ts, price_last=p, volume=1.0, yes_bid=np.nan, yes_ask=np.nan) for i, p in enumerate(prices)]
    final, placebo = ev.final_hours(["T0", "T1", "T2"], [100, 110, 120], 1.0, pd.DataFrame(rows), rel, 118.0, False)
    assert final["median_m24h"] == pytest.approx(110) and final["median_m6h"] > 110
    assert final["median_m0h"] == final["median_m1h"] == final["median_m6h"]    # the post-release candle is ignored
    assert final["abs_err_m0h"] < final["abs_err_m24h"]
    assert placebo["abs_err_m0h"] == pytest.approx(placebo["abs_err_m24h"]) == pytest.approx(final["abs_err_m24h"])


def test_analyst_forecasts_units_look_ahead_and_empty_rows():
    ev = pd.DataFrame({"event_ticker": ["E1", "E2"], "release_ts": pd.to_datetime(["2026-04-02 13:07", "2026-04-02 13:07"], utc=True)})
    snaps = pd.DataFrame({"event_ticker": ["E1", "E2"], "snapshot": "T-1", "snapshot_ts": pd.to_datetime(["2026-04-01 20:00", "2026-04-01 20:00"], utc=True)})
    cons = pd.DataFrame({"event_ticker": ["E1", "E2"], "snapshot_date": ["2026-04-01", None], "mean": [378.0, np.nan], "unit_multiplier": [1000, np.nan],
                         "n_estimates": [12, np.nan], "headline_sample": [True, False]})
    f = b.analyst_forecasts(cons, ev, snaps)
    # the FactSet date is the crowd snapshot's own calendar date: allowed, gap 0 days, one day before the release
    assert len(f) == 1 and f.point.iloc[0] == 378000 and f.days_before_release.iloc[0] == 1 and f.gap_days_vs_crowd.iloc[0] == 0
    assert f.forecaster.iloc[0] == "analysts" and bool(f.headline_sample.iloc[0])
    assert b.analyst_forecasts(cons.assign(snapshot_date="2026-03-31"), ev, snaps).gap_days_vs_crowd.iloc[0] == 1   # FactSet one day older
    assert b.analyst_forecasts(cons.assign(mean=np.nan), ev, snaps).empty                  # nothing filled gives nothing
    no_date = ev.assign(release_ts=pd.NaT.tz_localize("UTC")) if False else ev.assign(release_ts=pd.to_datetime([None, None], utc=True))
    assert b.analyst_forecasts(cons, no_date, snaps).empty                                 # no release date: not usable, not a crash
    with pytest.raises(AssertionError):                                                    # snapshot on the release date itself
        b.analyst_forecasts(cons.assign(snapshot_date="2026-04-02"), ev, snaps)
