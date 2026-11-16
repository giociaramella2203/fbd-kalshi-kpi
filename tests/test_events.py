"""Event-table logic on hand-made inputs (no network, no project data)."""
import numpy as np
import pandas as pd
import pytest

from kpi import events as ev
ev_mod = ev  # the test below names its frame `ev_df`
from kpi.io import env, read_candles


def utc(s):
    return pd.Timestamp(s, tz="America/New_York").tz_convert("UTC")


# ------------------------------------------------------------------ classification
@pytest.mark.parametrize("series, rule, expected", [
    ("KXLYFT", "If Lyft Inc. reports Above 268000000 total rides in Q3 2026, then the market resolves to Yes.", ("kpi", "")),
    ("KXTESLA", "If Tesla has at least 400000 total deliveries in Q3 2025, then the market resolves to Yes.", ("kpi", "")),
    ("KXAMZNCC", "If the Carbon Arc Amazon Credit Card Spend (October 2026) for October 2026 is above 157, then ...",
     ("excluded", "third_party_altdata_index")),
    ("KXH100WS", "If the value of NVIDIA H100 compute per hour is above $4 on Aug 07, 2026 at 4 PM ET, then ...",
     ("excluded", "gpu_memory_token_price")),
    ("KXSPACEXCOUNT", "If SpaceX has more than 200 launches in 2025, then the market resolves to Yes.", ("excluded", "launch_count")),
    ("KXIPO", "If Beast Industries confirms an IPO before Jan 1, 2026, then the market resolves to Yes.",
     ("excluded", "corporate_action_or_person")),
])
def test_classify(series, rule, expected):
    assert ev.classify(series, rule) == expected


# ------------------------------------------------------------------ settlement value parser
@pytest.mark.parametrize("text, value", [
    ("386,810", 386810.0), ("497099", 497099.0), ("14.4B", 14.4e9), ("155M", 155e6), ("312 billion", 312e9),
    ("271 Billion", 271e9), ("$393.1 billion", 393.1e9), ("9.33 million", 9.33e6), ("1.483e+08", 1.483e8),
    ("89.1%", 89.1), ("-7.5%", -7.5), ("-12", -12.0), ("0.2", 0.2), ("24.7M", 24.7e6), ("17,074,272", 17074272.0),
])
def test_parse_value_numbers(text, value):
    got, flag = ev.parse_value(text)
    assert got == pytest.approx(value) and flag == ""


@pytest.mark.parametrize("text, flag", [
    ("", "empty"), (None, "empty"), (np.nan, "empty"), ("Yes", "yes_no"), ("No", "yes_no"),
    ("Above 920 million", "bracket_only"), ("above 3.6 billion", "bracket_only"),
    ("4.6+ GW", "unparsed"), ("John Ternus", "unparsed"), ("12 apples", "unparsed"),
])
def test_parse_value_never_guesses(text, flag):
    assert ev.parse_value(text) == (None, flag)


def test_settlement_bracket():
    floors, res = [300, 325, 350, 375, 400], ["yes", "yes", "yes", "no", "no"]
    assert ev.settlement_bracket(floors, res, inclusive=False) == (350, 375, True)
    assert ev.settlement_bracket(floors, ["no"] * 5, False) == (None, 300, True)       # below the ladder
    assert ev.settlement_bracket(floors, ["yes"] * 5, False) == (400, None, True)      # above the ladder
    assert ev.settlement_bracket(floors, ["yes", "no", "yes", "no", "no"], False)[2] is False  # not monotone


def test_reconcile_scale():
    # Lyft: value and strikes in the same units
    assert ev.reconcile(2.735e8, 2.72e8, 2.74e8, [2.58e8, 2.78e8]) == (2.735e8, 0, "")
    # Coinbase 2024: strikes are in billions, the value is in dollars
    v, k, flag = ev.reconcile(185e9, None, 200, [200, 250, 300, 350])
    assert (v, k, flag) == (pytest.approx(185.0), -3, "rescaled_to_ladder")
    # Petrobras: value in millions, strikes in thousands
    v, k, flag = ev.reconcile(3.512, 3500, 3600, [3300, 3400, 3500, 3600])
    assert (v, k, flag) == (pytest.approx(3512.0), 1, "rescaled_to_ladder")
    # a small percentage near zero fits as written and is never rescaled
    assert ev.reconcile(0.2, 0.0, 0.5, [-1.0, 0.0, 0.5, 4.0]) == (0.2, 0, "")
    # Kalshi data error (a user count stored on a headcount ladder): left empty
    assert ev.reconcile(3.64e9, 77000, None, [64000, 77000]) == (None, None, "outside_bracket")
    assert ev.reconcile(None, 1, 2, [1, 2]) == (None, None, "")


def test_strike_multiplier_from_contract_text():
    r = "If Uber Technologies, Inc. reports Above 4.1 billion Trips in Q2, then the market resolves to Yes."
    assert ev.strike_multiplier(r, 4.1) == 1e9
    r = "If Lyft Inc. reports Above 268000000 total rides in Q3 2026, then the market resolves to Yes."
    assert ev.strike_multiplier(r, 268000000.0) == 1.0
    r = "If Life360, Inc. reports Above 108 million global monthly active users in Q3 2026, then ..."
    assert ev.strike_multiplier(r, 108e6) == 1.0          # the digits in the firm name are not the threshold
    r = "If Netflix adds 6 million subscribers or more in 2024 Q1, then the market resolves to Yes."
    assert ev.strike_multiplier(r, 6.0, legacy=True) == 1e6
    assert np.isnan(ev.strike_multiplier(r, 7.0, legacy=True))   # not a power of 1000: refuse
    assert np.isnan(ev.strike_multiplier("If Coinbase reports above || Count || trading volume", 200.0, legacy=True))


def test_parse_period():
    close = pd.Timestamp("2026-08-05", tz="UTC")
    assert ev.parse_period("Q3 2026") == ("2026Q3", "")
    assert ev.parse_period("2024 Q1") == ("2024Q1", "")
    assert ev.parse_period("fiscal 2026") == ("FY2026", "")
    assert ev.parse_period("Q2", close) == ("2026Q2", "period_year_inferred")
    assert ev.parse_period("this quarter", close) == (None, "period_unparsed")
    assert ev.period_key("2026Q1") < ev.period_key("2026Q3") < ev.period_key("FY2026") < ev.period_key("2027Q1")


# ------------------------------------------------------------------ day 0 and snapshots
def test_trading_days_skip_holidays():
    d = ev.trading_days()
    for closed in ["2025-01-09", "2026-04-03", "2026-07-03", "2025-12-25", "2026-11-26", "2026-01-19", "2026-06-20"]:
        assert pd.Timestamp(closed) not in d
    assert pd.Timestamp("2026-11-27") in d and pd.Timestamp("2026-07-02") in d


@pytest.mark.parametrize("release_et, expected", [
    ("2026-11-04 06:55", "2026-11-04"),   # before the open, Wednesday: same day
    ("2026-11-05 15:59", "2026-11-05"),   # during trading: same day
    ("2026-11-05 16:00", "2026-11-06"),   # at the close: next day
    ("2026-11-05 16:09", "2026-11-06"),   # after the close
    ("2026-11-06 16:30", "2026-11-09"),   # Friday after the close: Monday
    ("2026-11-07 10:00", "2026-11-09"),   # Saturday
    ("2026-04-02 16:30", "2026-04-06"),   # Thursday before Good Friday
    ("2026-11-26 08:00", "2026-11-27"),   # Thanksgiving morning
])
def test_day0(release_et, expected):
    assert ev.day0(utc(release_et)) == pd.Timestamp(expected)
    assert pd.isna(ev.day0(pd.NaT))


def test_snapshots():
    # headline = 16:00 ET on the trading day before the release DATE; precise = last hour before the cut-off
    rel, close = utc("2026-11-05 16:09"), utc("2026-11-05 16:31")
    s = ev.snapshots(rel, close)
    assert s["snap_headline_ts"] == utc("2026-11-04 16:00") and s["snap_precise_ts"] == utc("2026-11-05 16:00")
    assert s["snap_7d_ts"] == s["snap_headline_ts"] - pd.Timedelta(days=7) and s["info_cutoff_ts"] == rel
    # Tesla Q1 2024: press release in the morning of 2 April, 8-K accepted 16:47 ET. The headline snapshot
    # (1 April 16:00) is before the true release; the last 16:00 before the filing time (2 April) would not be.
    s = ev.snapshots(utc("2024-04-02 16:47"), utc("2024-03-31 23:59"))
    assert s["snap_headline_ts"] == utc("2024-04-01 16:00")
    # Monday release: the trading day before is Friday; day after a holiday: skip the holiday; Saturday release
    assert ev.snapshots(utc("2026-11-09 07:00"), utc("2026-11-09 09:00"))["snap_headline_ts"] == utc("2026-11-06 16:00")
    assert ev.snapshots(utc("2026-11-27 07:00"), utc("2026-11-27 09:00"))["snap_headline_ts"] == utc("2026-11-25 16:00")
    assert ev.snapshots(utc("2026-11-07 10:00"), utc("2026-11-07 12:00"))["snap_headline_ts"] == utc("2026-11-06 16:00")
    # precise: a release exactly on the hour does not use the candle ending at that instant
    s = ev.snapshots(utc("2026-10-02 09:00"), utc("2026-10-02 09:43"))
    assert s["snap_precise_ts"] == utc("2026-10-02 08:00") and s["snap_headline_ts"] == utc("2026-10-01 16:00")
    # market closed before the release: the precise cut-off is the market close
    s = ev.snapshots(utc("2024-04-02 09:00"), utc("2024-03-31 23:59"))
    assert s["info_cutoff_ts"] == utc("2024-03-31 23:59") and s["snap_precise_ts"] == utc("2024-03-31 23:00")
    assert pd.isna(ev.snapshots(pd.NaT, close)["snap_headline_ts"])


def test_release_session():
    assert [ev.release_session(utc(t)) for t in ("2026-05-06 06:56", "2026-05-06 11:00", "2026-05-06 16:05")] == \
        ["pre", "intraday", "post"]


# ------------------------------------------------------------------ SEC filing choice
def filings(rows):
    return pd.DataFrame([dict(form=f, items=i, accepted=utc(t)) for f, i, t in rows])


def test_pick_filing_prefers_the_earnings_8k_before_the_close():
    f = filings([("8-K", "5.02", "2026-11-05 08:00"), ("8-K", "2.02,9.01", "2026-11-05 16:09"),
                 ("10-Q", "", "2026-11-05 16:20"), ("8-K", "2.02,9.01", "2026-08-06 16:10")])
    p = ev.pick_filing(f, utc("2026-11-05 16:31"))
    assert p["accepted"] == utc("2026-11-05 16:09") and p["pick"] == "before_close"
    assert p["later_periodic_before_close"]            # a 10-Q also landed before the market closed


def test_pick_filing_market_closed_before_the_release():
    f = filings([("8-K", "8.01", "2024-03-30 10:00"), ("8-K", "2.02,9.01", "2024-04-02 09:05")])
    p = ev.pick_filing(f, utc("2024-03-31 23:59"))
    assert p["accepted"] == utc("2024-04-02 09:05") and p["pick"] == "after_close"


def test_pick_filing_foreign_filer_and_no_match():
    f = filings([("6-K", "", "2026-07-30 07:00"), ("6-K", "", "2026-07-28 07:00"), ("424B2", "", "2026-07-30 09:00")])
    p = ev.pick_filing(f, utc("2026-07-30 10:00"))
    assert p["form"] == "6-K" and p["accepted"] == utc("2026-07-30 07:00") and p["n_candidates"] == 2
    assert ev.pick_filing(f, utc("2026-01-10 10:00")) is None


# ------------------------------------------------------------------ one event, end to end
def test_one_event_handles_units_duplicates_and_bad_values():
    firm = pd.Series(dict(firm="Coinbase", stock_ticker="COIN", listing="US", cik=1679788))
    g = pd.DataFrame(dict(
        ticker=["A-200", "A-250", "A-300", "A-300B"], series_ticker="KXCBVOLUME", floor=[200.0, 250.0, 300.0, 300.0],
        vol=[10.0, 20.0, 5.0, 50.0], result=["no"] * 4, strike_type="greater", expiration_value="185 billion",
        rules_primary=["If Coinbase has more than %d billion total volume in 2024 Q3, then ..." % x for x in (200, 250, 300, 300)],
        rules_secondary="", title="Coinbase volume in Q3 2024?", yes_sub_title="",
        open_time=utc("2024-07-29 10:00"), close_time=utc("2024-10-31 10:00")))
    r = ev.one_event("CBVOLUME-Q3-24", g, firm)
    assert r["strikes"] == [200.0, 250.0, 300.0] and r["strike_tickers"][2] == "A-300B"   # twin: more traded one
    assert r["strike_mult"] == 1e9 and r["fiscal_period"] == "2024Q3" and r["volume_contracts"] == 85.0
    assert r["realized_ladder_units"] == pytest.approx(185.0) and r["realized_hi"] == 200.0
    assert "duplicate_strikes" in r["kflags"] and "rescaled_to_ladder" in r["kflags"]

    r = ev.one_event("X", g.assign(expiration_value="No"), firm)                          # no number published
    assert r["realized_ladder_units"] is None and "realized_yes_no" in r["kflags"]


def test_kpi_history_counts_only_earlier_periods_and_manual_wins():
    e = pd.DataFrame(dict(firm="T", stock_ticker="TSLA", kpi="total deliveries", unit="count",
                          fiscal_period=["2025Q1", "2025Q2", "2025Q3"], realized_kalshi=[336681.0, np.nan, 497099.0],
                          event_ticker=["a", "b", "c"], release_ts=pd.NaT))
    manual = pd.DataFrame(dict(firm="T", stock_ticker="TSLA", kpi="total deliveries", unit="count",
                               fiscal_period=["2025Q2", "2025Q3"], value=[384122.0, 497100.0], event_ticker="",
                               release_ts=pd.NaT, source_url="https://example.org"))
    h = ev.build_kpi_history(e, manual)
    assert h.fiscal_period.tolist() == ["2025Q1", "2025Q2", "2025Q3"]
    assert h.source.tolist() == ["kalshi_settlement", "manual", "manual"] and h.value.iloc[2] == 497100.0
    assert h.conflict.tolist() == [False, False, True]        # manual and Kalshi disagree for 2025Q3: visible


def test_likely_day0_by_volume_is_only_a_hint_for_flagged_events():
    days = ev.trading_days("2024-01-01", "2024-12-31")
    d = days[(days >= "2024-02-15") & (days <= "2024-04-05")]
    vol = pd.Series(100.0, index=d)
    vol[pd.Timestamp("2024-04-02")] = 150.0      # filing day
    vol[pd.Timestamp("2024-04-01")] = 400.0      # the day before: the real reaction
    prices = pd.DataFrame(dict(date=d, ticker="TSLA", volume=vol.values))
    e = pd.DataFrame(dict(stock_ticker="TSLA", release_ts=[utc("2024-04-02 16:47")] * 2,
                          day0=pd.Timestamp("2024-04-03"), flags=["filing_after_market_close", ""]))
    h = ev.likely_day0_by_volume(e, prices, days)
    assert h.likely_day0_by_volume[0] == pd.Timestamp("2024-04-01")
    assert (h.abvol_filing_day[0], h.abvol_prev_day[0], h.abvol_day0[0]) == (1.5, 4.0, 1.0)
    assert pd.isna(h.likely_day0_by_volume[1])                       # not flagged: no hint
    assert pd.isna(ev.likely_day0_by_volume(e.assign(stock_ticker="NOPE"), prices, days).likely_day0_by_volume[0])


def test_verification_file_keeps_what_humans_typed(tmp_path):
    e = pd.DataFrame(dict(
        event_ticker=["a", "b", "c"], firm="F", stock_ticker="T", kpi="k", unit="count", fiscal_period="2026Q1",
        volume_contracts=[30.0, 20.0, 10.0], strikes=[[1.0, 2.0]] * 3, expiration_value_raw="1", realized_kalshi=1.0,
        realized_lo=1.0, realized_hi=2.0, release_ts=utc("2026-05-06 06:56"), release_ts_source="edgar_8-k",
        filing_form="8-K", filing_items="2.02", day0=pd.Timestamp("2026-05-06"), likely_day0_by_volume=pd.NaT,
        abvol_prev_day=np.nan, abvol_filing_day=np.nan, abvol_day0=np.nan,
        release_type="with_earnings", flags="", definition_flag=None, rules_text="r",
        headline_looks_resolved=[False, False, True]))
    path = tmp_path / "v.csv"
    out = ev.write_verification_file(e, path, n=2)
    assert out.event_ticker.tolist() == ["a", "b", "c"]               # top 2 by volume + the resolved one
    assert out.notes.tolist() == ["", "", "find the actual KPI press release"]
    typed = pd.read_csv(path, dtype=str, keep_default_na=False)
    typed.loc[0, ["verified_value", "notes"]] = ["358023", "checked by GC"]
    typed.to_csv(path, index=False)
    again = ev.write_verification_file(e, path, n=2)
    assert again.verified_value[0] == "358023" and again.notes[0] == "checked by GC"
    assert again.notes[2] == "find the actual KPI press release"


# ------------------------------------------------------------------ io helpers
def test_env_reads_dotenv(tmp_path):
    p = tmp_path / ".env"
    p.write_text('# comment\nOTHER=1\nSEC_USER_AGENT="Bocconi FBD someone@example.org"\n', encoding="utf-8")
    assert env("SEC_USER_AGENT", p) == "Bocconi FBD someone@example.org"
    assert env("MISSING", p) == "" and env("X", tmp_path / "nope") == ""


def test_read_candles_unifies_both_api_generations(tmp_path):
    raw = pd.DataFrame(dict(
        ticker=["LIVE", "LIVE", "HIST"], end_period_ts=[1764993600, 1764997200, 1764993600],
        price_close_dollars=["0.5700", None, None], price_close=[None, None, "0.4900"],
        volume_fp=["100.00", "0.00", None], volume=[None, None, "7"],
        yes_bid_close_dollars=["0.55", "0.55", None], yes_bid_close=[None, None, "0.4800"],
        yes_ask_close_dollars=["0.59", "0.60", None], yes_ask_close=[None, None, "0.5000"]))
    raw.to_parquet(tmp_path / "c.parquet")
    c = read_candles(tmp_path / "c.parquet")
    assert c.price_last.tolist()[0] == 0.57 and np.isnan(c.price_last[1]) and c.price_last[2] == 0.49
    assert c.volume.tolist() == [100.0, 0.0, 7.0] and c.yes_bid[2] == 0.48 and str(c.ts.dt.tz) == "UTC"


def test_add_release_manual_override_confidence_splits_verified_and_pending():
    ev_df = pd.DataFrame({"event_ticker": ["A", "B", "C"], "cik": pd.array([pd.NA] * 3, dtype="Int64"), "kpi": "deliveries", "close_ts": pd.Timestamp("2026-05-30", tz="UTC")})
    ov = pd.DataFrame({"release_ts_et": ["2026-04-14 11:00", "2026-04-15 11:00"], "confidence": ["high", "medium"]}, index=pd.Index(["A", "B"], name="event_ticker"))
    out = ev_mod.add_release(ev_df, "x", ov).set_index("event_ticker")
    assert out.loc["A", ["release_verified", "release_verified_pending"]].tolist() == [True, False]    # high = verified
    assert out.loc["B", ["release_verified", "release_verified_pending"]].tolist() == [False, True]    # medium / low = verified-pending
    assert out.loc["C", ["release_verified", "release_verified_pending"]].tolist() == [False, False]   # no override, no filing: neither
    assert out.loc["B", "release_ts_source"] == "manual" and str(out.loc["A", "day0"].date()) == "2026-04-14"


def test_verification_file_keeps_columns_added_by_other_tools(tmp_path):
    days = pd.Timestamp("2026-05-05 12:00", tz="UTC")
    e = pd.DataFrame({c: ["x"] for c in ["firm", "stock_ticker", "kpi", "unit", "fiscal_period", "strikes", "expiration_value_raw", "release_ts_source", "filing_form",
                                         "filing_items", "release_type", "flags", "definition_flag", "rules_text"]})
    e = e.assign(event_ticker="E1", volume_contracts=10.0, realized_kalshi=1.0, realized_lo=0.0, realized_hi=2.0, release_ts=days, day0=days.tz_localize(None),
                 likely_day0_by_volume=pd.NaT, abvol_prev_day=np.nan, abvol_filing_day=np.nan, abvol_day0=np.nan, headline_looks_resolved=False)
    path = tmp_path / "v.csv"
    ev.write_verification_file(e, path)
    old = pd.read_csv(path, dtype=str, keep_default_na=False).assign(cand_value="3,436")      # what tools/prefill_verification.py adds
    old.to_csv(path, index=False)
    assert ev.write_verification_file(e, path).cand_value.tolist() == ["3,436"]                # a rebuild must not drop it


def test_suspect_release_flags_late_filings_only():
    ts = lambda d: pd.Timestamp(d, tz="UTC")
    e = pd.DataFrame({"stock_ticker": ["LOW", "LOW", "PLTR", "TSLA", "TSLA", "BA"], "fiscal_period": ["2026Q2", "2026Q2", "2025Q4", "2026Q1", "2026Q1", "2026Q1"],
                      "release_type": ["with_earnings", "with_earnings", "with_earnings", "standalone_or_check", "with_earnings", "with_earnings"],
                      "release_ts_source": ["edgar_8-k", "edgar_8-k", "edgar_10-k", "edgar_8-k", "edgar_8-k", "manual"],
                      "release_ts": [ts("2026-08-19 10:00"), ts("2026-08-27 20:00"), ts("2026-02-17 11:00"), ts("2026-04-02 13:00"), ts("2026-04-22 20:00"), ts("2026-04-30 15:00")]})
    # the later Lowe's filing and the 10-K are suspect; Tesla's earnings three weeks after its standalone deliveries release are not; manual never is
    assert ev.suspect_release(e).tolist() == [False, True, True, False, False, False]
