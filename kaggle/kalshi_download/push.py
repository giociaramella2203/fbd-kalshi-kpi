"""
Push the downloader to its own Kaggle kernel, one slug per run:

    python kaggle/kalshi_download/push.py company        -> <user>/fbd-kalshi-company
    python kaggle/kalshi_download/push.py pretrain 2     -> <user>/fbd-kalshi-pretrain-2
    python kaggle/kalshi_download/push.py extra_count     -> <user>/fbd-kalshi-extra-count (M8 step 3b: listing only)
    python kaggle/kalshi_download/push.py extra 0 5      -> <user>/fbd-kalshi-pretrain-x0 (shard 0 of 5)
    python kaggle/kalshi_download/push.py company_new 2026-11-17  -> <user>/fbd-kalshi-company-new (A3: settled after the date)
    python kaggle/kalshi_download/push.py company_open   -> <user>/fbd-kalshi-company-open (A4: open ladders, live snapshot)

It copies kalshi_download.py into build/<slug>/ with MODE / SHARD filled in, writes the kernel
metadata there and runs `kaggle kernels push`. The Kaggle username comes from KAGGLE_USERNAME.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
N_PRETRAIN_SHARDS = 4


def configured(code, mode, shard, n_shards, extra_series=(), settled_after=None):
    """Return the script text with its MODE, SHARD, EXTRA_SERIES and SETTLED_AFTER lines replaced (exactly one of each)."""
    code, n1 = re.subn(r'^MODE = "\w+" +#.*$', f'MODE = "{mode}"', code, flags=re.M)
    code, n2 = re.subn(r'^SHARD, N_SHARDS = .*$', f'SHARD, N_SHARDS = {shard}, {n_shards}', code, flags=re.M)
    code, n3 = re.subn(r'^EXTRA_SERIES = \[\] .*$', f'EXTRA_SERIES = {list(extra_series)!r}', code, flags=re.M)
    code, n4 = re.subn(r'^SETTLED_AFTER = None .*$', f'SETTLED_AFTER = {settled_after!r}', code, flags=re.M)
    assert n1 == 1 and n2 == 1 and n3 == 1 and n4 == 1, "config lines not found in kalshi_download.py"
    return code


def extra_series():
    """Daily climate (before_local_day) and daily financials (before_et_day) series of the M8 step 1 rule table."""
    t = pd.read_csv(HERE.parents[1] / "reports" / "tables" / "pretrain_series.csv")
    t = t[t.rule.isin(["before_local_day", "before_et_day"])]
    return list(zip(t.series_ticker, t.bucket))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    settled_after = None
    if mode == "company":
        shard, n_shards, slug = 0, 1, "fbd-kalshi-company"
    elif mode == "company_new" and len(sys.argv) > 2:          # push.py company_new YYYY-MM-DD
        settled_after = str(pd.Timestamp(sys.argv[2]).date())
        shard, n_shards, slug = 0, 1, "fbd-kalshi-company-new"
    elif mode == "company_open":
        shard, n_shards, slug = 0, 1, "fbd-kalshi-company-open"
    elif mode == "pretrain" and len(sys.argv) > 2 and int(sys.argv[2]) in range(N_PRETRAIN_SHARDS):
        shard, n_shards = int(sys.argv[2]), N_PRETRAIN_SHARDS
        slug = f"fbd-kalshi-pretrain-{shard}"
    elif mode == "extra_count":
        shard, n_shards, slug = 0, 1, "fbd-kalshi-extra-count"
    elif mode == "extra" and len(sys.argv) > 3:                 # push.py extra <shard> <n_shards>
        shard, n_shards = int(sys.argv[2]), int(sys.argv[3])
        slug = f"fbd-kalshi-pretrain-x{shard}"
    else:
        sys.exit(__doc__)
    user = os.environ.get("KAGGLE_USERNAME") or sys.exit("set KAGGLE_USERNAME to your Kaggle username")

    build = HERE / "build" / slug
    build.mkdir(parents=True, exist_ok=True)
    code = (HERE / "kalshi_download.py").read_text(encoding="utf-8")
    ex = extra_series() if mode.startswith("extra") else ()
    (build / "kalshi_download.py").write_text(configured(code, mode, shard, n_shards, ex, settled_after), encoding="utf-8")
    meta = json.loads((HERE / "kernel-metadata.json").read_text(encoding="utf-8"))
    meta.update(id=f"{user}/{slug}", title=slug)
    if ex:
        meta["dataset_sources"] = [f"{user}/fbd-kalshi-data"]          # to skip the events already downloaded
    (build / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"pushing {user}/{slug}")
    sys.exit(subprocess.call(["kaggle", "kernels", "push", "-p", str(build)]))


if __name__ == "__main__":
    main()
