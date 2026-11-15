"""Fetch the text of every earnings 8-K (item 2.02) exhibit of the alt-data firms since 2023 into a cache
folder, one document at a time (M5: reported-KPI history for Coinbase, Lyft, Uber). No interpretation here.
usage: python tools/fetch_earnings_releases.py [cache dir]   (default data/raw/earnings_releases, git-ignored)"""
import html
import os
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi.events import edgar_filings
from kpi.io import RAW, env

OUT = sys.argv[1] if len(sys.argv) > 1 else str(RAW / "earnings_releases")
os.makedirs(OUT, exist_ok=True)
UA = env("SEC_USER_AGENT") or sys.exit("SEC_USER_AGENT missing in .env")
FIRMS = {"COIN": 1679788, "LYFT": 1759509, "UBER": 1543151}


def get(url):
    for i in range(4):
        r = requests.get(url, headers={"User-Agent": UA}, timeout=40)
        if r.status_code == 200:
            time.sleep(0.15)   # SEC fair-access limit: 10 requests per second
            return r
        time.sleep(2 ** i)
    return None


def text(raw):
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", raw)))


rows = []
for tk, cik in FIRMS.items():
    f = edgar_filings(cik, UA, since="2023-02-01")
    f = f[(f.form == "8-K") & f["items"].fillna("").str.contains("2.02")]
    for x in f.itertuples():
        acc = x.accessionNumber.replace("-", "")
        base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/"
        ix = get(base + "index.json")
        if ix is None:
            continue
        for it in ix.json()["directory"]["item"]:
            n = it["name"]
            if not re.search(r"\.html?$", n, re.I) or "index" in n.lower() or int(it.get("size") or 0) > 3_000_000:
                continue
            fn = f"{OUT}/{tk}__{x.accessionNumber}__{n}.txt"
            if not os.path.exists(fn):
                d = get(base + n)
                if d is not None:
                    open(fn, "w", encoding="utf-8").write(text(d.text))
                    del d
        rows.append((tk, x.accessionNumber, str(x.accepted), base))
        print(tk, x.accessionNumber, x.accepted, flush=True)
pd.DataFrame(rows, columns=["ticker", "acc", "accepted", "base"]).to_csv(f"{OUT}/_filings.csv", index=False)
