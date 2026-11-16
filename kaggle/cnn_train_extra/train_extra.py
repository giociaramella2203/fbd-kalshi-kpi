"""M8 step 3b: EXPLORATORY scaled-up CNN run (pre-registered in docs/decisions.md, 16 Nov 2026, before any download).
Kaggle GPU kernel. The headline of M8 (kaggle/cnn_train/train.py) is NOT replaced by this.

PROTOCOL
  pre-training    all non-company images (economics + daily financials + daily climate) regardless of close date. Validation
                  for early stopping = the last 10% by close time. Adam 0.001, batch 128, patience 5, <= 50 epochs, 5 seeds.
  variants        3 channels (headline image) and 5 channels (+ bid-ask spread, + open interest).
  company         train = closed by 31 Jul 2026 (127 events): the first 95 by close time fine-tune the heads (30 epochs, blocks
                  frozen); the LAST 32 are the validation set for temperature scaling (one T per seed and model, minimising
                  the log score). Test = closed after the cutoff, as in the headline run.
  models          per variant: zero-shot and fine-tuned, each raw and temperature-scaled (8 models), plus the CNN from
                  scratch on the same 95 events, raw and temperature-scaled. PRIMARY = fine-tuned + temperature scaling.
  baselines       the headline run's predictions (class frequencies, hand-crafted features, scratch CNN, headline CNN),
                  embedded from reports/tables/cnn/cnn_predictions.csv, not recomputed.
Outputs: cnnx_scores.csv, cnnx_tests.csv, cnnx_predictions.csv, cnnx_pretrain_log.csv, cnnx_samples.csv, cnnx_temperatures.csv
"""
EMBEDDED = {}
import os, sys
for _name, _text in EMBEDDED.items():
    os.makedirs(os.path.dirname("_repo/" + _name), exist_ok=True)
    open("_repo/" + _name, "w", encoding="utf-8").write(_text)
sys.path.insert(0, "_repo/src")

import copy, glob, io
import numpy as np, pandas as pd, torch
from kpi.cnn import model as md, scores as sc

OUT = "/kaggle/working" if os.path.isdir("/kaggle/working") else "."
DEV = "cuda" if torch.cuda.is_available() else "cpu"
CUTOFF = pd.Timestamp("2026-07-31 23:59:59", tz="UTC")
SEEDS, FT_EPOCHS, N_VAL_CO, VAL_SHARE, EPOCHS = range(5), 30, 32, 0.10, 50
VARIANTS = {"c3": 3, "c5": 5}
SMOKE = False        # `push.py --smoke` sets this True: a plumbing test only (200 pool images, 1 seed, 1 epoch), its numbers mean nothing
if SMOKE:
    SEEDS, FT_EPOCHS, EPOCHS = range(1), 1, 1
print("device:", DEV, "| SMOKE TEST" if SMOKE else "", flush=True)

# ----------------------------------------------------------------------------- data
src = os.environ.get("CNN_IMAGES_DIR") or os.path.dirname(glob.glob("/kaggle/input/**/image_index.csv", recursive=True)[0])
idx = pd.read_csv(f"{src}/image_index.csv")
idx["close_ts"] = pd.to_datetime(idx.close_ts, utc=True, format="ISO8601")
idx["week"] = idx.close_ts.dt.strftime("%G-W%V")
IMG = {pool: np.load(f"{src}/images_{pool}.npy") for pool in idx.pool.unique()}
if SMOKE:   # an old 3-channel image set is padded with zero channels so that the 5-channel code path runs; never done in a real run
    IMG = {p: a if a.shape[1] == 5 else np.concatenate([a, np.zeros((len(a), 5 - a.shape[1], *a.shape[2:]), a.dtype)], axis=1) for p, a in IMG.items()}
assert all(a.shape[1] == 5 for a in IMG.values()), "the image kernel must be the 5-channel version"


def arrays(t, ch):
    return np.stack([IMG[p][r][:ch] for p, r in zip(t.pool, t.row)]), t.lifetime_h.values, t.label.values, t.u.values


def tens(t, ch):
    return md.tensors(*arrays(t, ch), device=DEV)


pool = idx[idx.pool != "company"].sort_values("close_ts")
if SMOKE:
    pool = pool.sample(200, random_state=0).sort_values("close_ts")
n_val = int(round(VAL_SHARE * len(pool)))
p_tr, p_va = pool.iloc[:-n_val], pool.iloc[-n_val:]
co = idx[idx.pool == "company"].sort_values("close_ts")
co_train, co_test = co[co.close_ts <= CUTOFF], co[co.close_ts > CUTOFF].reset_index(drop=True)
co_ft, co_val = co_train.iloc[:-N_VAL_CO], co_train.iloc[-N_VAL_CO:]
samples = [dict(set="pretrain train", n=len(p_tr), weeks=p_tr.week.nunique(), first=str(p_tr.close_ts.min()), last=str(p_tr.close_ts.max())),
           dict(set="pretrain validation", n=len(p_va), weeks=p_va.week.nunique(), first=str(p_va.close_ts.min()), last=str(p_va.close_ts.max())),
           dict(set="company fine-tune", n=len(co_ft), weeks=co_ft.week.nunique(), first=str(co_ft.close_ts.min()), last=str(co_ft.close_ts.max())),
           dict(set="company validation (temperature)", n=len(co_val), weeks=co_val.week.nunique(), first=str(co_val.close_ts.min()), last=str(co_val.close_ts.max())),
           dict(set="company test", n=len(co_test), weeks=co_test.week.nunique(), first=str(co_test.close_ts.min()), last=str(co_test.close_ts.max()))]
for k, g in pool.groupby("pool"):
    samples.append(dict(set=f"pool {k} (all dates)", n=len(g), weeks=g.week.nunique(), first=str(g.close_ts.min()), last=str(g.close_ts.max())))

head = pd.read_csv(io.StringIO(EMBEDDED["reports/tables/cnn/cnn_predictions.csv"])) if EMBEDDED else pd.read_csv("reports/tables/cnn/cnn_predictions.csv")
head = head.set_index("event_ticker").reindex(co_test.event_ticker)
assert head.label.notna().all() and (head.label.values == co_test.label.values).all(), "company test set differs from the headline run"
BASE = {m: head[[f"{m}_p{c}" for c in range(3)]].values for m in ("prior_class_frequencies", "features_logistic", "features_gbm", "features_logistic_pooled",
                                                                  "cnn_scratch_company_only", "cnn_pre_all_finetuned")}
y_test, weeks, y_val = co_test.label.values, co_test.week.values, co_val.label.values
preds, temps, log = dict(BASE), [], []

# ----------------------------------------------------------------------------- per variant: pre-train, zero-shot, fine-tune, scratch
for v, ch in VARIANTS.items():
    tr, va, xv, xt, xval = tens(p_tr, ch), tens(p_va, ch), arrays(p_va, ch), arrays(co_test, ch), arrays(co_val, ch)
    prior_va = np.tile((np.bincount(p_tr.label, minlength=3) + 1) / (len(p_tr) + 3), (len(p_va), 1))
    keys = ("zero", "fine", "scratch")
    raw, ts = {k: [] for k in keys}, {k: [] for k in keys}
    vps = []

    def collect(kind, net, seed):
        z_val, z_test = md.predict_logits(net, xval[0], xval[1], DEV), md.predict_logits(net, xt[0], xt[1], DEV)
        t = md.fit_temperature(z_val, y_val)
        raw[kind].append(md.softmax(z_test)); ts[kind].append(md.softmax(z_test, t))
        temps.append(dict(variant=v, model=kind, seed=seed, T=t, val_log_score_raw=sc.log_score(md.softmax(z_val), y_val).mean(),
                          val_log_score_scaled=sc.log_score(md.softmax(z_val, t), y_val).mean()))

    for seed in SEEDS:
        torch.manual_seed(seed)
        net = md.BeliefCNN(channels=ch).to(DEV)
        epochs = md.fit(net, tr, va, epochs=EPOCHS, seed=seed)
        vp = md.predict(net, xv[0], xv[1], DEV)[0]
        vps.append(vp)
        log.append(dict(variant=v, seed=seed, epochs_run=len(epochs), best_val_loss=min(epochs), val_log_score=sc.log_score(vp, p_va.label.values).mean(),
                        val_log_score_prior=sc.log_score(prior_va, p_va.label.values).mean(), val_accuracy=(vp.argmax(1) == p_va.label.values).mean()))
        collect("zero", net, seed)
        ft = copy.deepcopy(net)
        md.fit(ft, tens(co_ft, ch), epochs=FT_EPOCHS, head_only=True, seed=seed)
        collect("fine", ft, seed)
        torch.manual_seed(seed)
        sn = md.BeliefCNN(channels=ch).to(DEV)
        md.fit(sn, tens(co_ft, ch), epochs=FT_EPOCHS, seed=seed)
        collect("scratch", sn, seed)
    ens = np.mean(vps, 0)
    log.append(dict(variant=v, seed="ensemble", val_log_score=sc.log_score(ens, p_va.label.values).mean(), val_log_score_prior=sc.log_score(prior_va, p_va.label.values).mean(),
                    val_accuracy=(ens.argmax(1) == p_va.label.values).mean(), **{f"val_{k}": x for k, x in sc.compare(sc.log_score(ens, p_va.label.values), sc.log_score(prior_va, p_va.label.values), p_va.week.values).items()}))
    for k in keys:
        preds[f"x_{v}_{k}_raw"], preds[f"x_{v}_{k}_ts"] = np.mean(raw[k], 0), np.mean(ts[k], 0)
    print(v, "done", flush=True)

# ----------------------------------------------------------------------------- scores and tests on the company test events
scores = pd.DataFrame([dict(model=m, exploratory=m.startswith("x_"), n_test=len(y_test), **{k: f(p, y_test).mean() for k, f in sc.SCORES.items()}, accuracy=(p.argmax(1) == y_test).mean())
                       for m, p in preds.items()])
PRIMARY = [f"x_{v}_fine_ts" for v in VARIANTS]
REFS = ("prior_class_frequencies", "features_logistic", "features_gbm", "features_logistic_pooled", "cnn_scratch_company_only", "cnn_pre_all_finetuned")
pairs = [(a, b) for a in preds if a.startswith("x_") for b in REFS] + [(a, f"x_{v}_scratch_ts") for v in VARIANTS for a in (f"x_{v}_fine_ts", f"x_{v}_zero_ts")] + [("x_c5_fine_ts", "x_c3_fine_ts"), ("x_c5_zero_ts", "x_c3_zero_ts")]
tests = pd.DataFrame([dict(model_a=a, model_b=b, primary=a in PRIMARY, score=k, **sc.compare(f(preds[a], y_test), f(preds[b], y_test), weeks)) for a, b in pairs for k, f in sc.SCORES.items()])
out = co_test[["event_ticker", "close_ts", "week", "label", "u"]].copy()
for m, p in preds.items():
    for c in range(3):
        out[f"{m}_p{c}"] = p[:, c]
scores.to_csv(f"{OUT}/cnnx_scores.csv", index=False); tests.to_csv(f"{OUT}/cnnx_tests.csv", index=False); out.to_csv(f"{OUT}/cnnx_predictions.csv", index=False)
pd.DataFrame(log).to_csv(f"{OUT}/cnnx_pretrain_log.csv", index=False); pd.DataFrame(samples).to_csv(f"{OUT}/cnnx_samples.csv", index=False)
pd.DataFrame(temps).to_csv(f"{OUT}/cnnx_temperatures.csv", index=False)
pd.set_option("display.width", 250)
print(pd.DataFrame(samples).to_string(index=False)); print(pd.DataFrame(log).round(4).to_string(index=False)); print(scores.round(4).to_string(index=False))
print(tests[tests.score == "log_score"].round(4).to_string(index=False))
