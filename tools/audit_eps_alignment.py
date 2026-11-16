"""Audit of the Yahoo EPS match used by run_m6.py (F10, M6b-3). For every earnings-day event: the Yahoo report
date within one day of the release date (the run_m6 rule), the date offset, the hour Yahoo gives (ET), and
whether that hour contradicts the event's release session (our day 0).

    python tools/audit_eps_alignment.py

Writes reports/tables/m6b_3_eps_alignment.csv (one row per earnings-day event) and
reports/tables/m6b_3_eps_alignment_sample20.csv (20 matched events, random sample, seed 20598).
`alignment_ok` is False when the date offset is not 0 or Yahoo's hour contradicts the release session:
Yahoo hour <= 9 (before the open) for an event we call after-close, or >= 16 for one we call pre-open.
Hours 10-15 say nothing (Yahoo often puts a placeholder such as 12:00). Used only as a sensitivity in
M6b-3; day 0 is never taken from Yahoo (D15).
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TAB = ROOT / "reports" / "tables"
ev = pd.read_parquet(ROOT / "data" / "interim" / "events.parquet")
eps = pd.read_csv(ROOT / "data" / "raw" / "eps" / "yahoo_earnings_dates.csv")
eps["et"] = pd.to_datetime(eps.earnings_ts, utc=True).dt.tz_convert("America/New_York")
eps["date"], eps["hour"] = pd.to_datetime(eps.et.dt.date), eps.et.dt.hour
eps = eps.dropna(subset=["eps_estimate", "eps_reported"])         # the same rows run_m6.py can use

rows = []
for e in ev[ev.event_study_ok & (ev.release_type == "with_earnings")].itertuples():
    rel = e.release_ts.tz_convert("America/New_York")
    d = pd.Timestamp(rel.date())
    own = eps[eps.ticker == e.stock_ticker].assign(off=lambda x: (x.date - d).dt.days)
    hit = own[own.off.abs() <= 1]
    row = dict(event_ticker=e.event_ticker, stock_ticker=e.stock_ticker, fiscal_period=e.fiscal_period, release_session=e.release_session,
               release_et=rel.strftime("%Y-%m-%d %H:%M"), day0=e.day0.date(), n_candidates=len(hit),
               nearest_other_report_days=int(own[own.off.abs() > 1].off.abs().min()) if (own.off.abs() > 1).any() else None)
    if len(hit):
        h = hit.iloc[0]
        wrong_time = (e.release_session == "post" and h.hour <= 9) or (e.release_session == "pre" and h.hour >= 16)
        row.update(yahoo_date=h.date.date(), yahoo_hour_et=int(h.hour), date_offset_days=int(h.off), session_contradicts_yahoo_hour=wrong_time,
                   alignment_ok=bool(h.off == 0 and not wrong_time))
    rows.append(row)
t = pd.DataFrame(rows)
t.to_csv(TAB / "m6b_3_eps_alignment.csv", index=False)
t[t.n_candidates > 0].sample(20, random_state=20598).sort_values(["release_session", "event_ticker"]).to_csv(TAB / "m6b_3_eps_alignment_sample20.csv", index=False)

m = t[t.n_candidates > 0]
print(f"{len(t)} earnings-day events, {len(m)} matched, {int((t.n_candidates > 1).sum())} with 2+ candidates")
print("date offset:", m.date_offset_days.value_counts().to_dict())
print("session contradicts Yahoo hour:", int(m.session_contradicts_yahoo_hour.sum()), "| alignment_ok:", int(m.alignment_ok.sum()), "of", len(m))
print("by session:\n", m.groupby("release_session").alignment_ok.agg(["size", "sum"]).rename(columns={"sum": "ok"}))
print("sample of 20: alignment_ok", int(pd.read_csv(TAB / "m6b_3_eps_alignment_sample20.csv").alignment_ok.sum()), "of 20")
