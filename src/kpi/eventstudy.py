"""Event study (methodology Step 6 and 7).

Abnormal returns: factor model estimated on trading days [-250, -30] before day 0 (one factor = market
model against SPY; three = Fama-French robustness). CAR = sum of abnormal returns over a window.
Inference for CAR-on-surprise regressions: week-clustered standard errors, a wild cluster bootstrap and a
permutation placebo. Everything is plain numpy so each step can be read and explained.
"""
import numpy as np
import pandas as pd
from scipy import stats


# ----------------------------------------------------------------------------- returns and CARs
def daily_returns(prices, market="SPY"):
    """Simple daily returns from adj_close, one column per ticker, on the market's trading dates.
    A price missing for one day is carried forward (a foreign holiday: zero return that day and the whole
    move on the next); longer gaps stay NaN."""
    wide = prices.pivot(index="date", columns="ticker", values="adj_close").sort_index()
    wide = wide[wide[market].notna()].ffill(limit=1)
    return wide.pct_change(fill_method=None)


def fit_model(ret, factors, day0, est=(-250, -30), min_days=100):
    """OLS of the stock return on the factor returns over trading days [day0-250, day0-30].
    `ret` (Series) and `factors` (DataFrame) share the same trading-date index.
    Returns dict(alpha, beta (array), resid_sd, n_est_days), or None if day 0 is not a trading day or
    fewer than `min_days` days are usable."""
    i = factors.index.get_indexer([pd.Timestamp(day0)])[0]
    if i < 0:
        return None
    rows = slice(max(0, i + est[0]), max(0, i + est[1] + 1))
    y, X = ret.iloc[rows].values, factors.iloc[rows].values
    ok = np.isfinite(y) & np.isfinite(X).all(axis=1)
    if ok.sum() < min_days:
        return None
    Xc = np.column_stack([np.ones(ok.sum()), X[ok]])
    coef = np.linalg.lstsq(Xc, y[ok], rcond=None)[0]
    resid = y[ok] - Xc @ coef
    return dict(alpha=coef[0], beta=coef[1:], resid_sd=resid.std(ddof=Xc.shape[1]), n_est_days=int(ok.sum()))


def car(ret, factors, model, day0, window):
    """Cumulative abnormal return over trading days [day0+a, day0+b] (both included).
    NaN if there is no model, the window runs off the data, or a return in it is missing."""
    i = factors.index.get_indexer([pd.Timestamp(day0)])[0]
    a, b = i + window[0], i + window[1]
    if model is None or i < 0 or a < 0 or b >= len(factors):
        return np.nan
    ar = ret.iloc[a:b + 1].values - model["alpha"] - factors.iloc[a:b + 1].values @ model["beta"]
    return float(ar.sum()) if np.isfinite(ar).all() else np.nan


def pit_surprise(pit, sign):
    """z = sign x Phi^-1(PIT): how far the realised KPI landed in the crowd's distribution, in normal
    units, positive = better news than expected. NaN when the KPI has no good-news sign (headcount, D13)."""
    return sign * stats.norm.ppf(pit)


# ----------------------------------------------------------------------------- tests on mean CARs
def car_tests(cars, dates):
    """Mean CAR with a plain t-test and a date-portfolio t-test (average the CARs that share a day 0,
    then test across dates, so that events on the same day count once)."""
    c = pd.DataFrame({"car": np.asarray(cars, float), "d": np.asarray(dates)}).dropna()
    port = c.groupby("d").car.mean()
    plain, by_date = stats.ttest_1samp(c.car, 0), stats.ttest_1samp(port, 0)
    return dict(n=len(c), mean=c.car.mean(), t_plain=plain.statistic, p_plain=plain.pvalue,
                n_dates=len(port), mean_date_portfolio=port.mean(), t_date=by_date.statistic, p_date=by_date.pvalue)


# ----------------------------------------------------------------------------- regressions with week clusters
def cluster_ols(y, X, groups):
    """OLS coefficients and cluster-robust standard errors (CR1, the Stata default).
    X must already contain the constant. Returns (coef, se)."""
    codes = pd.factorize(groups)[0]
    G, (n, k) = codes.max() + 1, X.shape
    XtX_inv = np.linalg.inv(X.T @ X)
    b = XtX_inv @ X.T @ y
    scores = np.zeros((G, k))
    np.add.at(scores, codes, X * (y - X @ b)[:, None])          # sum of x_i * residual_i within each cluster
    V = XtX_inv @ scores.T @ scores @ XtX_inv * G / (G - 1) * (n - 1) / (n - k)
    return b, np.sqrt(np.diag(V))


def wild_cluster_p(y, X, groups, j=1, n=9999, seed=20598):
    """Wild cluster bootstrap-t p-value for H0: coefficient j = 0 (Cameron, Gelbach & Miller 2008).
    The null is imposed: residuals of the regression without column j get one random sign per cluster,
    a new y is built, and the cluster t-statistic is recomputed; p = share of |t*| >= |t|."""
    codes = pd.factorize(groups)[0]
    b, se = cluster_ols(y, X, codes)
    Xr = np.delete(X, j, axis=1)
    fitted = Xr @ np.linalg.lstsq(Xr, y, rcond=None)[0]
    resid = y - fitted
    rng = np.random.default_rng(seed)
    t = np.empty(n)
    for i in range(n):
        signs = rng.choice([-1.0, 1.0], codes.max() + 1)[codes]
        bb, sb = cluster_ols(fitted + signs * resid, X, codes)
        t[i] = bb[j] / sb[j]
    return float((np.abs(t) >= abs(b[j] / se[j])).mean())


def permutation_p(y, X, strata=None, j=1, n=9999, seed=20598):
    """Placebo test: shuffle column j of X (the surprise) across events and re-estimate the coefficient;
    p = share of shuffles with |coef| >= the actual one. With `strata` (the week) the shuffle is within
    stratum only, which keeps week-level shocks in place; an event alone in its week then never moves."""
    codes = np.zeros(len(y), int) if strata is None else pd.factorize(strata)[0]
    base = np.argsort(codes, kind="stable")
    actual = abs(np.linalg.lstsq(X, y, rcond=None)[0][j])
    rng = np.random.default_rng(seed)
    Xp, hits = X.copy(), 0
    for _ in range(n):
        Xp[base, j] = X[np.lexsort((rng.random(len(y)), codes)), j]      # random order inside each stratum
        hits += abs(np.linalg.lstsq(Xp, y, rcond=None)[0][j]) >= actual - 1e-12
    return (1 + hits) / (n + 1)


def surprise_regression(df, y, x, controls=(), cluster="week", n=9999, seed=20598):
    """y = a + b*x + controls, clustered by `cluster`. Returns one dict: b, its cluster SE and p-value
    (t distribution with G-1 degrees of freedom), wild-bootstrap p, permutation p (within cluster and
    unrestricted), R2, the Spearman rank correlation of y and x, and the sample sizes. Rows with a missing value are dropped."""
    t = df[[y, x, *controls, cluster]].dropna()
    G = t[cluster].nunique()
    out = dict(y=y, x=x, controls="+".join(controls), n=len(t), n_clusters=G, beta=np.nan, se=np.nan, p_cluster=np.nan,
               p_wild=np.nan, p_perm_within_week=np.nan, p_perm_all=np.nan, r2=np.nan, n_in_weeks_with_2plus=0,
               spearman=float(stats.spearmanr(t[y], t[x]).statistic) if len(t) > 2 else np.nan)      # rank correlation: not driven by outliers
    if len(t) < 10 or G < 5:
        return out                                               # too small to say anything
    Y, X, g = t[y].values.astype(float), np.column_stack([np.ones(len(t)), t[[x, *controls]].values.astype(float)]), t[cluster].values
    b, se = cluster_ols(Y, X, g)
    resid = Y - X @ b
    out.update(beta=b[1], se=se[1], p_cluster=float(2 * stats.t.sf(abs(b[1] / se[1]), G - 1)),
               p_wild=wild_cluster_p(Y, X, g, n=n, seed=seed), p_perm_within_week=permutation_p(Y, X, g, n=n, seed=seed),
               p_perm_all=permutation_p(Y, X, None, n=n, seed=seed), r2=1 - resid.var() / Y.var(),
               n_in_weeks_with_2plus=int(t[cluster].map(t[cluster].value_counts()).ge(2).sum()))
    for c, bc, sc in zip(controls, b[2:], se[2:]):
        out[f"beta_{c}"], out[f"se_{c}"] = bc, sc
    return out


# ----------------------------------------------------------------------------- robustness (Step 7)
def twoway_cluster_se(y, X, g1, g2):
    """Two-way cluster-robust standard errors (Cameron, Gelbach & Miller 2011): the variance clustered by
    g1 plus the variance clustered by g2 minus the variance clustered by their intersection.
    Returns (coef, se); se is NaN where the combination is negative."""
    both = pd.factorize(pd.Series(g1).astype(str) + "|" + pd.Series(g2).astype(str))[0]
    b, s1 = cluster_ols(y, X, g1)
    s2, s12 = cluster_ols(y, X, g2)[1], cluster_ols(y, X, both)[1]
    return b, np.sqrt(np.where(s1**2 + s2**2 - s12**2 > 0, s1**2 + s2**2 - s12**2, np.nan))


def bmp_test(scar, r_bar=0.0):
    """Boehmer-Musumeci-Poulsen test of mean CAR = 0 on standardised CARs (CAR / its own standard
    deviation), which is robust to the variance rising on the event day. With r_bar, the average
    correlation between the events' abnormal returns, it becomes the Kolari-Pynnonen (2010) adjusted
    test: t_adj = t_BMP x sqrt((1 - r_bar) / (1 + (n - 1) r_bar)). Returns dict(n, t_bmp, p_bmp, t_kp, p_kp)."""
    s = np.asarray(scar, float)
    s = s[np.isfinite(s)]
    n = len(s)
    t_bmp = s.mean() / (s.std(ddof=1) / np.sqrt(n))
    t_kp = t_bmp * np.sqrt((1 - r_bar) / (1 + (n - 1) * r_bar))
    p = lambda t: float(2 * stats.t.sf(abs(t), n - 1))
    return dict(n=n, t_bmp=t_bmp, p_bmp=p(t_bmp), r_bar=r_bar, t_kp=t_kp, p_kp=p(t_kp))


# ----------------------------------------------------------------------------- trading rule (Step 7)
def corwin_schultz(high, low, close=None):
    """Corwin-Schultz (2012) bid-ask spread from daily highs and lows, as a fraction of the price (formula checked
    against the paper on 16 Nov 2026).
    Idea: the high-low range of one day contains the spread once and one day of volatility; the range over two days
    contains the spread once and two days of volatility, so the two can be separated. Returns the mean of the two-day
    estimates, negative ones set to zero.
    With `close` (the same days' closing prices) the overnight-gap adjustment of the paper is applied to the SECOND day of every
    two-day pair, against the previous day's raw close: if the second day's low is above the previous close, its high and low
    are both lowered by the gap; if its high is below the previous close, both are raised by it. An overnight move is then not
    mistaken for spread. The first day of the pair is not adjusted (each pair is adjusted on its own)."""
    h, l = np.asarray(high, float), np.asarray(low, float)
    h1, l1, h2, l2 = h[:-1], l[:-1], h[1:].copy(), l[1:].copy()
    if close is not None:
        c = np.asarray(close, float)[:-1]
        up, down = l2 - c, c - h2                # up > 0: the day stayed above the previous close; down > 0: below it
        shift = np.where(up > 0, -up, np.where(down > 0, down, 0.0))
        h2, l2 = h2 + shift, l2 + shift
    beta = np.log(h1 / l1)**2 + np.log(h2 / l2)**2
    gamma = np.log(np.maximum(h1, h2) / np.minimum(l1, l2))**2
    k = 3 - 2 * np.sqrt(2)
    a = (np.sqrt(2 * beta) - np.sqrt(beta)) / k - np.sqrt(gamma / k)
    return float(np.nanmean(np.maximum(2 * (np.exp(a) - 1) / (1 + np.exp(a)), 0)))


def one_trade_per_firm_day(t, volume):
    """Keep one row per (stock_ticker, day0): the one with the largest `volume` (M7 and M7b: the event with the largest
    Kalshi volume gives the signal)."""
    return t.assign(kalshi_volume=volume).sort_values("kalshi_volume").drop_duplicates(["stock_ticker", "day0"], keep="last")


def gap_signal(crowd, consensus, sign, percent):
    """M7b signal (docs/preregistration_18nov_gaprule.md): good-news sign x (ln crowd - ln consensus) for level KPIs,
    good-news sign x (crowd - consensus) / 100 for percent KPIs. NaN if a level is not positive."""
    from kpi.evaluation import forecast_error
    pct = np.asarray(percent, bool)
    return np.asarray(sign, float) * forecast_error(crowd, consensus, pct) / np.where(pct, 100.0, 1.0)


def rule_trades(t, events, prices):
    """The M7 trades. `t`: one row per trade with event_ticker, stock_ticker, day0, week, day0_confident, beta and `signal`
    (position = sign of the signal). Enter at the close of the T-1 snapshot day, exit at the close of day +1; hedged =
    stock minus beta x SPY (no alpha); cost = one Corwin-Schultz spread over the 20 days to entry, overnight-gap adjusted."""
    ret = daily_returns(prices)
    spy = ret[["SPY"]]
    high, low, close = (prices.pivot(index="date", columns="ticker", values=v).reindex(ret.index) for v in ("high", "low", "close"))
    ev = events.set_index("event_ticker") if "event_ticker" in events else events
    rows = []
    for e in t.itertuples():
        snap_day = ev.snap_headline_ts[e.event_ticker].tz_convert("America/New_York").tz_localize(None).normalize()
        i0, entry = ret.index.get_indexer([e.day0])[0], ret.index.get_indexer([snap_day])[0]
        assert 0 <= entry < i0, e.event_ticker                               # the signal is known before day 0
        hedge = dict(alpha=0.0, beta=np.array([e.beta]))
        hedged = car(ret[e.stock_ticker], spy, hedge, e.day0, (entry + 1 - i0, 1))
        h, l, c = (x[e.stock_ticker].iloc[entry - 19:entry + 1] for x in (high, low, close))
        rows.append(dict(event_ticker=e.event_ticker, stock_ticker=e.stock_ticker, day0=e.day0, week=e.week, entry_day=ret.index[entry],
                         holding_days=f"[{entry + 1 - i0},+1]", day0_confident=e.day0_confident, signal=e.signal, position=np.sign(e.signal),
                         hedged=hedged, cost=corwin_schultz(h, l, c)))
    trades = pd.DataFrame(rows)
    trades["gross"] = trades.position * trades.hedged
    trades["net"] = trades.gross - trades.cost
    return trades


def kp_average_correlation(resid, day_pos):
    """Average cross-event correlation r_bar for the Kolari-Pynnonen adjustment of the BMP test, for CARs over [0,+1].
    `resid`: DataFrame with one column per event (estimation-window residuals, signed like the CARs, NaN elsewhere);
    `day_pos`: the trading-day position of each event's day 0, in the column order. Pairs on the SAME day 0 count with
    weight 1 (identical windows); pairs whose day 0 is one trading day apart overlap on one of the two days of the
    window, so their covariance is half as large and they count with weight 0.5; all other pairs count 0. The sum is
    divided by all n(n-1)/2 pairs. Returns dict(r_bar, pairs_same_day, pairs_adjacent_day, corr_same_day, corr_adjacent_day)."""
    c = resid.corr(min_periods=30).values
    pos = np.asarray(day_pos)
    gap = np.abs(pos[:, None] - pos[None, :])
    upper = np.triu(np.ones(c.shape, bool), 1)
    same, adj = (gap == 0) & upper & np.isfinite(c), (gap == 1) & upper & np.isfinite(c)
    n = len(pos)
    total = c[same].sum() + 0.5 * c[adj].sum()
    return dict(r_bar=float(total / (n * (n - 1) / 2)), pairs_same_day=int(same.sum()), pairs_adjacent_day=int(adj.sum()),
                corr_same_day=float(c[same].mean()) if same.any() else np.nan, corr_adjacent_day=float(c[adj].mean()) if adj.any() else np.nan)


def rule_report(trades, n=9999, seed=20598):
    """Report for a long/short rule. `trades` has one row per trade: position (+1 / -1), hedged (the
    hedged stock return over the holding period, before the position sign), cost (full spread), week.
    Hit rate with a Clopper-Pearson interval, mean gross and net return with week-block bootstrap
    intervals, and the percentile of the actual mean among placebos with the positions shuffled."""
    from kpi.evaluation import block_bootstrap
    t = trades.dropna(subset=["position", "hedged", "cost"]).copy()
    t["gross"] = t.position * t.hedged
    t["net"] = t.gross - t.cost
    wins = int((t.gross > 0).sum())
    hit = stats.binomtest(wins, len(t)).proportion_ci(0.95, method="exact")
    boot = block_bootstrap(t, "week", lambda x: [x.gross.mean(), x.net.mean()], n=n, seed=seed)
    (g_lo, n_lo), (g_hi, n_hi) = np.percentile(boot, [2.5, 97.5], axis=0)
    rng = np.random.default_rng(seed)
    placebo = np.array([(rng.permutation(t.position.values) * t.hedged.values).mean() for _ in range(n)])
    return dict(n_trades=len(t), n_weeks=t.week.nunique(), share_long=(t.position > 0).mean(), hit_rate=wins / len(t),
                hit_ci_low=hit.low, hit_ci_high=hit.high, mean_gross=t.gross.mean(), gross_ci_low=g_lo, gross_ci_high=g_hi,
                mean_cost=t.cost.mean(), mean_net=t.net.mean(), net_ci_low=n_lo, net_ci_high=n_hi,
                placebo_percentile=float(100 * (placebo < t.gross.mean()).mean()))
