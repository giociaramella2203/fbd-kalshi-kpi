# Pre-registration, 28 Nov 2026: M7c, selling long shots on Kalshi KPI ladders

**Status.** Written and committed **before any profit or loss of this rule is computed** (the commit adding this
file comes before the results commit). Secondary, exploratory, descriptive backup. **What we already know:** the
M4 reliability table (`m4_reliability.csv`) shows that strikes priced 0-20 cents resolve "yes" a little less often
than priced (calibration slope 1.05); the idea comes from that and from Bürgi, Deng & Whelan (2026), who find a
favourite-longshot bias on Kalshi. No profit, fee or interval for this rule has been computed. This text is not
edited after the commit; results go to `docs/decisions.md`.

**Question.** In company KPI ladders, would selling cheap "yes" contracts at the T-1 snapshot have made money after
Kalshi's fees?

## The rule (one rule, no tuning)
- **Universe:** exactly the strikes of the M4 reliability table, main sample (quality_ok events; strike price =
  `price_last` at the T-1 snapshot, the last traded price carried forward; outcome = Kalshi's settled result).
- **Primary:** sell one "yes" contract on every strike priced **at or below 10 cents** (equivalently, buy "no" at
  1 - P). Profit per contract = P - 1{yes} - fee.
- **Fee:** Kalshi's general trading fee per contract, 0.07 x P x (1 - P), not rounded (as for a large order).
  Robustness row: rounded up to the next cent per contract (the worst case for a one-contract order).
- **Mirror row (secondary):** buy one "yes" on every strike priced **at or above 90 cents**; profit = 1{yes} - P - fee.
- **Full sample** as a robustness row.

## Reported
Number of contracts, events, firms and weeks; share resolving "yes" against the mean price; mean profit per
contract gross and net of fees; return on capital at risk (net profit / (1 - P) for sales, / P for purchases);
95% intervals from a **week-block bootstrap** (9,999 draws, seed 20598; strikes of one event share one outcome, and
events of one week move together). Minimum 10 events and 5 weeks for an interval; otherwise descriptive only.

**Decision rule.** "Profitable after fees" only if, in the main sample, the net mean profit per contract is above
zero and its week-block 95% interval excludes zero. Otherwise "no reliable profit".

**Expectation recorded now:** a small positive gross edge on the long-shot side, mostly or entirely removed by fees;
wide intervals, since few events contribute most cheap strikes.

**Limits stated in advance:** the last traded price may not have been available to trade at (no bid-ask data is
used); Kalshi is not accessible from Italy, so this is an academic exercise, not an implementable strategy.
