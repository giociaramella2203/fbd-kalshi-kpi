# Decisions log

One entry per milestone: what was done, choices and why, open issues, and the sanity check a human should look at.

## M0 – setup (14 Nov 2026)
- Starter pack created. Methodology in docs/methodology.md. Feasibility checks (11–12 Nov): ~350 settled company KPI ladder events; ≥50k non-company ladder events; Coinbase API ≈ 90% of reported spot volume; NYC ≈ 7% of Lyft rides.

## M0 – plan approved (14 Nov 2026)
- `docs/plan.md` approved. Owners: Giovanni (Kalshi data, density, accuracy, nowcasts), John (other data, event table, event study, trading rule), Ion (CNN from day 1).
- Decisions (details in plan.md section 0):
  - D1 hourly candles for all company markets; pre-training hourly below 30 days of lifetime, daily otherwise. *Why:* a daily candle cannot isolate the last price before an after-close release, and short markets would give too few image columns.
  - D2 pre-training sample stratified by series (equal cap per series, random within series, seed 20598). *Why:* the old first-come cap would have taken only the first few series of each category.
  - D3 one Kaggle kernel per run (`fbd-kalshi-company`, `fbd-kalshi-pretrain-0..3`). *Why:* shards on one kernel would overwrite each other's output.
  - D4 CNN label snapshot before the measured period starts, not mid-lifetime. *Why:* once the outcome is being observed the distribution collapses and the label carries no uncertainty.
  - D5 KPI history first from Kalshi's own earlier settlements, manual gap-filling, benchmarks only for firms with ≥ 4 prior quarters.
  - D6 no per-firm Fair–Shiller regressions (too few quarters); EPS-surprise control tried as robustness; standalone KPI releases reported separately.
  - D7 density → image-builder interface fixed (plan.md section 3a).
  - D8 EDGAR contact string from `SEC_USER_AGENT` in `.env` (git-ignored).
- D4 scope confirmed by Giovanni (14 Nov): last candle before the release for discretely released outcomes (CPI, claims, company KPIs); "before the measured period starts" only for continuously observed ones (weather, price ranges).

## M1 – data (started 14 Nov 2026, in progress)
- Downloader changes (`kaggle/kalshi_download/kalshi_download.py`): `candle_interval` (D1), `series_cap` + `shuffled` (D2), `markets_without_candles` counter in `progress.json`, faster candle flattening. New `push.py` writes MODE/SHARD and the kernel id, so the script is no longer edited by hand (D3). Offline tests in `tests/test_kalshi_download.py` (6 pass).
- Known limit kept: pre-training listing still reads at most 20 pages (20,000 markets) per series, so the very largest series are sampled from the part the API returns first.
- Company run pushed 14 Nov as `giociara22/fbd-kalshi-company` (version 1). Row counts: TODO when the run completes.
- Machine issue: Avast's HTTPS scanning re-signs all TLS traffic, and Python's `certifi` list does not contain Avast's root, so every `requests` call failed with CERTIFICATE_VERIFY_FAILED. Workaround used (verification stays on): a CA bundle = certifi + Windows certificate store, passed via `REQUESTS_CA_BUNDLE`. Permanent fix (14 Nov): `pip install pip-system-certs` on this machine, which makes `requests` use the Windows store; the temporary bundle is no longer used. Checked with verification on: Kaggle, PyPI, SEC and Coinbase all connect. Teammates without Avast do not need it.
- Open issues: pre-train shards are pushed only after the company output has been inspected; prices / TLC / Coinbase not started. `KAGGLE_USERNAME=giociara22` and `SEC_USER_AGENT` are set.
- Sanity check for the human: open the kernel log on Kaggle and read the lines "company: N series selected", "markets to download" and "done: N markets (M without candles)". Expect roughly 350 events × 8 strikes ≈ 2,800 markets and M close to 0.
