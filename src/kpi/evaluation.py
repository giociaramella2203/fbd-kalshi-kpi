"""Forecast evaluation: errors, equal-accuracy tests, calibration (methodology Step 4).

Convention: a loss differential d = loss(crowd) - loss(benchmark), so d < 0 means the crowd is better.
"""
import numpy as np
import pandas as pd
from scipy import stats


# ----------------------------------------------------------------------------- point errors
def forecast_error(realized, forecast, percent=False):
    """Scale-free error. Level KPIs: log error ln(A) - ln(F) (NaN unless both are positive).
    Percent KPIs (growth rates, margins, load factors): A - F in percentage points."""
    a, f = np.asarray(realized, float), np.asarray(forecast, float)
    pct = np.broadcast_to(np.asarray(percent, bool), a.shape)
    with np.errstate(invalid="ignore", divide="ignore"):
        log_err = np.where((a > 0) & (f > 0), np.log(a / f), np.nan)
    return np.where(pct, a - f, log_err)


def geo_mean_ratio(loss_a, loss_b, groups):
    """Geometric mean across groups (firms) of MAE_a / MAE_b (Davydenko & Fildes). < 1: a is better.
    Groups where either mean loss is 0 are left out."""
    t = pd.DataFrame({"a": loss_a, "b": loss_b, "g": groups}).dropna().groupby("g")[["a", "b"]].mean()
    t = t[(t.a > 0) & (t.b > 0)]
    return float(np.exp(np.log(t.a / t.b).mean())) if len(t) else np.nan


def win_rate(d):
    """Share of events where the first forecaster is closer (d < 0), with the exact two-sided binomial
    p-value against 50% (ties dropped). Returns (rate, p, n)."""
    d = np.asarray(d, float)
    d = d[np.isfinite(d) & (d != 0)]
    if len(d) == 0:
        return np.nan, np.nan, 0
    wins = int((d < 0).sum())
    return wins / len(d), float(stats.binomtest(wins, len(d), 0.5).pvalue), len(d)


# ----------------------------------------------------------------------------- equal-accuracy tests
def dm_hln(d, h=1):
    """Diebold-Mariano test of mean(d) = 0 with the Harvey-Leybourne-Newbold small-sample correction.
    Long-run variance uses autocovariances up to lag h-1; the statistic is compared with t(n-1).
    Returns (statistic, two-sided p-value, n)."""
    d = np.asarray(d, float)
    d = d[np.isfinite(d)]
    n = len(d)
    if n < 3:
        return np.nan, np.nan, n
    dbar, dc = d.mean(), d - d.mean()
    lrv = (dc @ dc) / n + 2 * sum((dc[k:] @ dc[:-k]) / n for k in range(1, h))
    if lrv <= 0:
        return np.nan, np.nan, n
    dm = dbar / np.sqrt(lrv / n)
    stat = dm * np.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    return float(stat), float(2 * stats.t.sf(abs(stat), n - 1)), n


def qtz_block_test(d, blocks):
    """Panel test of equal accuracy that allows events in the same calendar block to be correlated
    (Qu, Timmermann & Zhu): average d within each block, then a t-test on the K block means with K-1
    degrees of freedom. Meant for 2 <= K <= 14. Returns (statistic, two-sided p-value, K)."""
    t = pd.DataFrame({"d": d, "b": blocks}).dropna()
    m = t.groupby("b").d.mean().values
    k = len(m)
    if k < 2 or m.std(ddof=1) == 0:
        return np.nan, np.nan, k
    stat = m.mean() / (m.std(ddof=1) / np.sqrt(k))
    return float(stat), float(2 * stats.t.sf(abs(stat), k - 1)), k


def block_bootstrap(frame, block_col, stat, n=2000, seed=20598):
    """Resample whole blocks (events, weeks) with replacement and recompute `stat(frame)` each time.
    Returns the array of bootstrap statistics (shape n x len(stat output))."""
    rng = np.random.default_rng(seed)
    groups = [g for _, g in frame.groupby(block_col)]
    out = []
    for _ in range(n):
        pick = rng.integers(0, len(groups), len(groups))
        out.append(np.atleast_1d(stat(pd.concat([groups[i] for i in pick]))))
    return np.array(out, float)


# ----------------------------------------------------------------------------- calibration
def pit_histogram(pit, bins=5):
    """Counts of PIT values in equal bins and the chi-square p-value against uniformity. With about 8
    strikes per ladder the PIT is coarse, so 4-5 bins, not 10 (plan F6). Returns (counts, p-value)."""
    pit = np.asarray(pit, float)
    pit = pit[np.isfinite(pit)]
    counts = np.histogram(pit, bins=np.linspace(0, 1, bins + 1))[0]
    return counts, float(stats.chisquare(counts).pvalue) if len(pit) >= 5 * bins else np.nan


def reliability_curve(p, y, bins=10):
    """Reliability diagram data: per equal-width price bin, the mean price, the share that resolved yes
    and the number of strikes. Empty bins are dropped."""
    t = pd.DataFrame({"p": np.asarray(p, float), "y": np.asarray(y, float)}).dropna()
    t["bin"] = np.minimum((t.p * bins).astype(int), bins - 1)
    return t.groupby("bin").agg(mean_price=("p", "mean"), share_yes=("y", "mean"), n=("y", "size")).reset_index()


def brier(p, y):
    p, y = np.asarray(p, float), np.asarray(y, float)
    return float(np.nanmean((p - y) ** 2))


def calibration_slope(p, y):
    """Slope of a linear regression of the outcome on the price (1 = calibrated, < 1 = prices too extreme)."""
    t = pd.DataFrame({"p": p, "y": y}).dropna()
    return float(np.polyfit(t.p, t.y, 1)[0]) if t.p.nunique() > 1 else np.nan


# ----------------------------------------------------------------------------- encompassing (M5)
def _ols_hc3(y, X):
    import statsmodels.api as sm
    return sm.OLS(y, X).fit(cov_type="HC3")


def fair_shiller(g, g_crowd, g_alt, firm):
    """Pooled Fair-Shiller regression with firm intercepts and HC3 standard errors:
    g = a_firm + b_c * g_crowd + b_a * g_alt + u, all in log growth over the last reported value.
    b_c != 0: the crowd has information beyond the alt-data nowcast (and vice versa). Descriptive only
    with a handful of firms (plan F8). NaN if there are fewer than 3 residual degrees of freedom."""
    t = pd.DataFrame({"g": g, "c": g_crowd, "a": g_alt, "f": firm}).dropna()
    X = pd.concat([t[["c", "a"]], pd.get_dummies(t.f, dtype=float)], axis=1)
    nan = dict(b_crowd=np.nan, se_crowd=np.nan, p_crowd=np.nan, b_alt=np.nan, se_alt=np.nan, p_alt=np.nan, r2=np.nan, n=len(t))
    if len(t) - X.shape[1] < 3:
        return nan
    r = _ols_hc3(t.g, X)
    return dict(b_crowd=r.params["c"], se_crowd=r.bse["c"], p_crowd=r.pvalues["c"], b_alt=r.params["a"], se_alt=r.bse["a"],
                p_alt=r.pvalues["a"], r2=r.rsquared, n=len(t))


def chong_hendry(ln_a, ln_f_crowd, ln_f_alt):
    """Chong-Hendry form: (ln A - ln F_alt) = lambda * (ln F_crowd - ln F_alt) + u, no intercept, HC3.
    lambda is the weight on the crowd in the best log-linear combination (1 = crowd only, 0 = nowcast only)."""
    t = pd.DataFrame({"y": np.asarray(ln_a, float) - np.asarray(ln_f_alt, float),
                      "x": np.asarray(ln_f_crowd, float) - np.asarray(ln_f_alt, float)}).dropna()
    if len(t) < 4:
        return dict(lambda_crowd=np.nan, se=np.nan, p_vs_0=np.nan, p_vs_1=np.nan, n=len(t))
    r = _ols_hc3(t.y, t[["x"]])
    lam, se = r.params["x"], r.bse["x"]
    return dict(lambda_crowd=lam, se=se, p_vs_0=float(r.pvalues["x"]), p_vs_1=float(2 * stats.norm.sf(abs((lam - 1) / se))), n=len(t))


# ----------------------------------------------------------------------------- M6b (secondary analyses, plan section 9)
def calibration_summary(pit):
    """PIT calibration of a group of events in three numbers: mean PIT (0.5 if unbiased), share of PITs in
    [0.25, 0.75] (0.5 if calibrated; above = intervals too wide), SD of z = Phi^-1(PIT) (1 if calibrated;
    above 1 = over-confident)."""
    p = np.asarray(pit, float)
    p = p[np.isfinite(p)]
    if len(p) == 0:
        return dict(n_pit=0, mean_pit=np.nan, cover50=np.nan, sd_z=np.nan)
    return dict(n_pit=len(p), mean_pit=float(p.mean()), cover50=float(((p >= 0.25) & (p <= 0.75)).mean()),
                sd_z=float(stats.norm.ppf(p).std(ddof=1)) if len(p) > 1 else np.nan)


def ratio_bootstrap(num, den, blocks, n=9999, seed=20598):
    """Block bootstrap of sum(num) / sum(den): whole blocks (weeks) are drawn with replacement. Same idea as
    `block_bootstrap`, but done on the block totals, so it is fast. Returns the n bootstrap ratios."""
    t = pd.DataFrame({"num": np.asarray(num, float), "den": np.asarray(den, float), "b": np.asarray(blocks)}).dropna()
    tot = t.groupby("b")[["num", "den"]].sum().values
    pick = np.random.default_rng(seed).integers(0, len(tot), (n, len(tot)))
    with np.errstate(invalid="ignore", divide="ignore"):
        return tot[pick, 0].sum(axis=1) / tot[pick, 1].sum(axis=1)


def share_closed(abs_err_start, abs_err_end):
    """Share of the starting error that is gone at the end: 1 - sum|e_end| / sum|e_start| (a ratio of sums,
    so events with a tiny starting error do not blow it up). 1 = all closed, 0 = none, negative = worse."""
    a, b = np.asarray(abs_err_start, float), np.asarray(abs_err_end, float)
    ok = np.isfinite(a) & np.isfinite(b)
    return float(1 - b[ok].sum() / a[ok].sum()) if ok.any() and a[ok].sum() > 0 else np.nan


HOURS = (24, 6, 1, 0)        # cut-offs in hours before the release; 0 = the last candle before the release


def final_hours(tickers, strikes, mult, candles_ev, release_ts, realized, percent):
    """M6b-2, one event. Two dicts, window "final" (cut-offs release - 24h, -6h, -1h, release) and window
    "placebo" (the same cut-offs 7 days earlier): the DKW implied median and its absolute error against the
    realised value at each cut-off, and the D21 quality flag at the -24h cut-off. Only candles ending at or
    before a cut-off are used, so with a correct release time no post-release trade enters."""
    from .density import density_rows
    rows = []
    for window, end in (("final", release_ts), ("placebo", release_ts - pd.Timedelta(days=7))):
        row = dict(window=window)
        for h in HOURS:
            r = density_rows(tickers, strikes, mult, candles_ev, end - pd.Timedelta(hours=h))
            row[f"median_m{h}h"] = r[0]["median"] if r else np.nan
            row[f"abs_err_m{h}h"] = abs(float(forecast_error(realized, row[f"median_m{h}h"], percent)))
            if h == HOURS[0]:
                row["quality_ok"] = bool(r and r[0]["quality_ok"])
        rows.append(row)
    return rows


def r2(y, X, adjusted=False):
    """R-squared of an OLS regression of y on the columns of X plus a constant."""
    y, X = np.asarray(y, float), np.column_stack([np.ones(len(y)), np.asarray(X, float).reshape(len(y), -1)])
    resid = y - X @ np.linalg.lstsq(X, y, rcond=None)[0]
    out = 1 - (resid @ resid) / ((y - y.mean()) @ (y - y.mean()))
    return float(1 - (1 - out) * (len(y) - 1) / (len(y) - X.shape[1]) if adjusted else out)


def incremental_r2(y, base, add):
    """R2(y on base and add) - R2(y on base): what `add` explains beyond `base`. Never negative in sample."""
    return r2(y, np.column_stack([base, add])) - r2(y, base)


def incremental_r2_perm_p(y, base, add, strata=None, n=9999, seed=20598):
    """Permutation p-value of the incremental R2: `add` is shuffled across events (within `strata`, the week,
    if given) and the increment recomputed; p = share of shuffles with an increment at least as large."""
    y, base, add = np.asarray(y, float), np.asarray(base, float), np.asarray(add, float)
    codes = np.zeros(len(y), int) if strata is None else pd.factorize(strata)[0]
    order = np.argsort(codes, kind="stable")
    actual, rng, hits = incremental_r2(y, base, add), np.random.default_rng(seed), 0
    for _ in range(n):
        shuffled = np.empty(len(y))
        shuffled[order] = add[np.lexsort((rng.random(len(y)), codes))]       # random order inside each stratum
        hits += incremental_r2(y, base, shuffled) >= actual - 1e-12
    return (1 + hits) / (n + 1)
