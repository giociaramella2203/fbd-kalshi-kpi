"""Small shared helpers: project paths and the .env reader."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW, INTERIM, REFERENCE = ROOT / "data" / "raw", ROOT / "data" / "interim", ROOT / "data" / "reference"


def env(key, path=None):
    """Value of KEY from the git-ignored .env file (lines `KEY=value`); '' if missing."""
    path = Path(path or ROOT / ".env")
    if not path.exists():
        return ""
    for line in path.read_text(encoding="utf-8").splitlines():
        k, sep, v = line.partition("=")
        if sep and k.strip() == key:
            return v.strip().strip('"').strip("'")
    return ""


# Kalshi candles come in two generations of field names: markets served by the live endpoint use
# `price_close_dollars`, `volume_fp`, ...; markets served by /historical use `price_close`, `volume`, ...
# Both are dollar strings ("0.5700"). Each market has only one of the two filled.
CANDLE_FIELDS = {"price_last": ("price_close_dollars", "price_close"), "volume": ("volume_fp", "volume"),
                 "yes_bid": ("yes_bid_close_dollars", "yes_bid_close"), "yes_ask": ("yes_ask_close_dollars", "yes_ask_close"),
                 "open_interest": ("open_interest_fp", "open_interest")}


def read_candles(path, columns=("price_last", "volume", "yes_bid", "yes_ask")):
    """One candle part file with unified numeric columns: ticker, ts (candle end, UTC) + `columns`.
    price_last is NaN in hours without a trade. An empty part file (0 rows, no columns: the downloader
    writes one when a batch has no candles) gives an empty frame, and a part that only has one
    generation of field names is read from the fields it has."""
    import pyarrow.parquet as pq
    have = set(pq.ParquetFile(path).schema_arrow.names)
    if not {"ticker", "end_period_ts"} <= have:
        return pd.DataFrame({"ticker": pd.Series(dtype="object"), "ts": pd.Series(dtype="datetime64[ns, UTC]"),
                             **{c: pd.Series(dtype="float64") for c in columns}})
    fields = [f for c in columns for f in CANDLE_FIELDS[c] if f in have]
    raw = pd.read_parquet(path, columns=["ticker", "end_period_ts"] + fields)
    out = pd.DataFrame({"ticker": raw.ticker, "ts": pd.to_datetime(raw.end_period_ts, unit="s", utc=True)})
    for c in columns:
        vals = [pd.to_numeric(raw[f], errors="coerce") for f in CANDLE_FIELDS[c] if f in have]
        out[c] = vals[0].fillna(vals[1]) if len(vals) == 2 else vals[0] if vals else float("nan")
    return out
