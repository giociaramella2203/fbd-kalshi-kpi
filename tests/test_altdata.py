"""Tests for kpi.altdata: real-time information sets and the ratio nowcast."""
import numpy as np
import pandas as pd
import pytest

from kpi import altdata as a
from kpi import evaluation as ev

UTC = "UTC"


def daily(start="2025-01-01", end="2026-06-30", per_day=2.0):
    d = pd.date_range(start, end, freq="D")
    return pd.DataFrame({"date": d.strftime("%Y-%m-%d"), "usd_vol_approx": per_day})


def test_coinbase_quarterly_uses_only_days_before_the_snapshot():
    c = a.coinbase_quarterly(daily(), pd.Timestamp("2026-05-06 20:00", tz=UTC))
    assert c.loc[pd.Period("2026Q1"), "signal"] == 2.0 * 90 and c.loc[pd.Period("2026Q1"), "complete"]
    assert c.loc[pd.Period("2026Q2"), "n_days"] == 35 and not c.loc[pd.Period("2026Q2"), "complete"]   # 1 Apr .. 5 May
    d2 = daily(); d2.loc[d2.date >= "2026-05-06", "usd_vol_approx"] = 1e9                                 # later data changes nothing
    pd.testing.assert_frame_equal(c, a.coinbase_quarterly(d2, pd.Timestamp("2026-05-06 20:00", tz=UTC)))


def monthly():
    m = pd.period_range("2024-01", "2026-06", freq="M").astype(str)
    return pd.DataFrame({"month": m, "trips": np.arange(len(m)) * 1.0 + 100})


def test_tlc_month_available_from_end_of_m_plus_2():
    m = monthly()
    snap = pd.Timestamp("2026-05-06 20:00", tz=UTC)                    # Q1 release: Jan and Feb known, March not
    av = a.tlc_available(m, snap)
    assert av.month.max() == "2026-02"
    assert a.tlc_months_known(av, pd.Period("2026Q1")) == [0, 1]
    assert a.tlc_available(m, pd.Timestamp("2026-05-31 23:59:59.999999999", tz=UTC)).month.max() == "2026-03"
    assert a.tlc_available(m, pd.Timestamp("2026-05-31 12:00", tz=UTC)).month.max() == "2026-02"
    q = pd.Period("2026Q1")
    assert a.tlc_quarter_signal(av, q, [0, 1]) == m.set_index("month").trips[["2026-01", "2026-02"]].sum()
    assert np.isnan(a.tlc_quarter_signal(av, q, [0, 1, 2]))             # March is not public yet


def test_ratio_nowcast_past_quarters_only_and_exact_on_proportional_data():
    qs = pd.period_range("2025Q1", "2026Q1", freq="Q")
    signal = pd.Series([10.0, 12.0, 11.0, 14.0, 13.0], index=qs)
    reported = signal / 0.9                                            # perfectly proportional
    now, ratio, n = a.ratio_nowcast(signal.iloc[-1], signal.iloc[:-1], reported.iloc[:-1])
    assert now == pytest.approx(reported.iloc[-1]) and ratio == pytest.approx(1 / 0.9) and n == 4
    rep = pd.DataFrame({"q": qs, "value": reported.values,
                        "release_ts": [q.end_time.tz_localize(UTC) + pd.Timedelta(days=35) for q in qs]})
    snap = pd.Timestamp("2026-05-06 20:00", tz=UTC)
    prior = a.reported_before(rep, snap, qs[-1])
    assert list(prior.index) == list(qs[:-1])                           # the target quarter itself is never used
    rep2 = rep.copy(); rep2.loc[4, "value"] = 1e9                       # changing the target's value changes nothing
    assert a.reported_before(rep2, snap, qs[-1]).equals(prior)
    early = pd.Timestamp("2026-01-15", tz=UTC)                          # 2025Q4 not released yet
    assert list(a.reported_before(rep, early, qs[-1]).index) == list(qs[:3])
    assert np.isnan(a.ratio_nowcast(13.0, signal.iloc[:1], reported.iloc[:1])[0])   # one past quarter is not enough
    assert a.ratio_nowcast(13.0, signal.iloc[:-1], reported.iloc[:-1], window=2)[2] == 2


def test_encompassing_recovers_planted_weights():
    rng = np.random.default_rng(5)
    n = 400
    gc, ga = rng.normal(0, 0.1, n), rng.normal(0, 0.1, n)
    firm = rng.choice(["A", "B", "C"], n)
    g = 0.7 * gc + 0.3 * ga + rng.normal(0, 0.01, n) + np.where(firm == "A", 0.02, 0.0)
    fs = ev.fair_shiller(g, gc, ga, firm)
    assert fs["b_crowd"] == pytest.approx(0.7, abs=0.02) and fs["b_alt"] == pytest.approx(0.3, abs=0.02)
    assert fs["se_crowd"] > 0 and fs["n"] == n and fs["p_crowd"] < 0.001
    lnA = g
    ch = ev.chong_hendry(lnA, gc, ga)                                   # forecasts in the same log units
    assert ch["lambda_crowd"] == pytest.approx(0.7, abs=0.05) and ch["n"] == n
    small = ev.fair_shiller(g[:3], gc[:3], ga[:3], firm[:3])
    assert np.isnan(small["b_crowd"])                                    # not estimable
