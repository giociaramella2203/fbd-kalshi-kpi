"""Six example events at the headline snapshot: raw last-trade prices, DKW-repaired survival function,
lognormal fit and implied median. Output: reports/figures/density_examples_headline.png"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from kpi import density as d
from kpi.io import INTERIM, ROOT

EVENTS = ["KXTESLA-26-Q1", "KXCBVOLUME-26-Q4", "KXLYFT-26MAYRIDES", "KXUBERTRIPS-26JUL", "KXMETAHEADCOUNT-26JUL", "KXHOOD-26APRGOLDSUBS"]
BLUE, ORANGE, INK, MUTED = "#2a78d6", "#eb6834", "#0b0b0b", "#52514e"

ev = pd.read_parquet(INTERIM / "events.parquet").set_index("event_ticker").loc[EVENTS]
candles = d.company_candles([t for ts in ev.strike_tickers for t in ts])
fig, axes = plt.subplots(2, 3, figsize=(13, 7), facecolor="#fcfcfb")
for ax, (tk, e) in zip(axes.ravel(), ev.iterrows()):
    scale, unit = next((s, u) for s, u in ((1e9, "bn"), (1e6, "m"), (1e3, "k"), (1, "")) if e.strikes[-1] * e.strike_mult >= s)
    cf = d.carry_forward(candles[candles.ticker.isin(e.strike_tickers)], e.snap_headline_ts).reindex(e.strike_tickers)
    x, raw = d.to_survival(np.array(e.strikes) * e.strike_mult / scale, cf.price.values)
    s = d.repair_dkw(x, raw)
    med = d.moments(*d.bins(x, s))["median"]
    fit, _ = d.fit_parametric(x, raw, "lognormal")
    grid = np.linspace(x[0] - (x[1] - x[0]), x[-1] + (x[-1] - x[-2]), 200)
    ax.set_facecolor("#fcfcfb")
    if fit:
        ax.plot(grid, d._sf("lognormal", fit)(grid), color=ORANGE, lw=2, label="lognormal fit")
    ax.plot(x, s, color=BLUE, lw=2, marker="o", ms=5, label="DKW repaired (headline)")
    ax.scatter(x, raw, s=42, facecolors="none", edgecolors=MUTED, lw=1.2, zorder=3, label="last trade, carried forward")
    ax.axvline(med, color=INK, lw=1, ls="--")
    ax.annotate(f"median {med:,.4g}{unit}", (med, 0.5), xytext=(6, 8), textcoords="offset points", fontsize=9, color=INK)
    ax.axhline(0.5, color=MUTED, lw=0.5, alpha=0.5)
    stale = cf.stale_hours.dropna()
    ax.set_title(f"{e.firm.split(',')[0].replace(' Inc.', '')}: {e.kpi}, {e.fiscal_period}", fontsize=10, color=INK, loc="left")
    ax.text(0.98, 0.97, f"{len(x)} strikes, {int((np.abs(s - raw) > 1e-12).sum())} repaired\nmedian staleness {stale.median():.0f} h",
            transform=ax.transAxes, ha="right", va="top", fontsize=8, color=MUTED)
    ax.set_ylim(-0.03, 1.03)
    ax.set_xlabel(f"{e.kpi} ({unit})" if unit else e.kpi, fontsize=9, color=MUTED)
    ax.tick_params(labelsize=8, colors=MUTED)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#c9c8c2")
axes[0, 0].set_ylabel("Pr(KPI > strike)", fontsize=9, color=MUTED)
axes[1, 0].set_ylabel("Pr(KPI > strike)", fontsize=9, color=MUTED)
h, l = axes[0, 0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=3, frameon=False, fontsize=9)
fig.suptitle("Implied survival functions at the headline snapshot (16:00 ET, trading day before the release)", fontsize=12, color=INK, x=0.01, ha="left")
fig.tight_layout(rect=(0, 0.04, 1, 0.96))
out = ROOT / "reports" / "figures" / "density_examples_headline.png"
out.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(out, dpi=150)
print(out)
