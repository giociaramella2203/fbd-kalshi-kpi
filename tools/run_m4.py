"""M4: crowd accuracy, benchmarks, calibration. Reads the M2/M3 tables, writes
data/processed/forecasts.parquet, reports/tables/m4_*.csv and reports/figures/m4_*.png.

Realised value = Kalshi's settlement, or the verified value where Kalshi has none (events.realized, `realized_source`); `value_checked_spotcheck_pending`
marks the events whose value was checked against the filing (events.realized_verified: high confidence, spot-check pending).
Samples: "main" = D21 quality filter at the snapshot; "full" = every event with a density.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi import benchmarks as bm
from kpi import density as dn
from kpi import evaluation as ev
from kpi import prereg as pr
from kpi.io import INTERIM, RAW, ROOT

PROC, TAB, FIG = ROOT / "data" / "processed", ROOT / "reports" / "tables", ROOT / "reports" / "figures"
BLUE, ORANGE, INK, MUTED, BG = "#2a78d6", "#eb6834", "#0b0b0b", "#52514e", "#fcfcfb"
SNAPS = ["T-7", "T-3", "T-1"]

# ----------------------------------------------------------------------------- inputs
events = pd.read_parquet(INTERIM / "events.parquet")
hist = pd.read_parquet(INTERIM / "kpi_history.parquet")
dens = pd.read_parquet(PROC / "density.parquet")
strikes = pd.read_parquet(PROC / "strikes_at_snapshot.parquet")
ver = pd.read_csv(TAB / "events_to_verify.csv")
info = events.set_index("event_ticker")[["firm", "stock_ticker", "kpi", "unit", "realized", "release_ts", "n_strikes"]]
info["percent"] = info.unit == "percent"
info["value_checked_spotcheck_pending"] = events.set_index("event_ticker").realized_verified      # realised value checked against the filing (high confidence; spot-check pending)
info["block"] = info.release_ts.dt.tz_convert("America/New_York").dt.to_period("Q").astype(str)   # calendar quarter of the release
info["week"] = info.release_ts.dt.tz_convert("America/New_York").dt.strftime("%G-W%V")

# ----------------------------------------------------------------------------- forecasts table
crowd = dens[dens.method == "dkw"][["event_ticker", "snapshot", "snapshot_ts", "median", "sd", "quality_ok", "median_bracketed"]]
crowd = crowd.rename(columns={"median": "point"}).assign(forecaster="crowd_dkw", info_ts=lambda t: t.snapshot_ts)
bench = bm.build_benchmarks(events, hist, crowd[["event_ticker", "snapshot", "snapshot_ts"]])
bench = bench.merge(crowd[["event_ticker", "snapshot", "snapshot_ts", "quality_ok"]], on=["event_ticker", "snapshot"])
# analysts (secondary): FactSet consensus built by tools/build_analyst_consensus.py; compared with the crowd at T-1
consensus = pd.read_csv(ROOT / "data" / "reference" / "analyst_kpi_consensus.csv")
analysts = bm.analyst_forecasts(consensus, events, crowd[crowd.snapshot == "T-1"][["event_ticker", "snapshot", "snapshot_ts"]])
analysts = analysts.merge(crowd[["event_ticker", "snapshot", "snapshot_ts", "quality_ok"]], on=["event_ticker", "snapshot"])
fc = pd.concat([crowd, bench, analysts], ignore_index=True).join(info, on="event_ticker")
fc["err"] = ev.forecast_error(fc.realized, fc.point, fc.percent)
fc["abs_err"] = fc.err.abs()
fc["kpi_type"] = np.where(fc.percent, "percent (error in points)", "level (log error)")
fc.to_parquet(PROC / "forecasts.parquet", index=False)
c = fc[fc.forecaster == "crowd_dkw"]


def summary(t):
    return dict(n_events=len(t), n_firms=t.stock_ticker.nunique(), median_abs_err=t.abs_err.median(),
                mean_abs_err=t.abs_err.mean(), value_checked_spotcheck_pending=int(t.value_checked_spotcheck_pending.sum()),
                # median outside the ladder = censored at one grid step beyond the last strike: its "error" is not a forecast error
                n_median_outside_ladder=int((t.median_bracketed == False).sum()))  # noqa: E712


# ----------------------------------------------------------------------------- table 1: samples
d = dens[dens.method == "dkw"].join(info[["realized"]], on="event_ticker")
rows = []
for s in SNAPS:
    t = d[d.snapshot == s]
    rows.append(dict(snapshot=s, events_with_density=len(t), ge3_priced_strikes=int((t.n_strikes_used >= 3).sum()),
                     median_inside_ladder=int(t.median_bracketed.sum()), central_traded_72h=int((t.central_stale_hours <= 72).sum()),
                     main_sample=int(t.quality_ok.sum()), main_with_realized=int((t.quality_ok & t.realized.notna()).sum()),
                     full_with_realized=int(t.realized.notna().sum())))
pd.DataFrame(rows).to_csv(TAB / "m4_sample_counts.csv", index=False)

# ----------------------------------------------------------------------------- table 2: crowd accuracy
rows = []
for sample, mask in (("main", c.quality_ok), ("full", pd.Series(True, index=c.index))):
    for (s, k), t in c[mask & c.abs_err.notna()].groupby(["snapshot", "kpi_type"]):
        rows.append(dict(sample=sample, snapshot=s, kpi_type=k, **summary(t)))
acc = pd.DataFrame(rows).sort_values(["sample", "kpi_type", "snapshot"])
acc.to_csv(TAB / "m4_crowd_accuracy.csv", index=False)

# ----------------------------------------------------------------------------- table 3: accuracy by horizon (common sample)
w = c.pivot(index="event_ticker", columns="snapshot", values="abs_err")
q = c.pivot(index="event_ticker", columns="snapshot", values="quality_ok")
rows, hz = [], {}
for sample in ("main", "full"):
    keep = w[SNAPS].notna().all(axis=1) & ((q[SNAPS].fillna(False).all(axis=1)) if sample == "main" else True)
    x = w[keep].join(info)
    for k, t in x.groupby(np.where(x.percent, "percent (error in points)", "level (log error)")):
        hz[(sample, k)] = t
        for s in SNAPS:
            r = dict(sample=sample, kpi_type=k, snapshot=s, n_events=len(t), median_abs_err=t[s].median(), mean_abs_err=t[s].mean())
            if s != "T-1":   # is the earlier snapshot less accurate than T-1?  d = loss(earlier) - loss(T-1)
                dd = t[s] - t["T-1"]
                r.update(dm_hln_p=ev.dm_hln(dd)[1], block_test_p=ev.qtz_block_test(dd, t.block)[1],
                         n_blocks=ev.qtz_block_test(dd, t.block)[2], share_events_worse=float((dd > 0).mean()))
            rows.append(r)
pd.DataFrame(rows).to_csv(TAB / "m4_accuracy_by_horizon.csv", index=False)

# ----------------------------------------------------------------------------- table 4: benchmarks (D10, secondary)
t1 = fc[fc.snapshot == "T-1"]
cw = t1[t1.forecaster == "crowd_dkw"].set_index("event_ticker")
rows = []
for name in ("rw", "seasonal"):
    b = t1[t1.forecaster == name].set_index("event_ticker")
    j = b[["abs_err", "n_prior", "naive_scale"]].rename(columns={"abs_err": "bench"}).join(cw[["abs_err", "quality_ok"]].rename(columns={"abs_err": "crowd"})).join(info)
    j = j.dropna(subset=["bench", "crowd"])
    j["d"] = j.crowd - j.bench
    for label, m in (("D10: >= 4 prior periods, main sample", (j.n_prior >= 4) & j.quality_ok), ("D10: >= 4 prior periods, full sample", j.n_prior >= 4),
                     ("any prior period, main sample", j.quality_ok), ("any prior period, full sample", pd.Series(True, index=j.index))):
        for k, t in j[m].groupby(np.where(j[m].percent, "percent (error in points)", "level (log error)")):
            wr, wp, wn = ev.win_rate(t.d)
            dm, dmp, _ = ev.dm_hln(t.d)
            bt, btp, kb = ev.qtz_block_test(t.d, t.block)
            sc = t[t.naive_scale > 0]
            rows.append(dict(benchmark=name, sample=label, kpi_type=k, n_events=len(t), n_firms=t.stock_ticker.nunique(),
                             mae_crowd=t.crowd.mean(), mae_bench=t.bench.mean(), median_ae_crowd=t.crowd.median(), median_ae_bench=t.bench.median(),
                             geo_mean_ratio_across_firms=ev.geo_mean_ratio(t.crowd, t.bench, t.stock_ticker),
                             crowd_win_rate=wr, win_binom_p=wp, dm_hln_stat=dm, dm_hln_p=dmp, block_test_stat=bt, block_test_p=btp, n_blocks=kb,
                             scaled_err_crowd=(sc.crowd / sc.naive_scale).mean(), scaled_err_bench=(sc.bench / sc.naive_scale).mean(), n_scaled=len(sc),
                             value_checked_spotcheck_pending=int(t.value_checked_spotcheck_pending.sum())))
pd.DataFrame(rows).to_csv(TAB / "m4_benchmarks.csv", index=False)

# ----------------------------------------------------------------------------- table 5: analysts vs crowd (SECONDARY)
# FactSet consensus (daily, last value strictly before the release date) against the crowd's T-1 median, both against the
# realised value. d = loss(crowd) - loss(analysts): d < 0 = the crowd is closer. Headline sample = analyst_kpi_consensus.csv
# rows with headline_sample (a value and no note with NOT COMPARABLE / unreliable / ACCOUNTS / check); robustness = every row
# with a value; "excluded only" = the rest. Block test and bootstrap use ISO release weeks as blocks.
an = fc[(fc.forecaster == "analysts") & (fc.snapshot == "T-1")].set_index("event_ticker")
j = an[["abs_err", "err", "headline_sample", "days_before_release", "gap_days_vs_crowd", "n_estimates"]].rename(columns={"abs_err": "analysts", "err": "err_analysts"})
j = j.join(cw[["abs_err", "err", "quality_ok"]].rename(columns={"abs_err": "crowd", "err": "err_crowd"})).join(info)
j["d"] = j.crowd - j.analysts
j["headline_sample"] = j.headline_sample.astype(bool)
j.drop(columns=["release_ts", "realized"], errors="ignore").reset_index().to_csv(TAB / "m4_analysts_events.csv", index=False)   # one row per event with a value, evaluable or not
j = j.dropna(subset=["analysts", "crowd"])
SETS = [("headline, crowd main sample", j.headline_sample & j.quality_ok), ("headline, all crowd densities", j.headline_sample),
        ("headline, FactSet snapshot within 1 day of the crowd's, crowd main sample", j.headline_sample & j.quality_ok & (j.gap_days_vs_crowd.abs() <= 1)),
        ("headline, FactSet snapshot within 1 day of the crowd's, all crowd densities", j.headline_sample & (j.gap_days_vs_crowd.abs() <= 1)),
        ("robustness: all available, crowd main sample", j.quality_ok), ("robustness: all available, all crowd densities", pd.Series(True, index=j.index)),
        ("excluded only (flagged by the note rule), all crowd densities", ~j.headline_sample)]
rows = [dict(sample="rows in the consensus file", n_events=len(consensus), n_with_value=int(consensus["mean"].notna().sum()), n_headline_by_note=int(consensus.headline_sample.sum()), n_not_used_no_release_date_or_no_crowd_T1=int(consensus["mean"].notna().sum() - len(an)),
             n_evaluable=len(j), n_headline_evaluable=int(j.headline_sample.sum()),
             status="SECONDARY: evaluable = has a value, a realised Kalshi value and a crowd density at T-1")]
for label, m in SETS:
    for k, t in j[m].groupby(np.where(j[m].percent, "percent (error in points)", "level (log error)")):
        wr, wp, wn = ev.win_rate(t.d)
        dm, dmp, _ = ev.dm_hln(t.d)
        bt, btp, kb = ev.qtz_block_test(t.d, t.week)
        ci = np.percentile(ev.block_bootstrap(t, "week", lambda g: g.d.mean(), n=2000), [2.5, 97.5]) if kb >= 5 else [np.nan, np.nan]
        rows.append(dict(sample=label, kpi_type=k, n_events=len(t), n_firms=t.stock_ticker.nunique(), n_weeks=t.week.nunique(), mae_crowd=t.crowd.mean(), mae_analysts=t.analysts.mean(),
                         median_ae_crowd=t.crowd.median(), median_ae_analysts=t.analysts.median(), mean_d=t.d.mean(), mean_d_ci95_week_bootstrap=f"{ci[0]:.4f} to {ci[1]:.4f}" if kb >= 5 else "",
                         crowd_win_rate=wr, win_binom_p=wp, n_wins_ties_dropped=len(t) - wn, dm_hln_stat=dm, dm_hln_p=dmp, week_block_stat=bt, week_block_p=btp,
                         geo_mean_ratio_across_firms=ev.geo_mean_ratio(t.crowd, t.analysts, t.stock_ticker),
                         median_days_before_release=t.days_before_release.median(), max_gap_days_vs_crowd=t.gap_days_vs_crowd.abs().max(),
                         median_n_estimates=t.n_estimates.median(), status="SECONDARY; tests need >= 3 events (>= 5 weeks for the bootstrap interval)"))

# A1 (docs/preregistration_17nov.md, tag frozen-2026-11-17): the pre-registered headline row and robustness rows, appended
# after the rows above (which stay as they were). Headline = level KPIs, crowd main sample, FactSet snapshot within 1 day of
# the crowd's, note rule; decision rule in kpi.prereg.a1_verdict; tests only with >= 10 events in >= 5 weeks.
batch1 = {s.strip() for s in (ROOT / "data" / "reference" / "factset_batch1_events.txt").read_text().splitlines() if s.strip() and not s.startswith("#")}
level, near = ~j.percent, j.gap_days_vs_crowd.abs() <= 1
head = j.headline_sample & j.quality_ok & near
A1 = [("A1 HEADLINE: level KPIs, crowd main sample, FactSet within 1 day", head & level),
      ("A1 robustness 1: new events only (not in the 16 Nov batch)", head & level & ~j.index.isin(batch1)),
      ("A1 robustness 3: without Tesla", head & level & (j.stock_ticker != "TSLA")),
      ("A1 robustness 4a: all crowd densities (full sample), level KPIs", j.headline_sample & near & level),
      ("A1 robustness 4b: percent KPIs (error in points), crowd main sample", head & j.percent)]
for label, m in A1:
    rows.append(dict(sample=label, kpi_type="percent (error in points)" if "percent" in label else "level (log error)",
                     **pr.a1_row(j[m]), status="SECONDARY, PRE-REGISTERED 17 Nov (A1)"))
fv = pr.firm_vote(j[head & level].d, j[head & level].stock_ticker)
rows.append(dict(sample="A1 robustness 2: one vote per firm (mean d within firm, exact sign test across firms)", kpi_type="level (log error)",
                 n_events=int((head & level).sum()), n_firms=fv["n_firms"], crowd_win_rate=fv["share_firms_crowd_closer"], win_binom_p=fv["sign_test_p"],
                 verdict=("descriptive only (fewer than 10 firms)" if fv["n_firms"] < pr.MIN_EVENTS else
                          "crowd closer in most firms" if fv["sign_test_p"] < 0.05 and fv["firms_crowd_closer"] > fv["n_firms"] / 2 else
                          "analysts closer in most firms" if fv["sign_test_p"] < 0.05 else "no detectable difference"),
                 status="SECONDARY, PRE-REGISTERED 17 Nov (A1); crowd_win_rate = share of firms, win_binom_p = sign test across firms"))
pd.DataFrame(rows).to_csv(TAB / "m4_analysts.csv", index=False)
print("A1 verdict (pre-registered headline):", rows[-6]["verdict"], "|", {k: rows[-6][k] for k in ("n_events", "n_firms", "n_weeks", "mean_d", "dm_hln_p", "week_block_p")})

# ----------------------------------------------------------------------------- PIT (T-1)
st = strikes[strikes.snapshot == "T-1"]
pit = {}
for tk, g in st.groupby("event_ticker"):
    a = info.realized.get(tk)
    if pd.isna(a) or len(g) < 2:
        continue
    x, raw, s = g.strike.values, g.price_last.values, g.s_dkw.values
    family, fit, _ = dn.fit_main(x, raw)
    pit[tk] = dn.cdf(x, s, fit, family or "lognormal")(a)
p = pd.Series(pit, name="pit").to_frame().join(info).join(cw[["quality_ok"]])
p.reset_index(names="event_ticker").to_csv(TAB / "m4_pit_values.csv", index=False)


def shares(t):
    return np.histogram(t.pit, bins=np.linspace(0, 1, 6))[0] / len(t)


rows, pit_plot = [], {}
for sample, t in (("main", p[p.quality_ok]), ("full", p)):
    counts, chi_p = ev.pit_histogram(t.pit)
    boot = ev.block_bootstrap(t, "week", shares, n=2000)        # events released in the same week move together
    lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
    pit_plot[sample] = (counts / len(t), lo, hi, len(t))
    rows.append(dict(sample=sample, n_events=len(t), n_weeks=t.week.nunique(), **{f"share_bin{i + 1}": counts[i] / len(t) for i in range(5)},
                     **{f"ci95_bin{i + 1}": f"{lo[i]:.3f}-{hi[i]:.3f}" for i in range(5)}, chi2_p_iid=chi_p, mean_pit=t.pit.mean(),
                     share_below_ladder_clip=float((t.pit <= dn.CLIP[0]).mean()), share_above_ladder_clip=float((t.pit >= dn.CLIP[1]).mean()),
                     value_checked_spotcheck_pending=int(t.value_checked_spotcheck_pending.sum())))
pd.DataFrame(rows).to_csv(TAB / "m4_pit.csv", index=False)

# ----------------------------------------------------------------------------- reliability (T-1): every strike is a binary forecast
mk = pd.concat([pd.read_parquet(f, columns=["ticker", "result"]) for f in sorted((RAW / "kalshi" / "company").glob("markets_part*.parquet"))])
mk = mk[mk.result.isin(["yes", "no"])].drop_duplicates("ticker").set_index("ticker").result.eq("yes").astype(float)
r = st.join(mk.rename("y"), on="ticker").dropna(subset=["y"]).join(cw[["quality_ok"]], on="event_ticker")
r["quality_ok"] = r.quality_ok.fillna(False)


def rel_stat(t):
    cur = ev.reliability_curve(t.price_last, t.y).set_index("bin").share_yes.reindex(range(10)).values
    return np.concatenate([cur, [ev.brier(t.price_last, t.y), ev.calibration_slope(t.price_last, t.y)]])


rows, rel_plot = [], {}
for sample, t in (("main", r[r.quality_ok]), ("full", r)):
    cur = ev.reliability_curve(t.price_last, t.y)
    boot = ev.block_bootstrap(t, "event_ticker", rel_stat, n=1000)   # one realised KPI resolves every strike of its event
    lo, hi = np.nanpercentile(boot, [2.5, 97.5], axis=0)
    rel_plot[sample] = (cur, lo[:10], hi[:10])
    for _, b in cur.iterrows():
        i = int(b.bin)
        rows.append(dict(sample=sample, price_bin=f"{i / 10:.1f}-{(i + 1) / 10:.1f}", n_strikes=int(b.n), mean_price=b.mean_price,
                         share_yes=b.share_yes, ci95_lo=lo[i], ci95_hi=hi[i]))
    rows.append(dict(sample=sample, price_bin="all", n_strikes=len(t), n_events=t.event_ticker.nunique(), brier=ev.brier(t.price_last, t.y),
                     brier_ci95=f"{lo[10]:.4f}-{hi[10]:.4f}", calibration_slope=ev.calibration_slope(t.price_last, t.y),
                     slope_ci95=f"{lo[11]:.3f}-{hi[11]:.3f}"))
pd.DataFrame(rows).to_csv(TAB / "m4_reliability.csv", index=False)


# ----------------------------------------------------------------------------- figures
def style(ax):
    ax.set_facecolor(BG)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#c9c8c2")
    ax.tick_params(labelsize=9, colors=MUTED)


fig, axes = plt.subplots(1, 2, figsize=(10, 4), facecolor=BG, sharey=True)
for ax, sample in zip(axes, ("main", "full")):
    sh, lo, hi, n = pit_plot[sample]
    ax.bar(np.arange(5) + 0.5, sh, width=0.92, color=BLUE)
    ax.errorbar(np.arange(5) + 0.5, sh, yerr=[sh - lo, hi - sh], fmt="none", ecolor=INK, lw=1, capsize=3)
    ax.axhline(0.2, color=MUTED, lw=1, ls="--")
    ax.text(4.95, 0.205, "uniform", ha="right", va="bottom", fontsize=8, color=MUTED)
    ax.set_xticks(range(6), ["0", "0.2", "0.4", "0.6", "0.8", "1"])
    ax.set_title(f"{sample.capitalize()} sample, {n} events", fontsize=10, loc="left", color=INK)
    ax.set_xlabel("PIT = crowd CDF at the realised KPI", fontsize=9, color=MUTED)
    style(ax)
axes[0].set_ylabel("share of events", fontsize=9, color=MUTED)
fig.suptitle("PIT histogram at T-1 (bars: 95% interval from a bootstrap by release week)", fontsize=11, x=0.01, ha="left", color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.94))
fig.savefig(FIG / "m4_pit_histogram.png", dpi=300)

fig, axes = plt.subplots(1, 2, figsize=(10, 4.6), facecolor=BG, sharey=True)
for ax, sample in zip(axes, ("main", "full")):
    cur, lo, hi = rel_plot[sample]
    i = cur.bin.astype(int).values
    ax.plot([0, 1], [0, 1], color=MUTED, lw=1, ls="--")
    ax.errorbar(cur.mean_price, cur.share_yes, yerr=[cur.share_yes - lo[i], hi[i] - cur.share_yes], color=BLUE, lw=2, marker="o", ms=6, capsize=3, ecolor=INK, elinewidth=1)
    for _, b in cur.iterrows():
        ax.annotate(f"{int(b.n)}", (b.mean_price, 0.0), xytext=(0, -2), textcoords="offset points", ha="center", va="top", fontsize=7, color=MUTED)
    ax.set_title(f"{sample.capitalize()} sample, {int(cur.n.sum())} strikes", fontsize=10, loc="left", color=INK)
    ax.set_xlabel("price of the 'above strike' contract at T-1 (strikes per bin below)", fontsize=9, color=MUTED)
    ax.set_xlim(-0.03, 1.03); ax.set_ylim(-0.08, 1.03)
    style(ax)
axes[0].set_ylabel("share that resolved yes", fontsize=9, color=MUTED)
fig.suptitle("Reliability diagram at T-1 (bars: 95% interval from a bootstrap by event)", fontsize=11, x=0.01, ha="left", color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.94))
fig.savefig(FIG / "m4_reliability.png", dpi=300)

fig, axes = plt.subplots(1, 2, figsize=(10, 4), facecolor=BG)
for ax, k, unit in zip(axes, ("level (log error)", "percent (error in points)"), ("median absolute log error", "median absolute error, points")):
    for sample, col in (("main", BLUE), ("full", ORANGE)):
        t = hz.get((sample, k))
        if t is None or len(t) < 5:
            continue
        med = [t[s].median() for s in SNAPS]
        boot = ev.block_bootstrap(t, "week", lambda g: [g[s].median() for s in SNAPS], n=1000)
        lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
        ax.errorbar(range(3), med, yerr=[np.array(med) - lo, hi - np.array(med)], color=col, lw=2, marker="o", ms=6, capsize=3, label=f"{sample} sample ({len(t)} events)")
    ax.set_xticks(range(3), SNAPS)
    ax.set_ylim(bottom=0)
    ax.set_title(k.split(" (")[0].capitalize() + " KPIs", fontsize=10, loc="left", color=INK)
    ax.set_ylabel(unit, fontsize=9, color=MUTED)
    ax.set_xlabel("snapshot (trading days before the release)", fontsize=9, color=MUTED)
    ax.legend(frameon=False, fontsize=8)
    style(ax)
fig.suptitle("Crowd accuracy by horizon, same events at every snapshot (bars: 95% bootstrap by week)", fontsize=11, x=0.01, ha="left", color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.94))
fig.savefig(FIG / "m4_accuracy_by_horizon.png", dpi=300)

pd.set_option("display.width", 250, "display.max_columns", 40)
for f in ("m4_sample_counts", "m4_crowd_accuracy", "m4_accuracy_by_horizon", "m4_benchmarks", "m4_analysts", "m4_pit", "m4_reliability"):
    print("\n==", f)
    print(pd.read_csv(TAB / f"{f}.csv").round(4).to_string(index=False))
