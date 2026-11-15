"""Tests for kpi.density on synthetic ladders with known answers (written before the code)."""
import numpy as np
import pandas as pd
import pytest
from scipy import stats

from kpi import density as d

T0 = pd.Timestamp("2026-05-01 12:00", tz="UTC")
H = pd.Timedelta("1h")


def candles(rows):
    """rows: (ticker, hours after T0, price_last, yes_bid, yes_ask, volume)"""
    c = pd.DataFrame(rows, columns=["ticker", "h", "price_last", "yes_bid", "yes_ask", "volume"])
    c["ts"] = T0 + c.pop("h") * H
    return c


# ----------------------------------------------------------------------------- worked examples
def test_lyft_worked_example():
    x, s = np.array([240.0, 245.0, 250.0]), np.array([0.83, 0.34, 0.08])
    edges, mass = d.bins(x, s)
    assert np.allclose(edges, [235, 240, 245, 250, 255])
    assert np.allclose(mass, [0.17, 0.49, 0.26, 0.08]) and mass.sum() == pytest.approx(1.0)
    m = d.moments(edges, mass)
    assert m["mean"] == pytest.approx(243.75, abs=0.005)
    assert m["median"] == pytest.approx(243.37, abs=0.005)
    assert m["sd"] == pytest.approx(4.15, abs=0.005)
    assert m["mode"] == 242.5


def test_median_depends_only_on_central_strikes():
    x = np.array([200.0, 205.0, 210.0, 215.0])
    a = d.moments(*d.bins(x, np.array([0.95, 0.70, 0.40, 0.10])))["median"]
    b = d.moments(*d.bins(x, np.array([0.80, 0.70, 0.40, 0.30])))["median"]  # tails changed, centre not
    assert a == b == pytest.approx(205 + 5 * 0.2 / 0.3)


def test_lognormal_ladder_recovers_median_and_parameters():
    mu, sigma = np.log(100.0), 0.10
    x = np.arange(80.0, 121.0, 5.0)
    s = stats.norm.sf((np.log(x) - mu) / sigma)
    m = d.moments(*d.bins(x, s))
    assert abs(m["median"] - 100.0) < 2.5  # within half a grid step
    fit, rmse = d.fit_parametric(x, s, "lognormal")
    assert fit["mu"] == pytest.approx(mu, abs=1e-4) and fit["sigma"] == pytest.approx(sigma, abs=1e-4)
    assert rmse < 1e-6
    fit_sn, rmse_sn = d.fit_parametric(x, stats.norm.sf(x, 100, 8), "skewnormal")
    assert rmse_sn < 1e-4 and stats.skewnorm.median(fit_sn["a"], fit_sn["loc"], fit_sn["scale"]) == pytest.approx(100, abs=0.05)


def test_wide_ladder_150_strikes():
    x = np.linspace(50, 199, 150)
    s = stats.norm.sf(x, 120, 15)
    rep = d.repair_dkw(x, s + np.random.default_rng(0).normal(0, 0.01, 150))
    assert np.all(np.diff(rep) <= 1e-12) and rep.min() >= 0 and rep.max() <= 1
    assert d.moments(*d.bins(x, rep))["median"] == pytest.approx(120, abs=1.5)


# ----------------------------------------------------------------------------- monotone repair
def test_dkw_repair_outward_from_the_mode():
    x = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    s = np.array([0.90, 0.70, 0.75, 0.20, 0.25])  # mode bin is 3-4 (mass .55); 2 and 5 violate
    rep = d.repair_dkw(x, s)
    assert np.allclose(rep, [0.90, 0.75, 0.75, 0.20, 0.20])
    assert np.all(np.diff(rep) <= 0)
    ok = np.array([0.9, 0.6, 0.3, 0.1, 0.05])
    assert np.array_equal(d.repair_dkw(x, ok), ok)  # already monotone: unchanged


def test_isotonic_repair():
    x = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    rep = d.repair_isotonic(x, np.array([0.90, 0.70, 0.75, 0.20, 0.25]))
    assert np.allclose(rep, [0.90, 0.725, 0.725, 0.225, 0.225])
    ok = np.array([0.9, 0.6, 0.3, 0.1, 0.05])
    assert np.allclose(d.repair_isotonic(x, ok), ok)


# ----------------------------------------------------------------------------- ladder types
def test_bucket_ladder_equals_above_ladder():
    lo = np.array([np.nan, 240.0, 245.0, 250.0])  # bottom bucket has no lower edge
    x, s = d.to_survival(lo, np.array([0.17, 0.49, 0.26, 0.08]), "bucket")
    assert np.allclose(x, [240, 245, 250]) and np.allclose(s, [0.83, 0.34, 0.08])
    # prices that do not sum to 1 are normalised; an untraded bucket counts as zero
    x2, s2 = d.to_survival(lo, np.array([0.34, 0.98, 0.52, np.nan]), "bucket")
    assert np.allclose(s2, [1 - 0.34 / 1.84, 0.52 / 1.84, 0.0])
    xa, sa = d.to_survival(np.array([250.0, 240.0, 245.0, 260.0]), np.array([0.08, 0.83, 0.34, np.nan]), "above")
    assert np.allclose(xa, [240, 245, 250]) and np.allclose(sa, [0.83, 0.34, 0.08])  # sorted, unpriced strike dropped


# ----------------------------------------------------------------------------- carry-forward, staleness, D9
def test_carry_forward_staleness_and_no_lookahead():
    c = candles([("A", 0, 0.60, 0.58, 0.62, 10), ("A", 5, 0.70, 0.69, 0.71, 4), ("A", 6, np.nan, 0.69, 0.71, 0),
                 ("A", 12, 0.99, 0.98, 1.00, 50),             # after the snapshot: must never be used
                 ("B", 3, np.nan, 0.40, 0.46, 0)])             # never traded
    cf = d.carry_forward(c, T0 + 10 * H)
    assert cf.loc["A", "price"] == 0.70 and cf.loc["A", "stale_hours"] == pytest.approx(5.0)
    assert np.isnan(cf.loc["B", "price"]) and np.isnan(cf.loc["B", "stale_hours"])
    later = d.carry_forward(c, T0 + 13 * H)
    assert later.loc["A", "price"] == 0.99 and later.loc["A", "stale_hours"] == pytest.approx(1.0)
    assert d.carry_forward(c, T0 + 5 * H).loc["A", "price"] == 0.70  # candle ending at the snapshot is used


def test_midpoint_rule_only_when_spread_at_most_10c():
    c = candles([("A", 0, 0.60, 0.50, 0.56, 10),    # spread .06 -> mid .53
                 ("B", 0, 0.60, 0.40, 0.60, 10),    # spread .20 -> last trade
                 ("C", 0, 0.60, 0.45, 0.55, 10),    # spread exactly .10 -> mid .50
                 ("D", 0, 0.60, np.nan, 0.55, 10),  # one-sided quote -> last trade
                 ("E", 1, np.nan, 0.40, 0.46, 0)])  # never traded, tight quote -> mid, staleness unknown
    cf = d.carry_forward(c, T0 + 4 * H, price_rule="mid")
    assert cf.loc["A", "price"] == pytest.approx(0.53) and cf.loc["B", "price"] == 0.60
    assert cf.loc["C", "price"] == pytest.approx(0.50) and cf.loc["D", "price"] == 0.60
    assert cf.loc["E", "price"] == pytest.approx(0.43) and np.isnan(cf.loc["E", "stale_hours"])
    assert cf.loc["A", "stale_hours"] == pytest.approx(4.0)  # staleness is always from the last trade
    assert d.carry_forward(c, T0 + 4 * H).loc["A", "price"] == 0.60  # headline rule ignores quotes


# ----------------------------------------------------------------------------- CDF
def test_cdf_piecewise_linear_inside_parametric_tails_clipped():
    x = np.arange(80.0, 121.0, 5.0)
    s = stats.norm.sf((np.log(x) - np.log(100)) / 0.1)
    fit, _ = d.fit_parametric(x, s, "lognormal")
    F = d.cdf(x, s, fit)
    assert F(100.0) == pytest.approx(0.5, abs=1e-6)
    assert F(102.5) == pytest.approx(1 - (s[4] + s[5]) / 2)       # linear between strikes
    assert F(1.0) == 0.005 and F(1e6) == 0.995                      # clipped
    assert 0.005 < F(79.0) < 1 - s[0] and 1 - s[-1] < F(121.0) < 0.995
    grid = np.linspace(60, 140, 200)
    assert np.all(np.diff([F(g) for g in grid]) >= -1e-12)


def test_le_recalibration():
    p = np.array([0.1, 0.5, 0.9])
    assert np.allclose(d.recalibrate_le(p, 1.0), p)
    r = d.recalibrate_le(p, 1.5)
    assert r[0] < 0.1 and r[1] == pytest.approx(0.5) and r[2] > 0.9


# ----------------------------------------------------------------------------- interface 3a (path)
MK = pd.DataFrame({"ticker": ["L240", "L245", "L250"], "strike_type": "greater",
                   "floor_strike": [240.0, 245.0, 250.0], "cap_strike": np.nan})


def path_candles():
    return candles([("L240", 1, 0.80, np.nan, np.nan, 5), ("L245", 1, 0.40, np.nan, np.nan, 5), ("L250", 1, 0.10, np.nan, np.nan, 5),
                    ("L245", 2, 0.85, np.nan, np.nan, 2),                       # non-monotone hour
                    ("L240", 3, 0.83, np.nan, np.nan, 7), ("L245", 3, 0.34, np.nan, np.nan, 1), ("L250", 3, 0.08, np.nan, np.nan, 1),
                    ("L240", 9, 0.01, np.nan, np.nan, 99)])                     # after the snapshot


def test_survival_path_interface():
    p = d.survival_path(MK, path_candles(), T0 + 5 * H)
    assert list(p.columns) == ["ts", "strike", "s", "stale", "stale_hours", "volume"]
    assert p.ts.max() == T0 + 3 * H                                             # nothing after the snapshot
    for _, g in p.groupby("ts"):
        assert np.all(np.diff(g.s.values) <= 1e-12) and g.s.between(0, 1).all()
    h2 = p[p.ts == T0 + 2 * H].set_index("strike")
    assert h2.loc[240.0, "stale"] and not h2.loc[245.0, "stale"]
    assert h2.loc[240.0, "stale_hours"] == pytest.approx(1.0) and h2.loc[245.0, "volume"] == 2
    last = p[p.ts == p.ts.max()]
    assert np.allclose(last.s, [0.83, 0.34, 0.08])
    m, sd = d.snapshot_stats(p)
    assert m == pytest.approx(243.37, abs=0.005) and sd == pytest.approx(4.15, abs=0.005)
    assert d.cdf_at(p, 242.5) == pytest.approx(1 - (0.83 + 0.34) / 2)
    assert d.cdf_at(p, 0.001) == 0.005 and d.cdf_at(p, 1e9) == 0.995
    more = pd.concat([path_candles(), candles([("L250", 20, 0.9, np.nan, np.nan, 1)])])
    pd.testing.assert_frame_equal(p, d.survival_path(MK, more, T0 + 5 * H))     # later data changes nothing


def test_survival_path_bucket_ladder():
    mk = pd.DataFrame({"ticker": ["B0", "B1", "B2", "B3"], "strike_type": ["less", "between", "between", "greater"],
                       "floor_strike": [np.nan, 240.0, 245.0, 250.0], "cap_strike": [240.0, 245.0, 250.0, np.nan]})
    c = candles([("B0", 1, 0.17, np.nan, np.nan, 1), ("B1", 1, 0.49, np.nan, np.nan, 1),
                 ("B2", 1, 0.26, np.nan, np.nan, 1), ("B3", 1, 0.08, np.nan, np.nan, 1)])
    p = d.survival_path(mk, c, T0 + 2 * H)
    assert np.allclose(p.strike, [240, 245, 250]) and np.allclose(p.s, [0.83, 0.34, 0.08])


# ----------------------------------------------------------------------------- one density row
def test_density_rows_units_and_staleness():
    c = candles([("L240", 1, 0.83, 0.80, 0.84, 5), ("L245", 2, 0.34, 0.20, 0.50, 5), ("L250", 30, 0.08, 0.07, 0.09, 5)])
    rows = d.density_rows(["L240", "L245", "L250"], [240.0, 245.0, 250.0], 1e6, c, T0 + 40 * H)
    r = {x["method"]: x for x in rows}
    assert set(r) == {"dkw", "dkw_mid", "isotonic", "parametric", "skewnormal"}
    assert r["dkw"]["fit_family"] == "lognormal" and np.isfinite(r["dkw"]["mu_log"]) and np.isnan(r["dkw"]["mu_norm"])
    assert r["dkw"]["central_stale_hours"] == pytest.approx(39.0) and r["dkw"]["quality_ok"]   # median between 240 (39 h) and 245 (38 h)
    assert r["dkw"]["median"] == pytest.approx(243.37e6, rel=1e-4) and r["dkw"]["sd"] == pytest.approx(4.15e6, rel=2e-3)
    assert r["dkw"]["n_strikes_used"] == 3 and r["dkw"]["n_violations"] == 0
    assert r["dkw"]["max_stale_hours"] == pytest.approx(39.0) and r["dkw"]["n_stale_24h"] == 2
    assert r["dkw"]["tail_mass_low"] == pytest.approx(0.17) and r["dkw"]["median_bracketed"]
    assert r["dkw_mid"]["median"] != r["dkw"]["median"]              # 240 strike uses the .82 midpoint
    assert not any(k.startswith("realized") for k in r["dkw"])        # ex-ante table: no outcome columns
    assert d.density_rows(["L240", "L245"], [240.0, 245.0], 1.0, c[c.ticker == "L240"], T0 + 40 * H) == []  # < 2 priced strikes


def test_normal_fit_where_lognormal_is_impossible_and_quality_filter():
    x = np.array([-2.0, -1.0, 0.0, 1.0, 2.0, 3.0])                # growth rates: strikes <= 0
    sv = stats.norm.sf(x, 0.6, 1.2)
    c = candles([(f"G{i}", 1 if i != 3 else -100, p, np.nan, np.nan, 1) for i, p in enumerate(sv)])
    rows = {r["method"]: r for r in d.density_rows([f"G{i}" for i in range(6)], x, 1.0, c, T0 + 2 * H)}
    p = rows["parametric"]
    assert p["fit_family"] == "normal" and p["mu_norm"] == pytest.approx(0.6, abs=1e-4) and p["sigma_norm"] == pytest.approx(1.2, abs=1e-4)
    assert np.isnan(p["mu_log"]) and p["median"] == pytest.approx(0.6, abs=1e-4)
    assert d.fit_main(x, sv)[0] == "normal" and d.fit_main(x + 10, stats.norm.sf(x, 0.6, 1.2))[0] == "lognormal"
    # the median (0.6) lies between strikes 0 and 1; strike 1 last traded 102 h before the snapshot -> fails the 72 h rule
    assert rows["dkw"]["central_stale_hours"] == pytest.approx(102.0) and not rows["dkw"]["quality_ok"]
    two = d.density_rows(["G2", "G3"], x[2:4], 1.0, c, T0 + 2 * H)
    assert two and not two[0]["quality_ok"]                        # only 2 priced strikes


def test_t3_snapshot_is_two_sessions_before_the_headline():
    from kpi.events import trading_days
    head = pd.Timestamp("2026-07-06 16:00", tz="America/New_York").tz_convert("UTC")   # Monday after the 3 July holiday
    t3 = d.snap_t3(head, trading_days())
    assert t3 == pd.Timestamp("2026-07-01 16:00", tz="America/New_York").tz_convert("UTC")
    assert pd.isna(d.snap_t3(pd.NaT, trading_days()))
