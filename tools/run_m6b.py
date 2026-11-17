"""M6b: three SECONDARY analyses, pre-registered in docs/plan.md section 9 (commit 33dd00d) before this
file was written. M4 and M6 stay the headline. PROVISIONAL: nothing is human-verified yet.

    python tools/run_m6b.py        (needs the outputs of tools/run_m4.py and tools/run_m6.py)
    python tools/run_m6b.py --eps-main factset
                                   A2 (docs/preregistration_17nov.md): M6b-3 with the FactSet EPS surprise as the main rows and
                                   Yahoo as a robustness row; needs `tools/run_m6.py --eps-main factset` first. Without the flag: as before.

  M6b-1  Where is the crowd accurate?      -> reports/tables/m6b_1_groups.csv, m6b_1_regression.csv
  M6b-2  The final hours before the release -> reports/tables/m6b_2_final_hours.csv, m6b_2_summary.csv
  M6b-3  Economic size vs Gomez-Cram et al. -> reports/tables/m6b_3_r2.csv
One figure per analysis in reports/figures/ (m6b1_, m6b2_, m6b3_).
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi import density as dn
from kpi import evaluation as ev
from kpi import eventstudy as es
from kpi.io import INTERIM, ROOT

PROC, TAB, FIG = ROOT / "data" / "processed", ROOT / "reports" / "tables", ROOT / "reports" / "figures"
BLUE, ORANGE, INK, MUTED, BG = "#2a78d6", "#eb6834", "#0b0b0b", "#52514e", "#fcfcfb"
N_DRAWS = 9999
EPS_MAIN = sys.argv[sys.argv.index("--eps-main") + 1] if "--eps-main" in sys.argv else "yahoo"
assert EPS_MAIN in ("yahoo", "factset"), "--eps-main must be yahoo or factset"
ET = "America/New_York"


def style(ax):
    ax.set_facecolor(BG)
    ax.tick_params(labelsize=8, colors=MUTED)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)


def ci95(boot):
    lo, hi = np.nanpercentile(boot, [2.5, 97.5])
    return float(lo), float(hi)


# ----------------------------------------------------------------------------- inputs
events = pd.read_parquet(INTERIM / "events.parquet").set_index("event_ticker", drop=False)
fc = pd.read_parquet(PROC / "forecasts.parquet")
dens = pd.read_parquet(PROC / "density.parquet")
dens = dens[(dens.method == "dkw") & (dens.snapshot == "T-1")].set_index("event_ticker")
pit = pd.read_csv(TAB / "m4_pit_values.csv").set_index("event_ticker").pit
candles = dn.company_candles([t for ts in events.strike_tickers for t in ts])       # hourly, company events only
ticker_event = {t: e for e, ts in zip(events.event_ticker, events.strike_tickers) for t in ts}
candles["event_ticker"] = candles.ticker.map(ticker_event)

# =============================================================================== M6b-1: where is the crowd accurate?
c = fc[(fc.forecaster == "crowd_dkw") & (fc.snapshot == "T-1") & fc.abs_err.notna()].set_index("event_ticker").copy()
# volume traded up to the T-1 snapshot (candles ending at or before it): later volume could react to the surprise
before = candles[candles.ts <= candles.event_ticker.map(c.snapshot_ts)]
c["volume_to_snap"] = before.groupby("event_ticker").volume.sum().reindex(c.index)
c["volume_lifetime"] = events.volume_contracts.reindex(c.index)
c["ln_vol"] = np.log(c.volume_to_snap.where(c.volume_to_snap > 0))
c["ln_vol_lifetime"] = np.log(c.volume_lifetime.where(c.volume_lifetime > 0))
c["n_priced"] = dens.n_strikes_used.reindex(c.index).astype(float)
c["pit"] = pit.reindex(c.index)
c["klass"] = np.where(c.percent, "percent (error in points)", "level (log error)")
rel = c.release_ts.dt.tz_convert(ET)
c["period"] = np.where(rel.dt.year < 2026, "2024-25", "2026Q" + rel.dt.quarter.astype(str))
c["kpi_type"] = c.unit.map({"count": "count", "USD": "currency", "percent": "percent"})
c["release"] = np.where(events.release_type.reindex(c.index) == "with_earnings", "with earnings", "standalone")
c["volume_tercile"] = pd.qcut(c.volume_to_snap, 3, labels=["1 low", "2 middle", "3 high"]).astype(str)   # cut-points: full sample
c["strikes_group"] = pd.cut(c.n_priced, [0, 5, 8, 99], labels=["<= 5", "6-8", ">= 9"]).astype(str)
c["all"] = "all"
SAMPLES1 = {"main": c[c.quality_ok], "full": c}
SPLITS = {"all events": "all", "volume to T-1 (terciles)": "volume_tercile", "priced strikes": "strikes_group", "KPI type": "kpi_type",
          "release": "release", "calendar period": "period"}

rows = []
for sname, s in SAMPLES1.items():
    for split, col in SPLITS.items():
        for group, g in s.groupby(col):
            # accuracy by error unit (never averaged across units); calibration also for all KPI types together
            for klass, t in [*g.groupby("klass"), ("all KPI types (calibration only)", g)]:
                r = dict(sample=sname, split=split, group=group, kpi_class=klass, n_events=len(t), n_firms=t.stock_ticker.nunique(),
                         n_weeks=t.week.nunique(), median_volume_to_snap=t.volume_to_snap.median())
                if not klass.startswith("all"):
                    r.update(median_abs_err=t.abs_err.median(), mean_abs_err=t.abs_err.mean())
                p = t.pit.dropna()
                r.update(ev.calibration_summary(p))
                if len(p) >= 10 and t.week[p.index].nunique() >= 5:
                    inside = ((p >= 0.25) & (p <= 0.75)).astype(float)
                    r["cover50_ci95_lo"], r["cover50_ci95_hi"] = ci95(ev.ratio_bootstrap(inside, np.ones(len(p)), t.week[p.index], n=N_DRAWS))
                r["pit_chi2_p_5bins"] = ev.pit_histogram(p)[1]            # NaN below 25 events
                r["value_checked_spotcheck_pending"] = int(t.value_checked_spotcheck_pending.sum())
                rows.append(r)
groups = pd.DataFrame(rows)
groups.to_csv(TAB / "m6b_1_groups.csv", index=False)

# pooled regression of the absolute error on all the splits at once
for q in ("2026Q1", "2026Q2", "2026Q3", "2026Q4"):
    c["p_" + q] = (c.period == q).astype(float)                           # base period: 2024-25
c["standalone"] = (c.release == "standalone").astype(float)
c["currency"] = (c.kpi_type == "currency").astype(float)
c["percent_kpi"] = c.percent.astype(float)
c["abs_err_pooled"] = np.where(c.percent, c.abs_err / 100, c.abs_err)     # points / 100 ~ log points (the M6 convention)
PERIODS = ["p_2026Q1", "p_2026Q2", "p_2026Q3", "p_2026Q4"]
CONTROLS = ["n_priced", "standalone", "currency", *PERIODS]
rows = []


def reg1(spec, sname, t, y="abs_err", x="ln_vol", controls=CONTROLS):
    """One row: y on x (the volume measure) and the controls that vary in this sample, week clusters."""
    t = t.dropna(subset=[y, x, *controls])
    keep = [k for k in controls if t[k].nunique() > 1]                    # a dummy that is constant here cannot be estimated
    design = lambda: np.column_stack([np.ones(len(t)), t[[x, *keep]].values.astype(float)])
    note = ""
    while np.linalg.matrix_rank(design()) < len(keep) + 2 and any(k in PERIODS for k in keep):
        # no event in the base period (2024-25) in this sample: the period dummies add up to the constant. Dropping
        # one of them moves the base period and leaves the coefficient on volume unchanged.
        keep.remove([k for k in keep if k in PERIODS][-1])
        note = "no 2024-25 event here: base period moved (volume coefficient unaffected)"
    r = dict(spec=spec, sample=sname, dropped_controls="+".join(k for k in controls if k not in keep), note=note)
    if len(t) < 10 or np.linalg.matrix_rank(design()) < len(keep) + 2:
        r.update(n=len(t), note="not estimable (too few events or collinear regressors)")
    else:
        r.update(es.surprise_regression(t, y, x, keep, n=N_DRAWS))
    rows.append(r)


for sname in ("main", "full"):
    s = c[c.quality_ok] if sname == "main" else c
    lev, pct = s[~s.percent], s[s.percent]
    reg1("HEADLINE: level KPIs, abs log error on ln(volume to T-1) + controls", sname, lev)
    reg1("level KPIs, ln(volume to T-1) alone", sname, lev, controls=[])
    reg1("level KPIs, lifetime volume instead", sname, lev, x="ln_vol_lifetime")
    reg1("level KPIs, abs error winsorised at the 95th percentile", sname,
         lev.assign(abs_err_w=lev.abs_err.clip(upper=lev.abs_err.quantile(0.95))), y="abs_err_w")
    reg1("percent KPIs, abs error in points", sname, pct, controls=["n_priced", "standalone", *PERIODS])
    reg1("all KPI types pooled (percent errors / 100, percent dummy)", sname, s, y="abs_err_pooled", controls=[*CONTROLS, "percent_kpi"])
reg_tab = pd.DataFrame(rows)
reg_tab.to_csv(TAB / "m6b_1_regression.csv", index=False)

# figure: accuracy by volume
fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), facecolor=BG)
ax = axes[0]
for k, (sname, col) in enumerate((("main", BLUE), ("full", ORANGE))):
    t = SAMPLES1[sname]
    t = t[~t.percent]
    labels = sorted(t.volume_tercile.unique())
    med = np.array([t[t.volume_tercile == g].abs_err.median() for g in labels])
    cis = np.array([ci95(ev.block_bootstrap(t[t.volume_tercile == g], "week", lambda x: x.abs_err.median(), n=2000)) for g in labels])
    xs = np.arange(len(labels)) + (k - 0.5) * 0.12
    ax.errorbar(xs, 100 * med, yerr=100 * np.array([med - cis[:, 0], cis[:, 1] - med]), color=col, marker="o", ms=6, lw=0, elinewidth=1.5, capsize=3,
                label=f"{sname} sample ({len(t)} events)")
ax.set_xticks(range(len(labels)), [f"{g[2:]}\n(n main / full: {(SAMPLES1['main'].query('~percent').volume_tercile == g).sum()} / "
                                   f"{(SAMPLES1['full'].query('~percent').volume_tercile == g).sum()})" for g in labels], fontsize=8)
ax.set_ylim(bottom=0)
ax.set_xlabel("Kalshi volume traded up to the T-1 snapshot (terciles of the full sample)", fontsize=9, color=MUTED)
ax.set_ylabel("median absolute log error, %", fontsize=9, color=MUTED)
ax.set_title("Level KPIs: error by volume tercile (bars: 95% bootstrap by week)", fontsize=10, loc="left", color=INK)
ax.legend(frameon=False, fontsize=8)
ax = axes[1]
t = c[~c.percent & (c.abs_err > 0) & c.ln_vol.notna()]
for mask, col, label in ((~t.quality_ok, ORANGE, "full sample only"), (t.quality_ok, BLUE, "main sample")):
    ax.scatter(t.volume_to_snap[mask], 100 * t.abs_err[mask], s=14, color=col, alpha=0.6, lw=0, label=f"{label} ({mask.sum()})")
ax.set_xscale("log"); ax.set_yscale("log")
ax.set_xlabel("contracts traded up to the T-1 snapshot (log scale)", fontsize=9, color=MUTED)
ax.set_ylabel("absolute log error, % (log scale)", fontsize=9, color=MUTED)
ax.set_title("Level KPIs: each event", fontsize=10, loc="left", color=INK)
ax.legend(frameon=False, fontsize=8)
for a in axes:
    style(a)
fig.suptitle("M6b-1 (secondary): is the crowd more accurate where more is traded? 54 events checked against filings (spot-check pending)", fontsize=11, x=0.01, ha="left", color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.93))
fig.savefig(FIG / "m6b1_accuracy_by_volume.png", dpi=300)


# =============================================================================== M6b-2: the final hours before the release
def final_hours_table(ver):
    """One row per event and window (final / placebo) for the events in `ver` (rows of events.parquet)."""
    by_ticker = {k: g for k, g in candles[candles.event_ticker.isin(ver.event_ticker)].groupby("ticker")}
    rows = []
    for e in ver.itertuples():
        ce = pd.concat([by_ticker[t] for t in e.strike_tickers if t in by_ticker] or [candles.iloc[:0]])
        mult = e.strike_mult if np.isfinite(e.strike_mult) else 1.0
        for r in ev.final_hours(list(e.strike_tickers), list(e.strikes), mult, ce, e.release_ts, e.realized, e.unit == "percent"):
            rows.append(dict(event_ticker=e.event_ticker, group="snap_looks_resolved" if e.snap_excluded else "verified_pending" if e.release_verified_pending else "regular",
                             percent=e.unit == "percent", week=e.release_ts.tz_convert(ET).strftime("%G-W%V"), release_ts=e.release_ts, **r))
    cols = ["event_ticker", "group", "percent", "week", "release_ts", "window", "quality_ok",
            *[f"{a}_m{h}h" for h in ev.HOURS for a in ("median", "abs_err")]]
    return pd.DataFrame(rows, columns=cols)


def final_hours_summary(fh):
    """Summary rows per group (regular / snap_looks_resolved, never pooled) and sample (main / full)."""
    if fh.empty:
        return pd.DataFrame([dict(group="regular", sample="-", row="-", n_events=0,
                                  note="0 events with a human-verified release timestamp: not computable yet")])
    f, p = (fh[fh.window == w].set_index("event_ticker") for w in ("final", "placebo"))
    ok = f.abs_err_m24h.notna() & f.abs_err_m0h.notna()
    rows = []
    for group in ("regular", "verified_pending", "snap_looks_resolved"):
        for sname, mask in (("main", ok & f.quality_ok & (f.group == group)), ("full", ok & (f.group == group))):
            a, b = f[mask], p.reindex(f.index)[mask]
            for klass, k in (("level (log error)", ~a.percent), ("percent (error in points)", a.percent)):
                x, y = a[k], b[k]
                if x.empty:
                    continue
                r = dict(group=group, sample=sname, row="errors: " + klass, n_events=len(x), n_weeks=x.week.nunique())
                for h in ev.HOURS:
                    r[f"mean_abs_err_m{h}h"], r[f"median_abs_err_m{h}h"] = x[f"abs_err_m{h}h"].mean(), x[f"abs_err_m{h}h"].median()
                    r[f"placebo_mean_abs_err_m{h}h"] = y[f"abs_err_m{h}h"].mean()
                r["share_of_24h_error_closed"] = ev.share_closed(x.abs_err_m24h, x.abs_err_m0h)
                if len(x) >= 10 and x.week.nunique() >= 5:
                    lo, hi = ci95(1 - ev.ratio_bootstrap(x.abs_err_m0h, x.abs_err_m24h, x.week, n=N_DRAWS))
                    r["share_closed_ci95_lo"], r["share_closed_ci95_hi"] = lo, hi
                r["placebo_share_closed"] = ev.share_closed(y.abs_err_m24h, y.abs_err_m0h)
                pos = x[x.abs_err_m24h > 0]
                r["median_event_share_closed"] = (1 - pos.abs_err_m0h / pos.abs_err_m24h).median()
                r["share_median_unchanged_24h"] = float((x.median_m24h == x.median_m0h).mean())
                rows.append(r)
            # test: does the median move towards the realised value more than in the placebo window?
            scale = np.where(a.percent, 0.01, 1.0)                        # percent KPIs in points / 100, so types can be pooled
            for h in ev.HOURS[:-1]:
                d = pd.DataFrame({"m_final": (a[f"abs_err_m{h}h"] - a.abs_err_m0h) * scale,
                                  "m_placebo": (b[f"abs_err_m{h}h"] - b.abs_err_m0h) * scale, "week": a.week}).dropna()
                d["d"] = d.m_final - d.m_placebo
                r = dict(group=group, sample=sname, row=f"test: movement towards the realised value, last {h} h minus placebo",
                         n_events=len(d), n_weeks=d.week.nunique(), mean_move_final=d.m_final.mean(), mean_move_placebo=d.m_placebo.mean(), mean_d=d.d.mean())
                if len(d) >= 10 and d.week.nunique() >= 5:
                    ones = np.ones((len(d), 1))
                    b0, se = es.cluster_ols(d.d.values, ones, d.week.values)
                    win = ev.win_rate(-d.d)                               # share of events with d > 0 among d != 0
                    r.update(se=se[0], p_cluster=float(2 * stats.t.sf(abs(b0[0] / se[0]), d.week.nunique() - 1)),
                             p_wild=es.wild_cluster_p(d.d.values, ones, d.week.values, j=0, n=N_DRAWS),
                             share_d_positive=win[0], p_binomial=win[1], n_d_nonzero=win[2])
                rows.append(r)
    return pd.DataFrame(rows)


verified = events[(events.release_verified | events.release_verified_pending) & events.release_ts.notna() & events.realized.notna()]
fh = final_hours_table(verified)
fh.to_csv(TAB / "m6b_2_final_hours.csv", index=False)
fh_sum = final_hours_summary(fh)
fh_sum.to_csv(TAB / "m6b_2_summary.csv", index=False)
if not fh.empty:                                                          # figure only when there is something to show
    f = fh[(fh.group == "regular") & ~fh.percent & fh.abs_err_m24h.notna() & fh.abs_err_m0h.notna()]
    fig, ax = plt.subplots(figsize=(6.5, 4), facecolor=BG)
    for w, col in (("final", BLUE), ("placebo", MUTED)):
        g = f[f.window == w]
        ax.plot(range(4), [100 * g[f"abs_err_m{h}h"].mean() for h in ev.HOURS], color=col, marker="o", lw=2,
                label=f"{'final 24 hours' if w == 'final' else 'placebo: same hours one week earlier'} ({len(g)} events)")
    ax.set_xticks(range(4), ["release - 24 h", "- 6 h", "- 1 h", "last candle\nbefore release"], fontsize=8)
    ax.set_ylabel("mean absolute log error of the implied median, %", fontsize=9, color=MUTED)
    ax.set_ylim(bottom=0)
    ax.legend(frameon=False, fontsize=8)
    style(ax)
    ax.set_title("M6b-2 (secondary): level KPIs, checked release times (spot-check pending)", fontsize=10, loc="left", color=INK)
    fig.tight_layout()
    fig.savefig(FIG / "m6b2_final_hours.png", dpi=300)

# =============================================================================== M6b-3: economic size vs Gomez-Cram et al.
t = pd.read_parquet(PROC / "eventstudy.parquet")
t["volume_contracts"] = t.event_ticker.map(events.volume_contracts)
# tools/audit_eps_alignment.py: does Yahoo's report date / hour agree with our release (day 0)?
t["eps_alignment_ok"] = t.event_ticker.map(pd.read_csv(TAB / "m6b_3_eps_alignment.csv").set_index("event_ticker").alignment_ok).fillna(False).astype(bool)
if EPS_MAIN == "factset":
    assert (t.eps_source.isin(["factset", ""])).all(), "eventstudy.parquet was not built with `run_m6.py --eps-main factset`"
    ty = t[~t.standalone].assign(eps_surprise=t.eps_surprise_yahoo).dropna(subset=["car_0_1", "eps_surprise", "z_pit"])   # A2 robustness: Yahoo
t = t[~t.standalone].dropna(subset=["car_0_1", "eps_surprise", "z_pit"])


def r2_stats(g):
    """R2 of CAR[0,+1] on the EPS surprise, on the crowd surprise, on both, and the increment of the crowd."""
    y, e, z = g.car_0_1.values, g.eps_surprise.values, g.z_pit.values
    both = np.column_stack([e, z])
    return [ev.r2(y, e), ev.r2(y, z), ev.r2(y, both), ev.r2(y, both) - ev.r2(y, e)]


rows, r2_plot, specs3 = [], {}, []
for sname, s in (("main (day 0 confident)", t[t.day0_confident]), ("full", t)):
    one = s.sort_values("volume_contracts").drop_duplicates(["stock_ticker", "day0"], keep="last")
    specs3 += [(sname, "event", s), (sname, "one event per firm-day (largest Kalshi volume)", one)]
    if EPS_MAIN == "yahoo":
        specs3.append((sname, "NOT PRE-REGISTERED: only events whose Yahoo EPS date and hour agree with our release", s[s.eps_alignment_ok]))
    else:                                                                 # A2 robustness rows
        specs3.append((sname, "A2 robustness: FactSet EPS without 'check actual basis' rows", s[~s.eps_factset_check_basis.astype(bool)]))
        specs3.append((sname, "A2 robustness: Yahoo EPS (unverified) instead of FactSet", ty[ty.day0_confident] if sname.startswith("main") else ty))
for sname, unit, g in specs3:
    y, e, z = g.car_0_1.values, g.eps_surprise.values, g.z_pit.values
    m1, m2, m3 = (es.surprise_regression(g, "car_0_1", x, k, n=N_DRAWS) for x, k in (("eps_surprise", ()), ("z_pit", ()), ("z_pit", ("eps_surprise",))))
    point = r2_stats(g)
    boot = ev.block_bootstrap(g[["car_0_1", "eps_surprise", "z_pit", "week"]], "week", r2_stats, n=N_DRAWS)
    lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
    r2_plot[(sname, unit)] = (point, lo, hi, len(g))
    rows.append(dict(
        source="this project (PROVISIONAL; EPS estimate from Yahoo, unverified)" if EPS_MAIN == "yahoo" or "Yahoo" in unit else "this project (A2: EPS estimate from FactSet)", sample=sname, unit=unit, n=len(g), n_weeks=g.week.nunique(),
        n_firms=g.stock_ticker.nunique(),
        beta_eps_alone=m1["beta"], se_eps_alone=m1["se"], p_wild_eps_alone=m1["p_wild"],
        beta_crowd_alone=m2["beta"], se_crowd_alone=m2["se"], p_wild_crowd_alone=m2["p_wild"],
        beta_crowd_joint=m3["beta"], se_crowd_joint=m3["se"], p_wild_crowd_joint=m3["p_wild"],
        beta_eps_joint=m3.get("beta_eps_surprise"), se_eps_joint=m3.get("se_eps_surprise"),
        r2_eps_alone=point[0], r2_crowd_alone=point[1], r2_both=point[2],
        adj_r2_eps_alone=ev.r2(y, e, adjusted=True), adj_r2_crowd_alone=ev.r2(y, z, adjusted=True), adj_r2_both=ev.r2(y, np.column_stack([e, z]), adjusted=True),
        incremental_r2_crowd_over_eps=point[3], incremental_r2_ci95_lo=lo[3], incremental_r2_ci95_hi=hi[3],
        r2_both_over_r2_eps=point[2] / point[0] if point[0] > 0 else np.nan,
        r2_eps_ci95=f"{lo[0]:.4f}-{hi[0]:.4f}", r2_crowd_ci95=f"{lo[1]:.4f}-{hi[1]:.4f}", r2_both_ci95=f"{lo[2]:.4f}-{hi[2]:.4f}",
        p_perm_incremental_within_week=ev.incremental_r2_perm_p(y, e, z, g.week.values, n=N_DRAWS),
        p_perm_incremental_unrestricted=ev.incremental_r2_perm_p(y, e, z, None, n=N_DRAWS)))
GC = dict(r2_eps_alone=0.036, r2_both=0.058)                              # as quoted in docs/methodology.md; to re-read in the paper (M9 list)
rows.append(dict(source="Gomez-Cram, Guo, Jensen & Kung (2025), as quoted in docs/methodology.md (not re-read in the paper): analyst EPS surprise, "
                        "then + Polymarket EPS-beat surprise", sample="their sample", unit="firm-quarter", **GC,
                 incremental_r2_crowd_over_eps=GC["r2_both"] - GC["r2_eps_alone"], r2_both_over_r2_eps=GC["r2_both"] / GC["r2_eps_alone"]))
r2_tab = pd.DataFrame(rows)
r2_tab.to_csv(TAB / "m6b_3_r2.csv", index=False)

fig, ax = plt.subplots(figsize=(8.5, 4.2), facecolor=BG)
bars = [("EPS surprise alone", MUTED, 0), ("crowd KPI surprise alone", ORANGE, 1), ("both", BLUE, 2)]
for i, sname in enumerate(("main (day 0 confident)", "full")):
    point, lo, hi, n = r2_plot[(sname, "event")]
    for label, col, k in bars:
        ax.bar(i + (k - 1) * 0.25, point[k], width=0.23, color=col, label=label if i == 0 else None)
        ax.errorbar(i + (k - 1) * 0.25, point[k], yerr=[[point[k] - lo[k]], [hi[k] - point[k]]], ecolor=INK, lw=1, capsize=3)
        ax.text(i + (k - 1) * 0.25, hi[k] + 0.004, f"{point[k]:.3f}", ha="center", fontsize=8, color=INK)
ax.bar(2 - 0.25, GC["r2_eps_alone"], width=0.23, color=MUTED)
ax.bar(2 + 0.25, GC["r2_both"], width=0.23, color=BLUE)
for x, v in ((2 - 0.25, GC["r2_eps_alone"]), (2 + 0.25, GC["r2_both"])):
    ax.text(x, v + 0.004, f"{v:.3f}", ha="center", fontsize=8, color=INK)
ax.set_xticks(range(3), [f"ours, main sample\n({r2_plot[('main (day 0 confident)', 'event')][3]} events)", f"ours, full sample\n({r2_plot[('full', 'event')][3]} events)",
                         "Gómez-Cram et al. (2025)\nanalyst EPS, + Polymarket EPS-beat"], fontsize=8)
ax.set_ylabel("R² of CAR[0,+1] (bars: 95% week-block bootstrap)", fontsize=9, color=MUTED)
ax.legend(frameon=False, fontsize=8, loc="upper right")
style(ax)
ax.set_title("M6b-3 (secondary): how much of the announcement return do the surprises explain? PROVISIONAL", fontsize=10, loc="left", color=INK)
fig.tight_layout()
fig.savefig(FIG / "m6b3_r2.png", dpi=300)

# =============================================================================== M6b-3b: analysts' surprise next to EPS and the crowd
# ADDED 16 Nov 2026, AFTER the pre-registration (secondary, not pre-registered). FactSet analyst KPI consensus (m4_analysts_events.csv:
# tools/run_m4.py) gives a point forecast, so the analysts' surprise is the signed forecast error: sign x ln(A / consensus) for level KPIs,
# sign x (A - consensus) / 100 for percent KPIs, positive = better news. The comparable crowd quantity is the same error of its T-1 median
# (s_crowd_median); z_pit is the M6b-3 crowd surprise. Sample: earnings-day events with CAR, EPS surprise, z_pit and an evaluable consensus.
aj = pd.read_csv(TAB / "m4_analysts_events.csv").dropna(subset=["analysts", "crowd"]).set_index("event_ticker")
a3 = pd.read_parquet(PROC / "eventstudy.parquet")
a3 = a3[~a3.standalone].dropna(subset=["car_0_1", "eps_surprise", "z_pit"]).join(aj[["err_analysts", "err_crowd", "headline_sample"]], on="event_ticker", how="inner")
a3["sign"], a3["pct"] = a3.event_ticker.map(events.good_news_sign), (a3.event_ticker.map(events.unit) == "percent")
a3["s_analysts"] = a3.sign * a3.err_analysts / np.where(a3.pct, 100, 1)
a3["s_crowd_median"] = a3.sign * a3.err_crowd / np.where(a3.pct, 100, 1)
a3 = a3.dropna(subset=["s_analysts", "s_crowd_median"])
SPECS = {"EPS surprise alone": ["eps_surprise"], "crowd PIT surprise z alone": ["z_pit"], "crowd median error alone": ["s_crowd_median"],
         "analysts' surprise alone": ["s_analysts"], "EPS + analysts": ["eps_surprise", "s_analysts"], "EPS + crowd z": ["eps_surprise", "z_pit"],
         "EPS + analysts + crowd z": ["eps_surprise", "s_analysts", "z_pit"]}
rows = []
for sname, g in (("all available consensus values", a3), ("headline sample (note rule)", a3[a3.headline_sample]), ):
    y = g.car_0_1.values
    base = dict(sample=sname, n=len(g), n_weeks=g.week.nunique(), n_firms=g.stock_ticker.nunique(), n_day0_confident=int(g.day0_confident.sum()))
    testable = len(g) >= 10 and g.week.nunique() >= 5            # pre-registered minimum for any test
    for name, xs in SPECS.items():
        r = dict(base, row=name, r2=ev.r2(y, g[xs].values), adj_r2=ev.r2(y, g[xs].values, adjusted=True))
        if testable:
            m = es.surprise_regression(g, "car_0_1", xs[-1] if len(xs) == 1 else xs[1], [x for x in xs if x != (xs[-1] if len(xs) == 1 else xs[1])], n=N_DRAWS)
            r.update(coef_on=xs[-1] if len(xs) == 1 else xs[1], beta=m["beta"], se=m["se"], p_wild=m["p_wild"])
        rows.append(r)
    for name, b, add in (("incremental R2: analysts over EPS", ["eps_surprise"], "s_analysts"), ("incremental R2: crowd z over EPS", ["eps_surprise"], "z_pit"),
                         ("incremental R2: crowd z over EPS + analysts", ["eps_surprise", "s_analysts"], "z_pit"),
                         ("incremental R2: analysts over EPS + crowd z", ["eps_surprise", "z_pit"], "s_analysts")):
        r = dict(base, row=name, r2=ev.incremental_r2(y, g[b].values, g[add].values))
        if testable:
            r["p_perm_within_week"] = ev.incremental_r2_perm_p(y, g[b].values, g[add].values, g.week.values, n=N_DRAWS)
        rows.append(r)
a3tab = pd.DataFrame(rows)
a3tab["status"] = "SECONDARY, ADDED AFTER PRE-REGISTRATION; tests only with >= 10 events in >= 5 weeks; " + ("EPS source: FactSet (A2)" if EPS_MAIN == "factset" else "unverified EPS source (Yahoo); few events")
a3tab.to_csv(TAB / "m6b_3_analysts.csv", index=False)

if __name__ == "__main__":
    pd.set_option("display.width", 300, "display.max_columns", 60, "display.max_colwidth", 70, "display.max_rows", 300)
    print("events with a T-1 error:", len(c), "| without volume before the snapshot:", int(c.ln_vol.isna().sum()),
          "| volume tercile cut-points:", c.volume_to_snap.quantile([1 / 3, 2 / 3]).round(0).tolist())
    print(groups.round(4).to_string(index=False))
    print(reg_tab.round(5).to_string(index=False))
    print("M6b-2: verified events:", len(verified))
    print(fh_sum.round(4).to_string(index=False))
    print(r2_tab.drop(columns=["source"]).round(4).T.to_string())
    print(a3tab.drop(columns=["status"]).round(4).to_string(index=False))
