# The 16 hardest questions, with short answers

Every team member should be able to give each answer. Numbers are in `results_summary.md`; the weak points
are in `docs/review_m9.md`.

**1. How do you know your "pre-release" price is really before the release? One late date and your accuracy is look-ahead.**
The snapshot is the 16:00 ET close of the trading day before the release date, never the release hour. Dates come from SEC filing times, which can be late. Two guards: a ladder whose traded strikes are all at 3c or 97c at the snapshot is excluded, and so is any event dated by a 10-Q / 10-K or by a filing more than a day after the same firm's earnings release. In the 54 events we checked, 4 had a wrong date and all 4 had already been excluded by the first guard. The review found 4 more through the second rule; they were in the full sample only. About 265 events remain unchecked: that is the main caveat of the project.

**2. Who verified the data?**
54 events (the highest-volume ones) were checked against the filings by an AI assistant: realised value, release time, source. Kalshi's settlement agreed with the filing in all 42 comparable cases. A human spot-check of those rows is still pending, and we say so on every slide. The other events use Kalshi's settlement values and SEC filing times.

**3. A median error of 0.95%: is that good, or are KPIs just easy to forecast?**
Against the random walk (last quarter's value) the crowd's error is 2.5% against 12.7% on 62 events in 33 firms, and it is closer in 92% of them. Against seasonal growth, 3.0% against 12.6%, but on 11 events in 3 firms. Against the analyst consensus of the same day (secondary), closer in 15 of 21. So it is good relative to what is freely available; we cannot compare with paid alternative data.

**4. Why the median and not the mean of the implied distribution?**
The median depends only on the two strikes around 50%, which are the most traded. The mean needs the tails, where cheap contracts are overpriced (favourite-longshot bias; our reliability slope is 1.05) and where the last bin is open-ended.

**5. What happens when the outcome is outside the ladder?**
If more than half of the probability lies beyond the last strike, the median is not identified: we place it one grid step outside. Such events (26 of 237 in the full sample) are excluded from the main sample, because their "error" is censoring, not forecasting. The calibration tests (PIT, reliability) still use them correctly.

**6. Your event-study coefficient is not significant in the main sample. Is there an effect or not?**
The estimate is 1.3% per unit of surprise in the main sample (p 0.12, 128 events) and 1.7% in the full sample (p 0.08 with the cluster bootstrap, 265 events). Same sign and size, wide intervals. The mean signed announcement return is 2.4% with a BMP t of 2.4. We read it as: prices move with the crowd's surprise on the announcement, with modest statistical support. We do not claim more.

**7. Why cluster by week and use a wild bootstrap?**
Earnings releases bunch on the same days, so returns are correlated within a week. With 44 to 58 week clusters, standard cluster errors are too optimistic; the wild cluster bootstrap corrects that. It matters: in the full sample the plain cluster p is 0.02 and the bootstrap p is 0.08. A permutation test gives 0.003, but it treats events as exchangeable, so we quote the bootstrap.

**8. How many tests did you run? Is the result a product of searching?**
The event-study table has about 50 regressions. Pre-specified, with the specification committed before computing: the trading rule (M7), the CNN protocol (M8), the three secondary analyses (M6b). The announcement regression was fixed in the plan before any data. Everything else is labelled robustness or secondary. Two "findings" that came from unplanned tests did not survive more data (the pre-drift) or are flagged as such (the dispersion result for standalone releases).

**9. Is the KPI surprise just the earnings surprise in disguise?**
Partly. With the FactSet EPS surprise in the regression (pre-registered A2) the main-sample slope falls from 1.06% to 0.90% (p 0.31, 105 events); in the full sample it stays at 2.05% (p 0.11). The incremental R² of the crowd over EPS is 0.008 in the main sample (permutation p 0.35) and 0.035 in the full sample (Gómez-Cram et al. report 0.022 for an EPS market). With Yahoo EPS instead the numbers are similar (0.71%; 0.005 and 0.030). So the KPI surprise is not just the EPS surprise, but its own contribution is small and not significant in the main sample.

**10. If the crowd is so accurate, why can't you trade on it?**
Because accuracy about the KPI is not information about the stock that the stock market lacks. The crowd's revision in the last week does not predict the surprise or the return. The pre-specified rule (long if the crowd revised up) has a 48% hit rate and loses 0.8% per trade after the spread (interval -2.1% to +0.7%, so we cannot rule out zero). The surprise itself moves the stock, but it is known only at the release.

**11. Does the market leak the number before the release?**
We tested it (pre-registered): does the implied median move towards the outcome in the final 24 hours more than in the same hours a week earlier? No: the difference is -0.003 (p 0.46, 37 events) and the error is not smaller at the last candle. Caveat: most release times are filing times, which can be minutes to hours late.

**12. The CNN failed. Why show it?**
It was a pre-specified test of whether the path of beliefs contains information beyond the final distribution. The answer is no: the headline model scores 1.223 against 1.016 for class frequencies, and a larger exploratory run (24,154 pre-training images, temperature scaling) reaches 1.062, no better than the prior (interval -0.01 to +0.09). Re-running after correcting the release dates changed the scores by a few hundredths but not the verdict. A calibrated market leaves nothing for a pattern detector to find, which is consistent with our calibration and trading results. We report it as run, without tuning on the test set.

**13. Is your CNN the Jiang-Kelly-Xiu model?**
No, and we checked how it differs (paper's appendix, 16 Nov). Same: 5x3 kernels, batch norm, leaky ReLU 0.01, dropout 0.5, batch 128, Adam, an ensemble of 5. Different: two blocks of 32 / 64 filters instead of three of 64 / 128 / 256 (we have thousands of images, they had millions); no stride or dilation (our images are 16x30, theirs 64x60); a class head plus a PIT head and the market's lifetime as an input; learning rate 1e-3 instead of 1e-5; early-stopping patience 5 instead of 2; default PyTorch initialisation instead of Xavier; and a split by time instead of a random 70/30 split, which we need so that markets of the same week do not leak across train and test. The settings were fixed before any test result and not tuned. We call it a small CNN in the style of JKX.

**14. Is the comparison with analysts fair?**
It is secondary. After a post-hoc look at 21 events we pre-registered the test (17 Nov, A1) and collected FactSet for every eligible event. Both forecasts are dated the day before the release (FactSet daily consensus; crowd at the 16:00 close); the FactSet item was chosen from the contract wording. On 80 events in 37 firms the crowd is closer in 57 (p 0.0002), mean error 2.6% against 4.8%, and in 30 of 37 firms; but the pre-registered rule needs both the Diebold-Mariano and the week-block test below 0.05, and the week-block p is 0.051. So the verdict is "no detectable difference". Without Tesla, on new events only, and with all densities the crowd is still closer in 60-72% of events, none significant. We say "usually closer", not "better than analysts"; the FactSet values are not yet spot-checked by a human.

**15. What would change your conclusions?**
(a) The human spot-check finding errors in the checked values or dates. (b) Wrong release dates among the 265 unchecked events: this would mostly add noise to the event study, and the guards above protect the accuracy numbers. (c) A different EPS source changing slide 9. The accuracy and calibration results rest on the largest samples and are the most robust; the event-study and analyst results are the most fragile.

**16. Could you trade on the disagreement between the crowd and the analysts?**
We tried once, as a secondary and exploratory test: the idea came after seeing that the crowd is usually closer than the analysts (A1), so we pre-registered the rule (18 Nov, tag `prereg-gaprule-2026-11-18`) before computing any return. Long the stock when the crowd's T-1 median is better news than the FactSet consensus, short otherwise; same entry, exit, beta hedge and Corwin-Schultz cost as M7. It does not make money: 62 trades in the main sample, hit rate 52%, net -1.83% per trade (-4.28 to +0.54%), placebo percentile 12. The first link works: the gap predicts on which side of the consensus the KPI lands in 60% of trades (66% of 134 in the full sample, p 0.0002). The second does not: the announcement return is unrelated to the gap (R2 0.005). Beating the analysts on a KPI is not the same as knowing what the stock price has not already priced; this matches M6b-3, where the analysts' KPI surprise explains almost nothing of the return.
