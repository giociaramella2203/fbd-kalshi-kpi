"""
Milestone 2: the event table.

    python -m kpi.events        (from the repository root, with src/ on PYTHONPATH or `pip install -e .`)

Reads   data/raw/kalshi/company/{markets,candles}_part*.parquet   (part files one at a time)
        data/reference/firm_map.csv            series -> firm, stock ticker, SEC CIK   (hand-checked)
        data/reference/release_overrides.csv   optional manual release times           (hand-filled)
        data/reference/kpi_history_manual.csv  optional manual KPI history             (hand-filled)
Writes  data/interim/events.parquet, data/interim/kpi_history.parquet,
        reports/tables/excluded_events.csv, reports/tables/events_to_verify.csv

Rules that matter (CLAUDE.md 2-5):
  * nothing is guessed: a settlement value that cannot be parsed or reconciled stays empty and is flagged;
  * release time = SEC EDGAR acceptance time of the matching filing (true UTC), flagged when doubtful;
  * headline snapshot = 16:00 ET on the trading day before the release date; the precise snapshot
    (last hourly candle before min(release time, Kalshi market close)) is for verified release times only.
"""
import json
import re
import time

import numpy as np
import pandas as pd
import requests
from pandas.tseries.holiday import (AbstractHolidayCalendar, GoodFriday, Holiday, USLaborDay,
                                    USMartinLutherKingJr, USMemorialDay, USPresidentsDay,
                                    USThanksgivingDay, nearest_workday)

from kpi.io import INTERIM, RAW, REFERENCE, ROOT, env, read_candles

ET = "America/New_York"

# ----------------------------------------------------------------------------- 1. classification
# A company-KPI event is a ladder on a number the COMPANY ITSELF reports. Two ways to recognise one:
#   (a) the contract rule reads "If <firm> reports Above <number> <kpi> in <period>, ..."  (2025-26 template)
#   (b) the series is one of Kalshi's nine older hand-written KPI series, listed here with firm and KPI.
KPI_RULE = re.compile(
    r"^If (?P<firm>.+?) reports? (?P<dir>above|at least|more than)\s+(?P<thr>-?\$?[\d.,]*\d%?)\s*"
    r"(?P<scale>thousand|million|billion|trillion)?\s*(?P<kpi>.*?)\s+(?:in|for|during)\s+(?:the )?"
    r"(?P<period>Q[1-4] ?\d{4}|\d{4} ?Q[1-4]|fiscal(?: year)? ?\d{4}|FY ?\d{4}|Q[1-4]|\d{4})\b", re.I)
LEGACY = {  # series -> KPI name (firm comes from firm_map.csv)
    "KXCBVOLUME": "total trading volume", "KXMETADAP": "family daily active people",
    "KXNETFLIXSUBS": "net subscriber additions", "KXNYTSUBS": "net digital subscriber additions",
    "KXRHGOLD": "gold subscribers", "KXSOFIMEMBERS": "new members", "KXSPOTIFYSUBS": "premium subscribers",
    "KXTESLA": "total deliveries", "KXTESLAPROD": "total production",
}
EXCLUDE_RULES = [  # (reason, pattern on the contract rule) - first match wins
    ("third_party_altdata_index", r"Carbon Arc"),
    ("gpu_memory_token_price", r"compute per hour|spot price|per million tokens"),
    ("billionaire_net_worth", r"net worth"),
    ("corporate_action_or_person", r"acqui|IPO|CEO|Editor-in-Chief|added to|removed from|joins the S&P|"
                                   r"layoff|FDA|NDA|releases iPhone|stake of|developer of"),
    ("launch_count", r"launches"),
]
MIN_STRIKES = 3


def classify(series_ticker, rule):
    """('kpi', '') for a company-reported KPI event, else ('excluded', reason)."""
    if series_ticker in LEGACY or KPI_RULE.match(rule or ""):
        return "kpi", ""
    for reason, pat in EXCLUDE_RULES:
        if re.search(pat, rule or ""):
            return "excluded", reason
    return "excluded", "other_not_company_reported"


# ----------------------------------------------------------------------------- 2. parsing
_SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9,
          "billion": 1e9, "t": 1e12, "trillion": 1e12}
_VALUE = re.compile(r"^\$?\s*(-?\d[\d,]*\.?\d*(?:e[+-]?\d+)?)\s*(%|[a-z]+)?$", re.I)


def parse_value(text):
    """Kalshi expiration value -> (number, flag). Handles '386,810', '14.4B', '312 billion', '89.1%',
    '1.483e+08', '$2.7 billion'. Returns (None, flag) instead of guessing:
    'empty', 'yes_no' (binary result, no number), 'bracket_only' ('Above 920 million'), 'unparsed'."""
    s = "" if text is None or (isinstance(text, float) and np.isnan(text)) else str(text).strip()
    if not s:
        return None, "empty"
    if s.lower() in ("yes", "no"):
        return None, "yes_no"
    if re.match(r"^(above|below|at least|more than|less than|under|over)\b", s, re.I):
        return None, "bracket_only"
    m = _VALUE.match(s)
    if not m:
        return None, "unparsed"
    num, suffix = float(m.group(1).replace(",", "")), (m.group(2) or "").lower()
    if suffix in ("", "%"):
        return num, ""
    if suffix in _SCALE:
        return num * _SCALE[suffix], ""
    return None, "unparsed"


_FIRST_NUMBER = re.compile(r"(-?\$?\d[\d.,]*\d|\d)%?\s*(thousand|million|billion|trillion)?", re.I)


def strike_multiplier(rule, floor, legacy=False):
    """Factor that turns this event's strikes into the units of the contract text. The rule of a strike
    says e.g. 'more than 300 billion' while its floor_strike is 300, so strikes * 1e9 are dollars.
    Returns NaN if the rule has no readable threshold or the ratio is not a power of 1000."""
    m = _FIRST_NUMBER.search(rule or "") if legacy else KPI_RULE.match(rule or "")
    if not m or not floor or pd.isna(floor):
        return np.nan
    num, word = (m.group(1), m.group(2)) if legacy else (m.group("thr"), m.group("scale"))
    base = float(num.replace("$", "").replace(",", "").rstrip("%")) * _SCALE.get((word or "").lower(), 1.0)
    k = np.log(abs(base / floor)) / np.log(1000.0) if base else np.nan
    return 1000.0 ** round(k) if np.isfinite(k) and abs(k - round(k)) < 1e-6 else np.nan


def has_scale_word(text):
    """True if the value states its own scale ('14.4B', '312 billion')."""
    m = _VALUE.match(str(text or "").strip())
    return bool(m and (m.group(2) or "").lower() in _SCALE)


def settlement_bracket(floors, results, inclusive):
    """Interval implied by which strikes settled yes/no: (lo, hi, consistent).
    lo = highest strike that resolved yes, hi = lowest strike that resolved no (None if open-ended)."""
    yes = [f for f, r in zip(floors, results) if r == "yes"]
    no = [f for f, r in zip(floors, results) if r == "no"]
    lo, hi = (max(yes) if yes else None), (min(no) if no else None)
    return lo, hi, (lo is None or hi is None or lo < hi or (inclusive and lo == hi))


def reconcile(value, lo, hi, floors):
    """Put a parsed settlement value on the ladder's scale. Kalshi writes strikes and the settlement
    value in different units for some series (strikes '300' = billions, value '185 billion').
    Returns (value_in_strike_units, k, flag) where value_in_strike_units = value * 1000**k.
    Accepted only if exactly one k in -3..3 puts the value inside the settlement bracket AND within a
    factor 3 of the ladder; otherwise (None, None, 'outside_bracket' or 'ambiguous_scale')."""
    if value is None:
        return None, None, ""
    fmin, fmax = min(map(abs, floors)), max(map(abs, floors))
    ok = []
    for k in range(-3, 4):
        v = value * 1000.0 ** k
        in_bracket = (lo is None or v >= lo) and (hi is None or v <= hi)
        near = (abs(v) >= fmin / 3 and abs(v) <= fmax * 3) or (fmin == 0 and abs(v) <= max(fmax, 1) * 3)
        if in_bracket and near:
            ok.append(k)
    if 0 in ok:  # the value fits as written: never rescale it
        return value, 0, ""
    if len(ok) == 1:
        return value * 1000.0 ** ok[0], ok[0], "rescaled_to_ladder"
    return None, None, "ambiguous_scale" if ok else "outside_bracket"


def parse_period(text, close_ts=None):
    """'Q3 2026' / '2024 Q1' -> '2026Q3'; 'fiscal 2026' / 'FY2026' / '2026' -> 'FY2026'.
    A bare 'Q2' gets its year from the market close date minus 45 days (flag 'period_year_inferred')."""
    t = (text or "").strip()
    m = re.search(r"Q([1-4]) ?(\d{4})", t, re.I)
    if m:
        return f"{m.group(2)}Q{m.group(1)}", ""
    m = re.search(r"(\d{4}) ?Q([1-4])", t, re.I)
    if m:
        return f"{m.group(1)}Q{m.group(2)}", ""
    m = re.search(r"(?:fiscal(?: year)?|FY) ?(\d{4})", t, re.I) or re.fullmatch(r"(\d{4})", t)
    if m:
        return f"FY{m.group(1)}", ""
    m = re.fullmatch(r"Q([1-4])", t, re.I)
    if m and close_ts is not None:
        return f"{(close_ts - pd.Timedelta(days=45)).year}Q{m.group(1)}", "period_year_inferred"
    return None, "period_unparsed"


KPI_ALIASES = {  # same firm, same reported quantity, worded differently across Kalshi series
    "trips": "total trips", "total cars produced": "total production", "headcount": "total headcount",
    "customers": "total customers", "deliveries": "commercial deliveries", "gold subs": "gold subscribers",
}  # not merged on purpose: Philip Morris 'zyn ... shipment volume' wordings (cans vs pouches are different units)


def clean_kpi(text):
    k = re.sub(r"\s+", " ", (text or "").strip().lower()).strip(" ,.")
    return KPI_ALIASES.get(k, k)


def kpi_unit(thr, kpi):
    if "%" in thr or re.search(r"growth|margin|rate\b|load factor|%", kpi):
        return "percent"
    return "USD" if "$" in thr else "count"


# ----------------------------------------------------------------------------- 3. release time, day 0
class _NYSE(AbstractHolidayCalendar):
    rules = [Holiday("NewYear", month=1, day=1, observance=nearest_workday), USMartinLutherKingJr,
             USPresidentsDay, GoodFriday, USMemorialDay,
             Holiday("Juneteenth", month=6, day=19, observance=nearest_workday),
             Holiday("Independence", month=7, day=4, observance=nearest_workday), USLaborDay,
             USThanksgivingDay, Holiday("Christmas", month=12, day=25, observance=nearest_workday)]


def trading_days(start="2023-01-01", end="2027-12-31"):
    """NYSE trading days from the holiday rules (+ the 9 Jan 2025 closure). Checked on 15 Nov 2026
    against SPY's price dates: identical on all 971 sessions from 3 Jan 2023 to 13 Nov 2026."""
    hol = set(_NYSE().holidays(start, end)) | {pd.Timestamp("2025-01-09")}
    return pd.DatetimeIndex([d for d in pd.bdate_range(start, end) if d not in hol])


def day0(release_ts, days=None):
    """First trading session that can react: the release date if it is a trading day and the release is
    before 16:00 ET, otherwise the next trading day."""
    if pd.isna(release_ts):
        return pd.NaT
    days = trading_days() if days is None else days
    t = release_ts.tz_convert(ET)
    d = pd.Timestamp(t.date())
    if d in days and t.hour < 16:
        return d
    return days[days.searchsorted(d, side="right")]


def release_session(release_ts):
    if pd.isna(release_ts):
        return None
    t = release_ts.tz_convert(ET)
    minutes = t.hour * 60 + t.minute
    return "pre" if minutes < 570 else ("intraday" if minutes < 960 else "post")


def snapshots(release_ts, close_ts, days=None):
    """Snapshot times (decision of 15 Nov 2026).
    snap_headline_ts  16:00 ET on the last trading day BEFORE the release date. It cannot contain
                      post-release trades even if the SEC filing lags the press release by hours
                      (Tesla Q1 2024: press release in the morning, 8-K accepted 16:47 ET).
    snap_7d_ts        snap_headline_ts minus 7 days
    snap_precise_ts   end of the last hourly candle strictly before min(release, Kalshi close).
                      Robustness only, and only for events whose release time has been verified."""
    if pd.isna(release_ts):
        return dict(info_cutoff_ts=pd.NaT, snap_headline_ts=pd.NaT, snap_7d_ts=pd.NaT, snap_precise_ts=pd.NaT)
    days = trading_days() if days is None else days
    release_date = pd.Timestamp(release_ts.tz_convert(ET).date())
    prev_day = days[days.searchsorted(release_date, side="left") - 1]   # last trading day < release date
    headline = (prev_day + pd.Timedelta(hours=16)).tz_localize(ET).tz_convert("UTC")
    cut = min(release_ts, close_ts)
    return dict(info_cutoff_ts=cut, snap_headline_ts=headline, snap_7d_ts=headline - pd.Timedelta(days=7),
                snap_precise_ts=(cut - pd.Timedelta(1, "ns")).floor("h"))


FORMS = ("8-K", "6-K", "10-Q", "10-K", "20-F", "40-F")


def _rank(form, items):
    """0 = earnings 8-K (item 2.02), 1 = other 8-K or 6-K, 2 = periodic report."""
    if form == "8-K":
        return 0 if "2.02" in (items or "") else 1
    return 1 if form == "6-K" else 2


def pick_filing(filings, close_ts, before="72h", after="10D"):
    """Choose the SEC filing that most plausibly carried the KPI. `filings` has columns form, items,
    accepted (UTC). Preference order:
      1. earnings 8-K accepted in the 72 h before the Kalshi market closed (latest one)
      2. earnings 8-K accepted in the 10 days after the close (earliest)  - market closed before the release
      3. any other candidate form in the 72 h before the close (best rank, latest)
      4. any other candidate form in the 10 days after the close (best rank, earliest)
    Returns a dict (form, items, accepted, pick, n_candidates) or None."""
    f = filings[filings.form.isin(FORMS)].copy()
    f["rank"] = [_rank(a, b) for a, b in zip(f.form, f["items"])]
    a = f[(f.accepted > close_ts - pd.Timedelta(before)) & (f.accepted <= close_ts)]
    b = f[(f.accepted > close_ts) & (f.accepted <= close_ts + pd.Timedelta(after))]
    for pool, pick, latest, only_rank0 in ((a, "before_close", True, True), (b, "after_close", False, True),
                                           (a, "before_close", True, False), (b, "after_close", False, False)):
        p = pool[pool["rank"] == 0] if only_rank0 else pool[pool["rank"] == pool["rank"].min()]
        if len(p):
            r = p.sort_values("accepted").iloc[-1 if latest else 0]
            later_periodic = bool(((a["rank"] == 2) & (a.accepted > r.accepted)).any())
            return dict(form=r.form, items=r["items"], accepted=r.accepted, pick=pick,
                        n_candidates=len(p), later_periodic_before_close=later_periodic)
    return None


def edgar_filings(cik, user_agent, cache=RAW / "edgar", since="2023-12-01"):
    """All filings of one company since `since` from the SEC submissions API (cached on disk).
    `acceptanceDateTime` is true UTC (checked: Tesla Q3 2025 deliveries 8-K = 13:04Z = 09:04 ET)."""
    cache.mkdir(parents=True, exist_ok=True)

    def get(name):
        p = cache / name
        if not p.exists():
            r = requests.get(f"https://data.sec.gov/submissions/{name}", headers={"User-Agent": user_agent}, timeout=30)
            r.raise_for_status()
            p.write_text(r.text, encoding="utf-8")
            time.sleep(0.15)  # SEC fair-access limit is 10 requests per second
        return json.loads(p.read_text(encoding="utf-8"))

    j = get(f"CIK{int(cik):010d}.json")
    parts = [j["filings"]["recent"]] + [get(x["name"]) for x in j["filings"].get("files", []) if x["filingTo"] >= since]
    f = pd.concat([pd.DataFrame(p)[["form", "items", "acceptanceDateTime", "accessionNumber"]] for p in parts])
    f["accepted"] = pd.to_datetime(f.pop("acceptanceDateTime"), utc=True)
    return f[f.accepted >= since].drop_duplicates("accessionNumber").reset_index(drop=True)


# ----------------------------------------------------------------------------- 5. definition checks
# Events whose settlement quantity is not what our free alternative data measures (CLAUDE.md rule 4).
DEFINITION_FLAGS = [
    (r"^UBER$", r"trips", "uber_trips_include_delivery: Uber 'Trips' = Mobility rides + Delivery orders; "
                          "NYC TLC HV0003 sees only part of Mobility"),
    (r"^LYFT$", r"rides", "lyft_rides_include_bikes_scooters: 'Rides' include bike and scooter rides, and "
                          "possibly FREENOW from 2025Q3 (unconfirmed); NYC TLC HV0005 is rideshare only"),
    (r"^COIN$", r"volume", "coinbase_volume_spot_only: Coinbase 'Total Trading Volume' is spot (consumer + "
                           "institutional); derivatives are reported separately. Contract says 'total volume': "
                           "confirm it settled on the spot figure"),
    (r"^TSLA$", r"deliver|production", "tesla_standalone_release: released in the quarterly production & "
                                       "deliveries report, days before earnings"),
]
STANDALONE_HINT = re.compile(r"deliver|production|produced|vehicles|launched", re.I)  # KPIs often released outside earnings


# ----------------------------------------------------------------------------- build
def load_markets(raw=RAW / "kalshi" / "company"):
    """All market (strike) rows; this table is small. Candles are read part by part elsewhere."""
    m = pd.concat([pd.read_parquet(p) for p in sorted(raw.glob("markets_part*.parquet"))], ignore_index=True)
    m["floor"] = pd.to_numeric(m.floor_strike, errors="coerce")
    m["vol"] = pd.to_numeric(m.volume_fp, errors="coerce").fillna(0.0)
    for c in ("open_time", "close_time"):
        m[c] = pd.to_datetime(m[c], utc=True, format="ISO8601")
    return m


def one_event(ev_ticker, g, firm_row):
    """One row of the event table from the strikes `g` of one event (no release info yet)."""
    series = g.series_ticker.iloc[0]
    filled = g.rules_primary[~g.rules_primary.str.contains("||", regex=False)]  # skip unfilled templates
    rule = (filled if len(filled) else g.rules_primary).iloc[0]
    close_ts, flags, volume = g.close_time.max(), [], float(g.vol.sum())
    if g.floor.isna().any():  # a few 2024 markets lack floor_strike: read it from "Above 600,000"
        txt = g.yes_sub_title.str.replace(r"^(above|at least|more than)\s+", "", regex=True, case=False)
        g = g.assign(floor=g.floor.fillna(txt.map(lambda t: parse_value(t)[0])))
        flags.append("strike_from_subtitle")
    ok_rows = g[g.floor.notna() & ~g.rules_primary.str.contains("||", regex=False)]
    big = ok_rows.loc[ok_rows.floor.abs().idxmax()] if len(ok_rows) else g.iloc[0]  # a strike that is not 0
    mult = strike_multiplier(big.rules_primary, big.floor, legacy=series in LEGACY)  # strikes * mult = contract units
    if g.floor.duplicated().any():  # the same strike listed twice: keep the more traded market
        flags.append("duplicate_strikes")
    conflict = g.groupby("floor").result.transform("nunique") > 1  # twin markets that settled differently
    conflict_floors = set(g.floor[conflict])
    if conflict_floors:
        flags.append("duplicate_strikes_conflicting_results")
    full = g.sort_values(["floor", "vol"], ascending=[True, False]).drop_duplicates("floor")
    g = full[full.floor.notna()]
    m = KPI_RULE.match(rule)
    if series in LEGACY:
        kpi, kpi_raw, thr = LEGACY[series], LEGACY[series], ""
        period, pf = parse_period(rule, close_ts)
        if period is None:  # one 2026 market has a broken rule template: the title carries the period
            period, pf = parse_period(g.title.iloc[0], close_ts)
        unit = "count" if series != "KXCBVOLUME" else "USD"
    else:
        kpi_raw, thr = m.group("kpi"), m.group("thr")
        kpi, unit = clean_kpi(kpi_raw), kpi_unit(thr, kpi_raw.lower())
        period, pf = parse_period(m.group("period"), close_ts)
    flags.append(pf)

    ladder_ok = len(g) >= MIN_STRIKES and len(g) == len(full)
    inclusive = (g.strike_type == "greater_or_equal").all()
    if not g.strike_type.isin(["greater", "greater_or_equal"]).all():
        flags.append("strike_type_mixed")
    raw_values = g.expiration_value.fillna("").astype(str).str.strip()
    raw = raw_values.mode().iloc[0]
    if raw_values.nunique() > 1:
        flags.append("expiration_value_differs_across_strikes")
    value, vflag = parse_value(raw)
    lo = hi = realized = k = None
    if ladder_ok:
        b = g[~g.floor.isin(conflict_floors)]  # strikes with an unambiguous settlement
        lo, hi, consistent = settlement_bracket(b.floor.tolist(), b.result.tolist(), inclusive)
        if not consistent:
            flags.append("settlement_not_monotone")
        realized, k, rflag = reconcile(value, lo, hi, g.floor.tolist())
        flags.append(rflag)
        if realized is not None and k and mult == 1.0 and has_scale_word(raw):
            # the rule gives no unit ("above 200 trading volume") but the settlement does ("271 Billion"),
            # and it only fits the ladder after rescaling: the strikes are in that unit
            mult = 1000.0 ** -k
        if pd.isna(mult):
            flags.append("strike_mult_unreadable")
    else:
        flags.append("not_a_clean_ladder")
    flags.append("realized_" + vflag if vflag else "")

    return dict(
        event_ticker=ev_ticker, series_ticker=series, firm=firm_row.firm, stock_ticker=firm_row.stock_ticker,
        listing=firm_row.listing, cik=firm_row.cik, kpi=kpi, kpi_raw=kpi_raw, unit=unit, fiscal_period=period,
        ladder_type="above_or_equal" if inclusive else "above", n_strikes=len(g), strikes=g.floor.tolist(),
        rules_text=(rule + " " + (g.rules_secondary.iloc[0] or "")).strip(),
        strike_tickers=g.ticker.tolist(), strike_mult=mult,
        open_ts=g.open_time.min(), close_ts=close_ts, volume_contracts=volume,
        expiration_value_raw=raw, realized_ladder_units=realized, realized_scale_k=k, realized_lo=lo, realized_hi=hi,
        good_news_sign=(np.nan if re.search(r"employee|headcount|churn|cost|loss", kpi) else 1.0),
        kflags=[f for f in flags if f], _ladder_ok=ladder_ok)


def add_release(ev, user_agent, overrides):
    """Release time, day 0 and snapshots for every event (EDGAR first, manual overrides on top)."""
    days, rows, cache = trading_days(), [], {}
    for r in ev.itertuples():
        out, flags = dict(release_ts=pd.NaT, release_ts_source="TODO", filing_form=None, filing_items=None,
                          filing_pick=None, hours_release_to_close=np.nan, release_confidence=""), []
        if r.event_ticker in overrides.index and pd.notna(overrides.release_ts_et[r.event_ticker]):
            out.update(release_ts=pd.Timestamp(overrides.release_ts_et[r.event_ticker]).tz_localize(ET).tz_convert("UTC"),
                       release_ts_source="manual",
                       release_confidence=str(overrides.confidence[r.event_ticker]) if "confidence" in overrides else "high")
        elif pd.notna(r.cik):
            if r.cik not in cache:
                cache[r.cik] = edgar_filings(r.cik, user_agent)
            p = pick_filing(cache[r.cik], r.close_ts)
            if p is None:
                flags.append("no_sec_filing_near_close")
            else:
                out.update(release_ts=p["accepted"], release_ts_source="edgar_" + p["form"].lower(),
                           filing_form=p["form"], filing_items=p["items"], filing_pick=p["pick"])
                if p["pick"] == "after_close":  # market closed first: scheduled close, or the filing lags the release
                    flags.append("filing_after_market_close")
                if p["form"] != "8-K" or "2.02" not in (p["items"] or ""):
                    flags.append("not_an_earnings_8k")
                if p["n_candidates"] > 1:
                    flags.append("several_candidate_filings")
                if p["later_periodic_before_close"]:
                    flags.append("later_10q_10k_before_close")
        else:
            flags.append("no_sec_registration")
        ts = out["release_ts"]
        if pd.notna(ts):
            out["hours_release_to_close"] = (r.close_ts - ts).total_seconds() / 3600
            if release_session(ts) == "intraday" and out["release_ts_source"] != "manual":
                flags.append("intraday_acceptance_may_lag_release")
        standalone = bool(STANDALONE_HINT.search(r.kpi)) or (out["filing_form"] == "8-K" and "2.02" not in (out["filing_items"] or ""))
        out.update(release_type="standalone_or_check" if standalone else "with_earnings",
                   release_session=release_session(ts), day0=day0(ts, days), **snapshots(ts, r.close_ts, days),
                   # manual override with high / human confidence = verified; medium / low = verified-pending (flagged, not yet trusted)
                   release_verified=out["release_ts_source"] == "manual" and out["release_confidence"] in ("high", "human"),
                   release_verified_pending=out["release_ts_source"] == "manual" and out["release_confidence"] in ("medium", "low"))
        out["rflags"] = flags
        rows.append(out)
    return pd.concat([ev.reset_index(drop=True), pd.DataFrame(rows)], axis=1)


def candle_checks(ev, m, snap_col, raw=RAW / "kalshi" / "company"):
    """Per event, from the hourly candles up to the snapshot `snap_col` (one part file in memory at a
    time): time of the last trade, number of strikes that traded, traded strike-hours, and whether every
    traded strike was already at <= 0.03 or >= 0.97 (the ladder looked resolved: a look-ahead alarm)."""
    snap = m[["ticker", "event_ticker"]].merge(ev[["event_ticker", snap_col]], on="event_ticker").dropna()
    snap = snap.set_index("ticker")[snap_col]
    parts = []
    for p in sorted(raw.glob("candles_part*.parquet")):
        c = read_candles(p, columns=("price_last",))
        c = c[c.ticker.isin(snap.index) & c.price_last.notna()]  # hours with a trade
        c = c[c.ts <= c.ticker.map(snap)].sort_values("ts")
        parts.append(c.groupby("ticker").agg(last_trade_ts=("ts", "last"), n_trade_hours=("ts", "size"),
                                             last_price=("price_last", "last")))
        del c
    t = pd.concat(parts).join(m.set_index("ticker").event_ticker)
    t["extreme"] = (t.last_price <= 0.03) | (t.last_price >= 0.97)
    g = t.groupby("event_ticker").agg(last_trade_ts=("last_trade_ts", "max"), n_strikes_traded=("last_price", "size"),
                                      n_trade_hours=("n_trade_hours", "sum"), all_extreme=("extreme", "all"))
    g = g.reindex(ev.event_ticker)
    g["n_strikes_traded"] = g.n_strikes_traded.fillna(0).astype(int)
    g["n_trade_hours"] = g.n_trade_hours.fillna(0).astype(int)
    g["all_extreme"] = g.all_extreme.fillna(False).astype(bool) & (g.n_strikes_traded >= 3)
    return g.reset_index(drop=True)


def likely_day0_by_volume(ev, prices, days=None):
    """HINT FOR VERIFICATION ONLY, never used in the analysis. For events whose SEC filing came after the
    Kalshi market had closed (so the filing may lag the press release), compare the stock's trading
    volume on the filing date and on the trading day before it, each relative to the mean volume of the
    20 trading days before both. Returns the date with the larger ratio and both ratios, plus the same
    ratio on the computed day 0 (`abvol_day0`) for context: when the filing came after 16:00 ET the computed
    day 0 is the NEXT session, which is not one of the two candidates, so a large `abvol_day0` means the
    computed day 0 is probably right whatever the hint says."""
    days = trading_days() if days is None else days
    vol = {t: g.set_index("date").volume for t, g in prices.groupby("ticker")}
    out = []
    for r in ev.itertuples():
        row = dict(likely_day0_by_volume=pd.NaT, abvol_filing_day=np.nan, abvol_prev_day=np.nan, abvol_day0=np.nan)
        if "filing_after_market_close" in r.flags and pd.notna(r.release_ts) and r.stock_ticker in vol:
            i = days.searchsorted(pd.Timestamp(r.release_ts.tz_convert(ET).date()), side="left")
            filing_day, prev_day = days[i], days[i - 1]      # filing date (or next session) and the session before
            v = vol[r.stock_ticker].reindex(days[i - 21:i + 1])
            base = v.iloc[:20].mean()
            if v.iloc[:20].notna().sum() >= 15 and base > 0 and v.iloc[20:].notna().all():
                a_f, a_p = v[filing_day] / base, v[prev_day] / base
                v0 = vol[r.stock_ticker].get(r.day0, np.nan) if pd.notna(r.day0) else np.nan
                row = dict(likely_day0_by_volume=filing_day if a_f >= a_p else prev_day,
                           abvol_filing_day=round(a_f, 2), abvol_prev_day=round(a_p, 2), abvol_day0=round(v0 / base, 2))
        out.append(row)
    return pd.DataFrame(out)


def period_key(p):
    """Sortable key: '2026Q3' -> 2026.5, 'FY2026' -> 2026.99."""
    if not isinstance(p, str):
        return np.nan
    return int(p[2:]) + 0.99 if p.startswith("FY") else int(p[:4]) + (int(p[5]) - 1) / 4


def build_kpi_history(ev, manual):
    """One row per firm x KPI x fiscal period. First source: Kalshi's own settlements (D5); manual rows
    (from the 50-event verification) are added and win over a Kalshi row for the same key."""
    k = ev[ev.realized_kalshi.notna() & ev.fiscal_period.notna()]
    k = k.assign(value=k.realized_kalshi, source="kalshi_settlement", source_url="")[
        ["firm", "stock_ticker", "kpi", "unit", "fiscal_period", "value", "source", "event_ticker", "release_ts", "source_url"]]
    h = pd.concat([manual.assign(source="manual"), k], ignore_index=True) if len(manual) else k
    dup = h.duplicated(["stock_ticker", "kpi", "fiscal_period"], keep=False)
    h["conflict"] = dup & (h.groupby(["stock_ticker", "kpi", "fiscal_period"]).value.transform("nunique") > 1)
    h = h.drop_duplicates(["stock_ticker", "kpi", "fiscal_period"], keep="first")
    h["period_key"] = h.fiscal_period.map(period_key)
    return h.sort_values(["stock_ticker", "kpi", "period_key"]).reset_index(drop=True)


def definitionkflags(ev):
    """Per event: mismatch with our alt data (rule list above) and wording changes within a firm x KPI."""
    out = []
    template = ev.rules_text.str.replace(r"-?\$?\d[\d.,]*%?", "#", regex=True).str.replace(r"Q# ?#|# ?Q#", "<period>", regex=True)
    n_templates = template.groupby([ev.stock_ticker, ev.kpi]).transform("nunique")
    n_series = ev.series_ticker.groupby([ev.stock_ticker, ev.kpi]).transform("nunique")
    for i, r in enumerate(ev.itertuples()):
        f = [msg for tick, pat, msg in DEFINITION_FLAGS if re.match(tick, str(r.stock_ticker)) and re.search(pat, r.kpi)]
        if n_templates.iloc[i] > 1:
            f.append("wording_changed: the contract text for this firm and KPI is not the same in every period"
                     + (" (the KPI moved to a different Kalshi series)" if n_series.iloc[i] > 1 else ""))
        out.append(" | ".join(f) or None)
    return out


HUMAN_COLS = ["verified_value", "source_url", "release_time_checked", "notes"]


def write_verification_file(ev, path, n=50):
    """Write the hand-check list. What a human already typed into HUMAN_COLS is kept on a re-run."""
    cols = ["event_ticker", "firm", "stock_ticker", "kpi", "unit", "fiscal_period", "volume_contracts", "strikes",
            "expiration_value_raw", "realized_kalshi", "realized_lo", "realized_hi", "release_ts_et", "release_ts_source",
            "filing_form", "filing_items", "day0", "likely_day0_by_volume", "abvol_prev_day", "abvol_filing_day",
            "abvol_day0", "release_type", "flags", "definition_flag",
            "rules_text"]
    pick = ev.sort_values("volume_contracts", ascending=False)
    top = pd.concat([pick.head(n), pick[pick.headline_looks_resolved & ~pick.event_ticker.isin(pick.head(n).event_ticker)]]).copy()
    top["release_ts_et"] = top.release_ts.dt.tz_convert(ET).dt.strftime("%Y-%m-%d %H:%M")
    for c in ("day0", "likely_day0_by_volume"):
        top[c] = pd.to_datetime(top[c]).dt.strftime("%Y-%m-%d")
    out = top[cols].assign(**{c: "" for c in HUMAN_COLS})
    out.loc[top.headline_looks_resolved.values, "notes"] = "find the actual KPI press release"
    if path.exists():  # carry over what was typed by hand
        old = pd.read_csv(path, dtype=str, keep_default_na=False).set_index("event_ticker")
        for c in HUMAN_COLS:
            if c in old:
                typed = out.event_ticker.map(old[c]).fillna("")
                out[c] = np.where(typed != "", typed, out[c])
        for c in old.columns.difference(out.columns):       # columns added by other tools (the cand_* prefill) are kept, not dropped
            out[c] = out.event_ticker.map(old[c]).fillna("")
    out.to_csv(path, index=False)
    return out


def suspect_release(ev):
    """True where the release time is probably the date of a LATER filing: it comes from a 10-Q / 10-K, or the event is
    an earnings-day event dated more than one day after the earliest earnings-day event of the same firm and fiscal
    period. Manual (checked) release times are never suspect."""
    rel_date = ev.release_ts.dt.tz_convert(ET).dt.tz_localize(None).dt.normalize()
    earn = ev.release_type == "with_earnings"
    first_earn = rel_date.where(earn).groupby([ev.stock_ticker, ev.fiscal_period]).transform("min")
    return (ev.release_ts_source != "manual") & (ev.release_ts_source.isin(["edgar_10-q", "edgar_10-k"])
                                                 | (earn & ((rel_date - first_earn).dt.days > 1)))


def build_events(user_agent=None):
    user_agent = user_agent or env("SEC_USER_AGENT")
    if not user_agent:
        raise SystemExit("SEC_USER_AGENT is empty: put a contact string in .env (SEC requires it)")
    m = load_markets()
    fm = pd.read_csv(REFERENCE / "firm_map.csv", dtype={"cik": "Int64"}, keep_default_na=False,
                     na_values={"cik": [""]}).set_index("series_ticker")

    # 1. classification
    first = m.groupby("event_ticker").agg(series_ticker=("series_ticker", "first"), rule=("rules_primary", "first"),
                                          title=("title", "first"), n_strikes=("ticker", "size"), volume_contracts=("vol", "sum"))
    cls = [classify(s, r) for s, r in zip(first.series_ticker, first.rule)]
    first["klass"], first["reason"] = [c[0] for c in cls], [c[1] for c in cls]

    rows = [one_event(e, g, fm.loc[g.series_ticker.iloc[0]])
            for e, g in m[m.event_ticker.isin(first.index[first.klass == "kpi"])].groupby("event_ticker")]
    ev = pd.DataFrame(rows)
    bad = ev[~ev._ladder_ok]
    first.loc[bad.event_ticker, ["klass", "reason"]] = ["excluded", "kpi_but_not_a_numeric_ladder_of_3+_strikes"]
    ev = ev[ev._ladder_ok].drop(columns="_ladder_ok").reset_index(drop=True)
    # strikes * strike_mult, realized_kalshi, realized_lo and realized_hi are all in contract units, so
    # values are comparable across the events (and Kalshi series) of one firm and KPI
    series_mult = ev.groupby("series_ticker").strike_mult.agg(lambda x: x.dropna().unique())
    for i in ev.index[ev.strike_mult.isna()]:  # unreadable rule: use the series' multiplier if unambiguous
        u = series_mult[ev.series_ticker[i]]
        ev.loc[i, "strike_mult"] = u[0] if len(u) == 1 else np.nan
    for c in ("realized_ladder_units", "realized_lo", "realized_hi"):
        ev[c] = pd.to_numeric(ev[c], errors="coerce")
    ev["realized_kalshi"] = ev.pop("realized_ladder_units") * ev.strike_mult
    ev["realized_lo"], ev["realized_hi"] = ev.realized_lo * ev.strike_mult, ev.realized_hi * ev.strike_mult
    (ROOT / "reports" / "tables").mkdir(parents=True, exist_ok=True)
    first[first.klass == "excluded"].drop(columns="klass").sort_values(["reason", "series_ticker"]).to_csv(
        ROOT / "reports" / "tables" / "excluded_events.csv")

    # 3. release time, day 0, snapshots; candle-based checks
    op = REFERENCE / "release_overrides.csv"
    overrides = pd.read_csv(op).set_index("event_ticker") if op.exists() else pd.DataFrame(columns=["release_ts_et"])
    ev = add_release(ev, user_agent, overrides)
    head, prec = candle_checks(ev, m, "snap_headline_ts"), candle_checks(ev, m, "snap_precise_ts")
    ev["last_trade_before_snap_ts"] = head.last_trade_ts          # the three trade counts refer to the headline snapshot
    ev["n_strikes_traded_before_snap"], ev["n_trade_hours_before_snap"] = head.n_strikes_traded, head.n_trade_hours
    ev["headline_looks_resolved"], ev["precise_looks_resolved"] = head.all_extreme, prec.all_extreme
    # decision 15 Nov: an event whose ladder looked resolved at either snapshot is excluded from BOTH until checked
    # M9 review: a release time taken from a 10-Q / 10-K, or from a filing more than a day after another earnings-day
    # event of the same firm and fiscal period, is the date of a LATER filing, not of the release. The "pre-release"
    # snapshot would then already contain the outcome (look-ahead), and day 0 would be wrong. Such events are excluded
    # from the density, accuracy and event-study samples until a human enters the release time (manual rows are exempt).
    ev["release_suspect"] = suspect_release(ev)
    ev["snap_excluded"] = ev.headline_looks_resolved | ev.precise_looks_resolved | ev.release_suspect

    # 4. KPI history and number of prior periods
    mp = REFERENCE / "kpi_history_manual.csv"
    manual = pd.read_csv(mp) if mp.exists() else pd.DataFrame()
    hist = build_kpi_history(ev, manual)
    key = ev.fiscal_period.map(period_key)
    same_freq = lambda p, q: isinstance(p, str) and isinstance(q, str) and p.startswith("FY") == q.startswith("FY")
    hk = {k: g for k, g in hist.groupby(["stock_ticker", "kpi"])}
    ev["n_prior_periods"] = [
        int(sum(pk < key.iloc[i] and same_freq(p, r.fiscal_period)
                for pk, p in zip(hk[(r.stock_ticker, r.kpi)].period_key, hk[(r.stock_ticker, r.kpi)].fiscal_period)))
        if (r.stock_ticker, r.kpi) in hk and pd.notna(key.iloc[i]) else 0
        for i, r in enumerate(ev.itertuples())]

    # 5. definition checks; collect flags
    ev["definition_flag"] = definitionkflags(ev)
    ev["flags"] = [";".join(a + b + (["release_date_suspect"] if r else ["snap_looks_resolved"] if s else []))
                   for a, b, s, r in zip(ev.pop("kflags"), ev.pop("rflags"), ev.snap_excluded, ev.release_suspect)]
    # usable in the event study: verified stock ticker and a day 0 (decision 15 Nov: Paramount Skydance is out)
    ev["event_study_ok"] = ev.day0.notna() & (ev.series_ticker.map(fm.ticker_check) == "sec_name_match") & ~ev.release_suspect
    # realised value: Kalshi's settlement; where Kalshi has none, the verified value (high confidence only, tools/build_realized_verified.py)
    rv_path = REFERENCE / "realized_verified.csv"
    rv = pd.read_csv(rv_path).set_index("event_ticker") if rv_path.exists() else pd.DataFrame(columns=["contract_value", "check", "confidence", "source_url"])
    ev["realized_check"] = ev.event_ticker.map(rv["check"]).fillna("")
    ev["realized_filing"] = np.where(ev.realized_check == "fill", ev.event_ticker.map(rv.contract_value), np.nan)
    ev["realized"] = ev.realized_kalshi.where(ev.realized_kalshi.notna(), ev.realized_filing)
    ev["realized_source"] = np.where(ev.realized_kalshi.notna(), "kalshi_settlement", np.where(ev.realized_filing.notna(), "verified_fill", ""))
    ev["realized_verified"] = ev.realized_check.isin(["agrees", "fill"]) & (ev.event_ticker.map(rv.confidence) == "high")   # medium / low, approx and differing rows stay pending
    ev["realized_source_url"] = ev.event_ticker.map(rv.source_url).fillna("")
    ev["verified_by"] = np.where(ev.realized_check != "", "Claude 2026-11-16 (spot-check pending)", "")
    pp = RAW / "prices" / "daily.parquet"   # the volume hint needs stock prices (tools/download_prices.py)
    if pp.exists():
        hint = likely_day0_by_volume(ev, pd.read_parquet(pp, columns=["date", "ticker", "volume"]))
    else:
        hint = pd.DataFrame(dict(likely_day0_by_volume=pd.NaT, abvol_filing_day=np.nan, abvol_prev_day=np.nan,
                                 abvol_day0=np.nan), index=ev.index)
    ev = pd.concat([ev, hint.set_index(ev.index)], axis=1)
    ev["cik"] = ev.cik.astype("Int64")
    ev["day0"] = pd.to_datetime(ev.day0)

    INTERIM.mkdir(parents=True, exist_ok=True)
    ev.to_parquet(INTERIM / "events.parquet", index=False)
    hist.to_parquet(INTERIM / "kpi_history.parquet", index=False)

    # 6. events for the human check: the 50 highest-volume ones, plus the events that still looked
    #    resolved at the headline snapshot (their release date is treated as wrong)
    write_verification_file(ev, ROOT / "reports" / "tables" / "events_to_verify.csv")
    return first, ev, hist


if __name__ == "__main__":
    first, ev, hist = build_events()
    print("events:", len(first), "| KPI events kept:", len(ev), "| excluded:", (first.klass == "excluded").sum())
    print(first[first.klass == "excluded"].reason.value_counts().to_string())
    print("history rows:", len(hist))
