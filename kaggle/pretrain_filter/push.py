"""python kaggle/pretrain_filter/push.py  -> pushes the D19 filter kernel (D20: runs on Kaggle, reads the dataset).
Pull results: kaggle kernels output giociara22/fbd-kalshi-pretrain-filter -p reports/tables/pretrain_filter"""
import subprocess, sys
from pathlib import Path
sys.exit(subprocess.call(["kaggle", "kernels", "push", "-p", str(Path(__file__).parent)]))
