"""Push the A5 live kernel (docs/preregistration_30nov_live.md):

    python kaggle/kalshi_live/push.py snapshot                -> <user>/fbd-kalshi-live-snapshot
    python kaggle/kalshi_live/push.py settle EV1 EV2 ...       -> <user>/fbd-kalshi-live-settle

Copies live_kernel.py into build/<slug>/ with MODE / EVENTS filled in and kaggle/kalshi_download/kalshi_download.py
embedded unchanged (its API helpers), writes the metadata (internet on) and runs `kaggle kernels push`.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
REPO = HERE.parents[1]
EMBED = "kaggle/kalshi_download/kalshi_download.py"


def build(mode, events=()):
    code = (HERE / "live_kernel.py").read_text(encoding="utf-8")
    code, n1 = re.subn(r'^MODE = "\w+" .*$', f'MODE = "{mode}"', code, flags=re.M)
    code, n2 = re.subn(r'^EVENTS = \[\] .*$', f'EVENTS = {list(events)!r}', code, flags=re.M)
    code, n3 = re.subn(r'^EMBEDDED = \{\}$', lambda _: f"EMBEDDED = {{{EMBED!r}: {(REPO / EMBED).read_text(encoding='utf-8')!r}}}", code, flags=re.M)
    assert n1 == n2 == n3 == 1, "config lines not found in live_kernel.py"
    return code


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in ("snapshot", "settle") or (mode == "settle" and len(sys.argv) < 3):
        sys.exit(__doc__)
    user = os.environ.get("KAGGLE_USERNAME") or sys.exit("set KAGGLE_USERNAME to your Kaggle username")
    slug = f"fbd-kalshi-live-{mode}"
    out = HERE / "build" / slug
    out.mkdir(parents=True, exist_ok=True)
    (out / "live_kernel.py").write_text(build(mode, sys.argv[2:]), encoding="utf-8")
    meta = dict(id=f"{user}/{slug}", title=slug, code_file="live_kernel.py", language="python", kernel_type="script",
                is_private=True, enable_gpu=False, enable_internet=True, dataset_sources=[], competition_sources=[], kernel_sources=[])
    (out / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"pushing {user}/{slug}")
    sys.exit(subprocess.call(["kaggle", "kernels", "push", "-p", str(out)]))


if __name__ == "__main__":
    main()
