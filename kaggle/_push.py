"""Shared helper for the Kaggle kernels of M8: copy a kernel script into build/<slug>/, embed small repo files
in it (source modules, rule tables), write the metadata and run `kaggle kernels push`.

A Kaggle script kernel uploads ONE code file. So the files listed in `embed` are written into the script as a
dict (the line `EMBEDDED = {}` is replaced); the script writes them back to disk when it starts (see `UNPACK`).
The Kaggle username comes from KAGGLE_USERNAME.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# paste at the top of a kernel script, after the line `EMBEDDED = {}`
UNPACK = '''
import os, sys
for _name, _text in EMBEDDED.items():
    os.makedirs(os.path.dirname("_repo/" + _name), exist_ok=True)
    open("_repo/" + _name, "w", encoding="utf-8").write(_text)
sys.path.insert(0, "_repo/src")
'''


def push(code_file, slug, embed=(), gpu=False, kernel_sources=(), dry_run=False):
    user = os.environ.get("KAGGLE_USERNAME") or sys.exit("set KAGGLE_USERNAME to your Kaggle username")
    code = Path(code_file).read_text(encoding="utf-8")
    assert code.count("EMBEDDED = {}") == 1, "the kernel script needs exactly one line `EMBEDDED = {}`"
    files = {str(p).replace("\\", "/"): (REPO / p).read_text(encoding="utf-8") for p in embed}
    build = Path(code_file).parent / "build" / slug
    build.mkdir(parents=True, exist_ok=True)
    (build / Path(code_file).name).write_text(code.replace("EMBEDDED = {}", f"EMBEDDED = {files!r}"), encoding="utf-8")
    meta = dict(id=f"{user}/{slug}", title=slug, code_file=Path(code_file).name, language="python", kernel_type="script", is_private=True,
                enable_gpu=gpu, enable_internet=False, dataset_sources=[f"{user}/fbd-kalshi-data"], competition_sources=[],
                kernel_sources=[f"{user}/{k}" for k in kernel_sources])
    (build / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"pushing {user}/{slug} ({len(files)} embedded files)")
    return 0 if dry_run else subprocess.call(["kaggle", "kernels", "push", "-p", str(build)])
