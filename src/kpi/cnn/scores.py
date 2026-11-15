"""Scores for three-class probability forecasts (Step 8e) and the week-block comparison of two forecasters.
p: array [n, 3] of probabilities for the classes low / middle / high; y: array [n] of labels 0, 1, 2.
All three scores are losses: lower is better. Each function returns one value per event."""
import numpy as np
import pandas as pd

from kpi.evaluation import block_bootstrap, dm_hln


def log_score(p, y):
    """-log of the probability given to the class that happened (clipped at 1e-6)."""
    return -np.log(np.clip(p[np.arange(len(y)), y], 1e-6, 1))


def brier(p, y):
    """Sum over classes of (probability - outcome)^2; 0 = perfect, 2 = certain and wrong."""
    return ((p - np.eye(p.shape[1])[y]) ** 2).sum(axis=1)


def rps(p, y):
    """Ranked probability score: squared error of the CUMULATIVE probabilities, so that predicting the
    neighbouring class is punished less than predicting the far one. Divided by (classes - 1)."""
    cum_p, cum_y = p.cumsum(axis=1), np.eye(p.shape[1])[y].cumsum(axis=1)
    return ((cum_p - cum_y) ** 2).sum(axis=1) / (p.shape[1] - 1)


SCORES = {"log_score": log_score, "brier": brier, "rps": rps}


def compare(loss_a, loss_b, weeks, n=9999, seed=20598):
    """Is forecaster A better than B? d = loss_a - loss_b per event (negative = A better).
    Returns the mean of d, the HLN-corrected Diebold-Mariano test on the WEEK means of d (events in the same
    week share news, so the week is the observation), and a week-block bootstrap 95% interval of the mean."""
    t = pd.DataFrame({"d": np.asarray(loss_a) - np.asarray(loss_b), "week": np.asarray(weeks)})
    stat, p, k = dm_hln(t.groupby("week").d.mean().values)
    boot = block_bootstrap(t, "week", lambda x: x.d.mean(), n=n, seed=seed)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return dict(mean_diff=t.d.mean(), dm_hln_stat=stat, dm_hln_p=p, n_weeks=k, ci_low=lo, ci_high=hi, n=len(t))
