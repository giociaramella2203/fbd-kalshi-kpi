# Do prediction markets know the quarter? Study guide for the 4 December talk

> **Where this sits.** Bocconi 20598 Finance with Big Data, group project (Giovanni Ciaramella, John Garang, Ion Babin). This guide rebuilds the whole project from the repository (`fbd-kalshi-kpi`) so that each of you can explain every slide, every number and every method choice without opening the code. The order follows the dark deck: setup, the crowd, the stock, the verdict.

## Orientation

### The question in one paragraph

Kalshi lets people trade $1 yes/no contracts on company numbers before the company publishes them: "Will Tesla deliver more than 400k cars?", "more than 420k?", "more than 440k?". A set of such contracts on the same number is a **ladder**. Our project asks two things. First, is the price of such a ladder a good forecast of the number, better than what is freely available (mechanical rules, free alternative data, analysts)? Second, do stock prices react to how far the real number lands from the crowd's forecast, and can anyone make money from that?

### The answer in one paragraph

The crowd is accurate (median miss 0.95% the day before the release) and honest about its uncertainty (a 70% price comes true about 70% of the time). It beats mechanical forecasts by a wide margin and is usually closer than the analyst consensus, though the pre-registered test of the average gap just misses significance. Stock prices move with the crowd's surprise at the release (about +1.3% to +1.7% two-day return per unit of surprise, borderline significance) and not before or after. Because the crowd's forecast is public, it is already in the price, so a trading rule fixed in advance earns nothing after costs, and a CNN on the shape of the price path does no better than base rates.

### How the argument is built

Each step answers a question the previous step leaves open:

1. A ladder is just a list of prices. **How do we turn it into one forecast?** (Section 1–2: the density method.)
2. We have a forecast. **Is it accurate, and accurate compared to what?** (Sections 4–5.)
3. A point forecast can be right by luck. **Are the probabilities themselves honest?** (Section 6: calibration.)
4. If the crowd is accurate, **does it know more than free data or analysts?** (Sections 7–8.)
5. If the crowd is a good expectation, **does the stock react to the surprise relative to it?** (Section 9.)
6. If the stock reacts, **can we trade on it?** (Sections 11–12.)
7. All of this used past data. **How do we know we did not tune it?** (Section 13: pre-registration, frozen code, out-of-sample test.)

## Table of contents

1. What a Kalshi ladder is
2. From a ladder to a forecast: the density method
3. The data and the sample
4. Result 1: accuracy
5. Compared to what? Benchmarks and the tests behind them
6. Result 2: calibration
7. Result 3: free alternative data
8. Result 4: analysts (pre-registered A1)
9. Result 5: do stock prices listen? The event study
10. Result 6: liquidity and the final hours
11. Result 7: the trading rule
12. Extension: the CNN on belief paths
13. Credibility: pre-registration, frozen code and the out-of-sample test
14. Synthesis
15. Active recall: the questions you will get
16. Sources
17. Reconstruction note

---

## 1. What a Kalshi ladder is

### Starting point: a single contract

A Kalshi contract pays $1 if an event happens and $0 if it does not. If the contract "Lyft rides above 245M" trades at 34 cents, a buyer pays 34c to win $1 if Lyft reports more than 245M rides. If traders are risk-neutral and the market is efficient, the price is the crowd's probability that the event happens: here, 34%.

Our project, like Gómez-Cram et al. (2025) and Diercks, Katz & Wright (2026), reads the price as a probability. The justification used in that literature is that the contracts are short-dated and the risk is firm-specific, so any risk premium should be small (`docs/methodology.md`).

### The problem: one contract gives one probability, not a forecast

Gómez-Cram et al. study single "will EPS beat?" markets on Polymarket. One probability cannot tell you *by how much* the number will beat or miss. To turn it into a point forecast they need an extra assumption about the shape of surprises (their "location-shift trick").

Kalshi's company markets are different: they offer **many strikes on the same number**. That is what makes our project possible.

### A ladder is a survival function

For an "above X" ladder, each price is one point of the **survival function**:

$$S(x_j) = \Pr(\text{KPI} > x_j).$$

In words: the price of the strike at $x_j$ is the crowd's probability that the reported number ends above $x_j$. As the strike rises, the event becomes harder, so the prices must fall. A list of falling prices across strikes is therefore a picture of the crowd's whole distribution.

**Worked example (Kalshi's published Lyft Q1 2026 ladder, from `docs/methodology.md`).** Prices: above 240M rides at 83%, above 245M at 34%, above 250M at 8%.

The probability of each interval (a **bin**) is the drop in $S$ between two strikes:

| Bin | Probability | How it is computed |
|---|---|---|
| below 240M | 17% | $1 - 0.83$ |
| 240–245M | 49% | $0.83 - 0.34$ |
| 245–250M | 26% | $0.34 - 0.08$ |
| above 250M | 8% | $0.08$ |

The four probabilities add up to 100%. So three prices have given us a full (coarse) probability distribution for Lyft's rides. Section 2 explains how we read a forecast from it.

---

## 2. From a ladder to a forecast: the density method

The recipe follows Diercks, Katz & Wright (2026), "DKW", who built it for Kalshi's CPI and Fed markets. We are the first we know of to apply it to company KPI ladders. Each step solves a specific problem.

### Step 1: when do we look? The snapshot

**Problem.** If we read prices after the number is public, the "forecast" is trivially right (look-ahead).

**Choice.** The headline snapshot is the **16:00 ET close of the trading day before the release date** ("T-1"). We only use hourly candles that *end* at or before that time. We also take snapshots at T-3 and T-7 to ask how early the crowd knows (decision D11/D21 in `docs/plan.md`).

**Guard.** If at the snapshot all traded strikes are already at about 3c or 97c, the ladder "looks resolved": the number was probably already known. Such events are flagged `snap_excluded` and dropped (15 events).

### Step 2: which price? Last trade, carried forward

**Problem.** Most strikes do not trade every hour. In the hourly candles, **97.8% of hours have no trade** (`docs/plan.md`). So for most strikes there is no "current" trade at 16:00.

**Choice.** For each strike we use the **last traded price at or before the snapshot, carried forward**, and we record how many hours old it is (`stale_hours`). DKW do the same and found that bid-ask midpoints, which can be very wide on tail strikes, gave worse errors. The midpoint rule (only when the spread is at most 10c) is a robustness check.

### Step 3: repair the ladder so it is a proper distribution

**Problem.** Because prices are stale or noisy, a higher strike can sometimes be priced *above* a lower strike. That would imply a negative probability for the bin between them, which is impossible.

**Choice: repair outward from the mode (DKW).** Find the bin with the most probability (the mode). Keep the two strikes around it. Then move left: $S$ may only rise. Move right: $S$ may only fall. Any price that breaks this is pulled back into line.

**Why outward from the mode.** The centre of the ladder trades the most and is the most reliable. Repairing from the centre outward means a noisy, stale price in the tail can never move the centre of the distribution. Isotonic regression is the robustness alternative (`density.py`, `repair_isotonic`).

### Step 4: bins and tails

The bin probabilities are differences of the repaired $S$. The two open-ended tail bins ("below the lowest strike", "above the highest") are given the width of the neighbouring grid step, so their midpoint sits half a step beyond the last strike (`density.py`, `bins`).

### Step 5: read the median

The **median** is the value where $S$ crosses 0.5: the crowd thinks it is equally likely to land above or below. Inside a bin we spread the probability evenly, so the median is found by linear interpolation.

**Lyft example, continued.** $S$ is 0.83 at 240M and 0.34 at 245M, so it crosses 0.5 inside the 240–245M bin. We have travelled $0.83 - 0.5 = 0.33$ of the bin's total drop of $0.83 - 0.34 = 0.49$:

$$\text{median} = 240 + \frac{0.33}{0.49}\times 5 = 240 + 3.37 \approx 243.4\text{M rides}.$$

For comparison, the mean from the bin midpoints (237.5, 242.5, 247.5, 252.5) is $0.17\cdot 237.5 + 0.49\cdot 242.5 + 0.26\cdot 247.5 + 0.08\cdot 252.5 \approx 243.8$M.

**Why we lead with the median, not the mean.**
- The median depends only on the two strikes around 50%, which are the most traded.
- The mean needs the tails, where cheap contracts are overpriced (the **favourite-longshot bias**, see Section 6) and where the outer bins are open-ended, so their midpoints are a guess.

So the median is the most robust point forecast. The mean, SD and a lognormal fit exist as robustness checks.

### Step 6: the main sample (quality filter)

Not every ladder gives a usable forecast. The **main sample** (decision D21) keeps events with:
- at least 3 priced strikes;
- the median inside the ladder;
- the central strikes traded within the last 72 hours.

**Why "median inside the ladder".** If more than half of the probability lies beyond the last strike, the median is not identified: we only know it is "beyond". The code places it one grid step outside, but its "error" then reflects the ladder's range, not the crowd's forecasting (censoring). That happens in 26 of 237 full-sample ladders. These events stay in the calibration tests, which handle them correctly.

The **full sample** (all events with a distribution) is always reported as robustness.

---

## 3. The data and the sample

### Sources

| Source | What it provides |
|---|---|
| Kalshi (downloaded on Kaggle, because Kalshi is blocked from Italy) | Hourly prices of every strike |
| Stock prices (Yahoo, Tiingo) | Daily returns for the event study, against SPY |
| FactSet | Analyst KPI consensus and EPS consensus |
| SEC EDGAR filings and press releases | Release times; realised values |
| NYC taxi commission (TLC) trip data | Uber and Lyft nowcasts |
| Coinbase exchange API | Coinbase volume nowcast |

### The funnel

- 847 settled company events downloaded from Kalshi;
- **338 real KPI ladders in 135 firms** (269 of them from 2026: the market is new);
- 305 with a distribution at T-1;
- **211 in the main sample** (193 with a realised value).

### Release times matter

Many KPIs come out before the open or after the close. Getting the release day wrong would put day 0 of the event study on the wrong day and could let post-release prices into the "forecast". Release times are SEC filing times by default, with 57 corrected by hand from press releases (45 verified, 12 pending).

### Two "main samples": do not mix them up

- For **accuracy and calibration**, "main" is the density quality filter above (211 events).
- For the **event study**, "main" is the set where day 0 is confident (128 events in the headline regression).

### The honest caveat on data

54 events (the highest-volume ones) were checked against filings by an AI assistant: realised value, release time, source. Kalshi's settlement matched the company's number in all 42 comparable cases. A human spot-check of those rows, and of 10 FactSet rows, is still pending. The other events use Kalshi settlement values and SEC filing times. You should say this out loud if asked who verified the data.

---

## 4. Result 1: accuracy

### How we measure the error

**Problem.** Tesla deliveries (hundreds of thousands), Coinbase volume (billions of dollars) and Lyft rides (hundreds of millions) live on completely different scales. An error of "10,000" means nothing across them.

**Choice: the absolute log error.** For a level KPI with realised value $A$ and forecast $F$:

$$e = \left|\ln A - \ln F\right|.$$

For small errors this is approximately the percentage error: $\ln(1.0095) \approx 0.0095$, so an error of 0.0095 means about 0.95% off. It is scale-free and symmetric (over- and under-forecasting by the same ratio give the same error). Percent KPIs (growth rates, margins, same-store sales) are already in percent, so their error is in **percentage points**, $A - F$.

### The numbers

- **Median absolute log error at T-1: 0.95%** (main sample, 160 level-KPI events, 79 firms). Full sample: 1.03%.
- **Mean: 2.5%.** The mean is much larger than the median because a few big misses pull the average up. That is why we lead with the median.
- Percent KPIs: median error 0.77 points (32 events).

### Does the last week help?

On the same 83 events at every snapshot: 0.92% at T-7, 0.77% at T-3, 0.82% at T-1. The T-7 vs T-1 comparison: DM p 0.051, block test p 0.56. So there is no clear gain in the last week: the crowd already knows most of what it will know a week before.

**What this means.** The typical forecast misses by less than 1%. On its own this does not tell us whether KPIs are just easy to forecast; that is what Section 5 checks.

---

## 5. Compared to what? Benchmarks and the tests behind them

### Why benchmarks

A 1% error is impressive only if a naive forecast would do much worse. Because analyst KPI consensus was not in our original data (FactSet was added later, Section 8), the first comparison is with **mechanical forecasts** that anyone could compute for free:

- **Random walk:** "this quarter = last quarter's reported number";
- **Seasonal growth:** "same quarter last year times the recent year-on-year growth".

### The tests: three ways of asking "who is closer?"

For each event, define the loss differential

$$d_i = |e^{\text{crowd}}_i| - |e^{\text{benchmark}}_i|.$$

$d_i < 0$ means the crowd was closer on event $i$. Three tests look at the $d_i$ from different angles:

1. **Win rate with an exact binomial test.** Count the events where the crowd is closer. If the two forecasts were equally good, each event would be a coin flip, so the count follows a Binomial($n$, 0.5). The p-value is the probability of a count at least this extreme under coin flips. This only uses the *sign* of each $d_i$, so a few huge misses cannot dominate it.

2. **Diebold–Mariano (DM) test with the Harvey–Leybourne–Newbold correction.** Tests whether the *average* $d$ is zero, like a t-test on the $d_i$, with a small-sample correction (`evaluation.py`, `dm_hln`). This uses the size of each $d_i$, so a few huge misses can dominate it.

3. **Week-block test.** Earnings releases bunch in the same weeks, and misses in the same week can be correlated (a shared shock). A test that treats every event as independent would then overstate how much evidence we have. So events are grouped by release week and the test is done on the week-level averages, in the spirit of Qu, Timmermann & Zhu (2024). Each busy week counts once.

**Why the tests can disagree.** The binomial test asks "how often is the crowd closer?". DM and the week-block test ask "is the crowd closer *on average*, given correlated weeks?". If the crowd wins most events but loses a few by a lot, the first can be very significant while the others are not. This is exactly what happens with the analysts in Section 8.

### The numbers

| Benchmark | Events (firms) | Crowd error | Benchmark error | Crowd closer |
|---|---|---|---|---|
| Random walk, any prior quarter | 62 (33) | 2.5% | 12.7% | 92% of events, week-block p 0.001 |
| Random walk, 4+ prior quarters | 13 (3) | 2.9% | 18.9% | 13 of 13, DM p 0.002, block p 0.004 |
| Seasonal growth, 4+ prior quarters | 11 (3) | 3.0% | 12.6% | DM p 0.013, block p 0.025 |

These are mean absolute log errors. The crowd's error is about **5 times smaller** than the random walk's (2.5% vs 12.7%).

**Caveat to say out loud.** The benchmarks need several past quarters of the *same* KPI. Kalshi's company markets are new, so with 4+ prior quarters only 3 firms qualify. Read these rows as large gaps on small samples.

---

## 6. Result 2: calibration

### Why accuracy is not enough

A forecaster can have a good median and still be wrong about its own uncertainty: too confident (ranges too narrow) or too timid (ranges too wide). Since a ladder gives a whole distribution, we can test the distribution itself. Two tools do this.

### Tool 1: the reliability diagram (strike by strike)

Every strike is a binary forecast: "price $p$ that the KPI ends above $x_j$". In the main sample there are 1,832 strikes in 208 events.

- Group the strikes by price (for example all strikes priced 60–70c).
- In each group, compute the share that actually resolved "yes".
- If prices are honest probabilities, strikes priced around 65c resolve yes about 65% of the time: the points lie on the 45° line.

The **calibration slope** is the slope of a regression of the outcome (0/1) on the price. A slope of 1 means calibrated; below 1 would mean prices are too extreme.

**Result: slope 1.05 (interval 1.01 to 1.08), Brier score 0.086.** The Brier score is the average squared gap between price and outcome (lower is better).

**The favourite-longshot pattern.** Contracts priced 0–20c resolve yes a bit less often than their price says: cheap "long shots" are overpriced, a well-known pattern in betting markets. This is one more reason to read the median (centre of the ladder) rather than the tails.

**Why the interval is computed by event.** One realised number resolves *all* strikes of a ladder at once, so the strikes of an event are not independent. The bootstrap therefore resamples whole events.

### Tool 2: the PIT (event by event)

The **probability integral transform** of an event is the crowd's own probability that the KPI ends below the value that was actually reported:

$$\text{PIT} = \hat F_{\text{crowd}}(A).$$

Interpretation: a PIT of 0.5 means the number landed exactly at the crowd's median; 0.95 means it landed far in the upper tail, where the crowd gave only 5% chance of being above.

**Why PIT values should be uniform.** If the crowd's distributions are correct, then by construction the realised value is equally likely to fall in any slice of the distribution: in its lowest 20%, its next 20%, and so on. So across many events the PIT values spread evenly between 0 and 1.
- Too many PITs near 0 or 1 means outcomes keep landing in the tails: the crowd is over-confident.
- A hump in the middle means outcomes always land near the centre: the crowd is under-confident.

**Test.** A chi-square test of a flat histogram. With about 8 strikes per ladder the PIT is coarse, so we use 4–5 bins, not 10.

**Result: p 0.75** (main, 193 events, 46 weeks); 0.89 in the full sample (278 events). We cannot reject a flat histogram: the crowd is neither over- nor under-confident.

### How the crowd's CDF is evaluated between and beyond strikes

To compute $\hat F_{\text{crowd}}(A)$ we need the CDF at any value. Between strikes it is linear (probability spread evenly in a bin). Outside the ladder we use the tail of a fitted lognormal (normal where a lognormal is impossible), rescaled to join the ladder's end points. Values are clipped to [0.005, 0.995] (`density.py`, `cdf`).

---

## 7. Result 3: free alternative data

### The question

Big-data finance often builds "nowcasts" of company numbers from alternative data (satellite images, card spending, web traffic). If free data can forecast a KPI better than the crowd, the crowd is not adding much. We could build free nowcasts for three firms.

### The three nowcasts

- **Coinbase:** sum the USD trading pairs from Coinbase's public exchange API. This tracks about 90% of the reported spot volume, so the nowcast is very good.
- **Uber and Lyft:** NYC taxi-commission trip data. NYC is only a small part of their business (about 7% of Lyft's rides), and the companies' definitions differ from the city's data (Uber Trips include Delivery; Lyft Rides include bikes and scooters).

### Results (mean absolute log error, per firm)

| Firm | Quarters | Free-data nowcast | Crowd |
|---|---|---|---|
| Coinbase | 7 | **1.9%** | 4.4% |
| Uber | 4 | 7.4% | **1.2%** |
| Lyft | 3 | 5.2% | **1.6%** |

**Reading.** Free data beats the crowd only where it covers almost the whole KPI (Coinbase). Where it covers a slice (one city), the crowd wins easily. With 17 firm-quarters in 3 firms we report per-firm results and no pooled p-value. Coinbase's reported definition changes from 2025Q4 (spot plus stablecoin trading), so those quarters are flagged.

The methodology also planned Fair–Shiller and Chong–Hendry encompassing regressions (does the crowd add information beyond the nowcast?). With 3 firms these are descriptive only (`evaluation.py`).

---

## 8. Result 4: analysts (pre-registered test A1)

### Why this test was pre-registered

A first, unplanned look at 21 events showed the crowd closer than analysts in 15. Looking at data and then claiming the pattern you saw is a classic way to fool yourself. So on 17 November, before collecting more data, the team wrote down the exact test and the decision rule and committed it to git (`docs/preregistration_17nov.md`, tag `frozen-2026-11-17`). Then FactSet consensus was collected for every eligible event.

### The design

- Level KPIs, crowd main sample, FactSet consensus dated within 1 day of the crowd's T-1 snapshot (both forecasts made with the same information date).
- $d = |\text{error crowd}| - |\text{error analysts}|$.
- **Decision rule:** the crowd is "more accurate on average" only if **both** the DM test and the week-block test give p < 0.05.

### The result

- 80 events, 37 firms, 34 weeks.
- **Crowd closer in 57 of 80** (binomial p 0.0002), and in **30 of 37 firms** (one vote per firm, sign test p 0.0002).
- Mean absolute log error **2.6% vs 4.8%**; medians 0.58% vs 1.06%.
- DM p **0.038**, week-block p **0.051**.

Because the week-block p is 0.051, the pre-registered verdict is **"no detectable difference in average error"**.

### How to say it

"The crowd was closer in 57 of 80 events, which is very unlikely by chance. But the test of the *average* gap that we wrote down in advance needed both p-values below 0.05, and one is 0.051. So we do not claim the crowd is more accurate on average; we say it is usually closer."

**Why the average-gap test is weaker.** A few huge misses drive the averages, and many releases fall in the same weeks, which the week-block test correctly treats as fewer independent observations.

### Robustness (not the headline)

- New events only (59): crowd closer in 71%, DM p 0.12.
- Without Tesla (69): 72%, DM p 0.12.
- All crowd densities (120): 60%, DM p 0.22.
- **Percent KPIs (23): analysts slightly closer on average** (+0.24 points, DM p 0.07, not significant).
- Dropping 3 net-adds events would make the test pass, but that idea came *after* seeing the result, so it is not the result.

---

## 9. Result 5: do stock prices listen? The event study

### Starting point

We now have an expectation (the crowd's distribution) and a realised number. The finance question: does the stock move on the surprise relative to that expectation?

### Step 1: day 0

Day 0 is the first trading session after the release: the release day if it comes before the open or during trading, the next day if after the close. A day off would make the test meaningless. **Check that day 0 is right:** the average absolute abnormal return is 5.9–8.2% on day 0 against about 2% on the days before.

### Step 2: abnormal returns

A stock moves for many reasons, including the whole market moving. To isolate the firm-specific reaction we use the **market model**:

$$R_{i,t} = \alpha_i + \beta_i R_{\text{SPY},t} + \varepsilon_{i,t},$$

estimated by OLS over trading days [−250, −30] before day 0 (well before the event, so the event cannot contaminate the estimate). The **abnormal return** on an event day is the actual return minus what the model predicts: $AR_{i,t} = R_{i,t} - (\hat\alpha_i + \hat\beta_i R_{\text{SPY},t})$. The **CAR** (cumulative abnormal return) over a window adds them up. The headline window is **CAR[0,+1]**: day 0 and the day after.

### Step 3: the surprise, in crowd units

**Problem.** Surprises in different KPIs (cars, dollars, rides) cannot be compared directly.

**Solution: use the PIT.** We already know where the realised number landed in the crowd's own distribution (Section 6). Convert that position into normal units:

$$z = \text{sign} \times \Phi^{-1}(\text{PIT}),$$

where $\Phi^{-1}$ is the inverse of the standard normal CDF and "sign" is +1 when a higher KPI is good news and −1 when it is bad news (churn, costs). For headcount-type KPIs with no clear good direction, $z$ is not defined.

Reading $z$: $z = 0$ means the number landed at the crowd's median; $z = +1$ means it landed where the crowd gave only about 16% chance of a better number; $z = -1$ is the mirror image. For example, one of the out-of-sample events has PIT 0.768, so $z = \Phi^{-1}(0.768) \approx 0.73$ if the KPI is good-when-high.

This surprise is unit-free, comparable across very different KPIs, and impossible to build with a single-threshold market.

### Step 4: the regression

$$CAR_i[0,+1] = a + b\, z_i + u_i.$$

$b$ is the two-day abnormal return per unit of crowd surprise.

### Step 5: inference that respects busy weeks

**Problem.** Many releases happen in the same weeks, and returns in the same week share shocks. Standard errors that assume independent events would be too small.

**First fix: cluster by week.** Standard errors are computed allowing any correlation within a release week.

**Second fix: the wild cluster bootstrap.** With only 44–58 weekly clusters, even clustered errors can be too optimistic. The wild cluster bootstrap (Cameron, Gelbach & Miller 2008) works as follows (`eventstudy.py`, `wild_cluster_p`):

1. Fit the regression **without** the surprise, imposing the null hypothesis $b = 0$.
2. For each week, flip the sign of all its residuals together at random (+ or −).
3. Build a new $y$ from the fitted values plus the flipped residuals, re-run the full regression and compute the clustered t-statistic of $b$.
4. Repeat many times. The p-value is the share of bootstrap t-statistics at least as large in absolute value as the actual one.

Because whole weeks keep their residuals together, the correlation within weeks is preserved. It matters here: in the full sample the plain cluster p is 0.02 and the bootstrap p is 0.08. We quote the bootstrap.

### The results

- **Main sample: b = +1.33%** per unit of surprise (128 events, 44 weeks, SE 0.76, wild p 0.12).
- **Full sample: b = +1.73%** (265 events, SE 0.72, wild p 0.08).
- Same sign and size in both; on its own each is only borderline significant.
- **Mean signed CAR[0,+1]: 2.4%** with the BMP test t 2.37 and the Kolari–Pynnönen-adjusted t 2.39 (p 0.019), 107 firm-days. The Kolari–Pynnönen adjustment shrinks the BMP t-statistic when events on the same days are correlated: $t_{adj} = t_{BMP}\sqrt{(1-\bar r)/(1+(n-1)\bar r)}$.

### No drift before or after

- Pre-drift CAR[−10,−2]: +0.42% (p 0.57).
- Post-drift CAR[+2,+20]: +0.48% (p 0.62).
- Placebos: window [−30,−20] gives 0.4% (p 0.49); surprises shifted by a quarter give 0.4% (p 0.61).
- Dropping each firm in turn: slope 1.1–1.6% (main), so no single firm drives it.

**Reading.** Prices move with the crowd's surprise at the announcement, with modest statistical support, and do not drift before or after. This is what an efficient market looks like: information is priced when it arrives.

### Is the KPI surprise just the earnings surprise? (pre-registered A2)

KPIs usually come out with earnings, so the KPI surprise might just be the EPS surprise in disguise. With the FactSet EPS surprise added as a control:
- the main-sample slope falls from 1.06% to 0.90% (p 0.31, 105 events); full sample 2.05% (p 0.11, 225 events);
- the R² of CAR[0,+1] rises from 0.071 (EPS alone) to 0.079 with the crowd (main; permutation p 0.35), and from 0.008 to 0.043 in the full sample.

For comparison, Gómez-Cram et al. report 0.036 → 0.058 for a market on EPS itself (their Table 3). Since our markets are on a number *other* than EPS, a smaller increment is expected. Conclusion: the KPI surprise is not just the EPS surprise, but its own contribution is small and not significant in the main sample.

---

## 10. Result 6: liquidity and the final hours (pre-registered secondary analyses)

Both hypotheses were written down before computing (M6b).

**H1: does more trading make the crowd more accurate?** The error falls by 0.80 points per log unit of Kalshi volume (main sample, p 0.015); in the full sample −0.45 (p 0.17). By volume tercile, the mean error falls from 5.3% (least traded) to 1.6% (most traded), but the *median* error is 0.7–1.0% in every tercile. So volume removes the big misses; it does not sharpen the typical forecast. The result holds in the main sample only.

**H2: does the price drift toward the true number in the final 24 hours (a sign of leaks)?** Compare the error at release −24h, −6h, −1h and the last candle with the same hours one week earlier (placebo). Difference −0.003 (p 0.46, 37 events in 20 weeks); the share of the error closed in the final day is −23% (interval −96% to +13%). No sign of leaks. Caveat: most release times are filing times, which can be minutes to hours late.

---

## 11. Result 7: the trading rule

### The idea and why it was fixed in advance

If the crowd's forecast moves toward better news in the week before the release, maybe the stock has not caught up yet. The rule was written down before any return was computed (pre-specified M7):

- **Signal:** the change in the crowd's median over the last week (T-7 to T-1), in good-news direction.
- **Position:** buy the stock if the median moved toward better news, short it if toward worse news. One trade per firm and release day (the event with the largest Kalshi volume gives the signal).
- **Timing:** enter at the close of the T-1 snapshot day, exit at the close of day +1, so the release is inside the holding period.
- **Hedge:** stock return minus $\beta \times$ SPY return.
- **Cost:** one **Corwin–Schultz bid-ask spread** (about 0.86% here). The idea: a day's high–low range contains the spread once plus one day of volatility; a two-day range contains the spread once plus two days of volatility, so the two can be separated using only daily highs and lows. We use it because we have no quote data.

### How the result is reported, and why

- **Hit rate with a Clopper–Pearson interval:** an exact binomial interval for the share of profitable trades.
- **Mean return with a week-block bootstrap interval:** resample whole weeks, because trades in the same week are correlated.
- **Placebo percentile:** shuffle the long/short positions at random many times and see where the actual result falls. If it sits in the middle, the signal is noise.
- No annualised Sharpe ratio: with few, clustered trades it would be misleading.

### The result

| Quantity | Value |
|---|---|
| Trades | 107 |
| Hit rate | 48% (38–58%): a coin flip |
| Mean return before costs | +0.09% per trade (−1.21% to +1.57%) |
| After one spread | **−0.77%** per trade (−2.07% to +0.73%) |
| Placebo percentile | 49: indistinguishable from random signs |

Say: "earns nothing before costs, negative after", not "loses money for sure" (the interval includes zero).

### Why knowing the KPI does not make money (the economic core of the talk)

1. The crowd's forecast is **public**. Anyone can read Kalshi's prices, so the stock price already reflects them.
2. The stock moves on the **surprise relative to the crowd**: the part nobody knew. That part becomes known only at the release.
3. The crowd's last-week revision does not predict the surprise (rank correlation about −0.15) or the return. The stock's return on the crowd's T-7 to T-1 revision is −0.1% per SD (p 0.76).

So accuracy about the KPI is not information the stock market lacks. This is consistent with the event study: the reaction happens at the release, with no drift before.

### Two more pre-registered rules (appendix slide)

- **Gap rule (M7b, pre-registered 18 Nov):** buy if the crowd expects better news than the analyst consensus, short if worse. 62 trades, hit rate 52%, net −1.83% per trade (−4.3% to +0.5%), placebo percentile 12. The gap *does* predict which side of the consensus the KPI lands on (66% of 134 in the full sample, p 0.0002), but not the stock return (R² 0.005). Beating analysts on the KPI is not the same as knowing what the stock has not priced.
- **Long-shot rule (M7c, pre-registered 28 Nov):** sell "yes" contracts priced 10c or less on Kalshi itself, betting on the favourite-longshot bias. Fee $0.07\cdot P\cdot(1-P)$ per contract. +1.18c per contract after fees, interval −0.90c to +2.77c: includes zero, so no reliable profit.

---

## 12. Extension: the CNN on belief paths

### The question

Everything so far uses the *final* distribution at T-1. Does the *path* of beliefs (drifting, jumping, settling) carry extra information about where the number will land?

### The idea (Jiang, Kelly & Xiu 2023)

JKX turned stock price charts into small images and showed that a convolutional neural network trained on millions of them predicts returns. We turned each market's price path into a small **3×16×30 image** and asked a small CNN where the outcome would land in the ladder.

### The obstacle and the workaround

A few hundred company events are far too few to train a CNN. Kalshi runs the same "above X" ladder format on many other outcomes (weather, crypto, index levels, macro), about 50,000 settled ladder events in total. So the CNN is **pre-trained** on those non-company ladders and then **fine-tuned** on company events, with a strict time split (training before a cut-off, testing after) so markets of the same week cannot leak across train and test.

### How it is scored

With the **log score** on 166 company test events: minus the log of the probability the model gave to the outcome that happened (lower is better). The baseline is the class frequencies: always predicting the historical share of each outcome class.

### The result

| Model | Log score (lower is better) |
|---|---|
| Class frequencies (baseline) | **1.016** |
| Pre-specified CNN | 1.223: worse (+0.21, interval +0.10 to +0.30) |
| Exploratory runs, 24,154 pre-training images, temperature scaling | 1.06–1.07: a tie at best |

**Reading.** What the CNN learned on other markets does not transfer, and a calibrated market leaves nothing for a pattern detector to find in the path. It is a negative result consistent with the rest of the talk. It is a small CNN in the JKX style (two convolution blocks instead of three, smaller images, a time split instead of a random split), not a replication, and the settings were fixed before any test result.

---

## 13. Credibility: pre-registration, frozen code and the out-of-sample test

### Why this matters

With ~50 regressions in the event-study tables and many possible choices, a sceptic can always ask: "did you search until something looked significant?" The project answers with three safeguards.

### Safeguard 1: pre-registration with git tags

Before running a test, the team wrote down the hypothesis, the sample, the statistic and the decision rule, committed it to GitHub and tagged the commit. Git timestamps prove the order. Pre-registered: the trading rule (M7), the CNN protocol (M8), the secondary analyses (M6b), A1–A4 (17 Nov, tag `frozen-2026-11-17`), the gap rule (18 Nov, tag `prereg-gaprule-2026-11-18`), the long-shot rule (28 Nov), and the live test A5 (30 Nov).

### Safeguard 2: the frozen-code out-of-sample test (A3)

On 17 November the code was frozen. On 3 December every KPI event released after the freeze was scored with exactly that code. Nothing could be tuned, because the events did not exist when the code was frozen.

**Result (3 Dec, tag `oos-final-2026-12-03`):**
- **3 level-KPI events** in 3 firms (KXBULL funded accounts, KXURBN stores, KXGTLB customers above $100k).
- **Median absolute log error 0.53%** (in-sample 0.95%); mean 0.47%.
- **3 of 3** inside the crowd's central 80% interval; PIT values 0.278, 0.488, 0.768.
- Percent KPIs (not pre-registered, descriptive): 4 events, median miss 0.88 points, 3 of 4 inside the 80% range.
- **No verdict:** the pre-registered rule computes a test only with at least 10 events in at least 5 weeks. So: "encouraging, not evidence".

**Why only 3.** 16 events could have been scored. 9 failed the frozen density-quality filter at T-1 (a larger share than in-sample), and the rest were released before the cutoff, lacked a firm-map row, or looked resolved. Nothing was dropped by hand; only one firm-map row (Five Below) was added before scoring, as the runbook allows.

### Safeguard 3: live forecasts

- **A5 (30 Nov):** a live test on every company ladder resolving by 4 December. One snapshot found **zero eligible ladders** (all 323 open company ladders settle in 2027 or later). The zero was reported and the window was not widened.
- **A4 (3 Dec):** the pre-registered rule picked the most-traded open ladder closing after 11 December: **Boeing commercial deliveries in 2026** (Kalshi ticker KXBAA-28JANDELIV). Snapshot 3 Dec 09:56 UTC; **crowd median 631, 80% range 610 to 648**; about 608,000 contracts traded on 10 strikes. Boeing reports the number in January 2027. Some strikes had not traded for over a week, so the range is a little stale. One event says nothing about accuracy; it is a forecast on record, checkable later.

### What we cannot claim (limits)

- A few hundred events, mostly from 2026.
- Hand-checked values and FactSet values: human spot-check pending.
- Benchmarks and free data cover only a few firms.
- The analyst test is borderline (p 0.051).
- The event-study slopes have p 0.08–0.12 on their own.
- About 265 events have unchecked release times; wrong dates would mostly add noise to the event study.

---

## 14. Synthesis

1. A Kalshi ladder is a survival function. Repaired from the centre outward and read at its median, it gives the crowd's forecast of a company number the day before the release.
2. That forecast misses by under 1% at the median, about five times less than a random walk. Its probabilities are honest: reliability slope 1.05 and flat PITs.
3. Free data beats it only where it covers the whole KPI (Coinbase). The crowd is usually closer than analysts (57 of 80), but the pre-registered average-gap test just misses.
4. Measuring the surprise in the crowd's own units (the PIT, turned into $z$), stocks move about 1.3–1.7% per unit of surprise at the release, with borderline significance and no drift before or after. The effect is partly, not wholly, the earnings surprise.
5. Because the crowd is public and the stock reacts only to what nobody knew, trading on the crowd earns nothing after costs. The same holds for the analyst-gap rule, the long-shot rule and a CNN on the price path.
6. The design is credible: tests were written down before running, the code was frozen, and three new events scored with the frozen code missed by 0.53%. Too few for a verdict, but encouraging.

**The one-line takeaway:** Kalshi's company-KPI markets are a free, accurate and honest gauge of what the market expects, at least as good as analysts most of the time; stocks price the surprise relative to that gauge at the release, which is exactly why there is no free money in it.

---

## 15. Active recall: the questions you will get

Try to answer each one out loud in under a minute before opening the answer.

**1. How do you turn a ladder of prices into a forecast?**
<details><summary>Answer</summary>
Each "above X" price is a point of the survival function Pr(KPI > X). We take the last traded price of every strike at 16:00 ET on the day before the release (carried forward, because most hours have no trade), repair the ladder so prices fall with the strike (outward from the mode, so noisy tails cannot move the centre), and read the median where the survival function crosses 50%, interpolating linearly inside the bin.
</details>

**2. Why the median and not the mean?**
<details><summary>Answer</summary>
The median depends only on the two strikes around 50%, which trade the most. The mean needs the tails, where cheap contracts are overpriced (favourite-longshot bias) and the outer bins are open-ended.
</details>

**3. How do you know the "pre-release" price is really before the release?**
<details><summary>Answer</summary>
The snapshot is the 16:00 ET close of the trading day before the release date, using only candles that end before it. Ladders that already look resolved (all strikes near 3c or 97c) are excluded, and so are events dated by a late filing. In the 54 hand-checked events, the 4 with a wrong date had already been excluded by the first guard. About 265 events remain unchecked: that is the main data caveat.
</details>

**4. Is 0.95% good, or are KPIs just easy to forecast?**
<details><summary>Answer</summary>
Against a random walk (last quarter's number) the crowd's error is 2.5% vs 12.7% on 62 events in 33 firms, closer in 92% of them. Against seasonal growth 3.0% vs 12.6%, but on 3 firms only. So it is good relative to what is freely available.
</details>

**5. What does a calibration slope of 1.05 mean?**
<details><summary>Answer</summary>
Regressing the 0/1 outcome of every strike on its price gives a slope of 1.05 (1.01–1.08): strikes priced at 70c come true about 70% of the time. A slope of 1 is perfect calibration.
</details>

**6. What is the PIT, and why should it be uniform?**
<details><summary>Answer</summary>
The PIT is the crowd's probability that the KPI ends below the value actually reported. If the crowd's distributions are right, the realised value is equally likely to fall in any slice of them, so PITs spread evenly between 0 and 1. Ours do (chi-square p 0.75): neither over- nor under-confident.
</details>

**7. You say the crowd beats analysts in 57 of 80 events, but the test is not significant. Which is it?**
<details><summary>Answer</summary>
Both are true and measure different things. The count (57 of 80, binomial p 0.0002) asks how often the crowd is closer. The pre-registered rule asks whether the average gap is different from zero, and needed both the DM test (p 0.038) and the week-block test (p 0.051) below 0.05. A few huge misses and correlated weeks weaken the average-gap test. So we say "usually closer", not "more accurate on average".
</details>

**8. How is the surprise measured, and why not just actual minus forecast?**
<details><summary>Answer</summary>
z = sign × Φ⁻¹(PIT): where the number landed in the crowd's own distribution, in normal units, positive for good news. Actual minus forecast is in different units for every KPI (cars, dollars, rides); z is unit-free and also accounts for how uncertain the crowd was.
</details>

**9. Your event-study coefficient is not significant in the main sample. Is there an effect?**
<details><summary>Answer</summary>
1.33% per unit of surprise in the main sample (p 0.12), 1.73% in the full sample (p 0.08): same sign and size, wide intervals. The mean signed announcement return is 2.4% with an adjusted t of 2.39. We read it as: prices move with the crowd's surprise at the release, with modest statistical support. We do not claim more.
</details>

**10. Why cluster by week and use a wild bootstrap?**
<details><summary>Answer</summary>
Releases bunch in the same weeks and share shocks, so events are not independent. With 44–58 week clusters, clustered standard errors are still too optimistic; the wild cluster bootstrap flips the sign of whole weeks' residuals under the null and rebuilds the t-statistic, keeping the within-week correlation. In the full sample the plain cluster p is 0.02, the bootstrap p 0.08: we quote the bootstrap.
</details>

**11. If the crowd is so accurate, why can't you trade on it?**
<details><summary>Answer</summary>
Because the crowd's forecast is public, so it is already in the stock price. The stock moves on the surprise relative to the crowd, which nobody knows before the release. The crowd's last-week revision predicts neither the surprise nor the return. The pre-specified rule has a 48% hit rate and −0.77% per trade after costs (interval includes zero).
</details>

**12. Is the KPI surprise just the earnings surprise?**
<details><summary>Answer</summary>
Partly. With the FactSet EPS surprise as a control the main-sample slope falls from 1.06% to 0.90% (p 0.31); the incremental R² is 0.008 in the main sample and 0.035 in the full sample. Gómez-Cram et al. find 0.022 for a market on EPS itself. So the KPI surprise has its own small contribution, not significant in the main sample.
</details>

**13. Does the market leak the number before the release?**
<details><summary>Answer</summary>
Pre-registered test: the crowd's median does not move toward the outcome in the final 24 hours more than in the same hours a week earlier (difference −0.003, p 0.46, 37 events). Caveat: release times are mostly filing times.
</details>

**14. Why show a CNN that failed?**
<details><summary>Answer</summary>
It was a pre-specified test of whether the path of beliefs adds information beyond the final distribution. It does not: 1.223 vs 1.016 for class frequencies, and a larger exploratory run only ties. A calibrated market leaves nothing for a pattern detector to find, consistent with the calibration and trading results.
</details>

**15. How many tests did you run? Is this a product of searching?**
<details><summary>Answer</summary>
The event-study tables have about 50 regressions. The ones we headline were fixed in advance: the announcement regression in the plan before any data, and the trading rule, CNN protocol, secondary analyses and A1–A4 committed with git tags before computing. Everything else is labelled robustness or secondary. We also scored new events with frozen code (A3).
</details>

**16. Why does the out-of-sample test have only 3 events, and why no verdict?**
<details><summary>Answer</summary>
Of 16 events released after the freeze, 9 failed the frozen quality filter and the rest were released before the cutoff, lacked a firm row or looked resolved; nothing was dropped by hand. The pre-registered rule needs at least 10 events in 5 weeks for a test. The 3 events missed by 0.53% and all fell inside the 80% range: encouraging, not evidence.
</details>

**17. Why doesn't your live forecast resolve before the talk?**
<details><summary>Answer</summary>
We tried: on 30 November we pre-registered a live test on every company ladder resolving by 4 December and found zero eligible (all open company ladders settle in 2027 or later). We reported the zero and did not widen the window. The pre-registered live forecast picked Boeing's 2026 deliveries (median 631, 80% range 610–648), which Boeing reports in January 2027.
</details>

**18. What would change your conclusions?**
<details><summary>Answer</summary>
The human spot-check finding errors in the checked values or dates; wrong release dates among the unchecked events (mostly noise in the event study); a different EPS source. Accuracy and calibration rest on the largest samples and are the most robust; the event-study and analyst results are the most fragile.
</details>

---

## 16. Sources

**Repository files used (all in `fbd-kalshi-kpi`):**
- `reports/slides_material/results_summary.md`: every headline number and its source table.
- `reports/slides_material/qa.md`: the hardest questions and agreed answers.
- `docs/methodology.md`: literature and method design.
- `docs/plan.md`: decisions D9, D11, D21 (prices, snapshots, main sample).
- `docs/preregistration_17nov.md`, `preregistration_18nov_gaprule.md`, `preregistration_28nov_longshot.md`, `preregistration_30nov_live.md`; `docs/oos_runbook.md`.
- `src/kpi/density.py`, `evaluation.py`, `eventstudy.py`, `prereg.py`: what each step actually computes.
- The A3/A4 report of 3 December 2026 (commit 8d6202e, tag `oos-final-2026-12-03`).

**Papers the project builds on** (as cited in `docs/methodology.md`):
- Gómez-Cram, Guo, Jensen & Kung (2025/26), "Financial Prediction Markets: A New Measure of Earnings Expectations".
- Diercks, Katz & Wright (2026), "Kalshi and the Rise of Macro Markets", FEDS 2026-010.
- Jiang, Kelly & Xiu (2023), "(Re-)Imag(in)ing Price Trends", *Journal of Finance*.
- Diebold & Mariano (1995); Harvey, Leybourne & Newbold (1997); Qu, Timmermann & Zhu (2024).
- Cameron, Gelbach & Miller (2008); Kolari & Pynnönen (2010); Corwin & Schultz (2012).
- Bürgi, Deng & Whelan (2025/26), "Makers and Takers" (Kalshi fees and favourite-longshot bias).

---

## 17. Reconstruction note

- **Numbers.** In-sample numbers are from the run of 17 November 2026 (`results_summary.md`); A3/A4 are from 3 December 2026. If a number on a slide differs from this guide, the repository tables are the authority.
- **Data checks pending.** The 54 hand-checked events and 10 FactSet rows still await a human spot-check, and every slide says so.
- **Week-block test.** This guide describes the analyst test's "week-block" p-value as a test that treats each release week as one unit; the exact implementation (block-mean t-test or block bootstrap) is in `tools/run_m4.py` if a question goes into that detail.
- **CNN details** (number of outcome classes, the PIT head) are summarised from `qa.md`; the full protocol is in the CNN pre-registration in `docs/decisions.md` and `kaggle/cnn_train/`.
