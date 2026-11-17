"""Rebuild every table and figure of the project from data/raw, in the right order.

    python tools/reproduce_all.py                      local steps only (needs data/raw already in place)
    python tools/reproduce_all.py --with-downloads     first re-download the free non-Kalshi data (needs internet)
    python tools/reproduce_all.py --eps yahoo          the pre-A2 version: Yahoo EPS as the main EPS surprise (default since the A2 run
                                                       of 17 Nov: FactSet, docs/preregistration_17nov.md, as in the committed tables)
    python tools/reproduce_all.py --dry-run            list the steps and what each needs, run nothing
    python tools/reproduce_all.py --only m7            one step;  --from m6   from that step to the end

What it does NOT do (needs Kaggle, see README.md): the Kalshi downloads (company events + candles, pre-training pool) and the
CNN image / training kernels. Kalshi is blocked from Italy, so those run as Kaggle kernels and their outputs are copied into
data/raw/kalshi/ and reports/tables/cnn/. The script stops with a message if data/raw/kalshi/company is missing.

Every step is an existing script, run with the same arguments as in decisions.md; seeds are fixed (20598), so a re-run writes
the same numbers. `python -m kpi.events` rewrites reports/tables/events_to_verify.csv without its human `cand_*` columns
(review C3 fixed this, but the committed 54-row file is the one the verification refers to), so the script restores it from a copy.
The committed tables (since 17 Nov) use the current data/reference files, including the FactSet KPI and EPS files of A1 / A2.
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

# (name, needs, command after the interpreter, what it writes)
DOWNLOADS = [
    ("prices", "internet (Yahoo; Tiingo key optional)", ["tools/download_prices.py"], "data/raw/prices, data/raw/ff"),
    ("eps_yahoo", "internet (Yahoo)", ["tools/download_eps.py"], "data/raw/eps"),
    ("tlc", "internet (NYC TLC range reads)", ["tools/download_tlc.py"], "data/raw/tlc"),
    ("coinbase", "internet (Coinbase public API)", ["tools/download_coinbase.py"], "data/raw/coinbase"),
    ("earnings_releases", "internet (SEC EDGAR, SEC_USER_AGENT in .env)", ["tools/fetch_earnings_releases.py"], "data/raw/earnings_releases"),
    ("altdata_reported", "step above", ["tools/build_altdata_reported.py"], "data/reference/altdata_reported.csv"),
]


def local_steps(eps):
    flag = ["--eps-main", "factset"] if eps == "factset" else []
    steps = [
        ("realized_verified", "", ["tools/build_realized_verified.py"], "data/reference/realized_verified.csv"),
        ("events", "data/raw/kalshi/company (Kaggle); SEC_USER_AGENT in .env; EDGAR (cached in data/raw/edgar)",
         ["-m", "kpi.events"], "data/interim/events.parquet, kpi_history.parquet, reports/tables/excluded_events.csv"),
        ("density", "", ["-m", "kpi.density"], "data/processed/density.parquet, strikes_at_snapshot.parquet"),
        ("density_examples", "", ["tools/plot_density_examples.py"], "reports/figures/density_examples_headline.png"),
        ("consensus", "", ["tools/build_analyst_consensus.py"], "data/reference/analyst_kpi_consensus.csv"),
        ("m4", "", ["tools/run_m4.py"], "reports/tables/m4_*.csv, reports/figures/m4_*.png, data/processed/forecasts.parquet"),
        ("m5", "", ["tools/run_m5.py"], "reports/tables/m5_*.csv, reports/figures/m5_*.png"),
    ]
    if eps == "factset":
        steps.append(("eps_factset", "", ["tools/build_eps_factset.py"], "data/reference/eps_factset.csv"))
    steps += [
        ("m6", "", ["tools/run_m6.py"] + flag, "reports/tables/m6_*.csv, reports/figures/m6_car_on_surprise.png, data/processed/eventstudy.parquet"),
        ("m6_robustness", "", ["tools/run_m6_robustness.py"], "reports/tables/m6_rob_*.csv"),
        ("m7", "", ["tools/run_m7.py"], "reports/tables/m7_*.csv"),
        ("eps_audit", "", ["tools/audit_eps_alignment.py"], "reports/tables/m6b_3_eps_alignment*.csv"),
        ("m6b", "", ["tools/run_m6b.py"] + flag, "reports/tables/m6b_*.csv, reports/figures/m6b*.png"),
        ("slide_figures", "", ["tools/make_slide_figures.py"], "reports/slides_material/figures/"),
    ]
    return steps


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--with-downloads", action="store_true")
    ap.add_argument("--eps", choices=["yahoo", "factset"], default="factset")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only")
    ap.add_argument("--from", dest="start")
    a = ap.parse_args(argv)

    steps = (DOWNLOADS if a.with_downloads else []) + local_steps(a.eps)
    names = [s[0] for s in steps]
    for k in (a.only, a.start):
        if k and k not in names:
            sys.exit(f"unknown step {k!r}; steps: {', '.join(names)}")
    if a.only:
        steps = [s for s in steps if s[0] == a.only]
    elif a.start:
        steps = steps[names.index(a.start):]

    if a.dry_run:
        for i, (name, needs, cmd, out) in enumerate(steps, 1):
            print(f"{i:2d}. {name:18s} python {' '.join(cmd)}\n      needs: {needs or 'earlier steps'}\n      writes: {out}")
        return 0

    if not list((ROOT / "data" / "raw" / "kalshi" / "company").glob("markets_part*.parquet")):
        sys.exit("data/raw/kalshi/company is empty: run the Kaggle download first (README.md, 'Reproduce'); Kalshi is blocked from Italy")
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    verify = ROOT / "reports" / "tables" / "events_to_verify.csv"
    backup = verify.with_suffix(".csv.bak")
    if verify.exists():
        shutil.copy2(verify, backup)
    try:
        for name, _, cmd, _ in steps:
            t0 = time.time()
            print(f"\n=== {name}: python {' '.join(cmd)}", flush=True)
            r = subprocess.run([PY] + cmd, cwd=ROOT, env=env)
            if r.returncode:
                sys.exit(f"step {name} failed (exit {r.returncode}); fix it and continue with: python tools/reproduce_all.py --from {name}")
            print(f"=== {name} done in {time.time() - t0:.0f} s", flush=True)
            if name == "events" and backup.exists():
                shutil.copy2(backup, verify)          # keep the committed verification file (review C3)
    finally:
        if backup.exists():
            shutil.copy2(backup, verify)
            backup.unlink()
    print("\nall steps done; compare with the committed tables: git diff --stat reports/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
