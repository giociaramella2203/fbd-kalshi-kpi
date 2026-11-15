"""Reported KPI history for the alt-data firms, read from the earnings releases fetched by
fetch_earnings_releases.py. Output: data/reference/altdata_reported.csv, one row per firm x series x quarter
with the value, its release time (EDGAR acceptance of that quarter's own earnings 8-K), source URL and the
verbatim text it was read from. A row is written only if its value occurs in the quoted text.
usage: python tools/build_altdata_reported.py [cache dir]   (default data/raw/earnings_releases)

Series
  LYFT  rides (millions)             table "Rides <current> <previous quarter> <year ago>"
  UBER  trips (millions)             table "Trips <year ago> <current>"; includes Delivery orders
  COIN  spot_first_reported ($B)     Consumer + Institutional "Trading Volume" as printed in the shareholder letters to Q3'25
        crypto_spot / stablecoin_trading / total_incl_derivatives ($B): the split used in the 2026 earnings decks
"""
import glob
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parents[1]
D = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "data" / "raw" / "earnings_releases")
fil = pd.read_csv(f"{D}/_filings.csv", parse_dates=["accepted"])
fil["q"] = [(pd.Period(a.tz_convert("America/New_York").tz_localize(None), freq="Q") - 1) for a in fil.accepted]   # the quarter reported


def find(ticker, acc, rx):
    """(source url, quote) of the first match of rx in that filing's documents."""
    for fn in sorted(glob.glob(f"{D}/{ticker}__{acc}__*.txt")):
        x = open(fn, encoding="utf-8").read()
        m = re.search(rx, x)
        if m:
            name = fn.replace("\\", "/").split("__")[-1][:-4]
            base = fil[fil.acc == acc].base.iloc[0]
            return base + name, x[max(0, m.start() - 120):m.end() + 40].strip(), m
    return None, None, None


rows = []


def add(ticker, series, q, value, unit, acc, url, quote, note=""):
    own = fil[(fil.ticker == ticker) & (fil.q == q)]            # that quarter's own earnings release = when it became public
    assert quote and str(value).rstrip("0").rstrip(".") in quote.replace(",", ""), (ticker, series, q, value)
    rows.append(dict(stock_ticker=ticker, series=series, fiscal_period=str(q), value=value, unit=unit,
                     release_ts=own.accepted.iloc[0] if len(own) else pd.NaT, source_url=url, quote=quote, note=note))


# ---- Lyft and Uber: one number per release
for r in fil[fil.ticker == "LYFT"].itertuples():
    url, quote, m = find("LYFT", r.acc, r"Rides ([\d.]+) [\d.]+ [\d.]+ (?:[\d.]+ [\d.]+ )?Gross Bookings")
    if m:
        add("LYFT", "rides", r.q, float(m.group(1)), "millions", r.acc, url, quote)
    url, quote, m = find("LYFT", r.acc, r"Rides 506\.4 139\.5 152\.1 155\.8 151\.1 598\.5 153\.0 177\.9 187\.4")   # Q3'23: first disclosure, with history
    if m:
        for q, v in zip(pd.period_range("2022Q1", "2023Q3", freq="Q"), (139.5, 152.1, 155.8, 151.1, 153.0, 177.9, 187.4)):
            rows.append(dict(stock_ticker="LYFT", series="rides", fiscal_period=str(q), value=v, unit="millions", release_ts=r.accepted,
                             source_url=url, quote=quote, note="first disclosed in the Q3 2023 release (history table); public from that date"))
for r in fil[fil.ticker == "UBER"].itertuples():
    url, quote, m = find("UBER", r.acc, r"Trips ([\d,]{5}) ([\d,]{5}) \d+ %")
    if m:
        add("UBER", "trips", r.q, float(m.group(2).replace(",", "")), "millions", r.acc, url, quote, "Mobility + Delivery")

# ---- Coinbase: tables differ by year, so the cells are listed explicitly and checked against the quoted text
SPOT = {  # quarter: (value, accession of the letter the number is read from, anchor)
    "2023Q1": (145, "0001679788-23-000071", r"21 124 145 Q1.23"),
    "2023Q2": (92, "0001679788-24-000148", r"Total 92 76 154 312 226"), "2023Q3": (76, "0001679788-24-000148", r"Total 92 76 154 312 226"),
    "2023Q4": (154, "0001679788-24-000148", r"Total 92 76 154 312 226"), "2024Q1": (312, "0001679788-24-000148", r"Total 92 76 154 312 226"),
    "2024Q2": (226, "0001679788-24-000148", r"Total 92 76 154 312 226"), "2024Q3": (185, "0001679788-24-000186", r"Total 76 154 312 226 185"),
    "2024Q4": (439, "0001679788-25-000021", r"Total 154 312 226 185 439"), "2025Q1": (393, "0001679788-25-000088", r"Total 312 226 185 439 393"),
    "2025Q2": (237, "0001679788-25-000153", r"Total 226 185 439 393 237"), "2025Q3": (295, "0001679788-25-000207", r"Total 185 439 393 237 295"),
}
for q, (v, acc, rx) in SPOT.items():
    url, quote, m = find("COIN", acc, rx)
    add("COIN", "spot_first_reported", pd.Period(q), float(v), "USD bn", acc, url, quote,
        "" if fil[fil.acc == acc].q.iloc[0] == pd.Period(q) else "read from a later letter's table; release time is the quarter's own letter")
DECK = "0001679788-26-000121"   # Q3'26 earnings deck: Q3'25 .. Q3'26; Q2'25 comes from the Q2'26 deck
NEW = {"crypto_spot": (r"Crypto Spot Trading Volume1? 294\.3 261\.5 192\.5 146\.4 134\.5", (294.3, 261.5, 192.5, 146.4, 134.5)),
       "stablecoin_trading": (r"Stablecoin Trading Volume1? 11\.0 9\.7 9\.8 7\.5 14\.4", (11.0, 9.7, 9.8, 7.5, 14.4)),
       "total_incl_derivatives": (r"Coinbase Total Trading Volume1? 1,249\.1 1,685\.1 1,371\.4 1,299\.7 1,213\.8", (1249.1, 1685.1, 1371.4, 1299.7, 1213.8))}
for series, (rx, vals) in NEW.items():
    url, quote, m = find("COIN", DECK, rx)
    for q, v in zip(pd.period_range("2025Q3", "2026Q3", freq="Q"), vals):
        add("COIN", series, q, v, "USD bn", DECK, url, quote, "as printed in the Q3 2026 deck (may be restated)")
for series, rx, v in (("crypto_spot", r"Crypto Spot Trading Volume 225\.6", 225.6), ("stablecoin_trading", r"Stablecoin Trading Volume2? 17\.6", 17.6),
                      ("total_incl_derivatives", r"Coinbase Total Trading Volume 1,345\.1", 1345.1)):
    url, quote, m = find("COIN", "0001679788-26-000087", rx)
    add("COIN", series, pd.Period("2025Q2"), v, "USD bn", "0001679788-26-000087", url, quote, "as printed in the Q2 2026 deck (restated)")

out = pd.DataFrame(rows).sort_values(["stock_ticker", "series", "fiscal_period"])
out.to_csv(ROOT / "data" / "reference" / "altdata_reported.csv", index=False)
print(out.groupby(["stock_ticker", "series"]).agg(n=("value", "size"), first=("fiscal_period", "min"), last=("fiscal_period", "max"),
                                                    no_release=("release_ts", lambda s: s.isna().sum())).to_string())
