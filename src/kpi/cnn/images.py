"""Belief-path images for the CNN (methodology Step 8a-8b, plan 3a and F5).

One ladder event becomes a float32 image [3, 16, 30] that has no units:
  columns  30 equal slices of the market's life, from its opening to the label SNAPSHOT (not calendar days);
  rows     16 outcome levels z = -3 ... +3, level = m + z * s, with m and s the crowd's implied median and SD
           at the snapshot (information available before the outcome);
  channel 0  Pr(outcome > level) at the end of the slice, from the repaired ladder (density.survival_path);
  channel 1  log(1 + contracts traded in the slice), divided by the image's maximum, same value in every row;
  channel 2  staleness mask: 1 if the strike nearest to that level did not trade in the slice.
  Exploratory 5-channel variant (M8 step 3b, `quotes=True`) adds two more channels, the same value in every row:
  channel 3  mean bid-ask spread over the strikes (dollars), last quote of the slice, carried forward, 0 before the first quote;
  channel 4  open interest summed over the strikes, last value of the slice, carried forward, log(1 + x) / its maximum.
Slices before the first trade are 0 with mask 1; slices without a trade after it carry the last curve
forward with mask 1. Nothing after the snapshot is read.

Label: u = crowd CDF at the snapshot evaluated at the realised outcome (PIT), and its class
(0: u < 0.25, 1: 0.25 <= u <= 0.75, 2: u > 0.75).
"""
import numpy as np
import pandas as pd

from kpi import density as dn

K, T = 16, 30
MAX_MASS = 0.95          # plan F5: a distribution that has collapsed onto one bin is dropped


def slice_candles(candles_ev, start_ts, snap_ts, T=T):
    """Candles of one event aggregated into T equal slices of (start_ts, snap_ts]: per ticker and slice
    the last traded price and the summed volume, stamped with the END of the slice (column k = slice
    number 1..T). Candles after snap_ts are dropped."""
    c = candles_ev[(candles_ev.ts > start_ts) & (candles_ev.ts <= snap_ts)]
    span = (snap_ts - start_ts).total_seconds()
    k = np.ceil((c.ts - start_ts).dt.total_seconds() / span * T).clip(1, T).astype(int)
    g = (c.assign(k=k.values).sort_values("ts").groupby(["ticker", "k"], as_index=False)
         .agg(price_last=("price_last", "last"), volume=("volume", "sum")))          # "last" skips hours without a trade
    g = g[g.price_last.notna()]                                                    # a slice without a trade is not a row
    g["ts"] = [snap_ts if i == T else start_ts + pd.Timedelta(seconds=span * i / T) for i in g.k]
    return g


def quote_channels(candles_ev, start_ts, snap_ts, T=T):
    """float32 [2, T]: mean bid-ask spread and log open interest per slice (see the module docstring).
    `candles_ev` needs ticker, ts, yes_bid, yes_ask, open_interest. Candles after snap_ts are not read."""
    c = candles_ev[(candles_ev.ts > start_ts) & (candles_ev.ts <= snap_ts)].sort_values("ts")
    k = np.ceil((c.ts - start_ts).dt.total_seconds() / (snap_ts - start_ts).total_seconds() * T).clip(1, T).astype(int)
    c = c.assign(k=k.values, spread=(c.yes_ask - c.yes_bid).where(c.yes_ask >= c.yes_bid))

    def per_slice(col, how):
        x = c.dropna(subset=[col]).groupby(["ticker", "k"])[col].last().unstack("k").reindex(columns=range(1, T + 1))
        x = x.ffill(axis=1)                                                # each strike keeps its last value
        return (getattr(x, how)(axis=0) if len(x) else pd.Series(0.0, index=range(1, T + 1))).fillna(0.0).values

    out = np.zeros((2, T), np.float32)
    out[0] = per_slice("spread", "mean")
    oi = np.log1p(per_slice("open_interest", "sum"))
    out[1] = oi / oi.max() if oi.max() > 0 else oi
    return out


def _columns(path, start_ts, snap_ts, T):
    """Slice number (0..T-1) of every row of a sliced path."""
    frac = (path.ts - start_ts).dt.total_seconds() / (snap_ts - start_ts).total_seconds()
    return (np.rint(frac * T).astype(int) - 1).clip(0, T - 1).values


def build_image(path, m, s, start_ts, snap_ts, K=K, T=T):
    """float32 [3, K, T] from a survival path built on sliced candles (see the module docstring)."""
    img = np.zeros((3, K, T), np.float32)
    img[2] = 1.0
    levels = m + np.linspace(-3, 3, K) * s
    col = _columns(path, start_ts, snap_ts, T)
    volume, curve = np.zeros(T), None
    for k in range(T):
        g = path[col == k]
        if len(g):
            x = g.strike.values
            curve = np.interp(levels, x, g.s.values)                       # flat outside the ladder
            nearest = np.abs(levels[:, None] - x[None, :]).argmin(axis=1)
            img[2, :, k] = g.stale.values[nearest]
            volume[k] = g.volume.sum()
        if curve is not None:
            img[0, :, k] = curve
    if volume.max() > 0:
        img[1] = (np.log1p(volume) / np.log1p(volume.max()))[None, :]
    return img


def realized_bracket(markets_ev):
    """(lo, hi) bracket of the outcome from the strikes' yes / no results; (nan, nan) if they are missing
    or contradict each other. Open ends are -inf / +inf."""
    kind, lo, flip = dn._ladder(markets_ev)
    m = markets_ev.set_index("ticker")
    if kind == "bucket":
        yes = m[m.result == "yes"]
        if len(yes) != 1:
            return np.nan, np.nan
        f, c = pd.to_numeric(yes.floor_strike, errors="coerce").iloc[0], pd.to_numeric(yes.cap_strike, errors="coerce").iloc[0]
        return (-np.inf if pd.isna(f) else float(f)), (np.inf if pd.isna(c) else float(c))
    known = m.result.isin(["yes", "no"]) & lo.notna()
    above = (m.result == "yes") ^ flip                                     # the outcome is above this strike
    low = lo[known & above].max() if (known & above).any() else -np.inf
    high = lo[known & ~above].min() if (known & ~above).any() else np.inf
    return (float(low), float(high)) if known.any() and low <= high else (np.nan, np.nan)


def pit_label(path, value=np.nan, lo=-np.inf, hi=np.inf):
    """(u, u_lo, u_hi, label). u = crowd CDF at the realised value if it is known and inside [lo, hi],
    otherwise the midpoint of the CDF over the realised bracket."""
    def F(v):
        return 0.0 if v == -np.inf else 1.0 if v == np.inf else float(dn.cdf_at(path, v))
    u_lo, u_hi = F(lo), F(hi)
    u = F(value) if np.isfinite(value) and lo <= value <= hi else (u_lo + u_hi) / 2
    return u, u_lo, u_hi, int(u >= 0.25) + int(u > 0.75)


def path_features(path, m, s, start_ts, snap_ts, T=T):
    """Hand-crafted summary of the belief path for the baselines (Step 8e), all unit-free:
    change of the implied median over the second half and over the last fifth of the life (in final SDs),
    log change of the implied SD over the same spans, final skewness and its change, share of the volume in
    the last fifth, share of strikes stale in the last slice, share of slices with a trade, tail masses."""
    col = _columns(path, start_ts, snap_ts, T)

    def at(k):                                                              # moments of the last curve at or before slice k
        g = path[col <= k]
        g = g[g.ts == g.ts.max()] if len(g) else g
        return dn.moments(*dn.bins(g.strike.values, g.s.values)) if len(g) >= 2 else dict(median=np.nan, sd=np.nan, skew=np.nan)

    end, half, late = at(T - 1), at(T // 2 - 1), at(T - T // 5 - 1)
    vol = np.bincount(col, weights=path.volume.values, minlength=T)
    last = path[path.ts == path.ts.max()]
    def log_ratio(a, b):
        """ln(a / b), NaN unless both are positive. `moments` returns plain floats, and a plain float divided by
        0.0 raises ZeroDivisionError instead of giving inf (an earlier slice whose strikes all sit at 0 or 1 has sd = 0)."""
        return float(np.log(a / b)) if a > 0 and b > 0 else np.nan

    with np.errstate(divide="ignore", invalid="ignore"):
        return dict(d_median_half=(end["median"] - half["median"]) / s, d_median_late=(end["median"] - late["median"]) / s,
                    d_logsd_half=log_ratio(end["sd"], half["sd"]), d_logsd_late=log_ratio(end["sd"], late["sd"]),
                    skew=end["skew"], d_skew_half=end["skew"] - half["skew"],
                    vol_share_late=vol[T - T // 5:].sum() / vol.sum() if vol.sum() > 0 else 0.0,
                    stale_share_last=float(last.stale.mean()), cols_valid_share=len(np.unique(col)) / T,
                    tail_low=float(1 - last.s.max()), tail_high=float(last.s.min()))


def event_image(markets_ev, candles_ev, start_ts, snap_ts, value=np.nan, bracket=None, K=K, T=T, quotes=False):
    """Image, label and features of one event. Returns (image, info dict), or (None, reason) if the event
    cannot be used. `markets_ev`: ticker, strike_type, floor_strike, cap_strike (+ result if `bracket` is
    not given); `candles_ev`: ticker, ts (candle end, UTC), price_last, volume."""
    if not snap_ts > start_ts:
        return None, "snapshot_not_after_open"
    sliced = slice_candles(candles_ev, start_ts, snap_ts, T)
    path = dn.survival_path(markets_ev, sliced, snap_ts) if len(sliced) else sliced
    if path.empty:
        return None, "no_trade_before_snapshot"
    m, s = dn.snapshot_stats(path)
    if not (np.isfinite(m) and np.isfinite(s) and s > 0):
        return None, "fewer_than_2_strikes_or_no_spread"
    x, surv = dn._last(path)
    max_mass = float(np.max(dn.bins(x, surv)[1]))
    if max_mass > MAX_MASS:
        return None, "distribution_collapsed"
    lo, hi = bracket if bracket is not None else realized_bracket(markets_ev)
    if np.isnan(lo) or np.isnan(hi):
        return None, "no_outcome"
    u, u_lo, u_hi, label = pit_label(path, value, lo, hi)
    info = dict(m=m, s=s, n_strikes=len(x), n_cols_valid=int(path.ts.nunique()), max_mass=max_mass, u=u, u_lo=u_lo, u_hi=u_hi, label=label,
                lifetime_h=(snap_ts - start_ts).total_seconds() / 3600, **path_features(path, m, s, start_ts, snap_ts, T))
    img = build_image(path, m, s, start_ts, snap_ts, K, T)
    if quotes:                                                              # candles_ev must then carry yes_bid, yes_ask, open_interest
        img = np.concatenate([img, np.repeat(quote_channels(candles_ev, start_ts, snap_ts, T)[:, None, :], K, axis=1)])
    return img, info
