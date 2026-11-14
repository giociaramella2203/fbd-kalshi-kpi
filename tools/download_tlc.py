"""
NYC TLC High-Volume FHV monthly trip counts by hvfhs_license_num (HV0003 Uber, HV0005 Lyft, ...).

Reads ONLY the license column of each monthly parquet through HTTP range requests, so the ~500 MB
trip files are never stored. Output: data/raw/tlc/hvfhv_monthly_counts.csv (one row per month x license).
Re-running skips months already in the file and stops at the first month that does not exist yet.

`last_modified` is the HTTP Last-Modified of the file. It is NOT a reliable publication date (TLC
re-uploaded old months in 2022), so `pub_date` stays TODO; altdata.py uses a conservative rule instead.
"""
import os
import time
from datetime import date

import fsspec
import pandas as pd
import pyarrow.parquet as pq
import requests

URL = "https://d37ci6vzurychx.cloudfront.net/trip-data/fhvhv_tripdata_{ym}.parquet"
OUT = "data/raw/tlc/hvfhv_monthly_counts.csv"
UA = {"User-Agent": "bocconi-fbd-research/0.2"}


def months(start=(2019, 2)):
    y, m = start
    while (y, m) <= (date.today().year, date.today().month):
        yield f"{y}-{m:02d}"
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def fetch_month(url, tries=4):
    """(HEAD response, license column), or (HEAD, None) on 404. CloudFront answers a burst of
    requests with a 403 "too much traffic", so wait and retry with a growing delay (30 s, 60 s, 120 s).
    A month that is not published yet also answers 403, so after the last try we report it as missing."""
    for i in range(tries):
        try:
            head = requests.head(url, headers=UA, timeout=30)
            if head.status_code == 404:
                return head, None
            if head.status_code != 200:
                raise RuntimeError(f"HTTP {head.status_code}")
            with fsspec.open(url, "rb", client_kwargs={"headers": UA}) as f:
                return head, pq.read_table(f, columns=["hvfhs_license_num"]).column(0).to_pandas()
        except Exception as e:  # blocked or network hiccup: wait, then retry
            if i == tries - 1:
                return None, None
            print(f"  {url[-18:]}: {type(e).__name__}, waiting {30 * 2 ** i}s", flush=True)
            time.sleep(30 * 2 ** i)


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    old = pd.read_csv(OUT) if os.path.exists(OUT) else pd.DataFrame()
    done = set(old.get("month", []))
    rows = []
    for ym in months():
        if ym in done:
            continue
        url = URL.format(ym=ym)
        head, col = fetch_month(url)
        if col is None:
            print(f"{ym}: not available (404, or 403 after retries = not published yet), stopping")
            break
        counts = col.value_counts()
        for lic, n in counts.items():
            rows.append(dict(month=ym, hvfhs_license_num=lic, trips=int(n), n_rows_file=len(col),
                             file_bytes=int(head.headers["Content-Length"]),
                             last_modified=head.headers.get("Last-Modified"), source_url=url,
                             pub_date="TODO"))
        print(f"{ym}: {len(col):,} trips, " + ", ".join(f"{k}={v:,}" for k, v in counts.items()), flush=True)
        pd.concat([old, pd.DataFrame(rows)]).to_csv(OUT, index=False)
        time.sleep(3)  # politeness
    print("rows in file:", len(pd.read_csv(OUT)))


if __name__ == "__main__":
    main()
