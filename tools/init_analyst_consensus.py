"""Create / extend data/reference/analyst_kpi_consensus.csv: one row per verification event (the 50 highest-volume
events of reports/tables/events_to_verify.csv, i.e. its first 50 rows; the file's last rows are extra events flagged
for a different reason). event_ticker, firm, kpi, fiscal_quarter are pre-filled; the FactSet columns are filled by
hand. Existing rows are never changed or removed; only missing events are appended.
    python tools/init_analyst_consensus.py
Columns: event_ticker, firm, kpi, fiscal_quarter, factset_item_path, snapshot_date (last FactSet month-end before the
release), mean, n_estimates, low, high (all in the units FactSet quotes), days_before_release (ET release date minus
snapshot date), notes, unit_multiplier (contract units per FactSet unit, 1000 if FactSet quotes thousands).
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "reference" / "analyst_kpi_consensus.csv"
COLS = ["event_ticker", "firm", "kpi", "fiscal_quarter", "factset_item_path", "snapshot_date", "mean", "n_estimates", "low", "high",
        "days_before_release", "notes", "unit_multiplier"]
v = pd.read_csv(ROOT / "reports" / "tables" / "events_to_verify.csv").head(50)
new = pd.DataFrame({"event_ticker": v.event_ticker, "firm": v.firm, "kpi": v.kpi, "fiscal_quarter": v.fiscal_period}).reindex(columns=COLS)
old = pd.read_csv(OUT) if OUT.exists() else pd.DataFrame(columns=COLS)
out = pd.concat([old, new[~new.event_ticker.isin(old.event_ticker)]], ignore_index=True)
out.to_csv(OUT, index=False)
print(f"{len(out)} rows ({len(out) - len(old)} added), {int(out['mean'].notna().sum())} with a mean")
