# Turn Kalshi KPI ladders into tested forecasts

The project should present itself as the **multi-strike, operating-KPI extension of Gómez-Cram, Guo, Jensen & Kung**. Their paper already shows that single-threshold Polymarket "will EPS beat?" prices forecast earnings about as well as analysts and add explanatory power for announcement returns ([Gómez-Cram et al.](https://www.hhs.se/contentassets/fa9e2f0927584e4c8ba7b098a98ccf2a/financial_prediction_markets.pdf)). The method for turning a Kalshi strike ladder into a probability distribution also already exists: Diercks, Katz & Wright worked it out for Fed and CPI markets, and Angelini refined it ([FEDS 2026-010](https://www.federalreserve.gov/econres/feds/files/2026010pap.pdf); [Angelini](https://arxiv.org/abs/2606.30040)). What the research team did **not** find is any study of Kalshi *company-KPI* ladders. Nobody has built full implied KPI distributions, tested whether the crowd knows more than free alternative data, or related implied dispersion and PIT-standardized surprises to equity returns. Those are the project's genuine contributions. The recommended design has six parts:

1. Extract each event's implied distribution with the Diercks–Katz–Wright recipe. Use a monotone parametric fit as a robustness check.
2. Because there is no analyst KPI consensus, evaluate the crowd against a ladder of mechanical benchmarks using scale-free log losses, panel Diebold–Mariano tests and proper scoring rules.
3. Run Fair–Shiller and Chong–Hendry encompassing tests of crowd versus alt-data nowcast for Coinbase, Lyft, Uber and possibly Tesla. Treat these as small-sample case studies, not headline p-values.
4. Run a short-window event study with PIT-based surprises, inference that is robust to many events falling on the same dates, and placebo tests.
5. Report a pre-registered trading rule with week-block bootstrap confidence intervals.
6. Before running any test, handle the definition traps: Uber Trips include Delivery, Lyft Rides include bikes, scooters and possibly FREENOW, NYC TLC data is published with a lag, longshot contracts are overpriced, and Kalshi's own Coinbase "$296B" forecast is inconsistent with its own ladder.

Verification flags are given throughout. Several classic econometrics references are cited from standard bibliographic knowledge and were not re-opened in this research session.

## The closest prior work answers "can a binary bet forecast EPS?", not "what does the crowd's KPI distribution know?"

### Gómez-Cram et al. set the template the project should extend

Gómez-Cram, Guo, Jensen & Kung, "Financial Prediction Markets: A New Measure of Earnings Expectations" (first version December 2025, revised March 2026), studies about **299 Polymarket EPS-beat markets between 15 September and 15 November 2025** ([PDF](https://www.hhs.se/contentassets/fa9e2f0927584e4c8ba7b098a98ccf2a/financial_prediction_markets.pdf)).

**How they read prices.** They treat a contract's price as the physical probability of a beat. Their argument is that the contract is short-dated and the risk is firm-specific, so the risk premium should be close to zero. To turn one beat probability into a point forecast they use a **location-shift trick**: all standardized surprises are assumed to share a common shape G, estimated from pooled realized surprises, and each firm-quarter differs only by a location μ = −G⁻¹(1−p). This gives an implied EPS forecast F^M = F − P·G⁻¹(1−p), where F is the analyst consensus and P the pre-announcement stock price ([PDF](https://www.hhs.se/contentassets/fa9e2f0927584e4c8ba7b098a98ccf2a/financial_prediction_markets.pdf)).

**Accuracy.** The markets classify beats and misses correctly **68% of the time at 7 days before the announcement, rising to 77% at 1 day**, against 62% for analysts. There is no formal test, and the two samples differ. Implied-EPS R² is 0.734 against 0.731 for analysts. Mincer–Zarnowitz slopes are 0.89–0.97, and a slope of 1 (an unbiased forecast) cannot be rejected. A Coibion–Gorodnichenko regression gives a coefficient of −0.45 on 3-day revisions, which points to short-horizon overreaction. Market price changes lead analyst consensus revisions ([PDF](https://www.hhs.se/contentassets/fa9e2f0927584e4c8ba7b098a98ccf2a/financial_prediction_markets.pdf)).

**Stock returns.** Regressing the announcement return on the analyst surprise alone gives R² 0.036. Adding the prediction-market surprise raises it to **0.058, a 61% increase**, with both coefficients significant. A one-point change in beat probability is worth **about 5bp of announcement return** ([PDF](https://www.hhs.se/contentassets/fa9e2f0927584e4c8ba7b098a98ccf2a/financial_prediction_markets.pdf)).

**What the paper does not do.** It does not study Kalshi, revenue or KPI contracts, multi-strike distributions, the favorite-longshot bias, or post-earnings drift ([PDF](https://www.hhs.se/contentassets/fa9e2f0927584e4c8ba7b098a98ccf2a/financial_prediction_markets.pdf)).

The paper hands the project four ready-made pieces: an accuracy table, efficiency tests, a CAR regression that reports incremental R², and a magnitude to benchmark against. It also shows that "first to study prediction markets on corporate results" would be a false claim. Bloomberg reported in April 2026 that quant funds see an edge in these Polymarket forecasts, but the research team saw only the headline, not the article text ([Bloomberg](https://bloomberg.com/news/articles/2026-04-16/wall-street-quants-see-an-edge-in-polymarket-earnings-forecasts)).

### Diercks–Katz–Wright supplies the density method and evaluation, but only for macro outcomes

Diercks, Katz & Wright, "Kalshi and the Rise of Macro Markets" (FEDS 2026-010 and NBER w34702, February 2026; revised September 2026 for the ECB conference), is the methodological backbone for the density side ([FEDS PDF](https://www.federalreserve.gov/econres/feds/files/2026010pap.pdf); [ECB version](https://www.ecb.europa.eu/press/conferences/shared/pdf/20261005_monpolconf/Wright_paper.pdf)).

**How they build a distribution.** The price of an "above X" contract is read as Pr(outcome > X). The probability of each bin is the difference between the prices of adjacent strikes. If a strike does not trade on a day, its last traded price is carried forward. When neighbouring strikes have tied prices, the probability is assigned to the outcome nearer the mode. The cumulative distribution must be monotone, and they enforce this **building outward from the mode**, so that noisy tail prices cannot contaminate the centre. They use last trades rather than bid-ask midpoints, because midpoints on wide-spread tail strikes produced error spikes ([FEDS PDF](https://www.federalreserve.gov/econres/feds/files/2026010pap.pdf)).

**How they evaluate it.** Kalshi is compared with Bloomberg consensus using MAE, RMSE and Diebold–Mariano tests. Calibration of the whole distribution is checked with PIT tests using Rossi–Sekhposyan bootstrap p-values. Daily changes in the distribution's moments are regressed on news surprises with HC3 standard errors.

**Results.** Kalshi is **"never significantly worse" than consensus**. For headline CPI it is significantly better: the Kalshi mean has RMSE 0.080 against 0.100 for Bloomberg ([FEDS PDF](https://www.federalreserve.gov/econres/feds/files/2026010pap.pdf)).

**Version differences.** The February version reported some evidence that risk premia tilt the odds toward higher inflation and unemployment. The September version reports no significant risk-premium distortion and calibration plots that sit on the 45° line. Cite whichever version you use ([ECB version](https://www.ecb.europa.eu/press/conferences/shared/pdf/20261005_monpolconf/Wright_paper.pdf)).

DKW cite Gómez-Cram et al. as concurrent work but study no company markets themselves.

### What remains novel

Against these two papers, the project has five defensible claims:

1. **Kalshi company-KPI ladders.** Deliveries, trading volume, rides and bookings rather than EPS, with a full distribution (median, dispersion, skew) instead of one beat probability.
2. **A different question.** With no analyst KPI consensus available, the project asks whether the crowd knows more than *free public data* and mechanical models. That is an encompassing question. The research team found no paper that combines prediction-market prices with alternative-data nowcasts for firm KPIs.
3. **Second-moment tests.** Does implied dispersion or skew predict the absolute size of the announcement return? No paper found tests this.
4. **PIT-standardized surprises.** These are comparable across very different KPIs, which the single-threshold design cannot produce.
5. **Cleaner event timing for some firms.** Some KPIs come in a standalone release before earnings. Tesla deliveries are the main example. These events separate the KPI news from the EPS news.

The sample is also longer: about 350 events across 2024–2026, against Gómez-Cram's two months.

Kalshi's institutional move into this space is recent. Benzinga, Kalshi and Fiscal.ai announced a KPI-data collaboration "to inform the creation and settlement of markets based on corporate performance" ([PR Newswire](https://www.prnewswire.com/news-releases/benzinga-kalshi-and-fiscalai-collaborate-to-expand-prediction-markets-with-company-kpi-data-302748724.html)). The two copies of the announcement disagree on the date: 21 April 2026 in the PR Newswire release, 12 May 2026 in a FISD repost ([FISD](https://fisd.net/benzinga-kalshi-fiscalai-collaborate-to-expand-prediction-markets-with-company-kpi-data/)).

**Limits of the novelty search.** It covered arXiv, SSRN via web search, Kalshi Research and news. It did not query Google Scholar or NBER directly, and one SSRN paper on price discovery in modern prediction markets could not be read ([Ng et al., SSRN 5331995](https://papers.ssrn.com/abstract=5331995)). Word novelty as "to our knowledge."

The adjacent literature gives the project its other half. Accounting research has shown since the 1990s that non-financial KPIs carry information beyond EPS. **Givoly, Li, Lourie & Nekrasov (2019)** find KPI news incrementally informative, but less so when the KPI's definition is not fully disclosed or changes over time ([RePEc](https://ideas.repec.org/a/spr/reaccs/v24y2019i4d10.1007_s11142-019-09514-y.html)). All of that work measures expectations with analyst KPI consensus from I/B/E/S or FactSet. The Kalshi crowd is a free, market-traded substitute, which is exactly the gap the project fills.

## The reading list, ranked from must-read to background

**Status legend.**
- **Verified:** full text or substantial content was read during the research session.
- **Abstract verified:** only the abstract or listing was read.
- **Prior knowledge:** a standard reference cited from background knowledge, with a DOI, not re-opened. Check pages before quoting numbers.
- **Unverified:** only the title or snippet was seen.

### Tier 1: read these first (they define the design)

| # | Source | What it gives the project methodologically | Status |
|---|---|---|---|
| 1 | Gómez-Cram, Guo, Jensen & Kung (2025/26), "Financial Prediction Markets" ([PDF](https://www.hhs.se/contentassets/fa9e2f0927584e4c8ba7b098a98ccf2a/financial_prediction_markets.pdf)) | The direct predecessor. Price read as a probability; location-shift implied forecast; accuracy, Mincer–Zarnowitz and Coibion–Gorodnichenko tests; lead-lag against analyst revisions; CAR regression on market and analyst surprises with incremental R²; price snapshots at 4pm ET, 7/5/3/1 days before the announcement. | Verified |
| 2 | Diercks, Katz & Wright (2026), FEDS 2026-010 and Sept 2026 ECB version ([FEDS](https://www.federalreserve.gov/econres/feds/files/2026010pap.pdf); [ECB](https://www.ecb.europa.eu/press/conferences/shared/pdf/20261005_monpolconf/Wright_paper.pdf)) | The ladder-to-density recipe (differencing, carry-forward, ties to the mode, monotone outward from the mode); last trade versus mid; mean, median and mode compared with consensus by Diebold–Mariano; PIT calibration tests; event studies on distribution moments. | Verified |
| 3 | Angelini (2026), "The Shape of Macroeconomic Beliefs" ([arXiv 2606.30040](https://arxiv.org/abs/2606.30040)) | An alternative clean-up (truncate negative bin masses, then renormalize); a "conservative midpoint" for the open tail bins; snapshots at seven horizons with staleness recorded; tail probabilities and AUCs; entropy as an uncertainty measure. | Verified |
| 4 | Bürgi, Deng & Whelan (2025/26), "Makers and Takers" ([PDF](https://www.karlwhelan.com/Papers/Kalshi.pdf)) | Kalshi favorite-longshot bias by category; the taker-fee formula 0.07·P·(1−P); sample filters (volume ≥ $1,000, spread ≤ 20c, market open ≥ 24h); Mincer–Zarnowitz tests clustered by event. | Verified |
| 5 | Le (2026), "Decomposing Crowd Wisdom" ([arXiv 2602.19520](https://arxiv.org/abs/2602.19520)) | A logistic recalibration you can apply directly, logit(q) = a + b·logit(p); finance-market calibration by horizon (well calibrated within 24h, underconfident beyond a week). | Verified |
| 6 | Froot, Kang, Ozik & Sadka (2017), *JFE* 125(1) ([RePEc](https://econpapers.repec.org/RePEc:eee:jfinec:v:125:y:2017:i:1:p:143-162); [NBER w22366](https://www.nber.org/papers/w22366)) | The template for "alt-data nowcast → surprise → CAR", including the split between within-quarter and post-quarter signals. | Abstract verified |
| 7 | Qu, Timmermann & Zhu (2024), "Comparing Forecasting Performance with Panel Data," *IJF* 40(3) ([EconPapers](https://econpapers.repec.org/RePEc:eee:intfor:v:40:y:2024:i:3:p:918-941); [WP PDF](https://rady.ucsd.edu/_files/faculty-research/timmermann/Panel_DM.pdf)) | Panel Diebold–Mariano tests. The time-block Ibragimov–Müller and randomization versions are robust to correlation across firms within an earnings season. | Verified (WP) |
| 8 | Kolari & Pynnönen (2010), *RFS* 23(11) ([SSRN](https://papers.ssrn.com/abstract=1830364)) | Shows that event-date clustering makes naive t-tests over-reject, and gives an adjusted BMP test. | Abstract verified; correction formula from prior knowledge |
| 9 | MacKinnon, Nielsen & Webb (2023), "Cluster-robust inference," *J. Econometrics* 232(2) ([arXiv](https://arxiv.org/abs/2205.03285v1)) | How to choose the cluster level; CV3 standard errors; wild cluster bootstrap variants; checks for influential clusters. | Verified |
| 10 | Givoly, Li, Lourie & Nekrasov (2019), *RAS* 24(4) ([RePEc](https://ideas.repec.org/a/spr/reaccs/v24y2019i4d10.1007_s11142-019-09514-y.html)) | Evidence that KPIs are informative beyond EPS; definitional instability as a measurement problem. The positioning paper on the accounting side. | Abstract verified |

### Tier 2: method references you will cite in the methodology section

| # | Source | Contribution | Status |
|---|---|---|---|
| 11 | Gürkaynak & Wolfers (2006), NBER w11929 ([NBER](https://www.nber.org/papers/w11929)) | The historical precedent: implied distributions from digital options on macro releases, compared with surveys and used to explain asset-price reactions. | Prior knowledge |
| 12 | Diebold & Mariano (1995) ([DOI](https://doi.org/10.1080/07350015.1995.10524599)); Harvey, Leybourne & Newbold (1997) ([DOI](https://doi.org/10.1016/S0169-2070(96)00719-4)); `dieboldmariano` package ([GitHub](https://github.com/edoannunziata/dieboldmariano)) | Tests of equal accuracy, with a small-sample correction. | Papers prior knowledge; package verified |
| 13 | Fair & Shiller (1989) ([DOI](https://doi.org/10.2307/1926979)); Chong & Hendry (1986) ([DOI](https://doi.org/10.2307/2297611)); Harvey, Leybourne & Newbold (1998) ([RePEc](https://econpapers.repec.org/RePEc:bes:jnlbes:v:16:y:1998:i:2:p:254-59); [implementation docs](https://macroforecast.readthedocs.io/en/stable/encyclopedia/l6/equal_predictive_test/harvey_newbold_encompassing.html)) | Encompassing tests: does the crowd add information beyond the alt-data forecast? | Prior knowledge; HLN docs verified |
| 14 | Gneiting (2011) ([DOI](https://doi.org/10.1198/jasa.2011.r10138)); Gneiting & Raftery (2007) ([DOI](https://doi.org/10.1198/016214506000001437)); Gneiting, Balabdaoui & Raftery (2007) ([DOI](https://doi.org/10.1111/j.1467-9868.2007.00587.x)) | Match the loss to the statistic you report (median → absolute error, mean → squared error); proper scoring rules (log score, CRPS); PIT histograms. | Prior knowledge |
| 15 | Vincenzi & Zhao, "Industry Expert Analysts and KPI Forecasts," Bocconi WP ([PDF](https://www.bayes.citystgeorges.ac.uk/__data/assets/pdf_file/0007/799819/Roberto-Vincenzi-Industry-Expert-Analysts-and-KPI-Forecasts.pdf)) | Symmetric-percentage KPI error; sign-flipping for "bad" KPIs; FactSet KPI coverage. Bocconi authors, so a natural local contact. | Verified |
| 16 | Jegadeesh & Livnat (2006), *JAE* 41 ([DOI](https://doi.org/10.1016/j.jacceco.2005.10.003)) | The revenue surprise (SURGE) adds to SUE for both announcement returns and drift. The template for "a non-EPS surprise beyond EPS." | Prior knowledge |
| 17 | Da & Huang (2020), *Management Science* ([author PDF](https://www3.nd.edu/~zda/crowd.pdf)) | Crowd-consensus construction; "horse-race" win rates; consensus error = average individual error − diversity; double clustering. | Verified |
| 18 | Jame, Johnston, Markov & Wolfe (2016), *JAR* ([IDEAS](https://ideas.repec.org/a/bla/joares/v54y2016i4p1077-1110.html)); Bartov, Faurel & Mohanram (2018), *TAR* ([manuscript](https://www.bayes.citystgeorges.ac.uk/__data/assets/pdf_file/0005/373154/Bartov-Faurel-Mohanram-July-18-2017-TAR-FINAL-VERSION.pdf)) | Incremental information from crowd forecasts. Timing that avoids overlap: measure the crowd over [−10,−2] and returns over [−1,+1]. | Jame abstract verified; Bartov verified |
| 19 | Babii, Ghysels & Striaukas (2022), *JBES* ([RePEc](https://econpapers.repec.org/RePEc:taf:jnlbes:v:40:y:2022:i:3:p:1094-1106)); Babii, Ball, Ghysels & Striaukas (2023) ([arXiv](https://arxiv.org/abs/2307.02673v1)) | Sparse-group-LASSO MIDAS for mixed-frequency data (R `midasml`); evidence that pooling across firms beats firm-by-firm models. | Abstract verified |
| 20 | Wu & Levinson (2022), *Frontiers in Future Transportation* ([article](https://www.frontiersin.org/articles/10.3389/ffutr.2022.876880/full)) | On NYC TLC data, a simple average of models beat stacking, RF and GBM ensembles when training data were limited. | Verified |
| 21 | Hirshleifer, Lim & Teoh (2009) ([EconPapers](https://econpapers.repec.org/RePEc:bla:jfinan:v:64:y:2009:i:5:p:2289-2325)); DellaVigna & Pollet (2009) ([NBER](https://www.nber.org/papers/w11683)); Berkman & Truong (2009) ([DOI](https://doi.org/10.1111/j.1475-679X.2008.00311.x)) | Investor distraction on busy announcement days; inattention on Fridays; day-0 alignment for releases after the close. | Citations verified; magnitudes prior knowledge |
| 22 | Breeden & Litzenberger (1978) ([JSTOR](https://www.jstor.org/stable/2352653)); Figlewski (2010) ([SSRN](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1256783)); Malz (2014) ([FRBNY](https://www.newyorkfed.org/research/staff_reports/sr677.html)); Engelberg, Manski & Williams (2009) ([DOI](https://doi.org/10.1198/jbes.2009.0003)) | Options-density logic: a digital option price is a survival probability. Tail extrapolation; spline interpolation for sparse strikes; generalized-beta fits to sparse histograms. | Prior knowledge |
| 23 | Wolfers & Zitzewitz (2006) ([NBER](https://www.nber.org/papers/w12200)); Manski (2006) ([DOI](https://doi.org/10.1016/j.econlet.2006.01.004)); Snowberg & Wolfers (2010) ([DOI](https://doi.org/10.1086/655844)) | When a price equals the mean belief and when it is only a quantile; why the favorite-longshot bias arises. | Prior knowledge |
| 24 | Cameron, Gelbach & Miller (2008) ([DOI](https://doi.org/10.1162/rest.90.3.414)); Ibragimov & Müller (2010) ([DOI](https://doi.org/10.1198/jbes.2009.08046)); Sefcik & Thompson (1986) ([DOI](https://doi.org/10.2307/2491136)); Young (2019) ([DOI](https://doi.org/10.1093/qje/qjy029)) | Inference with few clusters: wild bootstrap, group-wise t-tests, portfolio regressions, randomization inference. | Prior knowledge |
| 25 | Hansen, Lunde & Nason (2011), Model Confidence Set ([DOI](https://doi.org/10.3982/ECTA5771)); Timmermann (2006) ([DOI](https://doi.org/10.1016/S1574-0706(05)01004-9)); Smith & Wallis (2009) ([DOI](https://doi.org/10.1111/j.1468-0084.2008.00541.x)) | Choosing the set of best forecasts; why equal-weight combinations are hard to beat. | Prior knowledge |

### Tier 3: background, data documentation, and items to treat with caution

These are worth skimming but not worth building on.

**Background papers.**
- Katona, Painter, Patatoukas & Zeng (2025, *JFQA* 60(2)) on satellite data and informed trading ([IDEAS](https://ideas.repec.org/a/cup/jfinqa/v60y2025i2p551-579_1.html)). Abstract verified.
- Chen, Liu & Wu on app downloads, with "abnormal" signals defined against the trailing ten quarters ([AEA 2025](https://www.aeaweb.org/conference/2025/program/paper/tsKtGb3z)). Abstract verified.
- Cardozo & Rivero-Wildemauwe on Polymarket's favorite-longshot bias. Their measured bias flips sign depending on how trades are weighted, and they cluster by parent event ([arXiv 2609.12878](https://arxiv.org/abs/2609.12878)). Verified.
- Kim et al. on earnings-call *mention* markets, which use the market price as a prior for an LLM ([arXiv 2602.21229](https://arxiv.org/abs/2602.21229)). Verified abstract.
- So (2013) on "characteristic forecasts" as a benchmark for analysts ([IDEAS](https://ideas.repec.org/a/eee/jfinec/v108y2013i3p615-640.html)). Abstract verified.
- Kolari & Pynnönen (2011) rank tests ([DOI](https://doi.org/10.1016/j.jempfin.2011.08.003)), Sullivan, Timmermann & White (1999) ([DOI](https://doi.org/10.1111/0022-1082.00163)), Harvey, Liu & Zhu (2016) ([DOI](https://doi.org/10.1093/rfs/hhv059)) and Corwin & Schultz (2012) ([DOI](https://doi.org/10.1111/j.1540-6261.2012.01729.x)). All prior knowledge.

**Data documentation, all verified.**
- Kalshi API index ([docs](https://docs.kalshi.com/llms.txt)).
- Coinbase Q3'25 shareholder letter ([SEC](https://www.sec.gov/Archives/edgar/data/1679788/000167978825000207/q325shareholderletter.htm)).
- Lyft Q3 2025 release ([SEC](https://www.sec.gov/Archives/edgar/data/1759509/000162828025049556/lyft-20250930xpressrelease.htm)).
- Uber Q4 2025 release ([BusinessWire](https://www.businesswire.com/news/home/20260204947622/en/Uber-Announces-Results-for-Fourth-Quarter-and-Full-Year-2025)).

**Read with caution, or treat as unverified.**
- Kalshi Research's own calibration papers ([list](https://kalshi.com/research/publications)). The content was not read, and Kalshi has an obvious conflict of interest.
- "Toward Black Scholes for Prediction Markets" ([arXiv 2510.15205](https://arxiv.org/pdf/2510.15205)). Title only.
- Lee, Lee & Lee on Kalshi crypto ladders compared with Deribit options ([SSRN 6748186](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6748186)). Title only, but potentially useful because those ladders have the same structure as KPI ladders.
- Krause on Kalshi macro efficiency ([SSRN 7119120](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7119120)). Title only.

**Two citations from the original brief are wrong.** Zhu (2019, *RFS*) is titled "Big Data as a Governance Mechanism" ([IDEAS](https://ideas.repec.org/a/oup/rfinst/v32y2019i5p2021-2061..html)). It supports the motivation but offers no nowcasting method. No paper matching "Dichev & Qian, nowcasting revenues with credit card data" could be found; treat it as a mis-citation.

## A seven-step methodology the group can implement in Python

The pipeline has seven steps. Each builds on the previous one, and every modelling choice below is either taken from a cited paper or marked as the team's own inference.

### Step 1: Build the event table before touching prices

Download the Kalshi data in three stages:
1. Pull series, then events, then each event's markets.
2. Pull daily candlesticks with `period_interval=1440`.
3. For markets settled before Kalshi's "historical cutoff", use the separate `GET /historical/markets/{ticker}/candlesticks` endpoint. `Get Historical Cutoff Timestamps` tells you which side of the cutoff a market is on.

Trades can be pulled with a filter for block trades, and there are endpoints listing fee changes ([Kalshi docs](https://docs.kalshi.com/llms.txt)). The exact candlestick field names (bid, ask and price OHLC, open interest) were not confirmed, so check the API reference first.

For each event, record:
- the KPI and its exact contract wording;
- the realized value from the company filing;
- whether the KPI is released in a standalone release or with earnings;
- the release timestamp, before the open or after the close;
- a sign that makes "+" mean good news. Vincenzi & Zhao flip the sign of KPIs such as churn or costs ([PDF](https://www.bayes.citystgeorges.ac.uk/__data/assets/pdf_file/0007/799819/Roberto-Vincenzi-Industry-Expert-Analysts-and-KPI-Forecasts.pdf)).

Then apply Whelan-style liquidity filters: event volume of at least $1,000 and a closing spread of 20c or less per strike ([Whelan et al.](https://www.karlwhelan.com/Papers/Kalshi.pdf)). Report how many events survive.

### Step 2: Extract a distribution from each ladder, simply first, then smoothly

**Baseline (DKW/Angelini).**
1. **Pick the snapshot.** Use the last daily close strictly before the KPI release, in line with Gómez-Cram's 4pm ET convention. Add a horizon grid of T−7, T−3 and T−1 days to ask "how early does the crowd know?"
2. **Pick the price.** Use the last traded price per strike, carrying stale strikes forward and recording how many days old each one is. DKW and Angelini both do this, and DKW found that mids produced worse errors ([FEDS PDF](https://www.federalreserve.gov/econres/feds/files/2026010pap.pdf); [Angelini](https://arxiv.org/abs/2606.30040)).
3. **Turn prices into survival points.** Each "above X_j" price is a point S(X_j) = Pr(KPI > X_j) on the survival function.
4. **Make it monotone.** Repair non-monotone points outward from the mode (DKW), or truncate negative bin masses and renormalize (Angelini).
5. **Compute bin masses and moments.** Bin masses are differences of adjacent S values. Report mean, median, mode, standard deviation, skew and entropy from bin midpoints. Give the open tail bins a "conservative midpoint" one grid-width beyond the outermost strike.

The median, where S crosses 0.5, is the most robust point forecast. It depends only on the two central strikes, and DKW find the median and mode at least as accurate as the mean.

**A worked example using Kalshi's own published Lyft Q1 2026 ladder.** The prices were >240M rides at 83%, >245M at 34% and >250M at 8% ([Kalshi News](https://news.kalshi.com/p/earnings-report-kalshi-kpi-forecast-airbnb-coinbase-lyft-q1-2026)).

| Bin | Probability | Midpoint used |
|---|---|---|
| Below 240M | 17% | 237.5M (tail) |
| 240–245M | 49% | 242.5M |
| 245–250M | 26% | 247.5M |
| Above 250M | 8% | 252.5M (tail) |

These bins give:
- **mean ≈ 243.8M**;
- **median ≈ 243.4M**, by linear interpolation of where S crosses 0.5;
- **standard deviation ≈ 4.2M**, about 1.7% of the mean.

The calculation takes about five lines of pandas.

**Upgrade and robustness checks** (the team's inference, adapted from the options-density literature):
- **Monotone repair by isotonic regression.** Replace the "outward from the mode" rule with weighted isotonic regression, `sklearn.isotonic.IsotonicRegression(increasing=False)`, with weights of volume or 1/spread.
- **Parametric fit.** Fit a two- or three-parameter distribution to the survival points by weighted least squares: normal, skew-normal or lognormal, with `scipy.optimize.least_squares` and `scipy.stats.*.sf`. With a median of 8 strikes the parameters are well identified.
- **Monotone interpolation with parametric tails.** Interpolate with `scipy.interpolate.PchipInterpolator`, which preserves monotonicity, and append parametric tails in the spirit of Figlewski ([SSRN](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1256783)). Malz's clamped spline is the sparse-strike alternative ([FRBNY](https://www.newyorkfed.org/research/staff_reports/sr677.html)).
- **Gómez-Cram generalized to many strikes.** Estimate a location μ and scale σ for each event by least squares across all strikes, against a pooled standardized-surprise shape G.
- **Recalibration.** Re-estimate everything after applying Le's correction p* = p^θ/(p^θ+(1−p)^θ) to each strike ([Le](https://arxiv.org/abs/2602.19520)).

Report the moments from the discrete baseline and from the parametric fit side by side. KPI ladders cover wide continuous ranges, so the tail assumption moves the mean much more than the median.

### Step 3: Build a benchmark ladder, since there is no analyst KPI consensus

Without an analyst consensus, the crowd must beat mechanical forecasts to be interesting. Report six benchmarks:
1. **Random walk:** the last reported KPI.
2. **Seasonal random walk with trailing growth:** same quarter last year times trailing year-on-year growth. Bartov et al. use a seasonal random walk with drift ([manuscript](https://www.bayes.citystgeorges.ac.uk/__data/assets/pdf_file/0005/373154/Bartov-Faurel-Mohanram-July-18-2017-TAR-FINAL-VERSION.pdf)).
3. **Company guidance midpoint**, where it exists.
4. **A pooled "characteristic" growth model.** Regress log KPI growth on lagged growth, seasonal growth and sector dummies, estimated with an expanding window. This is the analogue of So (2013) ([IDEAS](https://ideas.repec.org/a/eee/jfinec/v108y2013i3p615-640.html)).
5. **The alt-data nowcast** (Step 5), for the four firms that have one.
6. **Combinations** of the above.

Every benchmark also needs a predictive *distribution* so it can be scored with CRPS. A lognormal with each firm's historical error variance is enough.

### Step 4: Evaluate accuracy, calibration and efficiency in scale-free units

Tesla deliveries, Coinbase dollar volume and Lyft rides live on wildly different scales. Do all point evaluation in logs:
- **Absolute log error** |ln A − ln F| for the median.
- **Squared log error** for the mean of log KPI. This pairing is Gneiting's consistency rule ([DOI](https://doi.org/10.1198/jasa.2011.r10138)).
- **MASE-style scaled errors**, which divide by each firm's mean seasonal-naive error. Hyndman & Koehler explain why MAPE should not be the headline ([DOI](https://doi.org/10.1016/j.ijforecast.2006.03.001)).
- **Geometric mean across firms of MAE_crowd/MAE_bench** as the headline number ([Davydenko & Fildes](https://doi.org/10.1016/j.ijforecast.2012.09.002)).

**Comparing accuracy across the full panel** (crowd vs benchmarks, about 350 events):
1. Compute each event's loss differential, d_i = loss of the crowd − loss of the benchmark.
2. Group events into K calendar blocks, for example announcement months, with K ≈ 6–10.
3. Run the Qu–Timmermann–Zhu time-block t-test on the block means.

This stays valid when firms in the same earnings season are correlated. Their Ibragimov–Müller critical values hold for 2 ≤ K ≤ 14 at α ≤ 0.1 ([Panel DM PDF](https://rady.ucsd.edu/_files/faculty-research/timmermann/Panel_DM.pdf)). Add Da–Huang horse-race win rates (the share of events where the crowd is closer) with a binomial sign test ([Da & Huang](https://www3.nd.edu/~zda/crowd.pdf)).

**Comparing accuracy on small per-firm samples:** use `dieboldmariano.dm_test(..., harvey_correction=True)` ([GitHub](https://github.com/edoannunziata/dieboldmariano)). For n below about 10, add exact sign and Wilcoxon tests via `scipy.stats`.

**Evaluating the whole distribution:**
- Compute each event's **PIT value**, the crowd CDF evaluated at the realized KPI. Under correct calibration these values are uniform, and pooling them across firms is automatically scale-free.
- Compute the **ranked probability score**, the discrete version of CRPS over the bins.
- Compute the **log score**, with a floor around 1% so empty bins do not produce infinite penalties.
- Each "above X" strike is also a binary forecast, so roughly 350 × 8 ≈ 2,800 strike outcomes are available for Brier scores and a reliability diagram (CORP method: [Dimitriadis et al.](https://doi.org/10.1073/pnas.2016191118)). **Bootstrap by event**, because a single realized KPI resolves every strike in that event.

**Efficiency tests:**
- A **Mincer–Zarnowitz regression** of ln A on ln F_crowd, testing intercept 0 and slope 1.
- **Nordhaus/Coibion–Gorodnichenko revision tests** on each event's daily path of implied medians: do revisions autocorrelate, and does the latest revision predict the final error? Gómez-Cram's −0.45 coefficient is the benchmark ([PDF](https://www.hhs.se/contentassets/fa9e2f0927584e4c8ba7b098a98ccf2a/financial_prediction_markets.pdf)).
- An **interaction of accuracy with market volume**, the Kalshi analogue of Jame et al.'s finding that crowd value rises with the number of contributors ([IDEAS](https://ideas.repec.org/a/bla/joares/v54y2016i4p1077-1110.html)).

### Step 5: Design the alt-data nowcasts honestly, then run encompassing tests

**Training sample.** Fit each nowcast on every quarter where both the alt data and the reported KPI exist, roughly from 2019 onward. The Kalshi quarters then serve only as the out-of-sample evaluation set. This is the biggest small-sample lever available (the team's inference). Use year-on-year log growth rather than estimating seasonal dummies.

**Firm-by-firm specifications:**
- **Coinbase.** Coinbase defines Trading Volume as **spot matched trades only**, and reports derivatives separately ([Q3'25 letter](https://www.sec.gov/Archives/edgar/data/1679788/000167978825000207/q325shareholderletter.htm)). Model reported volume ÷ Exchange-API volume as a slowly varying ratio. A local-level model or a trailing 4-quarter mean is enough. Test whether the ratio moves with the consumer share of volume.
- **Lyft.** Use a share model: log Rides = log NYC_signal + log s_q, where the coverage share s_q follows a random walk, estimated with `statsmodels` `UnobservedComponents` (the team's inference). Add Citi Bike trips as a second component, since Lyft's Rides include bike and scooter rides ([Lyft FY2023 release](https://www.businesswire.com/news/home/20240213430107/en/CORRECTING-and-REPLACING-Lyft-Announces-Fourth-Quarter-and-Full-Year-2023-Results)). That Citi Bike rides are counted in Lyft's Rides is unverified.
- **Uber.** Keep this one as a labelled stress test. Its target mixes Mobility and Delivery (see the pitfalls).
- **Tesla.** If included, use a bridge regression of deliveries on China weekly insurance registrations plus Norwegian and other European registrations, plus a US trend term. There is no free US registration source ([CnEVPost](https://cnevpost.com/2023/09/26/china-ev-insurance-registrations-for-week-ending-sept-24/); [elbilstatistikk](https://elbilstatistikk.no/en/graph)).

**Rebuild the information set in real time.** For each Kalshi snapshot, use only the TLC months that had been published by that date. Report "one month known" and "full quarter known" accuracy separately, in the spirit of real-time vintage evaluation ([Richardson et al.](https://econpapers.repec.org/RePEc:eee:intfor:v:37:y:2021:i:2:p:941-948)). Separate the alt-data signal into within-quarter and post-quarter parts, following Froot et al. ([NBER](https://www.nber.org/papers/w22366)). Coinbase candles after quarter end are free and clean for this.

**Model complexity.** Keep models to one to three predictors, optionally with a Bayesian prior β ~ N(1, 0.25²) on the NYC elasticity (PyMC). Wu & Levinson found that simple averages beat stacked tree and neural ensembles when TLC training data were limited ([Frontiers](https://www.frontiersin.org/articles/10.3389/ffutr.2022.876880/full)). Boosted trees fit on about 25 quarterly rows cannot extrapolate a trending KPI. Validate only with expanding-window, leave-future-out splits.

**The encompassing test is the project's core question.** Write g = ln(A/A_prev), with each forecast expressed the same way. Estimate:

g = a + b_c·ĝ_crowd + b_a·ĝ_alt + u (Fair–Shiller).

The crowd adds information beyond alt data if b_c ≠ 0. The equivalent Chong–Hendry form regresses the alt-data log error on (ln F_crowd − ln F_alt). Its slope λ is the optimal weight on the crowd in a combined forecast ([Chong & Hendry](https://doi.org/10.2307/2297611); [Fair & Shiller](https://doi.org/10.2307/1926979)).

Four firms cannot support firm-clustered standard errors. Instead:
- report the HLN-1998 statistic ([implementation](https://macroforecast.readthedocs.io/en/stable/encyclopedia/l6/equal_predictive_test/harvey_newbold_encompassing.html));
- report a 50/50 log combination against the estimated weight with a bootstrap CI, shrinking toward 0.5 ([Smith & Wallis](https://doi.org/10.1111/j.1468-0084.2008.00541.x));
- present per-firm tables as effect sizes with intervals.

For the full panel, run the Model Confidence Set over crowd, guidance and the mechanical forecasts ([Hansen et al.](https://doi.org/10.3982/ECTA5771)).

### Step 6: Run the event study around the KPI release, not the earnings date

**Day 0.** Day 0 is the first trading session after the release: the release day if it comes before the open or during trading, the next day if after the close ([Berkman & Truong](https://doi.org/10.1111/j.1475-679X.2008.00311.x)). For a standalone KPI release such as Tesla deliveries, the KPI release and the later earnings report are separate events.

**Abnormal returns.** Use a market model estimated over trading days [−250, −30], with at least 100 valid days. Fama–French factors from the free Kenneth French library serve as robustness ([French library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html)). Use US listings or ADRs for foreign names so day 0 lines up with the release.

**Windows.** Fix these in advance: pre-announcement [−10,−2], announcement [0,+1], with [−1,+1] as robustness, and drift [+2,+20].

**The surprise measure, in order of preference** (the team's inference, built on PIT logic):
1. **PIT surprise:** u = F̂_crowd(A) and z = Φ⁻¹(u), where F̂ is the crowd's implied CDF. This is unit-free and doubles as a calibration check.
2. **Standardized surprise:** (A − implied median)/implied SD.
3. **Log surprise**, winsorized at 1/99%.
4. **Within-quarter rank** of any of the above.

**Main regression:** CAR[0,+1] = α + β·z_crowd + controls. Then rerun it with the surprise measured against each mechanical benchmark. The expectation proxy whose surprise explains returns best, judged by coefficient and incremental R², is closest to "the market's expectation". This is the Gürkaynak–Wolfers and Jame et al. logic ([NBER](https://www.nber.org/papers/w11929)). Gómez-Cram's 5bp per probability point is the magnitude to compare against.

**Tests that are new here:**
- **Pre-announcement:** regress CAR[−10,−2] on the change in the crowd median over the same window. Separately, regress daily stock returns on same-day and lagged changes in the crowd median. Do prices move with the crowd, or does the crowd lag the stock?
- **Second moments:** regress |CAR[0,+1]| on the implied SD.
- **Attention moderators:** interact the surprise with the number of same-day announcements or a Friday dummy ([Hirshleifer et al.](https://econpapers.repec.org/RePEc:bla:jfinan:v:64:y:2009:i:5:p:2289-2325)). Label this exploratory, because power is low.

### Step 7: Inference that survives date clustering, and a trading rule reported with integrity

**Count the clusters first.** The roughly 350 events probably fall on 60–120 distinct dates and 30–40 calendar weeks.

**Mean-CAR tests:**
- the plain t-test;
- BMP;
- the Kolari–Pynnönen adjusted BMP, t_adj = t_BMP·√[(1−r̄)/(1+(n−1)r̄)], where r̄ is the average correlation of estimation-window residuals across firms. The formula is from prior knowledge, so check it against the paper ([SSRN](https://papers.ssrn.com/abstract=1830364));
- the GRANK rank test;
- a **date-portfolio t-test**: average the CARs within each date, then test across dates.

`event-study-toolkit` implements GRANK, Patell and generalized-sign tests, but not the KP-adjusted BMP ([PyPI](https://pypi.org/project/event-study-toolkit)).

**CAR-on-surprise regressions:**
- two-way firm × week clustering with `pyfixest`, `vcov={"CRV1": "firm + week"}`;
- a wild cluster bootstrap by week, `fit.wildboottest(...)`;
- randomization inference, permuting surprises within week, `fit.ritest(...)` ([pyfixest docs](https://py-econometrics.github.io/pyfixest/tutorials/standard-errors.html));
- Ibragimov–Müller group-wise t-tests as a robustness check.

**Placebos and influence checks:**
- surprises shifted to a date one quarter earlier;
- CAR[−30,−20] regressed on the surprise, where β should be about 0;
- leave-one-firm-out estimates, to check whether Tesla or Coinbase drives the result (MacKinnon–Nielsen–Webb recommend cluster-level influence checks, [arXiv](https://arxiv.org/abs/2205.03285v1)).

**Multiple testing.** Pre-specify one primary hypothesis (β > 0 in [0,+1]) and one secondary (pre-announcement co-movement). Holm- or Benjamini–Hochberg-adjust everything else, keeping in mind Harvey–Liu–Zhu's warning that t ≈ 2 is weak evidence after a specification search ([DOI](https://doi.org/10.1093/rfs/hhv059)).

**The trading rule.** Without an analyst consensus, the cleanest equity signal is one of:
- (a) the crowd's revision over [−10,−2];
- (b) for the alt-data firms, (alt nowcast − crowd median)/crowd SD.

Trade at the T−1 close, long when the signal is positive and short when negative, and hold over [0,+1]. Fix the threshold in advance, or choose it on 2024–25 and test on 2026.

Report the following, and avoid an annualized Sharpe ratio built from a handful of clustered weeks ([Lo](https://doi.org/10.2469/faj.v58.n4.2453)):
- N trades and N distinct weeks;
- the hit rate with a Clopper–Pearson confidence interval;
- the mean abnormal return per trade, with a 95% CI from a **week-block bootstrap**;
- returns net of costs, using a Corwin–Schultz spread estimate from daily highs and lows ([DOI](https://doi.org/10.1111/j.1540-6261.2012.01729.x));
- the percentile of the actual return within 9,999 shuffled-signal placebos.

A rule that trades the Kalshi contracts themselves must clear the taker fee of 0.07·P·(1−P) plus the spread. Average Kalshi takers lose about 31% after fees ([Whelan et al.](https://www.karlwhelan.com/Papers/Kalshi.pdf)).

### Step 8 (extension): read the crowd's belief path as an image, with Kalshi-wide pre-training

This extension adapts Jiang, Kelly & Xiu, "(Re-)Imag(in)ing Price Trends" (*Journal of Finance* 2023), who drew each stock's recent prices as a small image and showed that a convolutional neural network (CNN) trained on millions of such images predicts returns better than standard trend signals ([Yale PDF](https://economics.yale.edu/sites/default/files/2023-11/The%20Journal%20of%20Finance%20-%202023%20-%20JIANG%20-%20Re%25E2%2580%2590%20Imag%20in%20ing%20Price%20Trends_0.pdf)). The question here is different: **does the *shape* of how the crowd's beliefs evolved before the announcement (drifting, narrowing, splitting) carry information beyond the final implied median and spread?** No paper found does this for prediction markets, so the extension is new. It is also high-risk, and should be presented as an extension, not the headline.

**The obstacle and the workaround.** About 350 company events are far too few to train a CNN; JKX trained on millions of images. Pooling other prediction-market platforms does not fix this: Polymarket company markets are mostly single-threshold, duplicate events on two platforms share one outcome, and the formats differ. The workaround is **transfer learning inside Kalshi**. Kalshi runs the same "above X" ladder format on many non-company outcomes (CPI, Fed rates, jobs, weather, stock-index and crypto price ranges, some settling daily or hourly). Pre-train on that pool, then fine-tune on the company events.

**Census result (run 12 Nov 2026 with the script's `ladders` mode).** 1,039 non-company series contain settled ladder events (3 or more strikes). Together they hold **about 50,000 settled ladder events, of which about 38,000 traded at least 1,000 contracts**. This is a lower bound: 44 very large series (hourly temperature, 15-minute crypto, hourly index and FX ranges) hit the script's page cap.

| Category | Series | Ladder events | Traded ≥ 1,000 contracts | Examples |
|---|---|---|---|---|
| Climate and weather | 226 | 29,263 | 25,422 | Daily highs/lows by city, hourly temperature |
| Crypto | 177 | 7,692 | 4,277 | Bitcoin/Dogecoin ranges, 15-minute "coin race" |
| Financials | 537 | 7,562 | 3,922 | S&P 500 and Nasdaq ranges, EUR/USD, 10Y yield |
| Economics | 488 | 5,573 | 4,697 | CPI, unemployment, jobless claims, TSA check-ins, gas prices, ERCOT demand |

**Which pool to pre-train on.** The economics ladders are the closest analogue to company KPIs: scheduled releases of a single aggregate number (CPI, weekly jobless claims, weekly TSA check-ins) about which traders can gather information beforehand. Use them as the core pre-training set, add financial ranges and then weather as larger, more distant pools, and compare the three as an ablation. That turns domain shift into a result rather than a risk.

**Two practical adjustments the census forces.**
- **Normalize the time axis.** Many ladder markets live for hours, not 30 days. Define the T = 30 columns as equal slices of each market's lifetime (opening to close), not as calendar days, and record the lifetime as a scalar input. Alternatively, restrict pre-training to series open at least a week.
- **Sample rather than download everything.** Price history is fetched per strike, so 50,000 events × about 8 strikes is roughly 400,000 API calls, around 15–20 hours at a polite rate. A stratified sample of about 10,000 events (all economics, plus samples of financials and weather) is enough and takes a few Colab sessions. Check whether Kalshi offers a batch candlestick endpoint, which would cut this sharply (unverified).

**8a. Build a unit-free image for every ladder event.** Strike levels and counts differ across events, so map every event onto a fixed grid:
- **Rows (K = 16):** standardized outcome levels z = −3 … +3, where z = (level − m)/s, with m and s the implied median and standard deviation at the *snapshot* date from Step 2. This uses only information available before the outcome, so there is no look-ahead.
- **Columns (T = 30):** the last 30 trading days before the snapshot (fewer for short-lived markets, padded and masked).
- **Channel 1:** the implied exceedance probability Pr(outcome > level), interpolated from the repaired ladder of that day.
- **Channel 2:** log daily volume across the ladder (broadcast across rows) or per strike if available.
- **Channel 3:** a staleness mask (1 if the nearest strike did not trade that day).

**8b. Use a label that means the same thing in every market.** The realized outcome's PIT under the snapshot distribution, u = F(realized), is unit-free, so a CPI print, a temperature high and Tesla deliveries are comparable. Train on a three-class version (u < 0.25, 0.25–0.75, u > 0.75), or regress on u directly. For company events, a second head can predict the sign or absolute size of the announcement abnormal return from Step 6.

**8c. Use a small JKX-style network.** As described in JKX (check the exact details against the paper): two or three convolutional blocks (5×3 kernels, batch normalization, leaky ReLU, max-pooling, filters doubling per block from 64), a fully connected layer with 50% dropout, Adam with early stopping, and an ensemble of about five random seeds. Keep it small; the input is only 3 × 16 × 30.

**8d. Train in two stages, always splitting by time.**
1. **Pre-train** on all non-company ladder events, holding out the most recent months for validation.
2. **Fine-tune** on company events that closed before a cutoff date (for example 31 July 2026), freezing the convolutional blocks and retraining the head. **Test** only on company events after the cutoff. Never split randomly: events in the same week share news.

**8e. Beat three baselines out of sample, or report that it doesn't.**
- **Hand-crafted features:** the change in implied median, SD and skew over the 30-day window, final-week volume and staleness, fed to a logistic regression and a small gradient-boosting model.
- **The same CNN trained from scratch** on company events only. This isolates the value of pre-training.
- **The final-day distribution alone** (no path information), which by construction predicts u ≈ uniform if the crowd is calibrated.

Compare log score, Brier score and RPS on the test events, with HLN-corrected Diebold–Mariano tests clustered by week (Steps 4 and 7). The extension "works" only if the pre-trained CNN beats all three.

**8f. Interpret and connect it to the main project.** Grad-CAM saliency maps show which part of the belief path the network relies on, for example a late collapse in dispersion. If the CNN adds predictive power, its predicted surprise becomes one more signal in the Step 6 event study: does the stock price already reflect what the belief path reveals?

**Risks to state up front.**
- **Domain shift:** crypto and index range markets are close to random walks, and weather markets resolve on physics, not information. Belief paths there may not look like those before company KPIs. The from-scratch comparison in 8e measures whether pre-training helps.
- **Small test set:** perhaps 100–200 post-cutoff company events. Report confidence intervals and expect a modest effect at best.
- **Compute and access:** pre-training on tens of thousands of 3 × 16 × 30 images runs comfortably on a free Colab GPU. Kalshi is blocked in Italy, so data pulls also run on Colab.
- **A negative result is acceptable.** "Path information adds nothing beyond the final distribution" is itself evidence that the crowd's final price is a sufficient statistic, which supports the main analysis.

### Recommended Python stack

| Task | Package / function | Verification note |
|---|---|---|
| Kalshi data | `requests` against the Kalshi REST API; community `kalshi-python-sdk` ([docs](https://texascoding.github.io/kalshi-python-sdk/resources/historical/)) | API verified; SDK quality unverified |
| TLC / Citi Bike | `pandas` + `pyarrow` for the TLC parquet files (HV0003 = Uber, HV0005 = Lyft) | TLC page URL unverified |
| Stock prices | `yfinance` (`Adj Close`) or Stooq | Terms of use not checked |
| Density | `sklearn.isotonic`, `scipy.optimize.least_squares`, `scipy.stats`, `scipy.interpolate.PchipInterpolator` | Standard |
| Nowcasts | `statsmodels` (`UnobservedComponents`, `SARIMAX`, `DynamicFactorMQ`), `PyMC`, R `midasml` | APIs from prior knowledge |
| Forecast tests | `dieboldmariano` ([GitHub](https://github.com/edoannunziata/dieboldmariano)); `arch.bootstrap.MCS`/`SPA`; Qu–Timmermann–Zhu block test written by hand (~20 lines) | `dieboldmariano` verified; `arch` from prior knowledge |
| Scoring | `scoringrules` ([docs](https://scoringrules.readthedocs.io/en/latest/)) or `properscoring`; RPS and PIT written by hand | Function names unverified |
| Event study and inference | `event-study-toolkit` ([PyPI](https://pypi.org/project/event-study-toolkit)); `pyfixest` ([docs](https://py-econometrics.github.io/pyfixest/tutorials/standard-errors.html)); `wildboottest` ([PyPI](https://pypi.org/project/wildboottest), no multiway clustering); `statsmodels`/`linearmodels` clustered SEs | Verified, except the linearmodels API |
| Backtesting | `sktime` or `darts` expanding-window splitters | Unverified |
| Image CNN (Step 8) | `PyTorch` (`torch.nn.Conv2d`, `BatchNorm2d`, `LeakyReLU`, `MaxPool2d`); `captum` for Grad-CAM; free Colab GPU | Standard; JKX architecture details to check against the paper |

## Pitfalls that can silently manufacture or erase a result

The most dangerous errors here are not econometric. They come from comparing a crowd that forecasts one quantity with a nowcast that measures another. The table lists each trap and its fix.

| Issue | Why it bites | What to do |
|---|---|---|
| **Uber Trips include Delivery** | Uber defines Trips as "completed consumer Mobility rides and Delivery orders" and does not split them ([Uber Q4'25](https://www.businesswire.com/news/home/20260204947622/en/Uber-Announces-Results-for-Fourth-Quarter-and-Full-Year-2025)). NYC HV0003 sees only part of the Mobility side. | Present Uber as a stress test. Model Trips as a Mobility nowcast plus a smooth Delivery trend, or nowcast Mobility gross bookings instead. Check which quantity the Kalshi contract settles on. |
| **Lyft Rides include bikes and scooters, and possibly FREENOW** | Rides include "rideshare and bike and scooter rides" ([FY2023](https://www.businesswire.com/news/home/20240213430107/en/CORRECTING-and-REPLACING-Lyft-Announces-Fourth-Quarter-and-Full-Year-2023-Results)). The definition was reworded to rides "that contribute to our revenue" ([Q3'25](https://www.sec.gov/Archives/edgar/data/1759509/000162828025049556/lyft-20250930xpressrelease.htm)). FREENOW was acquired in July 2025 ([10-K](https://www.sec.gov/Archives/edgar/data/1759509/000162828026006960/lyft-20251231.htm)), and whether its rides count is **unconfirmed**. | Add Citi Bike trips as a signal. Add a structural-break dummy from Q3 2025. Read the prepared remarks ([Q3'25 remarks](https://d1io3yog0oux5.cloudfront.net/_49eec89c999a8613acfb70dfed37e5b0/lyft/db/3594/33164/prepared_remarks/Lyft-Q3-2025-Earnings-Prepared-Remarks.pdf)). |
| **Small and drifting coverage** | The working figures are NYC ≈ 7% of Lyft rides and the Coinbase API ≈ 90% of reported spot volume. Both come from the team's own calculations, not a cited source. A 7% slice amplifies noise, and both shares can drift. | Model the share or ratio as a time-varying state. Estimate it only on past quarters to avoid look-ahead. |
| **TLC publication lag** | TLC monthly data arrives with a lag of roughly two months, so at a Kalshi close usually only month 1, or at best month 2, of the quarter is known. Using full-quarter TLC data flatters the nowcast. | Scrape the TLC release dates. Rebuild the information set at each snapshot. Report "one month known" and "full quarter" results separately. |
| **Coinbase definition** | Reported volume is spot only; derivatives volume of over $840B in Q3'25 is reported separately ([letter](https://www.sec.gov/Archives/edgar/data/1679788/000167978825000207/q325shareholderletter.htm)). | Sum USD-pair spot candles only. Check the definition in older letters. |
| **Kalshi's Coinbase "$296B" inconsistency** | Kalshi's May 2026 article quotes a ladder of >$200B at 91%, >$205B at 68% and >$210B at 45%. That puts the median near **$209B**, yet the same article states a "forecast" of $296B ([Kalshi News](https://news.kalshi.com/p/earnings-report-kalshi-kpi-forecast-airbnb-coinbase-lyft-q1-2026)). Coinbase's reported Q3 2025 volume was $295B, so the figure may be stale or copied from another quarter, but this is speculation. | Never use Kalshi's editorial "forecast" numbers. Recompute everything from raw prices. Cite the discrepancy as a reason for doing so. |
| **Favorite-longshot bias and risk-neutral prices** | Contracts priced at 10c or less lose more than 60% on average across Kalshi ([Whelan et al.](https://www.karlwhelan.com/Papers/Kalshi.pdf)). That inflates tail mass, SD and skew, while medians are fairly robust. Polymarket estimates of the bias depend on how trades are weighted ([Cardozo & Rivero-Wildemauwe](https://arxiv.org/abs/2609.12878)). Separately, a KPI correlated with the firm's stock (Tesla) could carry a risk premium. | Lead with the median. Recalibrate each strike with Le's correction as a robustness check. Inspect the PIT histogram for excess tail mass and for mean bias. |
| **Thin and stale strikes** | Polymarket earnings prices update in only 41% of hours ([Gómez-Cram](https://www.hhs.se/contentassets/fa9e2f0927584e4c8ba7b098a98ccf2a/financial_prediction_markets.pdf)). Kalshi KPI tails are likely thinner still (the team's inference). | Carry forward and record staleness. Drop strikes stale for more than N days. Weight the fit by volume. |
| **Event-date clustering** | Correlation across firms on shared dates makes naive t-tests over-reject ([Kolari & Pynnönen](https://papers.ssrn.com/abstract=1830364)). | Cluster by week. Use the KP-adjusted BMP test, wild bootstrap and randomization inference (Step 7). |
| **Strike dependence** | All of an event's strikes resolve on a single number, so the roughly 2,800 binary outcomes are not independent. | Cluster or bootstrap by event. |
| **Wrong day 0** | Most releases fall outside trading hours ([Berkman & Truong](https://doi.org/10.1111/j.1475-679X.2008.00311.x)), and some KPIs precede earnings. | Use timestamps and treat the KPI release as its own event. |
| **Shifting settlement source and definitions** | KPI definitions change over time ([Givoly et al.](https://ideas.repec.org/a/spr/reaccs/v24y2019i4d10.1007_s11142-019-09514-y.html); [SEC 33-10751 summary](https://www.wilmerhale.com/en/insights/blogs/keeping-current-disclosure-and-governance-developments/20200203-sec-provides-guidance-on-disclosure-of-key-performance-indicators-and-metrics)). Kalshi's Fiscal.ai partnership dates from 2026, but the sample starts in 2024, so the settlement source may have changed during the sample (the team's inference). Netflix stopped reporting quarterly subscribers from 2025 (prior knowledge, unverified). | Store the contract wording for each event. Check that the realized value matches it. Flag any mismatched events. |
| **Low power in the alt-data subsample** | Roughly 20–40 events across four firms. | Report effect sizes with CIs. Never let a single pooled p-value carry the conclusion. |

## Ready-to-paste paragraph for the professor email

> Our project builds directly on Gómez-Cram, Guo, Jensen and Kung (2025, "Financial Prediction Markets: A New Measure of Earnings Expectations"). They show that Polymarket contracts on whether a firm will beat its EPS consensus forecast earnings about as well as analysts and add explanatory power for announcement-day returns. We extend their single-threshold design in three directions using Kalshi's company-KPI markets: about 350 settled events across about 150 firms in 2024–2026, each a ladder of roughly eight "above X" strikes on operating metrics such as Tesla deliveries, Coinbase trading volume and Lyft rides. First, following the density method of Diercks, Katz and Wright (FEDS 2026-010) for Kalshi macro markets, we recover each event's full implied KPI distribution rather than a single beat probability. We evaluate its accuracy and calibration against mechanical benchmarks. Second, for firms where free alternative data exist (the Coinbase exchange API, NYC TLC trip records, vehicle registrations), we test whether the crowd's forecast contains information beyond a public-data nowcast, using forecast-encompassing regressions. Third, we run an event study asking whether PIT-standardized surprises relative to the crowd, and the crowd's implied uncertainty, explain stock returns around KPI releases. To our knowledge, Kalshi's multi-strike company-KPI markets have not yet been studied in this way.

## Conclusion

The project's centre of gravity should move from "do prediction markets forecast company results?" to "**what does a full crowd distribution know that free data and simple models do not, and does the stock price already know it?**" Gómez-Cram et al. have already answered the first question for EPS. The second is open, and the missing analyst KPI consensus becomes an advantage rather than a gap. It forces a clean encompassing design against public information. It also makes the PIT-standardized crowd surprise the natural, unit-free regressor for a heterogeneous event study.

Two results would be the most interesting, and they are the ones worth pre-registering. The first is that the crowd fails to encompass a crude public-data nowcast, for example a Coinbase API-ratio model beating the crowd median. That would be direct evidence of slow information aggregation in a regulated market. The second is that implied dispersion predicts the size of the announcement return. That would show the ladders carry uncertainty information that a single beat contract cannot reveal.

Conversely, the biggest threat to credibility is not statistical power but definitional mismatch. Wrong timestamps and nowcasts built with data not yet published at the snapshot are equally serious. An Uber or Lyft result built on those errors would be an artefact, so the event table in Step 1 deserves as much care as any regression.
