"""Build data/reference/analyst_kpi_consensus.csv (the file M4's 'analysts' forecaster reads) from the collected FactSet
data data/reference/factset_kpi_consensus_raw.csv (Estimate History, DAILY consensus, last value strictly before the release
DATE) and data/reference/factset_kpi_units.csv (unit multiplier per event, decided from the factset_item name, the 'note'
column and a check against the realised KPI scale).   python tools/build_analyst_consensus.py

Added columns: unit_multiplier (contract units per FactSet unit), unit_basis (why that multiplier), headline_sample (True = available, with a value, and no
note containing NOT COMPARABLE / unreliable / ACCOUNTS / check; the robustness sample is every row with a value),
scale_ratio / scale_basis / scale_flag (mean x multiplier over the realised Kalshi value, or over the crowd's T-1 median
where there is no realised value; flagged when outside [1/1.5, 1.5]: a factor-of-1000 error would show as 1e-3 or 1e3).
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "data" / "reference"
EXCLUDE = re.compile(r"NOT COMPARABLE|unreliable|ACCOUNTS|check", re.I)

raw = pd.read_csv(REF / "factset_kpi_consensus_raw.csv")
units = pd.read_csv(REF / "factset_kpi_units.csv").set_index("event_ticker")
ev = pd.read_parquet(ROOT / "data" / "interim" / "events.parquet").set_index("event_ticker")
dens = pd.read_parquet(ROOT / "data" / "processed" / "density.parquet")
crowd = dens[(dens.method == "dkw") & (dens.snapshot == "T-1")].set_index("event_ticker")["median"]
has = raw["mean"].notna()
assert set(units.index) == set(raw.event_ticker[has]), "units table must cover exactly the rows with a value"

out = pd.DataFrame({"event_ticker": raw.event_ticker, "firm": raw.event_ticker.map(ev.firm), "kpi": raw.event_ticker.map(ev.kpi),
                    "fiscal_quarter": raw.event_ticker.map(ev.fiscal_period), "factset_item_path": raw.factset_item,
                    "snapshot_date": raw.snapshot_date, "mean": raw["mean"], "n_estimates": raw.n_estimates, "low": raw.low, "high": raw.high})
rel = raw.event_ticker.map(ev.release_ts).dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
out["days_before_release"] = (rel - pd.to_datetime(raw.snapshot_date)).dt.days
out["unit_multiplier"] = raw.event_ticker.map(units.unit_multiplier)
out["headline_sample"] = has & ~raw.note.fillna("").str.contains(EXCLUDE)
real = raw.event_ticker.map(ev.realized_kalshi)
ref = real.where(real.notna(), raw.event_ticker.map(crowd))
out["scale_basis"] = np.where(real.notna(), "realised", np.where(ref.notna(), "crowd median T-1", ""))
out["scale_ratio"] = raw["mean"] * out.unit_multiplier / ref
out["scale_flag"] = has & out.scale_ratio.notna() & ((out.scale_ratio < 1 / 1.5) | (out.scale_ratio > 1.5))
out["notes"] = raw.note
out["unit_basis"] = raw.event_ticker.map(units.reason)
out.to_csv(REF / "analyst_kpi_consensus.csv", index=False)
print(f"{len(out)} rows, {int(has.sum())} with a value, {int(out.headline_sample.sum())} in the headline sample, {int(out.scale_flag.sum())} scale flags")
print(out[out.scale_flag][["event_ticker", "mean", "unit_multiplier", "scale_ratio", "scale_basis", "unit_basis"]].to_string(index=False))
print("no scale reference (no realised value and no crowd density):", int((has & out.scale_ratio.isna()).sum()))
