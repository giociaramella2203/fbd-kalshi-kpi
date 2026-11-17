"""Small pure functions for the four additions pre-registered on 17 Nov 2026 (docs/preregistration_17nov.md, tag
frozen-2026-11-17). New code only: nothing here changes how the frozen functions in the other modules score.

A1  a1_verdict, a1_row, firm_vote      analysts (FactSet KPI consensus) vs the crowd's T-1 median
A2  factset_eps                        FactSet EPS surprise with the look-ahead guard
A3  after_cutoff, oos_summary          frozen-code out-of-sample accuracy
A4  pick_live_market                   which open ladder gets the live forecast
"""
import numpy as np
import pandas as pd
from scipy import stats

from . import evaluation as ev

SEED = 20598
MIN_EVENTS, MIN_WEEKS = 10, 5          # plan section 9: fewer -> descriptive rows only
IN_SAMPLE_MEDIAN = 0.0095              # A3: the in-sample M4 main-sample median absolute log error at T-1 (0.95%)
ET = "America/New_York"


# ----------------------------------------------------------------------------- A1
def a1_verdict(mean_d, block_p, dm_p, alpha=0.05):
    """Pre-registered decision rule. d = |error crowd| - |error analysts| (d < 0 = the crowd is closer)."""
    if not (np.isfinite(mean_d) and np.isfinite(block_p) and np.isfinite(dm_p)) or block_p >= alpha or dm_p >= alpha:
        return "no detectable difference"
    return "crowd more accurate" if mean_d < 0 else "analysts more accurate" if mean_d > 0 else "no detectable difference"


def a1_row(t, n_boot=2000):
    """All quantities of the A1 headline test for the events in `t` (columns d, crowd, analysts, week, stock_ticker).
    Tests and the verdict only with >= 10 events in >= 5 weeks; otherwise the row is descriptive."""
    n, k = len(t), t.week.nunique()
    out = dict(n_events=n, n_firms=t.stock_ticker.nunique(), n_weeks=k, mae_crowd=t.crowd.mean(), mae_analysts=t.analysts.mean(),
               median_ae_crowd=t.crowd.median(), median_ae_analysts=t.analysts.median(), mean_d=t.d.mean(),
               mean_d_ci95_week_bootstrap="", crowd_win_rate=np.nan, win_binom_p=np.nan, dm_hln_p=np.nan, week_block_p=np.nan)
    if n < MIN_EVENTS or k < MIN_WEEKS:
        out["verdict"] = f"descriptive only (fewer than {MIN_EVENTS} events or {MIN_WEEKS} weeks)"
        return out
    out["crowd_win_rate"], out["win_binom_p"], _ = ev.win_rate(t.d)
    out["dm_hln_p"] = ev.dm_hln(t.d)[1]
    out["week_block_p"] = ev.qtz_block_test(t.d, t.week)[1]
    lo, hi = np.percentile(ev.block_bootstrap(t[["d", "week"]], "week", lambda g: g.d.mean(), n=n_boot, seed=SEED), [2.5, 97.5])
    out["mean_d_ci95_week_bootstrap"] = f"{lo:.4f} to {hi:.4f}"
    out["verdict"] = a1_verdict(out["mean_d"], out["week_block_p"], out["dm_hln_p"])
    return out


def firm_vote(d, firm):
    """One vote per firm: mean d within each firm, then an exact two-sided sign test across firms (ties dropped)."""
    m = pd.Series(np.asarray(d, float), index=np.asarray(firm)).groupby(level=0).mean()
    m = m[m != 0]
    k = int((m < 0).sum())
    p = stats.binomtest(k, len(m), 0.5).pvalue if len(m) else np.nan
    return dict(n_firms=len(m), firms_crowd_closer=k, share_firms_crowd_closer=k / len(m) if len(m) else np.nan, sign_test_p=p)


# ----------------------------------------------------------------------------- A2
def factset_eps(raw, events):
    """FactSet EPS consensus rows -> one row per event with the per-share surprise actual - mean (scaled by the price in
    run_m6.py, as the Yahoo surprise). Look-ahead guard, as benchmarks.analyst_forecasts: the consensus date must be
    strictly before the release's ET date (AssertionError otherwise). Rows of events without a release time are dropped
    (the guard cannot be checked); rows without an actual are kept with a NaN surprise."""
    e = events.set_index("event_ticker")
    rows = []
    for r in raw.itertuples():
        rel = e.release_ts.get(r.event_ticker, pd.NaT)
        if pd.isna(rel):
            continue
        rel_date = pd.Timestamp(rel.tz_convert(ET).date())
        days = (rel_date - pd.Timestamp(r.snapshot_date)).days
        assert days >= 1, f"{r.event_ticker}: EPS consensus date {r.snapshot_date} is not strictly before the release date {rel_date.date()}"
        ok = bool(r.available) if pd.notna(r.available) else False
        mean, actual = (float(r.mean) if ok and pd.notna(r.mean) else np.nan), (float(r.actual) if ok and pd.notna(r.actual) else np.nan)
        rows.append(dict(event_ticker=r.event_ticker, stock_ticker=e.stock_ticker[r.event_ticker], snapshot_date=r.snapshot_date,
                         days_before_release=days, release_date_matches=str(r.release_date) == str(rel_date.date()),
                         eps_estimate=mean, eps_reported=actual, eps_surprise_per_share=actual - mean, n_estimates=r.n_estimates,
                         check_actual_basis="check actual basis" in str(r.note if pd.notna(r.note) else "").lower()))
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- A3
def after_cutoff(release_ts, cutoff_et="2026-11-17 18:00"):
    """True where the release is strictly after `cutoff_et` (ET wall clock); NaT -> False."""
    c = pd.Timestamp(cutoff_et).tz_localize(ET).tz_convert("UTC")
    return pd.Series(release_ts).gt(c).fillna(False).astype(bool).values


def oos_summary(abs_err, week, inside80, n_boot=9999, insample=IN_SAMPLE_MEDIAN):
    """A3 quantities: n events / weeks, median and mean absolute log error, week-block bootstrap 95% interval of the
    median, share of realised values inside the crowd's central 80% interval, and the pre-stated verdict
    ("consistent with 0.95%" if 0.95% lies inside the interval). Decision of 17 Nov (decisions.md): the common rule applies,
    10 events AND 5 weeks. With >= 10 events but fewer than 5 weeks the interval is still reported but there is NO verdict,
    only "descriptive (fewer than 5 weeks)"; with fewer than 10 events there is no interval either."""
    t = pd.DataFrame({"e": np.asarray(abs_err, float), "week": np.asarray(week), "in80": np.asarray(inside80, bool)})
    out = dict(n_events=len(t), n_weeks=t.week.nunique(), median_abs_err=t.e.median(), mean_abs_err=t.e.mean(),
               median_ci95_lo=np.nan, median_ci95_hi=np.nan, share_inside_central_80=t.in80.mean() if len(t) else np.nan,
               in_sample_median=insample)
    if len(t) < MIN_EVENTS:
        out["verdict"] = f"descriptive (fewer than {MIN_EVENTS} events)"
        return out
    lo, hi = np.percentile(ev.block_bootstrap(t, "week", lambda g: g.e.median(), n=n_boot, seed=SEED), [2.5, 97.5])
    out.update(median_ci95_lo=lo, median_ci95_hi=hi)
    if out["n_weeks"] < MIN_WEEKS:                      # decisions.md, 17 Nov: interval reported, no verdict
        out["verdict"] = f"descriptive (fewer than {MIN_WEEKS} weeks)"
        return out
    out["verdict"] = "consistent with 0.95%" if lo <= insample <= hi else "not consistent with 0.95%"
    return out


# ----------------------------------------------------------------------------- A4
def pick_live_market(markets, after="2026-12-11"):
    """A4 rule: among open ladders whose markets close after `after` (proxy for a release expected after that date),
    the event with the highest total Kalshi volume. `markets`: one row per strike (event_ticker, close_time, vol)."""
    g = markets.groupby("event_ticker").agg(close=("close_time", "max"), vol=("vol", "sum"))
    g = g[g.close > pd.Timestamp(after, tz="UTC")]
    if g.empty:
        raise ValueError(f"no open ladder closes after {after}")
    return g.vol.idxmax()
