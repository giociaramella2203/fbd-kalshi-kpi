"""
Push the downloader to its own Kaggle kernel, one slug per run:

    python kaggle/kalshi_download/push.py company        -> <user>/fbd-kalshi-company
    python kaggle/kalshi_download/push.py pretrain 2     -> <user>/fbd-kalshi-pretrain-2

It copies kalshi_download.py into build/<slug>/ with MODE / SHARD filled in, writes the kernel
metadata there and runs `kaggle kernels push`. The Kaggle username comes from KAGGLE_USERNAME.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
N_PRETRAIN_SHARDS = 4


def configured(code, mode, shard, n_shards):
    """Return the script text with its MODE and SHARD lines replaced (exactly one of each)."""
    code, n1 = re.subn(r'^MODE = "\w+" +#.*$', f'MODE = "{mode}"', code, flags=re.M)
    code, n2 = re.subn(r'^SHARD, N_SHARDS = .*$', f'SHARD, N_SHARDS = {shard}, {n_shards}', code, flags=re.M)
    assert n1 == 1 and n2 == 1, "config lines not found in kalshi_download.py"
    return code


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "company":
        shard, n_shards, slug = 0, 1, "fbd-kalshi-company"
    elif mode == "pretrain" and len(sys.argv) > 2 and int(sys.argv[2]) in range(N_PRETRAIN_SHARDS):
        shard, n_shards = int(sys.argv[2]), N_PRETRAIN_SHARDS
        slug = f"fbd-kalshi-pretrain-{shard}"
    else:
        sys.exit(__doc__)
    user = os.environ.get("KAGGLE_USERNAME") or sys.exit("set KAGGLE_USERNAME to your Kaggle username")

    build = HERE / "build" / slug
    build.mkdir(parents=True, exist_ok=True)
    code = (HERE / "kalshi_download.py").read_text(encoding="utf-8")
    (build / "kalshi_download.py").write_text(configured(code, mode, shard, n_shards), encoding="utf-8")
    meta = json.loads((HERE / "kernel-metadata.json").read_text(encoding="utf-8"))
    meta.update(id=f"{user}/{slug}", title=slug)
    (build / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"pushing {user}/{slug}")
    sys.exit(subprocess.call(["kaggle", "kernels", "push", "-p", str(build)]))


if __name__ == "__main__":
    main()
