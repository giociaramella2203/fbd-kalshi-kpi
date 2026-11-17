"""M6: event study around the KPI release (methodology Step 6; plan D11-D14, F10). PROVISIONAL: realised
values and release times are not human-verified yet.

    python tools/run_m6.py            (needs tools/run_m4.py outputs; tools/download_eps.py for the EPS control)
    python tools/run_m6.py --eps-main factset
                                      A2 (docs/preregistration_17nov.md): FactSet EPS (tools/build_eps_factset.py) is the
                                      main EPS control, Yahoo a robustness row. Without the flag the output is as before.

Writes data/processed/eventstudy.parquet, reports/tables/m6_*.csv and reports/figures/m6_car_on_surprise.png.

Samples
  main  = day 0 is confident: the filing was accepted before the 9:30 ET open (so day 0 is that same
          session), or a human has verified the release time.
  full  = every event with event_study_ok (robustness).
Signed regressions drop KPIs without a good-news sign (headcount, D13); Paramount is out already (D12).
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi import eventstudy as es
from kpi.io import INTERIM, RAW, ROOT

PROC, TAB, FIG = ROOT / "data" / "processed", ROOT / "reports" / "tables", ROOT / "reports" / "figures"
BLUE, ORANGE, INK, MUTED, BG = "#2a78d6", "#eb6834", "#0b0b0b", "#52514e", "#fcfcfb"
WINDOWS = {"car_0_1": (0, 1), "car_m10_m2": (-10, -2), "car_2_20": (2, 20), "car_m1_1": (-1, 1), "car_m30_m20": (-30, -20), "car_m7_m1": (-7, -1)}
N_DRAWS = 9999

# ----------------------------------------------------------------------------- inputs
events = pd.read_parquet(INTERIM / "events.parquet")
prices = pd.read_parquet(RAW / "prices" / "daily.parquet")
ret = es.daily_returns(prices)
spy = ret[["SPY"]]
ff = pd.read_csv(RAW / "ff" / "ff3_daily.csv", parse_dates=["date"]).set_index("date") / 100      # published in percent
ff = ff.reindex(ret.index)                                                                        # NaN after the library's last date
close = prices.pivot(index="date", columns="ticker", values="close").reindex(ret.index)
pit = pd.read_csv(TAB / "m4_pit_values.csv").set_index("event_ticker").pit                        # crowd CDF at the realised value, T-1
dens = pd.read_parquet(PROC / "density.parquet")
dens7 = dens[(dens.method == "dkw") & (dens.snapshot == "T-7")].set_index("event_ticker")
dens = dens[(dens.method == "dkw") & (dens.snapshot == "T-1")].set_index("event_ticker")
eps_file = RAW / "eps" / "yahoo_earnings_dates.csv"
eps = pd.read_csv(eps_file) if eps_file.exists() else pd.DataFrame(columns=["ticker", "earnings_ts", "eps_estimate", "eps_reported"])
eps["date"] = pd.to_datetime(eps.earnings_ts.astype(str).str.slice(0, 10))                        # Yahoo's local (ET) date
eps = eps.dropna(subset=["eps_estimate", "eps_reported"])
EPS_MAIN = sys.argv[sys.argv.index("--eps-main") + 1] if "--eps-main" in sys.argv else "yahoo"
assert EPS_MAIN in ("yahoo", "factset"), "--eps-main must be yahoo or factset"
EPS_LABEL = "FactSet" if EPS_MAIN == "factset" else "Yahoo, unverified"
fs_file = ROOT / "data" / "reference" / "eps_factset.csv"          # A2, built by tools/build_eps_factset.py
assert EPS_MAIN == "yahoo" or fs_file.exists(), "run tools/build_eps_factset.py first"
fs = pd.read_csv(fs_file).set_index("event_ticker") if fs_file.exists() else pd.DataFrame(columns=["eps_surprise_per_share", "check_actual_basis"])

# ----------------------------------------------------------------------------- one row per event
rows = []
for e in events[events.event_study_ok].itertuples():
    r = ret[e.stock_ticker]
    m = es.fit_model(r, spy, e.day0)
    row = dict(event_ticker=e.event_ticker, stock_ticker=e.stock_ticker, kpi=e.kpi, day0=e.day0, week=e.day0.strftime("%G-W%V"),
               release_type=e.release_type, release_session=e.release_session,
               day0_confident=bool(e.release_session == "pre" or e.release_verified),
               n_est_days=m["n_est_days"] if m else 0, alpha=m["alpha"] if m else np.nan, beta=m["beta"][0] if m else np.nan,
               resid_sd=m["resid_sd"] if m else np.nan, **{name: es.car(r, spy, m, e.day0, w) for name, w in WINDOWS.items()})
    # Fama-French robustness: excess return on the three factors (factors end before the latest events)
    rx = r - ff.rf
    row["car_ff_0_1"] = es.car(rx, ff[["mkt_rf", "smb", "hml"]], es.fit_model(rx, ff[["mkt_rf", "smb", "hml"]], e.day0), e.day0, (0, 1))
    # crowd surprise and dispersion at the T-1 snapshot (taken before the release, D11)
    row["pit"] = pit.get(e.event_ticker, np.nan)
    row["z_pit"] = es.pit_surprise(row["pit"], e.good_news_sign)
    d = dens.loc[e.event_ticker] if e.event_ticker in dens.index else None
    row["density_quality_ok"] = bool(d.quality_ok) if d is not None else False
    # relative dispersion: sd / median for level KPIs; for percent KPIs (growth rates, margins) the sd in points / 100,
    # which is the same quantity (a 1-point sd on a growth rate is a 1% sd on the level)
    row["implied_sd_rel"] = np.nan if d is None else d.sd / 100 if e.unit == "percent" else d.sd / abs(d["median"])
    # crowd revision: change of the implied median from the T-7 to the T-1 snapshot (both before the release), signed so
    # that + = the crowd moved towards better news. Log change for level KPIs, points / 100 for percent KPIs.
    if d is not None and e.event_ticker in dens7.index:
        d7 = dens7.loc[e.event_ticker]
        m1, m7 = d["median"], d7["median"]
        change = (m1 - m7) / 100 if e.unit == "percent" else np.log(m1 / m7) if min(m1, m7) > 0 else np.nan
        row["d_median"] = e.good_news_sign * change
        row["d_median_in_sd"] = e.good_news_sign * (m1 - m7) / d7.sd if d7.sd > 0 else np.nan     # in units of the crowd's own T-7 SD
        row["d_median_quality_ok"] = bool(d.quality_ok and d7.quality_ok)
        # stock CAR over exactly the trading days between the two snapshots (after the T-7 close, up to the T-1 close)
        day = lambda ts: ts.tz_convert("America/New_York").tz_localize(None).normalize()
        i0 = ret.index.get_indexer([e.day0])[0]
        a = ret.index.searchsorted(day(d7.snapshot_ts), side="right") - i0
        b = ret.index.searchsorted(day(d.snapshot_ts), side="right") - 1 - i0
        row["car_between_snaps"], row["between_snaps_window"] = es.car(r, spy, m, e.day0, (a, b)), f"[{a},{b}]"
    # F10: EPS surprise from Yahoo, matched on the earnings date (within one day of the release date), scaled by the
    # close of day -1. Source quality: unverified third-party estimate.
    rel = pd.Timestamp(e.release_ts.tz_convert("America/New_York").date())
    c = eps[(eps.ticker == e.stock_ticker) & ((eps.date - rel).abs() <= pd.Timedelta(days=1))]
    i = ret.index.get_indexer([e.day0])[0]
    px = close[e.stock_ticker].iloc[i - 1] if i > 0 else np.nan
    row["eps_surprise"] = (c.eps_reported.iloc[0] - c.eps_estimate.iloc[0]) / px if len(c) and e.release_type == "with_earnings" else np.nan
    row["eps_source"] = "yahoo_earnings_dates (unverified)" if pd.notna(row["eps_surprise"]) else ""
    # A2: FactSet surprise per share (consensus strictly before the release date), scaled the same way
    row["eps_surprise_factset"] = fs.eps_surprise_per_share.get(e.event_ticker, np.nan) / px if e.release_type == "with_earnings" else np.nan
    row["eps_factset_check_basis"] = bool(fs.check_actual_basis.get(e.event_ticker, False))
    rows.append(row)
t = pd.DataFrame(rows)
t["abs_car_0_1"] = t.car_0_1.abs()
t["log_implied_sd"] = np.log(t.implied_sd_rel)      # logs: the ratio is right-skewed (median 2%, maximum 250% when the median is near zero)
t["standalone"] = t.release_type != "with_earnings"
lo, hi = t.eps_surprise.quantile([0.01, 0.99])
t["eps_surprise"] = t.eps_surprise.clip(lo, hi)                                                    # winsorised 1/99
t["eps_surprise_yahoo"] = t.eps_surprise
lo, hi = t.eps_surprise_factset.quantile([0.01, 0.99])
t["eps_surprise_factset"] = t.eps_surprise_factset.clip(lo, hi)                                    # winsorised 1/99, as Yahoo
if EPS_MAIN == "factset":                                                                          # A2: FactSet is the main EPS surprise
    t["eps_surprise"] = t.eps_surprise_factset
    t["eps_source"] = np.where(t.eps_surprise.notna(), "factset", "")
t["d_median_std"] = t.d_median / t.d_median.std()      # in cross-sectional SDs (a constant: scaling only)
t["n_same_day"] = t.groupby("day0").stock_ticker.transform("nunique")
t["signed_car_0_1"] = np.sign(t.z_pit) * t.car_0_1
t.to_parquet(PROC / "eventstudy.parquet", index=False)

# ----------------------------------------------------------------------------- sample counts
SAMPLES = {"main (day 0 confident)": t[t.day0_confident], "full": t}
GROUPS = {"all releases": lambda x: x, "with earnings": lambda x: x[~x.standalone], "standalone KPI release": lambda x: x[x.standalone]}
rows = []
for sname, s in SAMPLES.items():
    for gname, g in GROUPS.items():
        x = g(s)
        sig = x[x.z_pit.notna() & x.car_0_1.notna()]
        rows.append(dict(sample=sname, group=gname, events=len(x), with_market_model=int(x.car_0_1.notna().sum()), with_pit=int(x.pit.notna().sum()),
                         signed_regression_sample=len(sig), firms=sig.stock_ticker.nunique(), firm_days=len(sig.drop_duplicates(["stock_ticker", "day0"])),
                         day0_dates=sig.day0.nunique(), weeks=sig.week.nunique(), with_drift_window=int(sig.car_2_20.notna().sum()),
                         with_eps_surprise=int(sig.eps_surprise.notna().sum()), density_quality_ok=int(sig.density_quality_ok.sum())))
counts = pd.DataFrame(rows)
counts.to_csv(TAB / "m6_sample_counts.csv", index=False)

# ----------------------------------------------------------------------------- mean CARs in the direction of the surprise
rows = []
for sname, s in SAMPLES.items():
    for gname, g in GROUPS.items():
        x = g(s)
        for name in ("car_m10_m2", "car_0_1", "car_2_20"):
            for label, v in (("signed by the surprise: sign(z) x CAR", np.sign(x.z_pit) * x[name]), ("absolute |CAR|", x[name].abs())):
                if v.notna().sum() >= 5:
                    rows.append(dict(sample=sname, group=gname, window=name, quantity=label, **es.car_tests(v, x.day0)))
car_tab = pd.DataFrame(rows)
car_tab.to_csv(TAB / "m6_car_tests.csv", index=False)

# ----------------------------------------------------------------------------- is day 0 the right day? mean |abnormal return| by event day
rows = []
for session, g in t.drop_duplicates(["stock_ticker", "day0"]).groupby("release_session"):
    ar = [[abs(es.car(ret[e.stock_ticker], spy, dict(alpha=e.alpha, beta=np.array([e.beta])), e.day0, (k, k))) for k in range(-3, 4)]
          for e in g[g.alpha.notna()].itertuples()]
    rows.append(dict(release_session=session, firm_days=len(ar), **{f"day_{k:+d}": v for k, v in zip(range(-3, 4), np.nanmean(ar, axis=0))}))
by_day = pd.DataFrame(rows)
by_day.to_csv(TAB / "m6_abs_ar_by_day.csv", index=False)

# ----------------------------------------------------------------------------- regressions
rows = []


def reg(spec, sample, group, x, y, xvar, controls=()):
    rows.append(dict(spec=spec, sample=sample, group=group, firms=x.dropna(subset=[y, xvar, *controls]).stock_ticker.nunique(),
                     **es.surprise_regression(x, y, xvar, controls, n=N_DRAWS)))


for sname, s in SAMPLES.items():
    for gname, g in GROUPS.items():
        x = g(s)
        for name in ("car_0_1", "car_m10_m2", "car_2_20"):
            reg("CAR on PIT surprise", sname, gname, x, name, "z_pit")
    reg("placebo window [-30,-20]", sname, "all releases", s, "car_m30_m20", "z_pit")
    reg("robustness: window [-1,+1]", sname, "all releases", s, "car_m1_1", "z_pit")
    reg("robustness: Fama-French CAR (events to Sep 2026)", sname, "all releases", s, "car_ff_0_1", "z_pit")
    reg("robustness: density quality filter (D21)", sname, "all releases", s[s.density_quality_ok], "car_0_1", "z_pit")
    reg("robustness: one event per firm-day (largest |z|)", sname, "all releases",
        s.assign(a=s.z_pit.abs()).sort_values("a").drop_duplicates(["stock_ticker", "day0"], keep="last"), "car_0_1", "z_pit")
    e = s[~s.standalone & s.eps_surprise.notna()]
    reg("F10: same events, no EPS control", sname, "with earnings, EPS available", e, "car_0_1", "z_pit")
    reg(f"F10: with EPS surprise control ({EPS_LABEL})", sname, "with earnings, EPS available", e, "car_0_1", "z_pit", ("eps_surprise",))
    if EPS_MAIN == "factset":      # A2 robustness rows
        e2 = e[~e.eps_factset_check_basis]
        reg("F10 robustness: same events, no EPS control (FactSet without 'check actual basis' rows)", sname, "with earnings, EPS available", e2, "car_0_1", "z_pit")
        reg("F10 robustness: with FactSet EPS control, without 'check actual basis' rows", sname, "with earnings, EPS available", e2, "car_0_1", "z_pit", ("eps_surprise",))
        ey = s[~s.standalone & s.eps_surprise_yahoo.notna()]
        reg("F10 robustness: same events, no EPS control (Yahoo sample)", sname, "with earnings, EPS available", ey, "car_0_1", "z_pit")
        reg("F10 robustness: with EPS surprise control (Yahoo, unverified)", sname, "with earnings, EPS available", ey, "car_0_1", "z_pit", ("eps_surprise_yahoo",))
    # second moments: all events, headcount KPIs included (unsigned)
    reg("|CAR[0,+1]| on log implied dispersion", sname, "all releases", s, "abs_car_0_1", "log_implied_sd")
    reg("|CAR[0,+1]| on log implied dispersion + stock volatility", sname, "all releases", s, "abs_car_0_1", "log_implied_sd", ("resid_sd",))
    reg("|CAR[0,+1]| on log implied dispersion + stock volatility", sname, "with earnings", s[~s.standalone], "abs_car_0_1", "log_implied_sd", ("resid_sd",))
    reg("|CAR[0,+1]| on log implied dispersion + stock volatility", sname, "standalone KPI release", s[s.standalone], "abs_car_0_1", "log_implied_sd", ("resid_sd",))
regs = pd.DataFrame(rows)
regs.to_csv(TAB / "m6_regressions.csv", index=False)

# ----------------------------------------------------------------------------- crowd revision T-7 -> T-1 (RQ part 2)
# (a) do stock prices move with the crowd before the release?  (b) does the revision predict the surprise that follows?
rows = []
for sname, s in SAMPLES.items():
    q = s[s.d_median_quality_ok.fillna(False).astype(bool)]
    reg("pre-release CAR on crowd revision", sname, "all releases", s, "car_m10_m2", "d_median_std")
    reg("pre-release CAR on crowd revision", sname, "all releases", s, "car_m7_m1", "d_median_std")
    reg("pre-release CAR on crowd revision", sname, "all releases", s, "car_between_snaps", "d_median_std")
    reg("pre-release CAR on crowd revision", sname, "with earnings", s[~s.standalone], "car_m7_m1", "d_median_std")
    reg("pre-release CAR on crowd revision", sname, "standalone KPI release", s[s.standalone], "car_m7_m1", "d_median_std")
    reg("robustness: density quality at both snapshots", sname, "all releases", q, "car_m7_m1", "d_median_std")
    reg("robustness: revision in units of the crowd's T-7 SD", sname, "all releases", s, "car_m7_m1", "d_median_in_sd")
    reg("robustness: events where the median moved", sname, "all releases", s[s.d_median != 0], "car_m7_m1", "d_median_std")
    reg("reverse: PIT surprise on crowd revision", sname, "all releases", s, "z_pit", "d_median_std")
    reg("reverse: PIT surprise on crowd revision", sname, "all releases, density quality at both snapshots", q, "z_pit", "d_median_std")
    reg("reverse: PIT surprise on crowd revision", sname, "all releases, revision in units of the T-7 SD", s, "z_pit", "d_median_in_sd")
rev = pd.DataFrame(rows)
rev.to_csv(TAB / "m6_crowd_revision.csv", index=False)

# ----------------------------------------------------------------------------- figure
main = t[t.day0_confident & t.z_pit.notna() & t.car_0_1.notna()]
fig, axes = plt.subplots(1, 2, figsize=(12, 4.3), facecolor=BG, gridspec_kw=dict(width_ratios=[1.25, 1]))
ax = axes[0]
for mask, color, label in ((~main.standalone, BLUE, "with earnings"), (main.standalone, ORANGE, "standalone KPI release")):
    ax.scatter(main.z_pit[mask], 100 * main.car_0_1[mask], s=22, color=color, alpha=0.7, lw=0, label=f"{label} ({mask.sum()})")
b = np.polyfit(main.z_pit, 100 * main.car_0_1, 1)
xs = np.array([main.z_pit.min(), main.z_pit.max()])
ax.plot(xs, b[1] + b[0] * xs, color=INK, lw=1.5)
ax.axhline(0, color=MUTED, lw=0.8)
ax.set_xlabel("PIT surprise z (positive = better than the crowd expected)", fontsize=9, color=MUTED)
ax.set_ylabel("CAR[0,+1], %", fontsize=9, color=MUTED)
ax.set_title(f"Announcement return on the crowd surprise: slope {b[0]:.2f}% per unit of z", fontsize=10, loc="left", color=INK)
ax.legend(frameon=False, fontsize=8)
ax = axes[1]
k = regs[(regs.spec == "CAR on PIT surprise") & (regs["sample"] == "main (day 0 confident)") & (regs.group == "all releases")].set_index("y")
names = ["car_m10_m2", "car_0_1", "car_2_20"]
ax.bar(range(3), 100 * k.beta[names], yerr=100 * 1.96 * k.se[names], color=[MUTED, BLUE, MUTED], width=0.55, error_kw=dict(ecolor=INK, lw=1, capsize=3))
ax.axhline(0, color=MUTED, lw=0.8)
ax.set_xticks(range(3), [f"pre-drift [-10,-2]\nn={k.n[names[0]]}", f"announcement [0,+1]\nn={k.n[names[1]]}", f"post-drift [+2,+20]\nn={k.n[names[2]]}"], fontsize=8)
ax.set_ylabel("slope on z, % (bars: 1.96 x week-clustered SE)", fontsize=9, color=MUTED)
ax.set_title("Slope by window", fontsize=10, loc="left", color=INK)
for a in axes:
    a.set_facecolor(BG)
    a.tick_params(labelsize=8, colors=MUTED)
    for sp in ("top", "right"):
        a.spines[sp].set_visible(False)
fig.suptitle("Event study, main sample (day 0 confident). 54 events checked against filings (spot-check pending)", fontsize=11, x=0.01, ha="left", color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.93))
fig.savefig(FIG / "m6_car_on_surprise.png", dpi=300)

pd.set_option("display.width", 280, "display.max_columns", 40, "display.max_colwidth", 55)
print(counts.to_string(index=False))
print(by_day.round(4).to_string(index=False))
print(car_tab.round(4).to_string(index=False))
print(regs.drop(columns=["x", "controls"]).round(4).to_string(index=False))
print(rev.drop(columns=["controls"]).round(4).to_string(index=False))
print(t.d_median.describe().round(4).to_string(), "| unchanged median:", int((t.d_median == 0).sum()), "| windows between snapshots:", t.between_snaps_window.value_counts().to_dict())
print(f"EPS coverage of earnings-day events: {t[~t.standalone].eps_surprise.notna().mean():.0%}")
