# Running this project with Claude Code

Paste these prompts into Claude Code **one milestone at a time**, from the repository root. Don't start the next milestone until you've looked at the sanity check the previous one produced and it makes sense to you.

## Which model for what

| Work | Model | Why |
|---|---|---|
| Planning, density extraction, forecast tests, event-study inference, CNN design, final review | **Claude Fable 5.2** | Hardest to get right; silent errors (look-ahead, wrong day 0, bad inference) ruin results |
| Download plumbing, data cleaning, plots, slide drafts | **Claude Sonnet 5.5** | Routine; saves your Fable usage |
| Fallback when Fable usage runs out | **Claude Opus 5.5** | Strong enough for the methodological milestones |

Switch with `/model` inside Claude Code. Rule of thumb: **Fable plans and reviews, Sonnet types.**

## Human setup (once, ~20 min)

1. Create a private GitHub repo, push this folder, and add your teammates.
2. Kaggle: create an account, **verify your phone number** (needed for internet in kernels), go to Settings → API → "Create New Token", and put `kaggle.json` in `~/.kaggle/` (Windows: `C:\Users\<you>\.kaggle\`).
3. `pip install -r requirements.txt`
4. In `kaggle/kalshi_download/kernel-metadata.json`, replace `YOUR_KAGGLE_USERNAME`.

---

## M0: Plan (Fable)

```
Read CLAUDE.md and docs/methodology.md in full. Then propose a concrete implementation plan for
milestones 1–9: modules and functions in src/kpi/, data schemas (columns + types) for the event
table, density table, forecasts table and event-study table, tests you will write, and a
day-by-day schedule until 4 Dec 2026 for a team of 3 (who owns what). Flag anything in the
methodology that is ambiguous or that you think is wrong. Do not write code yet. Save the plan
to docs/plan.md.
```

## M1: Data (Sonnet; Fable reviews)

```
Milestone 1 from docs/plan.md. (a) Push the Kaggle kernel in kaggle/kalshi_download with
MODE="company", poll its status until it completes, and download the output into
data/raw/kalshi/company/. Never call the Kalshi API from this machine. (b) Download daily
prices for every ticker that appears in the company events, plus SPY and the Fama-French daily
factors, into data/raw/prices/. (c) Download NYC TLC HVFHV monthly files from Feb 2019 and
keep only monthly trip counts by hvfhs_license_num (do not store the raw trip files); also
record each file's publication date if it can be found, otherwise TODO. (d) Coinbase Exchange
daily USD-pair volume since 2023. Log row counts and any failures in docs/decisions.md.
```

Then the pre-training pool for the CNN can start running in the background on Kaggle: set `MODE="pretrain"`, `N_SHARDS=4` and push once per `SHARD` (0–3).

## M2: Event table (Fable drafts, humans verify)

```
Milestone 2. Build data/interim/events.parquet: one row per settled company event with firm,
stock ticker, KPI name, unit, contract rules text, the threshold ladder, realized value and the
source URL of the company release, release timestamp (with timezone), day 0 (next trading day
if after the close), and snapshot timestamps (close-1d, close-7d). Use the contract rules text
to check what each market settles on. Flag mismatches (Uber trips incl. delivery, Lyft rides
incl. bikes/FREENOW, any changed definitions). Export the 50 highest-volume events to
reports/tables/events_to_verify.csv for manual checking. Never guess a realized value: leave it
empty with a TODO if you cannot find the source.
```

**Humans:** split the 50 events in three and check every row against the company's release.

## M3: Density extraction (Fable)

```
Milestone 3: src/kpi/density.py following docs/methodology.md Step 2 (DKW last-trade bins with
carry-forward, monotone repair outward from the mode, isotonic regression alternative, parametric
skew-normal/lognormal fit as robustness, staleness record). Write tests first on synthetic
ladders with known distributions, including stale and non-monotone cases. Then compute the
implied median, mean, SD, skew and quantiles for every event at each snapshot, and plot 6 example
events (incl. Tesla, Coinbase, Lyft) to reports/figures/.
```

## M4: Benchmarks, accuracy, calibration (Fable)

```
Milestone 4, methodology Steps 3–4. Benchmarks: random walk, seasonal growth, and guidance where
available, all real-time. Accuracy in absolute log error and MASE-style scaled errors; HLN-
corrected Diebold-Mariano tests; Qu-Timmermann-Zhu block panel test; PIT histogram and
reliability diagram with clustering by event. Write the main table and figures to reports/.
```

## M5: Alt-data nowcasts and encompassing (Fable)

```
Milestone 5, methodology Step 5, starting with Coinbase, then Lyft, Uber, and Tesla if data
exists. Respect real-time information sets exactly (TLC publication lag). Fit nowcasts on all
quarters since 2019, evaluate only on Kalshi quarters. Run Fair-Shiller and Chong-Hendry
encompassing per firm with HC3 SEs; report effect sizes and per-firm tables.
```

## M6–M7: Event study and trading rule (Fable)

```
Milestones 6 and 7, methodology Steps 6–7. CARs with a market model [-250,-30]; windows
[0,+1], [-10,-2], [+2,+20]; regressions on PIT surprise and implied dispersion with week-
clustered SEs, wild cluster bootstrap and 9,999-draw permutation placebo. Then pre-specify ONE
trading rule in docs/decisions.md BEFORE computing its returns, and report it as in Step 7.
```

## M8: CNN extension (Fable designs, Sonnet runs; Kaggle GPU)

```
Milestone 8, methodology Step 8. Build the belief-path image builder (3x16x30, lifetime-
normalized time axis) with tests, the JKX-style CNN in PyTorch, and a Kaggle GPU kernel for
pre-training (economics, then +financials, then +weather as ablation) and fine-tuning on
company events with a time cutoff. Compare against the three baselines with proper scoring
rules. Report honestly if it does not beat them.
```

## M9: Slides and final review (Fable)

```
Review the whole repository as a skeptical referee: look-ahead, wrong day 0, definition
mismatches, overfitting, inference errors, and numbers in reports/ that cannot be traced to code.
List problems by severity, then fix the critical ones. Then draft a 10-slide outline with one
key figure or table per slide, and anticipate the 10 hardest Q&A questions with answers.
```
