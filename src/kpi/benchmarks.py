"""Mechanical benchmark forecasts built in real time from the KPI history (methodology Step 3, D10).

A benchmark for an event may only use past values of the same firm and KPI that were RELEASED before
the snapshot (`release_ts < snapshot_ts`); a value without a release time is never used.
  rw        random walk: the previous period's value, A(t-1)
  seasonal  seasonal growth: A(t-4) * A(t-1) / A(t-5)  (same quarter last year times trailing yearly growth)
Guidance is not built: there is no guidance data in kpi_history yet (TODO, plan F7).
"""
import numpy as np
import pandas as pd


def _q(key):
    """Period key in quarters as an integer (2026.25 -> 8105), so that t-1 is exactly q-1.
    Fiscal years (key x.99) are spaced 4 quarters apart."""
    return int(round(key * 4)) if abs(key - round(key * 4) / 4) < 1e-9 else int(round((key - 0.99) * 4)) + 3


def prior_values(hist, stock_ticker, kpi, period_key, snapshot_ts):
    """Past values known at the snapshot: frame indexed by integer quarter with value, release_ts."""
    h = hist[(hist.stock_ticker == stock_ticker) & (hist.kpi == kpi) & (hist.period_key < period_key)
             & hist.release_ts.notna() & (hist.release_ts < snapshot_ts) & hist.value.notna()]
    return h.assign(q=h.period_key.map(_q)).drop_duplicates("q").set_index("q")[["value", "release_ts"]]


def random_walk(prior, q, step=1):
    """(forecast, info_ts): the value `step` quarters back; (nan, NaT) if it is not known."""
    if q - step not in prior.index:
        return np.nan, pd.NaT
    r = prior.loc[q - step]
    return float(r.value), r.release_ts


def seasonal_growth(prior, q):
    """(forecast, info_ts): A(t-4) * A(t-1) / A(t-5); needs all three and A(t-5) != 0."""
    need = [q - 1, q - 4, q - 5]
    if not all(k in prior.index for k in need) or prior.loc[q - 5, "value"] == 0:
        return np.nan, pd.NaT
    a1, a4, a5 = (float(prior.loc[k, "value"]) for k in need)
    return a4 * a1 / a5, prior.loc[need, "release_ts"].max()


def naive_scale(prior, percent=False):
    """MASE-style scale: mean absolute one-period change in the firm's own past values (log change for
    level KPIs, change in points for percent KPIs), from consecutive periods known at the snapshot.
    NaN with fewer than 2 such changes."""
    v = prior.value.sort_index()
    consecutive = np.diff(v.index.values) == 1
    a, b = v.values[1:][consecutive], v.values[:-1][consecutive]
    if not percent:
        ok = (a > 0) & (b > 0)
        ch = np.abs(np.log(a[ok] / b[ok]))
    else:
        ch = np.abs(a - b)
    return float(ch.mean()) if len(ch) >= 2 else np.nan


def build_benchmarks(events, hist, snapshots):
    """One row per event x snapshot x benchmark that can be computed.
    `snapshots`: frame with event_ticker, snapshot, snapshot_ts. Columns: event_ticker, snapshot,
    forecaster, point, info_ts, n_prior (periods known at the snapshot), naive_scale."""
    ev = events.set_index("event_ticker")
    rows = []
    for s in snapshots.itertuples():
        e = ev.loc[s.event_ticker]
        if not isinstance(e.fiscal_period, str) or pd.isna(s.snapshot_ts):
            continue
        from .events import period_key
        key = period_key(e.fiscal_period)
        prior = prior_values(hist, e.stock_ticker, e.kpi, key, s.snapshot_ts)
        q, step = _q(key), (4 if e.fiscal_period.startswith("FY") else 1)
        scale = naive_scale(prior, percent=e.unit == "percent")
        for name, (point, info_ts) in (("rw", random_walk(prior, q, step)), ("seasonal", seasonal_growth(prior, q))):
            if np.isfinite(point):
                assert info_ts < s.snapshot_ts, (s.event_ticker, name)   # no look-ahead, by construction
                rows.append(dict(event_ticker=s.event_ticker, snapshot=s.snapshot, forecaster=name, point=point,
                                 info_ts=info_ts, n_prior=len(prior), naive_scale=scale))
    return pd.DataFrame(rows)


def analyst_forecasts(consensus, events, snapshots):
    """Analyst consensus (data/reference/analyst_kpi_consensus.csv, built from the FactSet daily Estimate History by
    tools/build_analyst_consensus.py) as a forecaster. One row per consensus row with a mean x crowd snapshot of the same
    event; rows without a mean, and rows of events with no release date (`release_ts` missing), are ignored. `point` = mean x unit_multiplier.
    Look-ahead guard: the FactSet value is the last daily consensus strictly before the release DATE, so the function
    requires snapshot_date < the release's ET date (it raises otherwise). The FactSet date may equal the crowd snapshot's
    calendar date (both are "the day before the release"); no ordering against the crowd's 16:00 ET snapshot is required.
    `gap_days_vs_crowd` = crowd snapshot ET date - FactSet snapshot date (0 = the same day, > 0 = FactSet older).
    Columns as `build_benchmarks`, plus days_before_release, gap_days_vs_crowd, n_estimates, headline_sample;
    n_prior and naive_scale are NaN. info_ts = the start of the day after snapshot_date, UTC (nothing later is known)."""
    cols = ["event_ticker", "snapshot", "forecaster", "point", "info_ts", "n_prior", "naive_scale", "days_before_release",
            "gap_days_vs_crowd", "n_estimates", "headline_sample"]
    c = consensus.dropna(subset=["mean"])
    if c.empty:
        return pd.DataFrame(columns=cols)
    assert c.event_ticker.is_unique, "two consensus rows for one event"
    ev = events.set_index("event_ticker")
    et_date = lambda ts: pd.Timestamp(ts.tz_convert("America/New_York").date())
    rows = []
    for r in c.itertuples():
        e = ev.loc[r.event_ticker]                                   # KeyError = a consensus row for an unknown event
        if pd.isna(e.release_ts):
            continue                                                 # no release date in the event table: the guard cannot be checked, so the row is not used
        snap_date = pd.Timestamp(r.snapshot_date)
        days = (et_date(e.release_ts) - snap_date).days
        assert days >= 1, f"{r.event_ticker}: consensus snapshot {r.snapshot_date} is not strictly before the release date"
        mult = 1.0 if pd.isna(r.unit_multiplier) else float(r.unit_multiplier)
        for s in snapshots[snapshots.event_ticker == r.event_ticker].itertuples():
            rows.append(dict(event_ticker=r.event_ticker, snapshot=s.snapshot, forecaster="analysts", point=float(r.mean) * mult,
                             info_ts=(snap_date + pd.Timedelta(days=1)).tz_localize("UTC"), n_prior=np.nan, naive_scale=np.nan,
                             days_before_release=days, gap_days_vs_crowd=(et_date(s.snapshot_ts) - snap_date).days,
                             n_estimates=r.n_estimates, headline_sample=bool(getattr(r, "headline_sample", True))))
    return pd.DataFrame(rows, columns=cols)
