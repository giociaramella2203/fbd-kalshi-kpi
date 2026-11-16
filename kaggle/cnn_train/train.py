"""M8 steps 4-5: pre-train, fine-tune and test the belief-path CNN against its baselines. Kaggle GPU kernel.

Inputs : the output of the image kernel (images_<pool>.npy, image_index.csv) and the embedded kpi modules.
PROTOCOL (fixed in docs/decisions.md before this kernel was first run; nothing is tuned on the test events):
  cutoff          31 Jul 2026. Nothing that closed after it is used for any training, pre-training included.
  pre-training    non-company images closed by the cutoff. Train = closed before 1 Jun 2026, validation = June and
                  July 2026 (early stopping, patience 5, at most 50 epochs). Three stages: economics,
                  + daily financials, + climate.
  fine-tuning     company events closed by the cutoff, convolutional blocks frozen, heads retrained for exactly 30
                  epochs (too few events for a validation split).
  test            company events closed after the cutoff, touched once.
  ensemble        5 seeds, probabilities averaged.
  headline model  pre-trained on all three pools, fine-tuned ("cnn_pre_all_finetuned").
  baselines       (1) class frequencies of the company training events (= the final distribution alone: no path);
                  (2) hand-crafted path features -> logistic regression and a small gradient-boosting model;
                  (3) the same CNN trained from scratch on the company training events (30 epochs, 5 seeds).
  scores          log score, Brier, RPS (lower = better); differences tested with HLN-DM on week means and a
                  week-block bootstrap.
Outputs: cnn_scores.csv, cnn_tests.csv, cnn_predictions.csv, cnn_pretrain_log.csv, cnn_samples.csv, cnn_gradcam.png
"""
EMBEDDED = {}
import os, sys
for _name, _text in EMBEDDED.items():
    os.makedirs(os.path.dirname("_repo/" + _name), exist_ok=True)
    open("_repo/" + _name, "w", encoding="utf-8").write(_text)
sys.path.insert(0, "_repo/src")

import copy, glob, io
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np, pandas as pd, torch
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from kpi.cnn import model as md, scores as sc

OUT = "/kaggle/working" if os.path.isdir("/kaggle/working") else "."
DEV = "cuda" if torch.cuda.is_available() else "cpu"
CUTOFF, VAL_START = pd.Timestamp("2026-07-31 23:59:59", tz="UTC"), pd.Timestamp("2026-06-01", tz="UTC")
SEEDS, FT_EPOCHS = range(5), 30
STAGES = {"econ": ["economics"], "econ_fin": ["economics", "financials"], "all": ["economics", "financials", "climate"]}
FEATS = ["d_median_half", "d_median_late", "d_logsd_half", "d_logsd_late", "skew", "d_skew_half", "vol_share_late", "stale_share_last",
         "cols_valid_share", "tail_low", "tail_high", "log_life", "n_strikes"]
print("device:", DEV, flush=True)

# ----------------------------------------------------------------------------- data
src = os.environ.get("CNN_IMAGES_DIR") or os.path.dirname(glob.glob("/kaggle/input/**/image_index.csv", recursive=True)[0])   # env: local re-run
idx = pd.read_csv(f"{src}/image_index.csv")
idx["close_ts"] = pd.to_datetime(idx.close_ts, utc=True, format="ISO8601")
idx["week"] = idx.close_ts.dt.strftime("%G-W%V")
idx["log_life"] = np.log(idx.lifetime_h.clip(lower=1e-3))
# 16 Nov re-run (date corrections, docs/decisions.md): the image kernel now also holds the larger pre-training pool of the exploratory run and
# 5-channel images. This script keeps its pre-registered inputs: the SAME 6,519 pre-training events as the first run and channels 0-2 only,
# so that the only thing that changes is the company images whose snapshots were corrected.
_pool = pd.read_csv(io.StringIO(EMBEDDED["reports/tables/cnn/headline_pool_events.csv"])) if EMBEDDED else pd.read_csv("reports/tables/cnn/headline_pool_events.csv")
idx = idx[(idx.pool == "company") | idx.event_ticker.isin(set(_pool.event_ticker))]
IMG = {pool: np.load(f"{src}/images_{pool}.npy") for pool in idx.pool.unique()}


def arrays(t):
    """(images, lifetime, labels, u) of the rows of the index `t`."""
    return np.stack([IMG[p][r][:3] for p, r in zip(t.pool, t.row)]), t.lifetime_h.values, t.label.values, t.u.values


def tens(t):
    return md.tensors(*arrays(t), device=DEV)


co = idx[idx.pool == "company"]
co_train, co_test = co[co.close_ts <= CUTOFF], co[co.close_ts > CUTOFF].reset_index(drop=True)
pre = idx[(idx.pool != "company") & (idx.close_ts <= CUTOFF)]
y_test, weeks = co_test.label.values, co_test.week.values
samples = [dict(set="company train", n=len(co_train), weeks=co_train.week.nunique()), dict(set="company test", n=len(co_test), weeks=co_test.week.nunique())]
preds, u_preds, log = {}, {}, []

# ----------------------------------------------------------------------------- baselines 1 and 2
freq = (np.bincount(co_train.label, minlength=3) + 1) / (len(co_train) + 3)
preds["prior_class_frequencies"] = np.tile(freq, (len(co_test), 1))
u_preds["prior_class_frequencies"] = np.full(len(co_test), co_train.u.mean())
med = co_train[FEATS].replace([np.inf, -np.inf], np.nan).median()


def feats(t):
    return t[FEATS].replace([np.inf, -np.inf], np.nan).fillna(med).clip(-10, 10).values


logit = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000))
preds["features_logistic"] = logit.fit(feats(co_train), co_train.label).predict_proba(feats(co_test))
gbm = GradientBoostingClassifier(n_estimators=50, max_depth=2, learning_rate=0.05, subsample=0.8, random_state=0)
preds["features_gbm"] = gbm.fit(feats(co_train), co_train.label).predict_proba(feats(co_test))
pooled = pd.concat([pre, co_train])                               # the same features, with the pre-training events added
preds["features_logistic_pooled"] = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000)).fit(feats(pooled), pooled.label).predict_proba(feats(co_test))

# ----------------------------------------------------------------------------- baseline 3: CNN from scratch
x_test = arrays(co_test)
runs = []
for seed in SEEDS:
    torch.manual_seed(seed)
    net = md.BeliefCNN().to(DEV)
    md.fit(net, tens(co_train), epochs=FT_EPOCHS, seed=seed)
    runs.append(md.predict(net, x_test[0], x_test[1], DEV))
preds["cnn_scratch_company_only"], u_preds["cnn_scratch_company_only"] = np.mean([r[0] for r in runs], 0), np.mean([r[1] for r in runs], 0)

# ----------------------------------------------------------------------------- pre-train, then fine-tune
keep_net = None
for stage, pools in STAGES.items():
    p_tr, p_va = pre[pre.pool.isin(pools) & (pre.close_ts < VAL_START)], pre[pre.pool.isin(pools) & (pre.close_ts >= VAL_START)]
    samples.append(dict(set=f"pretrain {stage}: train", n=len(p_tr), weeks=p_tr.week.nunique()))
    samples.append(dict(set=f"pretrain {stage}: validation", n=len(p_va), weeks=p_va.week.nunique()))
    tr, va, xv = tens(p_tr), tens(p_va), arrays(p_va)
    val_prior = np.tile((np.bincount(p_tr.label, minlength=3) + 1) / (len(p_tr) + 3), (len(p_va), 1))
    zero, fine, val_p = [], [], []
    for seed in SEEDS:
        torch.manual_seed(seed)
        net = md.BeliefCNN().to(DEV)
        epochs = md.fit(net, tr, va, seed=seed)
        vp = md.predict(net, xv[0], xv[1], DEV)[0]
        val_p.append(vp)
        log.append(dict(stage=stage, seed=seed, epochs_run=len(epochs), best_val_loss=min(epochs), val_log_score=sc.log_score(vp, p_va.label.values).mean(),
                        val_log_score_prior=sc.log_score(val_prior, p_va.label.values).mean(), val_accuracy=(vp.argmax(1) == p_va.label.values).mean()))
        zero.append(md.predict(net, x_test[0], x_test[1], DEV))
        ft = copy.deepcopy(net)
        md.fit(ft, tens(co_train), epochs=FT_EPOCHS, head_only=True, seed=seed)
        fine.append(md.predict(ft, x_test[0], x_test[1], DEV))
        if stage == "all" and seed == 0:
            keep_net = ft
    for name, runs in ((f"cnn_pre_{stage}_zero_shot", zero), (f"cnn_pre_{stage}_finetuned", fine)):
        preds[name], u_preds[name] = np.mean([r[0] for r in runs], 0), np.mean([r[1] for r in runs], 0)
    ens = np.mean(val_p, 0)
    log.append(dict(stage=stage, seed="ensemble", val_log_score=sc.log_score(ens, p_va.label.values).mean(), val_log_score_prior=sc.log_score(val_prior, p_va.label.values).mean(),
                    val_accuracy=(ens.argmax(1) == p_va.label.values).mean(), **{f"val_{k}": v for k, v in sc.compare(sc.log_score(ens, p_va.label.values), sc.log_score(val_prior, p_va.label.values), p_va.week.values).items()}))
    print(stage, "done", flush=True)

# ----------------------------------------------------------------------------- scores and tests on the company test events
rows = []
for name, p in preds.items():
    r = dict(model=name, n_test=len(co_test), **{k: f(p, y_test).mean() for k, f in sc.SCORES.items()}, accuracy=(p.argmax(1) == y_test).mean())
    if name in u_preds:
        r["rmse_u"] = float(np.sqrt(((u_preds[name] - co_test.u.values) ** 2).mean()))
    rows.append(r)
scores = pd.DataFrame(rows)
scores.to_csv(f"{OUT}/cnn_scores.csv", index=False)

HEAD = "cnn_pre_all_finetuned"
rows = []
for a, b in [(HEAD, m) for m in ("prior_class_frequencies", "features_logistic", "features_gbm", "features_logistic_pooled", "cnn_scratch_company_only")] + \
            [(f"cnn_pre_{s}_finetuned", "prior_class_frequencies") for s in ("econ", "econ_fin")] + [(f"cnn_pre_{s}_zero_shot", "prior_class_frequencies") for s in STAGES] + \
            [(m, "prior_class_frequencies") for m in ("features_logistic", "features_gbm", "features_logistic_pooled", "cnn_scratch_company_only")]:
    for k, f in sc.SCORES.items():
        rows.append(dict(model_a=a, model_b=b, score=k, **sc.compare(f(preds[a], y_test), f(preds[b], y_test), weeks)))
tests = pd.DataFrame(rows)
tests.to_csv(f"{OUT}/cnn_tests.csv", index=False)
out = co_test[["event_ticker", "close_ts", "week", "label", "u"]].copy()
for name, p in preds.items():
    for c in range(3):
        out[f"{name}_p{c}"] = p[:, c]
out.to_csv(f"{OUT}/cnn_predictions.csv", index=False)
pd.DataFrame(log).to_csv(f"{OUT}/cnn_pretrain_log.csv", index=False)
pd.DataFrame(samples).to_csv(f"{OUT}/cnn_samples.csv", index=False)

# ----------------------------------------------------------------------------- Grad-CAM on six test events
p = preds[HEAD]
pick = [i for c in (0, 2) for i in np.argsort(-p[:, c])[:3]]                     # the three most confident "low" and "high" calls
fig, axes = plt.subplots(2, 3, figsize=(13, 6))
for ax, i in zip(axes.ravel(), pick):
    c = int(p[i].argmax())
    cam = md.grad_cam(keep_net, x_test[0][i], x_test[1][i], c, DEV)
    ax.imshow(x_test[0][i][0], cmap="Greys", aspect="auto", origin="lower", vmin=0, vmax=1)
    ax.imshow(cam, cmap="autumn", alpha=0.45 * cam, aspect="auto", origin="lower")
    ax.set_title(f"{co_test.event_ticker[i]}: predicted {['low', 'middle', 'high'][c]} ({p[i, c]:.2f}), actual {['low', 'middle', 'high'][y_test[i]]}", fontsize=8)
    ax.set_xlabel("slice of the market's life (30 = snapshot)", fontsize=7)
    ax.set_ylabel("outcome level, z from -3 to +3", fontsize=7)
fig.suptitle("Grad-CAM: where the fine-tuned CNN looks (grey = crowd's exceedance probability, colour = Grad-CAM weight)", fontsize=10)
fig.tight_layout()
fig.savefig(f"{OUT}/cnn_gradcam.png", dpi=140)

pd.set_option("display.width", 250, "display.max_columns", 30, "display.max_colwidth", 40)
print(pd.DataFrame(samples).to_string(index=False))
print(pd.DataFrame(log).round(4).to_string(index=False))
print(scores.round(4).to_string(index=False))
print(tests.round(4).to_string(index=False))
