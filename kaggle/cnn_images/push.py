"""python kaggle/cnn_images/push.py  -> pushes the image-builder kernel <user>/fbd-kalshi-cnn-images (D20).
Before: python tools/export_cnn_company_events.py, and the filter kernel must be complete.
Pull the small outputs: kaggle kernels output <user>/fbd-kalshi-cnn-images -p data/interim/cnn"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from _push import push

sys.exit(push(Path(__file__).parent / "build_images.py", "fbd-kalshi-cnn-images", kernel_sources=["fbd-kalshi-pretrain-filter"],
              embed=["src/kpi/__init__.py", "src/kpi/io.py", "src/kpi/density.py", "src/kpi/cnn/__init__.py", "src/kpi/cnn/images.py",
                     "data/interim/cnn_company_events.csv"]))
