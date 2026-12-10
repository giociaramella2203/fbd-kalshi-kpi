"""Alt-data nowcasts in real time (methodology Step 5).

Every function takes the snapshot time `as_of` and uses only data that existed then:
  Coinbase Exchange daily candles: days that ended before the snapshot's UTC date;
  NYC TLC monthly trip counts:     month m only from the end of month m+2 (conservative publication rule);
  reported KPIs:                   only values whose release_ts is before the snapshot.
The nowcast is always  signal of the quarter x mean(reported / signal) over the previous quarters,
so the coverage ratio is estimated on past quarters only.

Why a city signal for a company-wide number (design note added 10 Dec 2026; documentation only, no function changed):
  - The TARGET is forced. Kalshi settles on the figure the company reports: Uber "Trips" are worldwide and include
    Delivery; Lyft "Rides" are mostly US and Canada and include bikes and scooters. A city-level forecast could not be
    compared with the crowd, so every nowcast here predicts the reported company total.
  - The INPUT is forced. The question of M5 is whether FREE data beat the crowd. NYC TLC is the only free source found
    that splits trips by company every month (license numbers HV0003 Uber, HV0005 Lyft). Chicago publishes every
    rideshare trip but without the company; Massachusetts and California publish by-company figures only yearly and
    with long delays (checked 10 Dec 2026, docs/decisions.md).
  - The METHOD is the standard alt-data one: a sample that moves with the whole (cf. Froot, Kang, Ozik & Sadka 2017).
    The city gives the movement; the ratio reported / signal, estimated on past quarters only, gives the level. It
    assumes the city's share of the company total is stable from quarter to quarter.
  - That assumption is exactly what fails for Uber and Lyft. NYC is about 7% of Lyft's rides and a smaller share of
    Uber's global trips, and the share drifts (other regions and Delivery grow faster; NYC-specific rules such as
    congestion pricing). Coinbase is the contrast: the public exchange data cover about 90% of reported volume.
    Results and the comparison with a random walk are in tools/run_m5.py and reports/tables/m5_summary.csv.
"""
import numpy as np
import pandas as pd


def quarter(period):
    """'2026Q1' -> pandas Period."""
    return pd.Period(period, freq="Q")


# ----------------------------------------------------------------------------- Coinbase
def coinbase_quarterly(daily, as_of):
    """USD spot notional per calendar quarter from the daily candles (date, usd_vol_approx), using only
    days strictly before the UTC date of `as_of` (a daily candle is complete at midnight UTC).
    Returns a frame indexed by quarter (Period): signal, n_days, complete (all days of the quarter seen)."""
    d = pd.to_datetime(daily.date)
    cut = pd.Timestamp(as_of).tz_convert("UTC").tz_localize(None).normalize()
    x = daily[d < cut]
    g = x.groupby(pd.PeriodIndex(d[d < cut], freq="Q")).agg(signal=("usd_vol_approx", "sum"), n_days=("date", "nunique"))
    g["complete"] = [n == (q.end_time.normalize() - q.start_time).days + 1 for q, n in zip(g.index, g.n_days)]
    return g


# ----------------------------------------------------------------------------- TLC
def tlc_available(monthly, as_of):
    """Months whose data were public at `as_of`: month m is available from the end of month m+2
    (e.g. January from 31 March). `monthly`: month ('YYYY-MM'), trips. Returns the rows that qualify."""
    m = pd.PeriodIndex(monthly.month, freq="M")
    public = (m + 2).end_time.tz_localize("UTC")
    return monthly[public <= pd.Timestamp(as_of)]


def tlc_quarter_signal(monthly, q, positions):
    """Sum of trips over the given month positions (0, 1, 2) of quarter q; NaN if any is missing."""
    s = monthly.set_index(pd.PeriodIndex(monthly.month, freq="M")).trips
    months = [q.asfreq("M", "start") + i for i in positions]
    return float(s.reindex(months).sum()) if all(mm in s.index for mm in months) else np.nan


def tlc_months_known(monthly_available, q):
    """Positions (0..2) of the months of quarter q that are in `monthly_available`."""
    have = set(pd.PeriodIndex(monthly_available.month, freq="M"))
    return [i for i in range(3) if q.asfreq("M", "start") + i in have]


# ----------------------------------------------------------------------------- generic ratio nowcast
def ratio_nowcast(signal_now, prior_signal, prior_reported, window=4, min_quarters=2):
    """reported = signal x coverage ratio. The ratio is the mean of reported / signal over the last
    `window` previous quarters that have both (indexed by quarter). Returns (nowcast, ratio, n_used);
    NaN if fewer than `min_quarters` past quarters are available."""
    r = (prior_reported / prior_signal).replace([np.inf, -np.inf], np.nan).dropna().sort_index().iloc[-window:]
    if len(r) < min_quarters or not np.isfinite(signal_now):
        return np.nan, np.nan, len(r)
    return float(signal_now * r.mean()), float(r.mean()), len(r)


def reported_before(reported, as_of, q):
    """Reported values of quarters before q that were released before `as_of` (Series indexed by quarter)."""
    r = reported[(reported.release_ts < as_of) & (reported.q < q)]
    return r.drop_duplicates("q", keep="last").set_index("q").value
