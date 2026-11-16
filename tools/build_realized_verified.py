"""data/reference/realized_verified.csv from reports/tables/verify/events_verified_claude.csv: does the verified KPI value
agree with Kalshi's settlement, and for events where Kalshi has NO settlement value, what is the verified value in contract units.
    python tools/build_realized_verified.py
check = agrees   : Kalshi's settlement equals the first number of verified_value up to a power of 1000 (units) within 0.5%
        agrees_approx: the same within 2% where the verified text is approximate ('~', 'nearly')
        differs  : both exist and do not agree (needs a human)
        fill     : Kalshi has no value, confidence is high and the value is in FILL below (converted to contract units by hand,
                   each checked against the ladder / crowd scale); used as `realized` by events.py
        not_used : Kalshi has no value and the row is medium/low confidence, or the value needs a unit decision (PM, Coinbase, Schwab, Palantir)
Every row inherits confidence from the verification file; all of them say "spot-check pending".
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
v = pd.read_csv(ROOT / "reports" / "tables" / "verify" / "events_verified_claude.csv")
# verified value in CONTRACT units, Kalshi settlement missing, high confidence (see decisions.md)
FILL = {"KXRACE-26MAYSHIP": 3436.0,            # shipments, units (cars)
        "KXTESLA-25-Q4": 418227.0,             # deliveries
        "KXUBERTRIPS-26JUL": 3643e6,           # 'Trips 3,643' in millions (exact from the release table)
        "KXLYFT-26MAYRIDES": 236.9e6,          # rides, millions
        "KXDASHORDERS-26JUL": 933e6,           # rounded to the million in the text
        "KXABNB-26APRNEB": 156.2e6,            # 'Nights and Seats Booked' rounded to 0.1M (note)
        "KXMTCH-26MAYPAYERS": 13521e3}         # thousands
rows = []
for r in v.itertuples():
    first = re.search(r"-?\d[\d,]*\.?\d*", str(r.verified_value))
    x = float(first.group().replace(",", "")) if first else np.nan
    k = pd.to_numeric(str(r.kalshi_settlement).replace(",", ""), errors="coerce")
    if pd.notna(k):
        ratio = x / k if k else np.nan
        agrees = pd.notna(ratio) and any(abs(ratio * 10.0 ** e - 1) <= 0.005 for e in (0, 3, 6, 9, -3, -6, -9))
        approx = "~" in str(r.verified_value) and pd.notna(ratio) and any(abs(ratio * 10.0 ** e - 1) <= 0.02 for e in (0, 3, 6, 9, -3, -6, -9))
        check, value = ("agrees" if agrees else "agrees_approx" if approx else "differs"), k
    elif r.event_ticker in FILL and r.confidence == "high":
        check, value = "fill", FILL[r.event_ticker]
    else:
        check, value = "not_used", np.nan
    rows.append(dict(event_ticker=r.event_ticker, verified_value_text=r.verified_value, kalshi_settlement=k, contract_value=value, check=check,
                     confidence=r.confidence, source_url=r.source_url))
out = pd.DataFrame(rows)
assert set(FILL) <= set(out.event_ticker[out.check == "fill"]), "a FILL row was not applied"
out.to_csv(ROOT / "data" / "reference" / "realized_verified.csv", index=False)
print(out.check.value_counts().to_dict())
print(out[out.check.isin(["differs", "not_used"])][["event_ticker", "verified_value_text", "kalshi_settlement", "check", "confidence"]].to_string(index=False))
