"""Fetch the EDGAR filing text (main doc + exhibits) behind each events_to_verify row into a cache dir; no interpretation."""
import json, os, re, sys, time, html
import pandas as pd, requests
sys.path.insert(0, "src")
from kpi.events import edgar_filings
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
UA = [l.split("=", 1)[1].strip().strip('"') for l in open(".env") if l.startswith("SEC_USER_AGENT")][0]
H = {"User-Agent": UA}
t = pd.read_csv("reports/tables/events_to_verify.csv"); e = pd.read_parquet("data/interim/events.parquet").set_index("event_ticker")
def get(url):
    for i in range(4):
        r = requests.get(url, headers=H, timeout=40)
        if r.status_code == 200: time.sleep(0.15); return r
        time.sleep(2 ** i)
    return None
def text(raw):
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw); raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(raw))
WIDE = {"KXRIVN-26AUGDELIV", "NETFLIXSUBS-24-Q4", "KXSOFIMEMBERS-24-Q4", "KXSPOTIFYSUBS-24-Q4"}
rows, cache = [], {}

for tk in t.event_ticker:
    r = e.loc[tk]
    if "boeing" in str(r.firm).lower() or r.listing != "US":   # manual: Boeing website / SEDAR+
        rows.append((tk, "skipped (manual)")); continue
    if pd.isna(r.cik): rows.append((tk, "no cik")); continue
    if r.cik not in cache: cache[r.cik] = edgar_filings(r.cik, UA)
    f = cache[r.cik]
    # the picked filing plus every 8-K/6-K accepted within 4 days of it (several exhibits / re-filings possible)
    if pd.isna(r.release_ts): rows.append((tk, "no release_ts")); continue
    if tk in WIDE:   # wrong release dates: look wider, press-release forms only
        f = f[(f.accepted >= r.release_ts - pd.Timedelta("10D")) & (f.accepted <= r.release_ts + pd.Timedelta("10D")) & f.form.isin(["8-K", "6-K", "8-K/A"])]
    else:            # the filing the event table points to, plus any 8-K/6-K within 1 day (re-filings, separate exhibits)
        f = f[(f.accepted >= r.release_ts - pd.Timedelta("1D")) & (f.accepted <= r.release_ts + pd.Timedelta("1D")) & f.form.isin(["8-K", "6-K", "8-K/A"])]
    for _, x in f.iterrows():
        acc = x.accessionNumber.replace("-", ""); base = f"https://www.sec.gov/Archives/edgar/data/{int(r.cik)}/{acc}/"
        ix = get(base + "index.json")
        if ix is None: continue
        for it in ix.json()["directory"]["item"]:
            n = it["name"]
            if not re.search(r"\.(htm|html)$", n, re.I) or "index" in n.lower(): continue
            fn = f"{OUT}/{tk}__{x.accessionNumber}__{n}.txt"
            if os.path.exists(fn): continue
            d = get(base + n)
            if d is None: continue
            if len(d.content) > 3_000_000: open(fn, "w").write("TOO LARGE, skipped"); continue
            open(fn, "w", encoding="utf-8").write(text(d.text)); del d
        rows.append((tk, x.accessionNumber, x.form, str(x.accepted), x["items"], r.release_ts == x.accepted)); print(tk, x.accessionNumber, flush=True)
pd.DataFrame(rows).to_csv(f"{OUT}/_filings.csv", index=False)
print(len(rows))
