"""From a ladder of prices to an implied distribution (methodology Step 2, plan section 3 and 3a).

A ladder is a set of contracts on the same outcome. In an "above" ladder each price is a point of the
survival function, S(x_j) = Pr(outcome > x_j). In a "bucket" ladder each price is the probability of one
interval; we normalise the prices to sum to 1 and cumulate them, which gives the same kind of S.

Recipe (Diercks, Katz & Wright 2026 = "DKW"):
  1. price per strike = last trade at or before the snapshot, carried forward (`carry_forward`);
  2. survival points (`to_survival`);
  3. make S non-increasing, repairing outward from the mode (`repair_dkw`);
  4. bin masses = differences of S, tail bins one grid-width wide (`bins`);
  5. median by linear interpolation, mean / SD / skew from bin midpoints (`moments`).
Robustness: bid/ask midpoint when the spread is <= 10c (D9), isotonic repair, lognormal and skew-normal fits.

Nothing in this module reads a realised value, and no candle that ends after the snapshot is used.
A candle's `ts` is the END of its hour, so a candle with ts == snapshot only contains trades made up to
the snapshot and is used (same convention as events.candle_checks).
"""
import numpy as np
import pandas as pd
from scipy import optimize, stats
from sklearn.isotonic import IsotonicRegression

from .io import INTERIM, RAW, ROOT, read_candles

MAX_SPREAD = 0.10            # D9: midpoint only when ask - bid <= 10 cents
CLIP = (0.005, 0.995)        # plan F6: CDF values are clipped so PIT z-scores stay finite
QUANTILES = (0.05, 0.10, 0.25, 0.75, 0.90, 0.95)
METHODS = ("dkw", "dkw_mid", "isotonic", "parametric", "skewnormal")   # parametric = lognormal, or normal if strikes <= 0 (D21)
MIN_STRIKES, MAX_CENTRAL_STALE_H = 3, 72.0   # D21 quality filter for the main sample


# ----------------------------------------------------------------------------- 1. prices at a snapshot
def carry_forward(candles, as_of_ts, price_rule="last", max_spread=MAX_SPREAD):
    """Price of every ticker at `as_of_ts`. `candles`: ticker, ts (candle end, UTC), price_last (NaN in
    hours without a trade), and for the "mid" rule yes_bid / yes_ask.
    Returns a frame indexed by ticker: price, last_trade_ts, stale_hours (hours since the last TRADE;
    NaN if the ticker never traded), used_mid.
      price_rule="last": last traded price, carried forward (headline, DKW).
      price_rule="mid" : midpoint of the latest two-sided quote if its spread <= max_spread, else the
                         last trade (D9 robustness). Staleness is still measured from the last trade."""
    c = candles[candles.ts <= as_of_ts].sort_values("ts")
    tr = c[c.price_last.notna()].groupby("ticker").agg(price=("price_last", "last"), last_trade_ts=("ts", "last"))
    out = tr.reindex(sorted(c.ticker.unique()))
    out.index.name = "ticker"
    out["stale_hours"] = (as_of_ts - out.last_trade_ts).dt.total_seconds() / 3600
    out["used_mid"] = False
    if price_rule == "mid":
        q = c[c.yes_bid.notna() & c.yes_ask.notna()].groupby("ticker").agg(bid=("yes_bid", "last"), ask=("yes_ask", "last"))
        q = q[(q.ask - q.bid <= max_spread + 1e-9) & (q.ask >= q.bid)]
        mid = ((q.bid + q.ask) / 2).reindex(out.index)
        out["used_mid"] = mid.notna()
        out["price"] = mid.fillna(out.price)
    elif price_rule != "last":
        raise ValueError(price_rule)
    return out


# ----------------------------------------------------------------------------- 2. survival points
def to_survival(lo, prices, ladder_type="above"):
    """(x, s) with x increasing and s = Pr(outcome > x).
    "above":  lo = strikes, prices = Pr(outcome > strike). Strikes without a price are dropped.
    "bucket": lo = lower edge of each bucket (NaN for the bottom, open-ended bucket), prices = Pr(bucket).
              Prices are normalised to sum to 1 (an unpriced bucket counts as 0); x are the lower edges
              of all buckets but the bottom one and s the total mass at or above each edge."""
    lo, p = np.asarray(lo, float), np.asarray(prices, float)
    if ladder_type == "above":
        ok = np.isfinite(p) & np.isfinite(lo)
        o = np.argsort(lo[ok])
        return lo[ok][o], p[ok][o]
    if ladder_type != "bucket":
        raise ValueError(ladder_type)
    p = np.where(np.isfinite(p), p, 0.0)
    if p.sum() <= 0:
        return np.array([]), np.array([])
    lo = np.where(np.isfinite(lo), lo, -np.inf)
    o = np.argsort(lo)
    lo, mass = lo[o], p[o] / p.sum()
    s = mass[::-1].cumsum()[::-1]            # mass of this bucket and all higher ones
    keep = np.isfinite(lo)
    return lo[keep], np.clip(s[keep], 0.0, 1.0)


def _raw_mass(s):
    """Bin masses implied by survival points, tails included: len(s) + 1 numbers that sum to 1."""
    return -np.diff(np.concatenate([[1.0], s, [0.0]]))


def repair_dkw(x, s):
    """Make s non-increasing, working outward from the mode (DKW). The mode is the bin with the largest
    raw mass; the two strikes around it are kept, then moving left s may only rise and moving right it
    may only fall, so noisy tail prices cannot move the centre. Already-monotone input is returned unchanged."""
    s = np.clip(np.asarray(s, float), 0.0, 1.0)
    if len(s) < 2:
        return s
    k = int(np.argmax(_raw_mass(s)))         # mode bin lies between strikes k-1 and k
    out = s.copy()
    for i in range(k - 2, -1, -1):           # leftwards from the strike below the mode
        out[i] = max(out[i], out[i + 1])
    for i in range(max(k, 1), len(s)):       # rightwards from the strike above the mode
        out[i] = min(out[i], out[i - 1])
    return out


def repair_isotonic(x, s, w=None):
    """Alternative repair: weighted isotonic (non-increasing) regression of s on x."""
    s = np.clip(np.asarray(s, float), 0.0, 1.0)
    if len(s) < 2:
        return s
    return IsotonicRegression(increasing=False, y_min=0.0, y_max=1.0).fit(x, s, sample_weight=w).predict(x)


# ----------------------------------------------------------------------------- 3. bins and moments
def bins(x, s):
    """Bin edges and masses from monotone survival points. The two open tail bins are given the width
    of the neighbouring grid step (plan 6.3), so their midpoint is half a step beyond the last strike."""
    x, s = np.asarray(x, float), np.asarray(s, float)
    edges = np.concatenate([[x[0] - (x[1] - x[0])], x, [x[-1] + (x[-1] - x[-2])]])
    return edges, _raw_mass(s)


def quantile(edges, mass, q):
    """Quantile of the binned distribution, mass spread evenly inside each bin (linear interpolation of S)."""
    cum = np.concatenate([[0.0], np.cumsum(mass)])
    i = int(np.clip(np.searchsorted(cum, q, side="left") - 1, 0, len(mass) - 1))
    while i < len(mass) - 1 and mass[i] <= 0:  # skip empty bins
        i += 1
    if mass[i] <= 0:
        return float(edges[i])
    return float(edges[i] + (edges[i + 1] - edges[i]) * np.clip((q - cum[i]) / mass[i], 0.0, 1.0))


def moments(edges, mass):
    """median, mean, sd, skew, mode and quantiles. Mean / sd / skew use bin midpoints; the median and the
    quantiles interpolate linearly inside the bin, so the median only depends on the two central strikes."""
    edges, mass = np.asarray(edges, float), np.asarray(mass, float)
    mid = (edges[:-1] + edges[1:]) / 2
    mean = float((mass * mid).sum())
    var = float((mass * (mid - mean) ** 2).sum())
    sd = var ** 0.5
    out = dict(median=quantile(edges, mass, 0.5), mean=mean, sd=sd,
               skew=float((mass * (mid - mean) ** 3).sum() / sd ** 3) if sd > 0 else np.nan,
               mode=float(mid[int(np.argmax(mass))]))
    out.update({f"q{int(q * 100):02d}": quantile(edges, mass, q) for q in QUANTILES})
    return out


# ----------------------------------------------------------------------------- 4. parametric fits
def _sf(family, p):
    if family == "lognormal":
        return lambda x: stats.norm.sf((np.log(x) - p["mu"]) / p["sigma"])
    if family == "normal":
        return lambda x: stats.norm.sf(x, p["mu"], p["sigma"])
    return lambda x: stats.skewnorm.sf(x, p["a"], p["loc"], p["scale"])


def fit_parametric(x, s, family="lognormal", w=None):
    """Least-squares fit of a distribution's survival function to the points (x, s).
    lognormal -> {mu, sigma} (needs x > 0); normal -> {mu, sigma}; skewnormal -> {loc, scale, a}. Returns (params, rmse);
    (None, nan) if the fit cannot be done (too few points, non-positive strikes, no convergence)."""
    x, s = np.asarray(x, float), np.asarray(s, float)
    w = np.ones_like(s) if w is None else np.sqrt(np.asarray(w, float))
    span = max(x[-1] - x[0], 1e-12) if len(x) else 1.0
    centre = float(np.interp(0.5, s[::-1], x[::-1])) if len(x) > 1 and np.all(np.diff(s) <= 0) else float(np.median(x)) if len(x) else 0.0
    try:
        if family == "lognormal":
            if len(x) < 2 or x.min() <= 0 or centre <= 0:
                return None, np.nan
            names, x0 = ("mu", "sigma"), [np.log(centre), max(span / centre / 4, 1e-3)]
            lb, ub = [-np.inf, 1e-6], [np.inf, 10.0]
        elif family == "normal":
            if len(x) < 2:
                return None, np.nan
            names, x0 = ("mu", "sigma"), [centre, span / 4]
            lb, ub = [-np.inf, span * 1e-6], [np.inf, span * 100]
        elif family == "skewnormal":
            if len(x) < 3:
                return None, np.nan
            names, x0 = ("loc", "scale", "a"), [centre, span / 4, 0.0]
            lb, ub = [-np.inf, span * 1e-6, -20.0], [np.inf, span * 100, 20.0]
        else:
            raise ValueError(family)
        res = optimize.least_squares(lambda t: w * (_sf(family, dict(zip(names, t)))(x) - s), x0, bounds=(lb, ub))
    except (ValueError, FloatingPointError):
        if family not in ("lognormal", "normal", "skewnormal"):
            raise
        return None, np.nan
    p = dict(zip(names, map(float, res.x)))
    return p, float(np.sqrt(np.mean((_sf(family, p)(x) - s) ** 2)))


def parametric_moments(family, p):
    """Same keys as `moments`, from the fitted distribution."""
    if family == "lognormal":
        dist = stats.lognorm(p["sigma"], scale=np.exp(p["mu"]))
        mode = float(np.exp(p["mu"] - p["sigma"] ** 2))
    elif family == "normal":
        dist, mode = stats.norm(p["mu"], p["sigma"]), p["mu"]
    else:
        dist = stats.skewnorm(p["a"], p["loc"], p["scale"])
        mode = float(optimize.minimize_scalar(lambda v: -dist.pdf(v), bounds=(dist.ppf(0.01), dist.ppf(0.99)), method="bounded").x)
    out = dict(median=float(dist.median()), mean=float(dist.mean()), sd=float(dist.std()),
               skew=float(dist.stats(moments="s")), mode=mode)
    out.update({f"q{int(q * 100):02d}": float(dist.ppf(q)) for q in QUANTILES})
    return out


def cdf(x, s, fit=None, family="lognormal"):
    """Crowd CDF as a function: piecewise-linear between the strikes; outside the ladder the tail of the
    fitted distribution, rescaled to join the ladder at its end points (a linear tail one grid step wide
    if there is no fit). Values are clipped to [0.005, 0.995]."""
    x, F = np.asarray(x, float), 1.0 - np.asarray(s, float)
    edges, _ = bins(x, s)
    sf = _sf(family, fit) if fit else None

    def f(q):
        q = float(q)
        if q < x[0]:
            if sf and (family != "lognormal" or q > 0) and 1 - sf(x[0]) > 0:
                v = F[0] * (1 - sf(q)) / (1 - sf(x[0]))
            else:
                v = F[0] * np.clip((q - edges[0]) / (x[0] - edges[0]), 0, 1)
        elif q > x[-1]:
            if sf and sf(x[-1]) > 0:
                v = 1 - (1 - F[-1]) * sf(q) / sf(x[-1])
            else:
                v = F[-1] + (1 - F[-1]) * np.clip((q - x[-1]) / (edges[-1] - x[-1]), 0, 1)
        else:
            v = np.interp(q, x, F)
        return float(np.clip(v, *CLIP))
    return f


def recalibrate_le(p, theta):
    """Le's correction for the favourite-longshot bias: p* = p^theta / (p^theta + (1-p)^theta). Robustness only."""
    p = np.asarray(p, float)
    return p ** theta / (p ** theta + (1 - p) ** theta)


# ----------------------------------------------------------------------------- 5. interface 3a (belief path)
def _ladder(markets_ev):
    """(ladder_type, lower edge per ticker, flip per ticker). A "less than c" strike in an above ladder is
    flipped: S(c) = 1 - price."""
    m = markets_ev.set_index("ticker")
    floor, cap = pd.to_numeric(m.floor_strike, errors="coerce"), pd.to_numeric(m.cap_strike, errors="coerce")
    if (m.strike_type == "between").any():
        return "bucket", floor, pd.Series(False, index=m.index)   # bottom "less" bucket has floor NaN
    flip = m.strike_type == "less"
    return "above", floor.where(~flip, cap), flip


def survival_path(markets_ev, candles_ev, as_of_ts):
    """Repaired survival function of ONE event at every candle period up to `as_of_ts` (interface 3a).
    in : markets_ev (ticker, strike_type, floor_strike, cap_strike), candles_ev (ticker, ts, price_last, volume)
    out: one row per ts x strike, sorted: ts, strike, s (DKW-repaired, non-increasing in strike), stale
         (no trade at that strike in that period), stale_hours (since its last trade), volume.
    Strikes that have not traded yet at a ts are left out of that ts (buckets: counted as zero mass)."""
    kind, lo, flip = _ladder(markets_ev)
    tick = list(lo.index)
    c = candles_ev[(candles_ev.ts <= as_of_ts) & candles_ev.ticker.isin(tick)]
    cols = ["ts", "strike", "s", "stale", "stale_hours", "volume"]
    if c.empty:
        return pd.DataFrame(columns=cols)
    P = c.pivot_table(index="ts", columns="ticker", values="price_last", aggfunc="last", dropna=False).reindex(columns=tick)
    V = c.pivot_table(index="ts", columns="ticker", values="volume", aggfunc="sum").reindex(index=P.index, columns=tick).fillna(0.0)
    traded = P.notna()
    t_h = (P.index - P.index[0]).total_seconds().values[:, None] / 3600      # hours since the first candle
    last_h = pd.DataFrame(np.where(traded, t_h, np.nan)).ffill().values          # hour of each strike's last trade
    hours = t_h - last_h
    price = P.ffill().values
    price = np.where(flip.values[None, :], 1 - price, price)
    lo_v, out = lo.values, []
    for i, ts in enumerate(P.index):
        x, s = to_survival(lo_v, price[i], kind)
        if len(x) < 1:
            continue
        s = repair_dkw(x, s)
        if kind == "above":
            j = np.flatnonzero(np.isfinite(price[i]) & np.isfinite(lo_v))
            j = j[np.argsort(lo_v[j])]
        else:                                   # bucket k (lower edge x) carries the stale / volume info
            j = np.flatnonzero(np.isfinite(lo_v))
            j = j[np.argsort(lo_v[j])]
        out.append(pd.DataFrame({"ts": ts, "strike": x, "s": s, "stale": ~traded.values[i, j],
                                 "stale_hours": hours[i, j].astype("float32"), "volume": V.values[i, j]}))
    return pd.concat(out, ignore_index=True)[cols] if out else pd.DataFrame(columns=cols)


def _last(path):
    g = path[path.ts == path.ts.max()]
    return g.strike.values, g.s.values


def snapshot_stats(path):
    """(implied median, implied SD) at the last ts of a `survival_path`; (nan, nan) with fewer than 2 strikes."""
    x, s = _last(path)
    if len(x) < 2:
        return np.nan, np.nan
    m = moments(*bins(x, s))
    return m["median"], m["sd"]


def fit_main(x, s):
    """(family, params, rmse) of the main parametric fit: lognormal, or normal where a lognormal is
    impossible (strikes <= 0, e.g. growth rates) (D21). (None, None, nan) if neither can be fitted."""
    for family in ("lognormal", "normal"):
        fit, rmse = fit_parametric(x, s, family)
        if fit:
            return family, fit, rmse
    return None, None, np.nan


def cdf_at(path, value):
    """Crowd CDF at `value` from the last ts of a path (lognormal or normal tails), clipped."""
    x, s = _last(path)
    family, fit, _ = fit_main(x, s)
    return cdf(x, s, fit, family or "lognormal")(value)


# ----------------------------------------------------------------------------- 6. density table
def density_rows(tickers, strikes, mult, candles_ev, snap_ts):
    """All methods for one event at one snapshot: a list of dicts (plan 4.4), [] if fewer than 2 strikes
    have a price. `strikes * mult` are KPI units (mult = 1e6 / 1e9 for ladders quoted in millions / billions)."""
    x_all = pd.Series(np.asarray(strikes, float) * mult, index=tickers)
    cf = {r: carry_forward(candles_ev, snap_ts, r).reindex(tickers) for r in ("last", "mid")}
    rows = []
    for method in METHODS:
        c = cf["mid" if method == "dkw_mid" else "last"]
        x, raw = to_survival(x_all.values, c.price.values, "above")
        if len(x) < 2:
            return []
        used = c[c.price.notna()]
        base = dict(method=method, recalibrated=False, n_strikes_used=len(x),
                    median_stale_hours=float(used.stale_hours.median()), max_stale_hours=float(used.stale_hours.max()),
                    n_stale_24h=int((used.stale_hours > 24).sum()), fit_rmse=np.nan)
        if method in ("parametric", "skewnormal"):
            family, fit, rmse = fit_main(x, raw) if method == "parametric" else ("skewnormal", *fit_parametric(x, raw, "skewnormal"))
            s = repair_dkw(x, raw)
            mom = parametric_moments(family, fit) if fit else {k: np.nan for k in moments(*bins(x, s))}
            base.update(fit_rmse=rmse, n_violations=0)
        else:
            s = repair_isotonic(x, raw) if method == "isotonic" else repair_dkw(x, raw)
            mom = moments(*bins(x, s))
            base["n_violations"] = int((np.abs(s - np.clip(raw, 0, 1)) > 1e-12).sum())
        base.update(mom, tail_mass_low=float(1 - s[0]), tail_mass_high=float(s[-1]),
                    median_bracketed=bool(s[0] >= 0.5 >= s[-1]))
        rows.append(base)
    # written on every row of the event-snapshot: the parametric summary and the D21 quality inputs
    last = cf["last"][cf["last"].price.notna()]
    order = np.argsort(x_all[last.index].values)
    x, raw, stale = x_all[last.index].values[order], last.price.values[order], last.stale_hours.values[order]
    family, fit, _ = fit_main(x, raw)
    dkw = rows[0]
    i = int(np.searchsorted(x, dkw["median"], side="right")) - 1   # strikes i and i+1 bracket the median
    ok = dkw["median_bracketed"] and 0 <= i < len(x) - 1 and np.isfinite(stale[i:i + 2]).all()
    central = float(stale[i:i + 2].max()) if ok else np.nan
    quality = bool(dkw["n_strikes_used"] >= MIN_STRIKES and dkw["median_bracketed"] and central <= MAX_CENTRAL_STALE_H)
    for r in rows:
        r.update(fit_family=family, mu_log=fit["mu"] if family == "lognormal" else np.nan,
                 sigma_log=fit["sigma"] if family == "lognormal" else np.nan,
                 mu_norm=fit["mu"] if family == "normal" else np.nan, sigma_norm=fit["sigma"] if family == "normal" else np.nan,
                 central_stale_hours=central, quality_ok=quality)
    return rows


def snapshot_strikes(tickers, strikes, mult, candles_ev, snap_ts):
    """Per-strike view of one event at one snapshot (priced strikes only, sorted): ticker, strike (KPI
    units), price_last (carried forward), s_dkw (repaired), stale_hours. Used for the PIT and for the
    reliability diagram, where every strike is one binary forecast."""
    cf = carry_forward(candles_ev, snap_ts).reindex(tickers)
    t = pd.DataFrame({"ticker": list(tickers), "strike": np.asarray(strikes, float) * mult,
                      "price_last": cf.price.values, "stale_hours": cf.stale_hours.values})
    t = t[t.price_last.notna()].sort_values("strike").reset_index(drop=True)
    t["s_dkw"] = repair_dkw(t.strike.values, t.price_last.values)
    return t


def company_candles(tickers, raw=RAW / "kalshi" / "company"):
    """Hourly candles of the given tickers, read one part file at a time (empty part files are skipped)."""
    keep = set(tickers)
    parts = [c[c.ticker.isin(keep)] for c in (read_candles(p) for p in sorted(raw.glob("candles_part*.parquet")))]
    return pd.concat(parts, ignore_index=True)


def snap_t3(headline_ts, days):
    """16:00 ET three trading days before the release date = two sessions before the headline (T-1) snapshot (D21)."""
    if pd.isna(headline_ts):
        return pd.NaT
    d = pd.Timestamp(headline_ts.tz_convert("America/New_York").date())
    return (days[days.get_loc(d) - 2] + pd.Timedelta(hours=16)).tz_localize("America/New_York").tz_convert("UTC")


def build_density(events=None, candles=None, out=ROOT / "data" / "processed" / "density.parquet"):
    """density.parquet: one row per event x snapshot (T-1, T-3, T-7) x method for the company events that
    have a headline snapshot and are not `snap_excluded`. `quality_ok` marks the D21 main sample. Returns (table, skipped) where skipped lists the
    event-snapshots with fewer than 2 priced strikes. Also writes strikes_at_snapshot.parquet (one row per
    event x snapshot x priced strike; still no realised values)."""
    ev = pd.read_parquet(INTERIM / "events.parquet") if events is None else events
    ev = ev[~ev.snap_excluded & ev.snap_headline_ts.notna()]
    if candles is None:
        candles = company_candles([t for ts in ev.strike_tickers for t in ts])
    by_ticker = {k: g for k, g in candles.groupby("ticker")}
    from .events import trading_days
    days = trading_days()
    rows, skipped, strike_rows = [], [], []
    for e in ev.itertuples():
        c = pd.concat([by_ticker[t] for t in e.strike_tickers if t in by_ticker] or [candles.iloc[:0]])
        mult = e.strike_mult if np.isfinite(e.strike_mult) else 1.0
        # T-1 = D11 headline snapshot, T-3 = two sessions earlier, T-7 = headline minus 7 days
        for name, ts in (("T-1", e.snap_headline_ts), ("T-3", snap_t3(e.snap_headline_ts, days)), ("T-7", e.snap_7d_ts)):
            if pd.isna(ts):
                continue
            r = density_rows(list(e.strike_tickers), list(e.strikes), mult, c, ts)
            if not r:
                skipped.append((e.event_ticker, name))
            rows += [dict(event_ticker=e.event_ticker, snapshot=name, snapshot_ts=ts, **x) for x in r]
            if r:
                strike_rows.append(snapshot_strikes(list(e.strike_tickers), list(e.strikes), mult, c, ts)
                                   .assign(event_ticker=e.event_ticker, snapshot=name))
    t = pd.DataFrame(rows)
    first = ["event_ticker", "snapshot", "snapshot_ts", "method", "recalibrated", "median", "mean", "sd", "skew", "mode",
             "q05", "q10", "q25", "q75", "q90", "q95", "fit_family", "mu_log", "sigma_log", "mu_norm", "sigma_norm", "n_strikes_used", "n_violations",
             "median_stale_hours", "max_stale_hours", "n_stale_24h", "tail_mass_low", "tail_mass_high",
             "median_bracketed", "fit_rmse", "central_stale_hours", "quality_ok"]
    t = t[first].astype({"n_strikes_used": "int16", "n_violations": "int16", "n_stale_24h": "int16",
                         "median_stale_hours": "float32", "max_stale_hours": "float32"})
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        t.to_parquet(out, index=False)
        pd.concat(strike_rows, ignore_index=True).to_parquet(out.with_name("strikes_at_snapshot.parquet"), index=False)
    return t, skipped


if __name__ == "__main__":
    table, skipped = build_density()
    print(len(table), "rows,", table.event_ticker.nunique(), "events;", len(skipped), "event-snapshots skipped (< 2 priced strikes)")
