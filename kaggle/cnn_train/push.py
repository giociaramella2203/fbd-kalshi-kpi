"""python kaggle/cnn_train/push.py  -> pushes the training kernel <user>/fbd-kalshi-cnn-train (GPU).
The image kernel must be complete. Pull: kaggle kernels output <user>/fbd-kalshi-cnn-train -p reports/tables/cnn"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from _push import push

sys.exit(push(Path(__file__).parent / "train.py", "fbd-kalshi-cnn-train", gpu="--cpu" not in sys.argv, kernel_sources=["fbd-kalshi-cnn-images"],
              embed=["src/kpi/__init__.py", "src/kpi/io.py", "src/kpi/evaluation.py", "src/kpi/cnn/__init__.py", "src/kpi/cnn/model.py", "src/kpi/cnn/scores.py",
                     "reports/tables/cnn/headline_pool_events.csv"]))
