"""Tests for kpi.io.read_candles."""
import pandas as pd

from kpi.io import read_candles


def test_both_field_generations_and_empty_part(tmp_path):
    live = pd.DataFrame({"ticker": ["A"], "end_period_ts": [1767225600], "price_close_dollars": ["0.5700"], "price_close": [None],
                         "volume_fp": ["3.00"], "volume": [None], "yes_bid_close_dollars": ["0.55"], "yes_bid_close": [None],
                         "yes_ask_close_dollars": ["0.60"], "yes_ask_close": [None]})
    legacy = pd.DataFrame({"ticker": ["B"], "end_period_ts": [1767229200], "price_close": ["0.5700"], "volume": ["3"],
                           "yes_bid_close": ["0.55"], "yes_ask_close": ["0.60"]})  # no *_dollars columns at all
    live.to_parquet(tmp_path / "live.parquet"); legacy.to_parquet(tmp_path / "legacy.parquet")
    pd.DataFrame().to_parquet(tmp_path / "empty.parquet")
    a, b, e = (read_candles(tmp_path / f"{n}.parquet") for n in ("live", "legacy", "empty"))
    assert a.price_last.iloc[0] == b.price_last.iloc[0] == 0.57 and a.volume.iloc[0] == b.volume.iloc[0] == 3
    assert str(a.ts.dt.tz) == "UTC" and a.ts.iloc[0] == pd.Timestamp("2026-01-01", tz="UTC")
    assert len(e) == 0 and list(e.columns) == list(a.columns)
    assert len(pd.concat([a, e, b])) == 2
