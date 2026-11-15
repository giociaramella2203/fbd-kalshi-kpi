"""python kaggle/cnn_train_extra/push.py  -> pushes the EXPLORATORY training kernel <user>/fbd-kalshi-cnn-train-extra (GPU), M8 step 3b.
The image kernel (5-channel version, run on the enlarged dataset) must be complete.
Pull: kaggle kernels output <user>/fbd-kalshi-cnn-train-extra -p reports/tables/cnn"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from _push import push

sys.exit(push(Path(__file__).parent / "train_extra.py", "fbd-kalshi-cnn-train-extra", gpu="--cpu" not in sys.argv, kernel_sources=["fbd-kalshi-cnn-images"],
              embed=["src/kpi/__init__.py", "src/kpi/io.py", "src/kpi/evaluation.py", "src/kpi/cnn/__init__.py", "src/kpi/cnn/model.py", "src/kpi/cnn/scores.py",
                     "reports/tables/cnn/cnn_predictions.csv"]))
