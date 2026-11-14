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
                 "yes_bid": ("yes_bid_close_dollars", "yes_bid_close"), "yes_ask": ("yes_ask_close_dollars", "yes_ask_close")}


def read_candles(path, columns=("price_last", "volume", "yes_bid", "yes_ask")):
    """One candle part file with unified numeric columns: ticker, ts (candle end, UTC) + `columns`.
    price_last is NaN in hours without a trade."""
    raw = pd.read_parquet(path, columns=["ticker", "end_period_ts"] + [f for c in columns for f in CANDLE_FIELDS[c]])
    out = pd.DataFrame({"ticker": raw.ticker, "ts": pd.to_datetime(raw.end_period_ts, unit="s", utc=True)})
    for c in columns:
        new, old = CANDLE_FIELDS[c]
        out[c] = pd.to_numeric(raw[new].fillna(raw[old]), errors="coerce")
    return out
