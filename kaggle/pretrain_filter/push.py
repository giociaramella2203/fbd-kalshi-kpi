"""python kaggle/pretrain_filter/push.py  -> pushes the D19 filter kernel (D20: runs on Kaggle, reads the dataset).
Needs data/interim/pretrain_series.csv (python tools/build_pretrain_series.py), which is embedded in the kernel.
Pull results: kaggle kernels output <user>/fbd-kalshi-pretrain-filter -p reports/tables"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
from _push import push
sys.exit(push(Path(__file__).parent / "pretrain_filter.py", "fbd-kalshi-pretrain-filter", embed=["data/interim/pretrain_series.csv"]))
