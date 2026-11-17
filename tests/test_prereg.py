"""Tests for kpi.prereg (the pre-registered additions of 17 Nov 2026, docs/preregistration_17nov.md)."""
import numpy as np
import pandas as pd
import pytest

from kpi import prereg as pr


# ----------------------------------------------------------------------------- A1
def test_a1_verdict_rule():
    assert pr.a1_verdict(-0.01, 0.01, 0.02) == "crowd more accurate"
    assert pr.a1_verdict(+0.01, 0.01, 0.02) == "analysts more accurate"
    assert pr.a1_verdict(-0.01, 0.01, 0.20) == "no detectable difference"   # both tests must pass
    assert pr.a1_verdict(-0.01, 0.20, 0.01) == "no detectable difference"
    assert pr.a1_verdict(np.nan, np.nan, np.nan) == "no detectable difference"


def _frame(d, n_weeks):
    n = len(d)
    return pd.DataFrame({"d": d, "crowd": np.abs(d) + 0.01, "analysts": 0.01 + np.zeros(n),
                         "week": [f"W{i % n_weeks}" for i in range(n)], "stock_ticker": [f"F{i}" for i in range(n)]})


def test_a1_row_tests_only_with_enough_events_and_weeks():
    small = pr.a1_row(_frame(-0.01 * np.ones(9) + np.linspace(0, 0.001, 9), 5))
    assert small["n_events"] == 9 and small["verdict"].startswith("descriptive only")
    assert np.isnan(small["dm_hln_p"])
    few_weeks = pr.a1_row(_frame(-0.01 * np.ones(12) + np.linspace(0, 0.001, 12), 4))
    assert few_weeks["verdict"].startswith("descriptive only")


def test_a1_row_clear_crowd_win():
    rng = np.random.default_rng(1)
    d = -0.02 + 0.002 * rng.standard_normal(40)
    r = pr.a1_row(_frame(d, 10))
    assert r["n_events"] == 40 and r["n_weeks"] == 10
    assert r["mean_d"] < 0 and r["dm_hln_p"] < 0.05 and r["week_block_p"] < 0.05
    assert r["verdict"] == "crowd more accurate"
    lo, hi = (float(x) for x in r["mean_d_ci95_week_bootstrap"].split(" to "))
    assert lo < r["mean_d"] < hi < 0


def test_firm_vote_sign_test():
    d = pd.Series([-1, -1, -1, 1, -2, -2])
    firm = pd.Series(["A", "A", "A", "A", "B", "C"])   # A: mean -0.5, B: -2, C: -2 -> 3 of 3 firms favour the crowd
    r = pr.firm_vote(d, firm)
    assert r["n_firms"] == 3 and r["firms_crowd_closer"] == 3
    assert r["sign_test_p"] == pytest.approx(0.25)    # exact two-sided binomial, 3 of 3


# ----------------------------------------------------------------------------- A2
def _events():
    return pd.DataFrame({"event_ticker": ["E1", "E2", "E3"], "stock_ticker": ["AAA", "BBB", "CCC"],
                         "release_ts": pd.to_datetime(["2026-08-05 20:05", "2026-08-06 11:00", None], utc=True)})


def _raw(snap1="2026-08-04"):
    return pd.DataFrame({"event_ticker": ["E1", "E2", "E3"], "snapshot_date": [snap1, "2026-08-05", "2026-08-01"],
                         "release_date": ["2026-08-05", "2026-08-06", "2026-08-02"], "mean": [1.0, 2.0, 3.0],
                         "actual": [1.2, np.nan, 3.0], "n_estimates": [10, 5, 3], "available": [True, True, True],
                         "note": ["", "", "check actual basis: far outside"]})


def test_factset_eps_builds_surprise_and_flags():
    t = pr.factset_eps(_raw(), _events()).set_index("event_ticker")
    assert t.loc["E1", "eps_surprise_per_share"] == pytest.approx(0.2)
    assert np.isnan(t.loc["E2", "eps_surprise_per_share"])            # no actual: kept, no surprise
    assert "E3" not in t.index                                          # no release date: guard cannot be checked
    assert t.loc["E1", "days_before_release"] == 1 and bool(t.loc["E1", "release_date_matches"])


def test_factset_eps_lookahead_guard_raises():
    with pytest.raises(AssertionError, match="strictly before"):
        pr.factset_eps(_raw(snap1="2026-08-05"), _events())           # same day as the release: not allowed


def test_basis_flag():
    raw = _raw()
    raw.loc[0, "note"] = "check actual basis: actual far from range"
    t = pr.factset_eps(raw, _events()).set_index("event_ticker")
    assert bool(t.loc["E1", "check_actual_basis"]) and not bool(t.loc["E2", "check_actual_basis"])


# ----------------------------------------------------------------------------- A3
def test_oos_summary_descriptive_below_ten():
    r = pr.oos_summary(np.full(6, 0.01), [f"W{i}" for i in range(6)], np.ones(6, bool))
    assert r["n_events"] == 6 and r["verdict"] == "descriptive (fewer than 10 events)" and np.isnan(r["median_ci95_lo"])
    assert r["share_inside_central_80"] == 1.0
    two_weeks = pr.oos_summary(np.full(16, 0.01), ["W1", "W2"] * 8, np.ones(16, bool))
    assert two_weeks["verdict"] == "descriptive (fewer than 5 weeks)"      # no verdict, but the interval is reported
    assert two_weeks["median_ci95_lo"] <= 0.01 <= two_weeks["median_ci95_hi"]


def test_oos_summary_consistent_and_not():
    rng = np.random.default_rng(2)
    weeks = [f"W{i % 8}" for i in range(40)]
    near = np.abs(0.0095 + 0.003 * rng.standard_normal(40))
    r = pr.oos_summary(near, weeks, np.ones(40, bool))
    assert r["median_ci95_lo"] <= 0.0095 <= r["median_ci95_hi"]
    assert r["verdict"] == "consistent with 0.95%"
    far = np.full(40, 0.05) + 0.001 * rng.standard_normal(40)
    assert pr.oos_summary(far, weeks, np.ones(40, bool))["verdict"] == "not consistent with 0.95%"


def test_oos_cutoff_filter():
    rel = pd.to_datetime(["2026-11-17 22:59", "2026-11-17 23:01", None], utc=True)   # 18:00 ET = 23:00 UTC (EST)
    assert list(pr.after_cutoff(pd.Series(rel), "2026-11-17 18:00")) == [False, True, False]


# ----------------------------------------------------------------------------- A4
def test_pick_live_market_rule():
    m = pd.DataFrame({"event_ticker": ["A", "A", "B", "B", "C"], "close_time": pd.to_datetime(
        ["2027-01-02", "2027-01-02", "2026-12-05", "2026-12-05", "2027-01-20"], utc=True), "vol": [10, 20, 500, 500, 25]})
    assert pr.pick_live_market(m, after="2026-12-11") == "A"        # B has more volume but closes before 11 Dec; A (30) > C (25)
