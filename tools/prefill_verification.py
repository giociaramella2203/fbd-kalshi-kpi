"""Add candidate (cand_*) helper columns to events_to_verify.csv from the EDGAR texts fetched by fetch_release_docs.py.
Never touches verified_value / source_url / release_time_checked / notes, never copies Kalshi's value into a candidate.
A candidate is written only if the value string occurs inside the quote that was cut from the filing text.
usage: python tools/prefill_verification.py <docs dir>"""
import glob, re, sys
import pandas as pd

D = sys.argv[1]
T = "reports/tables/events_to_verify.csv"
t = pd.read_csv(T)
e = pd.read_parquet("data/interim/events.parquet").set_index("event_ticker")
fil = pd.read_csv(f"{D}/_filings.csv", header=None, names=["ev", "acc", "form", "accepted", "items", "is_pick"], skiprows=1)
MAN_BA, MAN_SEDAR = "manual: Boeing website", "manual: SEDAR+"
# event -> (value as printed, anchor regex, flags)
S = {
 "KXTESLA-26-Q1": ("358,023", r"Total 408,386 358,023", "release text rounds ('over 358,000'); exact figure is in the table"),
 "KXCAVA-26MAYREST": ("459", r"total CAVA Restaurants to 459", ""),
 "KXTESLA-25-Q4": ("418,227", r"Total 434,358 418,227", ""),
 "KXTSLA-26JULDELIV": ("480,126", r"Total 451,758 480,126", ""),
 "KXHOOD-26APRGOLDSUBS": ("4.3 million", r"Gold Subscribers grew 36% year-over-year to a record 4\.3 million", "rounded to 0.1 million"),
 "KXCBVOLUME-26-Q4": ("", "", "figure not found in the fetched Q4'25 letter text (tables not parsed); the Q2'26 earnings deck (a different document) lists Q4'25 total trading volume 1,685.1 and spot 261.5 ($B)"),
 "KXMETAHEADCOUNT-26JUL": ("77,986", r"Headcount was 77,986 as of March 31, 2026", ""),
 "KXUBERTRIPS-26JUL": ("3.6 billion", r"Trips during the quarter grew 20% year-over-year .{1,6}YoY.{1,6} to 3\.6 billion", "rounded to 0.1 billion (contract thresholds are in steps of 0.1bn); Trips include Delivery orders"),
 "KXCOINBASE-26JULVOL": ("1,299.7", r"Coinbase Total Trading Volume 1,345\.1 1,249\.1 1,685\.1 1,371\.4 1,299\.7", "earnings-deck table in $B, columns Q2'25..Q2'26 (inferred from the Select Operating Metrics header); total includes derivatives; spot-only (Crypto Spot Trading Volume) is 146.4. Contract says 'total trading volume' but the threshold 155bn is spot-scale: definition to confirm"),
 "KXLYFT-26MAYRIDES": ("236.9", r"Rides 236\.9 243\.5 218\.4", "millions; Rides include bikes/scooters"),
 "KXPM-26APRZYNSHIP": ("", "", "US ZYN shipment volume not found; release gives global ZYN shipments (2.3 billion pouches or 155 million cans) and a US figure may sit in a separate exhibit"),
 "KXCBVOLUME-Q4-24": ("439", r"Total 154 312 226 185 439 1162 468", "table 'Trading volume ($B)' = Consumer + Institutional (spot); contract text says 'total volume'"),
 "KXHOOD-26JULFUNDED": ("28.4 million", r"Funded Customers increased by 1\.9 million, or 7%, year-over-year to 28\.4 million", "rounded to 0.1 million"),
 "KXMETAHEADCOUNT-26Q4": ("78,865", r"Headcount was 78,865 as of December 31, 2025", ""),
 "KXTSLA-26JULPROD": ("451,758", r"Total 451,758 480,126", ""),
 "KXTESLA-25-Q2": ("384,122", r"Total [\d,]+ 384,122", ""),
 "KXTESLA-25-Q1": ("336,681", r"Total [\d,]+ 336,681", ""),
 "KXBA-26OCTDELIV": ("", "", MAN_BA),
 "KXCAKE-26OCTCOMP": ("15.2%", r"Comparable restaurant sales at The Cheesecake Factory restaurants increased 15\.2% year-over-year", "percent"),
 "KXDASHORDERS-26JUL": ("933 million", r"Total Orders increased 27% year-over-year \(Y/Y\) to 933 million", "rounded to the million in text"),
 "KXABNB-26APRNEB": ("156.2M", r"Nights and Seats Booked 156\.2M", "Airbnb's metric is now 'Nights and Seats Booked' (contract text says that figure is used); rounded to 0.1M"),
 "KXUAL-26JULPAX": ("48,692", r"Passengers \(thousands\) \(a\) 48,692 46,186", "thousands (quarter, as reported)"),
 "KXSPOTIFYMAU-26JUL": ("761", r"Total Monthly Active Users .{1,6}MAUs.{1,6} 678 751 761", "millions; columns Q1'25, Q4'25, Q1'26"),
 "KXRACE-26MAYSHIP": ("3,436", r"Total Shipments 3,436 3,593", "units (cars); columns Q1'26, Q1'25"),
 "KXAXP-26OCTCARDS": ("155.4", r"Cards-in-force 155\.4 155\.1", "millions"),
 "KXRBLX-26OCTHOURS": ("nearly 34 billion", r"hours engaged.{0,8}\(Hours\) reached nearly 34 billion", "rounded in text ('nearly 34 billion'); exact figure not found in the fetched letter"),
 "KXFSLR-26OCTMWSOLD": ("", "", "quarterly MW sold not found in the fetched press release text (only guidance in GW and a qualitative 'volume of modules sold')"),
 "KXCOST-26MAYCARDS": ("148.5MM", r"148\.5MM Total Cardholders", "millions"),
 "KXHOOD-26NOVFUNDED": ("28.7 million", r"Funded Customers increased by 1\.9 million, or 7%, year-over-year to 28\.7 million", "rounded to 0.1 million"),
 "KXBOEING-26JUL": ("", "", MAN_BA),
 "KXDPZ-26OCTSTORES": ("7,257", r"Store count at September 6, 2026 187 7,070 7,257", "Total U.S. Stores column (company-owned 187 + franchise 7,070)"),
 "KXAAL-26OCTPLF": ("83.4", r"Passenger load factor \(percent\) 83\.4 86\.0", "release has two load-factor tables (83.4 on 80,680m ASMs and 82.4 on 54,096m ASMs, probably mainline): contract scope to confirm"),
 "KXMETA-26SEPHEAD": ("75,472", r"Headcount was 75,472 as of June 30, 2026", ""),
 "KXPM-26JULZYNSHIP": ("", "", "US ZYN shipment volume not found in the fetched release text"),
 "KXCTCQ-26AUGCOMP": ("", "", MAN_SEDAR),
 "KXMTCH-26MAYPAYERS": ("13,521", r"Payers 13,521 14,198", "thousands; text says 13.5 million"),
 "KXTESLA-25-Q3": ("497,099", r"Total [\d,]+ 497,099", ""),
 "KXSCHW-26JULBROK": ("39,802", r"Active brokerage accounts \d+ % \d+ % 39,802", "thousands, quarter-end (June 2026)"),
 "KXCVNA-26OCTSALES": ("217,385", r"Retail units sold totaled 217,385", ""),
 "KXCCL-26SEPALBD": ("24.9", r"ALBDs \(in millions\) \(b\) 24\.9 24\.6", "millions, three months ended Aug 31, 2026"),
 "TESLA-24-Q4": ("495,570", r"Total [\d,]+ 495,570", ""),
 "KXTESLAPROD-26-Q1": ("408,386", r"Total 408,386 358,023", ""),
 "KXRIVN-26OCTDELIV": ("19,248", r"delivered 19,248 vehicles", ""),
 "TESLAPROD-24-Q4": ("459,445", r"Total 459,445", ""),
 "KXTSLA-26OCTDELIV": ("486,532", r"Total [\d,]+ 486,532", ""),
 "KXPLTR-26MAYCUST": ("", "", "customer count not found in the fetched press release text"),
 "KXHIMS-26AUGSUBS": ("2,891", r"Subscribers \(end of period\) 2,891 2,439", "thousands; text says 'nearly 2.9 million'"),
 "KXBA-26JULDELIV": ("", "", MAN_BA),
 "KXLUV-26OCTSEATS": ("57,593", r"Seats flown \(000s\) \(d\) 57,593 57,643", "thousands"),
 "KXCAVA-26AUGREST": ("476", r"total CAVA Restaurants to 476", ""),
 "KXRIVN-26AUGDELIV": ("12,194", r"delivered 12,194 vehicles", "release date in the event table looks wrong (market resolved before it); filing chosen by content"),
 "NETFLIXSUBS-24-Q4": ("18.91", r"Global Streaming Paid Net Additions 13\.12 9\.33 8\.05 5\.07 18\.91", "millions; the letter text says '19M paid net adds'; filing chosen by content (event-table release date looks wrong)"),
 "KXSOFIMEMBERS-24-Q4": ("", "", "figure not stated in the fetched release text; members at 31 Dec 2024 10,127,323 minus 30 Sep 2024 9,372,615 = 754,708 (derived, not a stated figure)"),
 "KXSPOTIFYSUBS-24-Q4": ("263", r"Premium Subscribers 236 252 263", "millions; columns Q4'23, Q3'24, Q4'24; filing chosen by content"),
}
rows = []
for tk in t.event_ticker:
    v, rx, fl = S[tk]
    out = dict(cand_source_url="", cand_value="", cand_quote="", cand_release_time="", cand_release_source="", cand_flags=fl)
    if v:
        hit = None
        for f in sorted(glob.glob(f"{D}/{tk}__*.txt")):
            x = open(f, encoding="utf-8").read()
            m = re.search(rx, x)
            if m:
                q = x[max(0, m.start() - 160):m.end() + 160].strip()
                if v in q:
                    hit = (f, q)
                    break
        if hit:
            f, q = hit
            acc, name = f.replace("\\", "/").split("/")[-1][:-4].split("__")[1:]
            cik = int(e.loc[tk, "cik"])
            out.update(cand_source_url=f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{name}", cand_value=v, cand_quote=q)
            a = fil[(fil.ev == tk) & (fil.acc == acc)]
            if len(a):
                ts = pd.Timestamp(a.accepted.iloc[0]).tz_convert("America/New_York")
                out.update(cand_release_time=ts.strftime("%Y-%m-%d %H:%M:%S %Z"),
                           cand_release_source=f"EDGAR acceptance of {acc} ({a.form.iloc[0]}); wire / IR timestamp not checked")
        else:
            out["cand_flags"] = "; ".join(x for x in ["value not found at anchor in fetched text", fl] if x)
    rows.append(out)
c = pd.DataFrame(rows)
t = t.drop(columns=[k for k in t.columns if k.startswith("cand_")]).reset_index(drop=True)
t = pd.concat([t, c], axis=1)
# hard cases first: filing after market close, wrong release date notes, snapshot already resolved
hard = (t["flags"].fillna("").str.contains("filing_after_market_close|snap_looks_resolved")
        | t["notes"].fillna("").str.contains("find the actual KPI press release")).astype(int)
t = t.assign(_h=-hard).sort_values("_h", kind="stable").drop(columns="_h")
t.to_csv(T, index=False)
print(len(t), "rows;", (t.cand_value != "").sum(), "with a candidate;", int(hard.sum()), "hard cases first")
print(t.loc[t.cand_value == "", ["event_ticker", "cand_flags"]].to_string(max_colwidth=80))
