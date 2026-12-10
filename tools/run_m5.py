"""M5: alt-data nowcasts (Coinbase Exchange volume, NYC TLC trips) against the crowd, and encompassing tests.
Writes reports/tables/m5_*.csv and reports/figures/m5_errors_by_quarter.png.

Targets are the values the firms reported (data/reference/altdata_reported.csv, read from the earnings
releases), not Kalshi's settlement strings. Snapshot = the T-1 snapshot of the Kalshi event; for quarters
without a Kalshi event, 20:00 UTC on the day before the release (nowcast-only context rows).

How to read the result (note added 10 Dec 2026; documentation only, nothing recomputed). Why a city signal is used
for a company total: see the module docstring of src/kpi/altdata.py. Errors are ln(reported / forecast), mean
absolute value on the Kalshi quarters (m5_summary.csv, "Kalshi quarters, clean definition"):
  - Coinbase (7 quarters): nowcast 1.9%, crowd 4.4%, random walk 41.8%. Coverage about 90%: free data win.
  - Uber (4 quarters):     nowcast 7.4%, crowd 1.2%, random walk 5.1%. The nowcast is worse than a random walk and
                           too LOW in every quarter (mean signed error = mean absolute error = +7.4%): Uber's total
                           grew faster than its NYC trips, so NYC's share of the total kept falling.
  - Lyft (3 quarters):     nowcast 5.2%, crowd 1.6%, random walk 5.7%; over all 12 quarters with a nowcast, 7.8% vs
                           4.2% for the random walk. Too low on average as well (mean signed error +3.4%).
Reading: free data beat the crowd only where they cover most of the KPI. With 3 firms the results are reported per
firm, with no pooled p-value; Uber is a labelled stress test (methodology Step 5). The specification was not changed
after seeing these numbers; a drifting-share model or a multi-city panel is future work.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi import altdata as ad
from kpi import evaluation as ev
from kpi.io import INTERIM, RAW, ROOT
from kpi.plot_style import BASE, BG, INK, MAIN

TAB, FIG = ROOT / "reports" / "tables", ROOT / "reports" / "figures"

rep = pd.read_csv(ROOT / "data" / "reference" / "altdata_reported.csv", parse_dates=["release_ts"])
rep["q"] = pd.PeriodIndex(rep.fiscal_period, freq="Q")
events = pd.read_parquet(INTERIM / "events.parquet")
dens = pd.read_parquet(ROOT / "data" / "processed" / "density.parquet")
crowd = dens[(dens.method == "dkw") & (dens.snapshot == "T-1")].set_index("event_ticker")[["median", "quality_ok"]]
daily = pd.read_csv(RAW / "coinbase" / "daily_usd_candles.csv", usecols=["date", "usd_vol_approx"])
tlc = pd.read_csv(RAW / "tlc" / "hvfhv_monthly_counts.csv", usecols=["month", "hvfhs_license_num", "trips"])

FIRMS = {"COIN": dict(kpi="total trading volume", scale=1e9), "LYFT": dict(kpi="total rides", scale=1e6, licence="HV0005"),
         "UBER": dict(kpi="total trips", scale=1e6, licence="HV0003")}


def series(ticker, name):
    return rep[(rep.stock_ticker == ticker) & (rep.series == name)][["q", "value", "release_ts"]]


# ----------------------------------------------------------------------------- Coinbase: one target series, definitions flagged
# "old" definition = Consumer + Institutional spot Trading Volume of the shareholder letters (to Q3'25).
# From Q4'25 the letters' table is not readable and the 2026 decks split spot into crypto spot and stablecoin
# trading. Kalshi's settlements for Q4'25 (271) and Q1'26 (202) equal crypto spot + stablecoin trading to
# rounding, so that sum continues the series, flagged, because in the two overlap quarters it does not
# reproduce the first-reported figure exactly (243.2 vs 237 and 305.3 vs 295).
old = series("COIN", "spot_first_reported").assign(definition="spot, first reported (letter)")
cs, st, tot = (series("COIN", s).set_index("q") for s in ("crypto_spot", "stablecoin_trading", "total_incl_derivatives"))
ext = (cs.value + st.value).rename("value").to_frame().join(cs.release_ts)
ext = ext[ext.index > old.q.max()].reset_index().assign(definition="crypto spot + stablecoin trading (2026 deck split): approximate continuation")
coin_target = pd.concat([old, ext], ignore_index=True)

kal = events[(events.stock_ticker == "COIN") & (events.kpi == "total trading volume")].copy()
kal["q"] = pd.PeriodIndex(kal.fiscal_period, freq="Q")
dt = kal.set_index("q")[["event_ticker", "realized_kalshi", "expiration_value_raw", "rules_text"]].sort_index()
dt["kalshi_settlement_bn"] = dt.realized_kalshi / 1e9
dt["spot_first_reported_bn"] = old.set_index("q").value
dt["crypto_spot_bn"], dt["stablecoin_trading_bn"], dt["total_incl_derivatives_bn"] = cs.value, st.value, tot.value
dt["crypto_spot_plus_stablecoin_bn"] = cs.value + st.value


def coin_flag(r):
    k = r.kalshi_settlement_bn
    if pd.notna(r.spot_first_reported_bn):
        if pd.isna(k):
            return "clean_no_kalshi_value: Kalshi settlement value missing; first-reported spot used as the target"
        return "clean: Kalshi settled on first-reported spot" if abs(k / r.spot_first_reported_bn - 1) < 0.005 else "MISMATCH: Kalshi differs from first-reported spot"
    if pd.isna(k):
        return "definition_break_no_kalshi_value: 2026 split; spot + stablecoin used as the target (approximate); total incl. derivatives is 8x larger"
    if abs(k / r.crypto_spot_plus_stablecoin_bn - 1) < 0.005:
        return "definition_break: Kalshi equals crypto spot + stablecoin trading (not crypto spot alone, not the total incl. derivatives)"
    return "MISMATCH: Kalshi value matches none of the reported series"


dt["definition_flag"] = dt.apply(coin_flag, axis=1)
dt["rules_text"] = dt.rules_text.str.slice(0, 160)
dt.drop(columns=["realized_kalshi"]).reset_index().to_csv(TAB / "m5_coinbase_definitions.csv", index=False)
coin_flags = dt.definition_flag

# ----------------------------------------------------------------------------- nowcasts for every quarter
rows = []
for tk, cfg in FIRMS.items():
    target = coin_target if tk == "COIN" else series(tk, "rides" if tk == "LYFT" else "trips").assign(definition="as reported")
    kev = events[(events.stock_ticker == tk) & (events.kpi == cfg["kpi"])].copy()
    kev["q"] = pd.PeriodIndex(kev.fiscal_period, freq="Q")
    kev = kev.set_index("q")
    monthly = tlc[tlc.hvfhs_license_num == cfg.get("licence")] if tk != "COIN" else None
    for t in target.sort_values("q").itertuples():
        has_event = t.q in kev.index and pd.notna(kev.loc[t.q, "snap_headline_ts"])
        snap = kev.loc[t.q, "snap_headline_ts"] if has_event else (t.release_ts.normalize() - pd.Timedelta(hours=4))
        prior_rep = ad.reported_before(target, snap, t.q)
        if tk == "COIN":
            sig = ad.coinbase_quarterly(daily, snap)
            ok = t.q in sig.index and sig.loc[t.q, "complete"]
            now_signal, prior_sig, known = (sig.loc[t.q, "signal"] / 1e9 if ok else np.nan), sig[sig.complete].signal / 1e9, "full quarter"
            hind = np.nan
        else:
            av = ad.tlc_available(monthly, snap)
            pos = ad.tlc_months_known(av, t.q)
            known = f"{len(pos)} of 3 months"
            now_signal = ad.tlc_quarter_signal(av, t.q, pos) / 1e6 if pos else np.nan
            prior_sig = pd.Series({q: ad.tlc_quarter_signal(av, q, pos) / 1e6 for q in prior_rep.index}) if pos else pd.Series(dtype=float)
            full_prior = pd.Series({q: ad.tlc_quarter_signal(monthly, q, [0, 1, 2]) / 1e6 for q in prior_rep.index})
            hind = ad.ratio_nowcast(ad.tlc_quarter_signal(monthly, t.q, [0, 1, 2]) / 1e6, full_prior, prior_rep)[0]   # NOT real time
        now, ratio, n = ad.ratio_nowcast(now_signal, prior_sig, prior_rep)
        a_prev = prior_rep.get(t.q - 1, np.nan)
        e = kev.loc[t.q] if has_event else None
        c = crowd["median"].get(e.event_ticker, np.nan) / cfg["scale"] if has_event else np.nan
        flag = coin_flags.get(t.q, "") if tk == "COIN" else ""
        if tk != "COIN" and has_event:
            k = e.realized_kalshi / cfg["scale"]
            flag = ("no_kalshi_value: reported value used" if pd.isna(k) else "clean" if abs(k / t.value - 1) < 0.002
                    else f"kalshi_rounded: Kalshi settlement {k:,.0f} vs reported {t.value:,.1f}")
        rows.append(dict(stock_ticker=tk, fiscal_period=str(t.q), kalshi_event=e.event_ticker if has_event else "", snapshot_ts=snap,
                         target=t.value, target_definition=t.definition, definition_flag=flag, data_known=known, signal=now_signal,
                         coverage_ratio=ratio, n_prior_quarters=n, nowcast=now, nowcast_full_quarter_hindsight=hind, crowd_median=c,
                         crowd_quality_ok=bool(crowd.quality_ok.get(e.event_ticker, False)) if has_event else np.nan, a_prev=a_prev))
t = pd.DataFrame(rows)
t["combo_5050"] = np.sqrt(t.nowcast * t.crowd_median)                      # 50/50 in logs
for name, col in (("nowcast", "nowcast"), ("crowd", "crowd_median"), ("combo", "combo_5050"), ("rw", "a_prev"), ("hindsight", "nowcast_full_quarter_hindsight")):
    t[f"logerr_{name}"] = np.log(t.target / t[col])
t["clean_definition"] = ~t.definition_flag.str.contains("definition_break|MISMATCH", na=False)
t["in_comparison"] = t.crowd_median.notna() & t.nowcast.notna()
# Coinbase quarters from Q4'25 on: Kalshi settles on a different series (crypto spot + stablecoin trading), so a crowd miss
# there may be a disagreement about the definition, not about volume. Do not read it as a pure forecasting error.
t["definition_break_period"] = (t.stock_ticker == "COIN") & (pd.PeriodIndex(t.fiscal_period, freq="Q") >= pd.Period("2025Q4"))
t["crowd_miss_over_10pct"] = t.logerr_crowd.abs() > 0.10
t.to_csv(TAB / "m5_nowcast_vs_crowd.csv", index=False)

# ----------------------------------------------------------------------------- summaries
rows = []
for tk, g in t.groupby("stock_ticker"):
    for label, x in (("Kalshi quarters, clean definition", g[g.in_comparison & g.clean_definition]), ("Kalshi quarters, all", g[g.in_comparison]),
                     ("all quarters with a nowcast (no crowd)", g[g.nowcast.notna()])):
        rows.append(dict(stock_ticker=tk, sample=label, n_quarters=len(x), **{f"mae_{k}": x[f"logerr_{k}"].abs().mean() for k in ("nowcast", "crowd", "combo", "rw")},
                         bias_nowcast=x.logerr_nowcast.mean(), crowd_closer_than_nowcast=int((x.logerr_crowd.abs() < x.logerr_nowcast.abs()).sum()),
                         crowd_misses_over_10pct=int(x.crowd_miss_over_10pct.sum()),
                         misses_in_definition_break_period=int((x.crowd_miss_over_10pct & x.definition_break_period).sum())))
summ = pd.DataFrame(rows)
summ.to_csv(TAB / "m5_summary.csv", index=False)

# ----------------------------------------------------------------------------- encompassing (pooled, firm intercepts, HC3)
x = t[t.in_comparison & t.a_prev.notna()].copy()
x["g"], x["g_crowd"], x["g_alt"] = np.log(x.target / x.a_prev), np.log(x.crowd_median / x.a_prev), np.log(x.nowcast / x.a_prev)


def lam_boot(z, n=2000, seed=20598):
    rng = np.random.default_rng(seed)
    out = [ev.chong_hendry(np.log(b.target), np.log(b.crowd_median), np.log(b.nowcast))["lambda_crowd"]
           for b in (z.iloc[rng.integers(0, len(z), len(z))] for _ in range(n))]
    return np.nanpercentile(out, [2.5, 97.5])


rows = []
for label, z in (("clean definitions, all three firms", x[x.clean_definition]), ("all Kalshi quarters, all three firms", x),
                 ("clean definitions, without Uber", x[x.clean_definition & (x.stock_ticker != "UBER")]), ("Coinbase only, all quarters", x[x.stock_ticker == "COIN"]),
                 # rule 7: per-firm rows. Lyft (3) and Uber (4) are too short for the regressions; their MAE columns are the result
                 ("Lyft only", x[x.stock_ticker == "LYFT"]), ("Uber only", x[x.stock_ticker == "UBER"])):
    fs = ev.fair_shiller(z.g, z.g_crowd, z.g_alt, z.stock_ticker)
    ch = ev.chong_hendry(np.log(z.target), np.log(z.crowd_median), np.log(z.nowcast))
    lo, hi = lam_boot(z) if len(z) >= 6 else (np.nan, np.nan)
    rows.append(dict(sample=label, n=len(z), n_firms=z.stock_ticker.nunique(), **{f"fs_{k}": v for k, v in fs.items() if k != "n"},
                     ch_lambda_crowd=ch["lambda_crowd"], ch_se=ch["se"], ch_p_vs_0=ch["p_vs_0"], ch_p_vs_1=ch["p_vs_1"], ch_boot_ci95=f"{lo:.2f} to {hi:.2f}",
                     mae_crowd=z.logerr_crowd.abs().mean(), mae_nowcast=z.logerr_nowcast.abs().mean(), mae_combo=z.logerr_combo.abs().mean()))
enc = pd.DataFrame(rows)
enc.to_csv(TAB / "m5_encompassing.csv", index=False)

# ----------------------------------------------------------------------------- figure
fig, axes = plt.subplots(1, 3, figsize=(13, 4), facecolor=BG, sharey=True)
for ax, tk in zip(axes, FIRMS):
    g = t[(t.stock_ticker == tk) & t.in_comparison].reset_index(drop=True)
    ax.axhline(0, color=BASE, lw=1)
    ax.plot(g.index, 100 * g.logerr_nowcast, color=BASE, lw=2, marker="s", ms=6, label="alt-data nowcast")
    ax.plot(g.index, 100 * g.logerr_crowd, color=MAIN, lw=2, marker="o", ms=6, label="crowd median (T-1)")
    for i in g.index[~g.clean_definition]:
        ax.annotate("def.", (i, 100 * g.logerr_crowd[i]), xytext=(0, 9), textcoords="offset points", ha="center", fontsize=7, color=INK)
    ax.set_xticks(g.index, [p[2:] for p in g.fiscal_period], fontsize=8, rotation=45)
    ax.set_title({"COIN": "Coinbase spot volume", "LYFT": "Lyft rides (TLC, 2 of 3 months)", "UBER": "Uber trips (TLC, partial coverage)"}[tk], fontsize=10, loc="left", color=INK)
    ax.set_facecolor(BG)
    ax.tick_params(labelsize=8, colors=INK)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
axes[0].set_ylabel("log error, % (reported minus forecast)", fontsize=9, color=INK)
axes[0].legend(frameon=False, fontsize=8)
fig.suptitle("Crowd vs alt-data nowcast, quarter by quarter ('def.' = Coinbase quarters with a changed definition)", fontsize=11, x=0.01, ha="left", color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.93))
fig.savefig(FIG / "m5_errors_by_quarter.png", dpi=300)

pd.set_option("display.width", 260, "display.max_columns", 40, "display.max_colwidth", 60)
print(dt[["kalshi_settlement_bn", "spot_first_reported_bn", "crypto_spot_bn", "crypto_spot_plus_stablecoin_bn", "total_incl_derivatives_bn", "definition_flag"]].round(1).to_string())
k = t[t.in_comparison]
print(k[["stock_ticker", "fiscal_period", "target", "data_known", "coverage_ratio", "n_prior_quarters", "nowcast", "crowd_median", "a_prev",
         "logerr_nowcast", "logerr_crowd", "logerr_combo", "logerr_rw", "clean_definition", "definition_break_period", "crowd_miss_over_10pct", "crowd_quality_ok"]].round(3).to_string(index=False))
print(summ.round(4).to_string(index=False))
print(enc.round(3).T.to_string())
