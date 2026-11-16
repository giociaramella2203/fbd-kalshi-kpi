"""Tests for kpi.cnn.images on synthetic ladders: a crowd whose belief about the outcome is normal with a
mean that drifts and a spread that narrows, traded hourly on a ladder of "above" strikes."""
import numpy as np
import pandas as pd
import pytest
from scipy import stats

from kpi.cnn import images as im

START = pd.Timestamp("2026-03-01 00:00", tz="UTC")
SNAP = START + pd.Timedelta(hours=300)


def ladder(strikes=np.arange(90, 111, 2.5), hours=300, scale=1.0, shift=0.0, trade_every=1, seed=0):
    """(markets, candles): belief mean goes 98 -> 101, SD 6 -> 3; every strike trades each `trade_every` hours."""
    rng = np.random.default_rng(seed)
    tick = [f"E-{i}" for i in range(len(strikes))]
    markets = pd.DataFrame({"ticker": tick, "strike_type": "greater", "floor_strike": strikes * scale + shift, "cap_strike": np.nan,
                            "result": np.where(strikes < 100.6, "yes", "no")})
    rows = []
    for h in range(1, hours + 1):
        mu, sd = 98 + 3 * h / hours, 6 - 3 * h / hours
        for t, x in zip(tick, strikes):
            traded = h % trade_every == 0
            rows.append((t, START + pd.Timedelta(hours=h), stats.norm.sf(x, mu, sd) if traded else np.nan, float(rng.integers(1, 50)) if traded else 0.0))
    return markets, pd.DataFrame(rows, columns=["ticker", "ts", "price_last", "volume"])


def test_image_shape_range_and_monotone_rows():
    img, info = im.event_image(*ladder(), START, SNAP)
    assert img.shape == (3, 16, 30) and img.dtype == np.float32
    assert img.min() >= 0 and img.max() <= 1
    assert (np.diff(img[0], axis=0) <= 1e-6).all()                       # exceedance falls as the level rises
    assert img[2].sum() == 0 and info["n_cols_valid"] == 30              # every strike trades in every slice
    assert info["m"] == pytest.approx(101, abs=0.5) and info["s"] == pytest.approx(3, abs=0.8)
    assert img[0, :, -1][7] > 0.5 > img[0, :, -1][8]                     # the median sits in the middle rows
    assert np.ptp(img[0, 3]) > 0.05                                      # the path is visible: the mean drifts, the spread narrows
    assert info["d_median_half"] > 0 and info["d_logsd_half"] < 0


def test_units_do_not_matter():
    a, _ = im.event_image(*ladder(), START, SNAP)
    b, _ = im.event_image(*ladder(scale=1e6, shift=5e7), START, SNAP)   # same market quoted in other units
    assert np.allclose(a, b, atol=1e-5)


def test_nothing_after_the_snapshot_is_used():
    markets, candles = ladder()
    a, ia = im.event_image(markets, candles, START, SNAP - pd.Timedelta(hours=60))
    later = candles.copy()
    later.loc[later.ts > SNAP - pd.Timedelta(hours=60), "price_last"] = 0.99          # the outcome leaks after the snapshot
    b, ib = im.event_image(markets, later, START, SNAP - pd.Timedelta(hours=60))
    assert np.array_equal(a, b) and ia["u"] == ib["u"]


def test_short_and_thin_markets_are_masked():
    markets, candles = ladder(hours=300, trade_every=50)                  # six trades in the whole life
    img, info = im.event_image(markets, candles, START, SNAP)
    assert info["n_cols_valid"] == 6
    assert (img[:, :, :4] == np.array([0, 0, 1])[:, None, None]).all()   # before the first trade: zeros, mask on
    assert img[2, :, 4].sum() == 0 and img[2, :, 5].sum() == 16           # slice 5 trades, slice 6 carries it forward
    assert np.array_equal(img[0, :, 5], img[0, :, 4])
    markets, candles = ladder(hours=3)                                    # a three-hour market still gives 30 columns
    img, info = im.event_image(markets, candles, START, START + pd.Timedelta(hours=3))
    assert img.shape == (3, 16, 30) and info["n_cols_valid"] == 3 and info["lifetime_h"] == 3


def test_zero_spread_at_mid_life_is_not_a_crash():
    # Every strike quoted at 100% until hour 150: the implied SD at mid-life is exactly 0.0, and the SD-change feature
    # used to divide a float by it (ZeroDivisionError; 47 pre-training events were dropped for it, M8 step 2-3).
    markets, candles = ladder()
    candles.loc[candles.ts <= START + pd.Timedelta(hours=150), "price_last"] = 1.0
    img, info = im.event_image(markets, candles, START, SNAP)
    assert img is not None and np.isnan(info["d_logsd_half"])               # undefined, not an error
    assert np.isfinite(info["d_logsd_late"]) and np.isfinite(info["d_median_half"])   # the late slice is normal again
    assert img.shape == (3, 16, 30) and np.isfinite(img).all()


def test_label_from_the_bracket_and_from_the_value():
    markets, candles = ladder()
    assert im.realized_bracket(markets) == (100.0, 102.5)
    _, info = im.event_image(markets, candles, START, SNAP)               # belief N(101, 3); outcome in (100, 102.5]
    assert info["u_lo"] < info["u"] < info["u_hi"] and info["label"] == 1
    _, hi = im.event_image(markets, candles, START, SNAP, value=107.0, bracket=(105.0, 107.5))
    assert hi["u"] == pytest.approx(stats.norm.cdf(107, 101, 3), abs=0.03) and hi["label"] == 2
    _, lo = im.event_image(markets, candles, START, SNAP, bracket=(-np.inf, 95.0))
    assert lo["u_lo"] == 0 and lo["label"] == 0
    flip = markets.assign(strike_type="less", cap_strike=markets.floor_strike, result=np.where(markets.floor_strike > 100.6, "yes", "no"))
    assert im.realized_bracket(flip) == (100.0, 102.5)                    # "less than" strikes say the same thing
    bad = markets.assign(result=["no", "yes"] + ["no"] * 7)
    assert np.isnan(im.realized_bracket(bad)[0])                          # contradictory results


def test_bucket_ladder_and_unusable_events():
    edges = np.arange(90, 111, 2.5)
    markets = pd.DataFrame({"ticker": [f"B-{i}" for i in range(len(edges) + 1)], "strike_type": ["less"] + ["between"] * (len(edges) - 1) + ["greater"],
                            "floor_strike": [np.nan, *edges], "cap_strike": [*edges, np.nan], "result": ["no"] * 5 + ["yes"] + ["no"] * 4})
    cdf = lambda x, h: stats.norm.cdf(x, 98 + 3 * h / 300, 6 - 3 * h / 300)
    rows = [(t, START + pd.Timedelta(hours=h), cdf(c if np.isfinite(c) else 1e9, h) - cdf(f if np.isfinite(f) else -1e9, h), 5.0)
            for h in range(1, 301, 5) for t, f, c in zip(markets.ticker, markets.floor_strike, markets.cap_strike)]
    img, info = im.event_image(markets, pd.DataFrame(rows, columns=["ticker", "ts", "price_last", "volume"]), START, SNAP)
    above, _ = im.event_image(*ladder(), START, SNAP)
    assert np.abs(img[0, :, -1] - above[0, :, -1]).max() < 0.03          # same belief, same picture
    assert im.realized_bracket(markets) == (100.0, 102.5) and info["label"] == 1
    markets, candles = ladder()
    assert im.event_image(markets, candles[candles.ts > SNAP], START, SNAP) == (None, "no_trade_before_snapshot")
    sure = candles.assign(price_last=np.where(candles.ticker.isin(["E-0", "E-1", "E-2", "E-3"]), 0.99, 0.01))
    assert im.event_image(markets, sure, START, SNAP)[1] == "distribution_collapsed"
    assert im.event_image(markets.assign(result=""), candles, START, SNAP)[1] == "no_outcome"


def test_quote_channels_spread_open_interest_and_no_look_ahead():
    markets, candles = ladder()
    h = (candles.ts - START).dt.total_seconds() / 3600
    candles["yes_bid"], candles["yes_ask"] = 0.40, 0.40 + 0.02 + 0.04 * (h > 150)       # spread 0.02, then 0.06 after hour 150
    candles["open_interest"] = np.where(h <= 150, 10.0, 90.0)
    img, _ = im.event_image(markets, candles, START, SNAP, quotes=True)
    assert img.shape == (5, 16, 30) and (img[3] == img[3][0]).all() and (img[4] == img[4][0]).all()   # same in every row
    assert img[3, 0, 0] == pytest.approx(0.02, abs=1e-6) and img[3, 0, -1] == pytest.approx(0.06, abs=1e-6)
    assert img[4, 0, 0] == pytest.approx(np.log1p(10 * 9) / np.log1p(90 * 9), abs=1e-6) and img[4, 0, -1] == pytest.approx(1.0)
    assert np.array_equal(img[:3], im.event_image(markets, candles, START, SNAP)[0])                     # channels 0-2 unchanged
    cut = SNAP - pd.Timedelta(hours=60)
    leaked = candles.assign(yes_ask=np.where(candles.ts > cut, 0.99, candles.yes_ask), open_interest=np.where(candles.ts > cut, 1e6, candles.open_interest))
    assert np.array_equal(im.event_image(markets, candles, START, cut, quotes=True)[0], im.event_image(markets, leaked, START, cut, quotes=True)[0])
