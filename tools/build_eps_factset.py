"""A2 (docs/preregistration_17nov.md): FactSet EPS consensus -> EPS surprise for M6 (EPS control) and M6b-3.

    python tools/build_eps_factset.py

Reads data/reference/factset_eps_consensus_raw.csv (daily EPS mean, last value strictly before the release's ET date, and
the FactSet actual on the consensus basis) and data/interim/events.parquet; writes data/reference/eps_factset.csv with one
row per event: eps_estimate, eps_reported, eps_surprise_per_share (= actual - mean), days_before_release,
release_date_matches (the file's release date equals the event table's), check_actual_basis (the collection note says the
actual may be on another basis; kept, and reported as a robustness row). The look-ahead guard (kpi.prereg.factset_eps)
raises if any consensus date is not strictly before the release date. run_m6.py scales the surprise by the close of day -1
and winsorises it at 1/99, exactly as the Yahoo surprise; `python tools/run_m6.py --eps-main factset` makes it the main one.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi import prereg as pr
from kpi.io import INTERIM, ROOT

REF = ROOT / "data" / "reference"
raw = pd.read_csv(REF / "factset_eps_consensus_raw.csv")
assert raw.event_ticker.is_unique, "two EPS rows for one event"
out = pr.factset_eps(raw, pd.read_parquet(INTERIM / "events.parquet"))
out.to_csv(REF / "eps_factset.csv", index=False)
print(f"{len(raw)} rows in the raw file, {len(out)} with a release time, {int(out.eps_surprise_per_share.notna().sum())} with a surprise, "
      f"{int(out.check_actual_basis.sum())} flagged 'check actual basis', {int((~out.release_date_matches).sum())} with a different release date")
