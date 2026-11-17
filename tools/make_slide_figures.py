"""M9: figures for the slides, all at 300 dpi, in reports/slides_material/figures/.

    python tools/make_slide_figures.py      (after the run_m*.py scripts)

Copies the final figures of reports/figures/ (the run scripts save them at 300 dpi) and draws two that had no figure:
  slide_analysts_vs_crowd.png   one dot per event: analysts' absolute error against the crowd's (reports/tables/m4_analysts_events.csv)
  crowd_vs_analysts.png         A1 hero figure: every event of the pre-registered headline sample, log axes, Tesla coloured, n and verdict in the title
  slide_cnn_scores.png          log score of every CNN / baseline on the 166 company test events (reports/tables/cnn/cnnx_scores.csv, cnnx_tests.csv)
Every number drawn comes from a table in reports/tables/.
"""
import shutil
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TAB, FIG, OUT = ROOT / "reports" / "tables", ROOT / "reports" / "figures", ROOT / "reports" / "slides_material" / "figures"
BLUE, ORANGE, INK, MUTED, GRID, BG = "#2a78d6", "#eb6834", "#0b0b0b", "#52514e", "#e4e3de", "#fcfcfb"
OUT.mkdir(parents=True, exist_ok=True)
for f in sorted(FIG.glob("*.png")):
    shutil.copy2(f, OUT / f.name)


def style(ax):
    ax.set_facecolor(BG)
    ax.tick_params(labelsize=9, colors=MUTED)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#c9c8c2")


# ----------------------------------------------------------------------------- analysts vs crowd: one dot per event
j = pd.read_csv(TAB / "m4_analysts_events.csv").dropna(subset=["analysts", "crowd"])
j = j[~j.percent & j.headline_sample & j.quality_ok & (j.gap_days_vs_crowd.abs() <= 1) & (j.analysts > 0) & (j.crowd > 0)]
fig, ax = plt.subplots(figsize=(6.4, 5.6), facecolor=BG)
lim = [0.0005, 1.0]
ax.plot(lim, lim, color=MUTED, lw=1, ls="--")
ax.text(0.30, 0.36, "equal error", rotation=45, fontsize=8, color=MUTED, ha="center", va="bottom")
tesla = j.stock_ticker == "TSLA"
for mask, col, label in ((tesla, ORANGE, "Tesla deliveries"), (~tesla, BLUE, "other firms")):
    ax.scatter(j.analysts[mask], j.crowd[mask], s=46, color=col, edgecolor=BG, linewidth=1.5, label=f"{label} ({int(mask.sum())})", zorder=3)
closer = int((j.crowd < j.analysts).sum())
ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlim(lim); ax.set_ylim(lim)
ticks = [0.001, 0.01, 0.1, 1.0]
ax.set_xticks(ticks, ["0.1%", "1%", "10%", "100%"]); ax.set_yticks(ticks, ["0.1%", "1%", "10%", "100%"])
ax.grid(color=GRID, lw=0.6); ax.set_axisbelow(True)
ax.set_xlabel("analysts' absolute error (FactSet consensus, day before the release)", fontsize=9, color=MUTED)
ax.set_ylabel("crowd's absolute error (Kalshi median, day before the release)", fontsize=9, color=MUTED)
ax.text(0.97, 0.05, f"below the line: crowd closer\n{closer} of {len(j)} events", transform=ax.transAxes, ha="right", va="bottom", fontsize=9, color=INK)
ax.legend(frameon=False, fontsize=9, loc="upper left")
ax.set_title("Crowd vs analysts, same-day forecasts (secondary, small sample)", fontsize=10, loc="left", color=INK)
style(ax)
fig.tight_layout()
fig.savefig(OUT / "slide_analysts_vs_crowd.png", dpi=300)
plt.close(fig)

# ----------------------------------------------------------------------------- A1 hero figure: the pre-registered headline sample
# docs/preregistration_17nov.md, A1: level KPIs, crowd main sample, FactSet snapshot within 1 day of the crowd's, note rule. Every
# headline event is drawn (n = the A1 HEADLINE row of m4_analysts.csv); errors below FLOOR (log axes cannot show 0) are drawn at FLOOR.
a1 = pd.read_csv(TAB / "m4_analysts.csv").set_index("sample")
row = a1.loc["A1 HEADLINE: level KPIs, crowd main sample, FactSet within 1 day"]
h = pd.read_csv(TAB / "m4_analysts_events.csv").dropna(subset=["analysts", "crowd"])
h = h[~h.percent & h.headline_sample & h.quality_ok & (h.gap_days_vs_crowd.abs() <= 1)]
assert len(h) == row.n_events, "hero figure sample differs from the A1 headline row"
FLOOR = 0.0005
fig, ax = plt.subplots(figsize=(6.6, 6.0), facecolor=BG)
lim = [FLOOR * 0.8, 1.0]
ax.plot(lim, lim, color=MUTED, lw=1, ls="--")
ax.text(0.30, 0.36, "equal error", rotation=45, fontsize=8, color=MUTED, ha="center", va="bottom")
tesla = h.stock_ticker == "TSLA"
for mask, col, label in ((~tesla, BLUE, "other firms"), (tesla, ORANGE, "Tesla deliveries")):
    ax.scatter(h.analysts[mask].clip(lower=FLOOR), h.crowd[mask].clip(lower=FLOOR), s=46, color=col, edgecolor=BG, linewidth=1.5,
               label=f"{label} ({int(mask.sum())})", zorder=3)
closer = int((h.crowd < h.analysts).sum())
n_floor = int(((h.analysts < FLOOR) | (h.crowd < FLOOR)).sum())
ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlim(lim); ax.set_ylim(lim)
ticks = [0.001, 0.01, 0.1, 1.0]
ax.set_xticks(ticks, ["0.1%", "1%", "10%", "100%"]); ax.set_yticks(ticks, ["0.1%", "1%", "10%", "100%"])
ax.grid(color=GRID, lw=0.6); ax.set_axisbelow(True)
ax.set_xlabel("analysts' absolute log error (FactSet consensus, day before the release)", fontsize=9, color=MUTED)
ax.set_ylabel("crowd's absolute log error (Kalshi T-1 median)", fontsize=9, color=MUTED)
ax.text(0.97, 0.05, f"below the line: crowd closer\n{closer} of {len(h)} events" + (f"\n{n_floor} error(s) < 0.05% drawn at 0.05%" if n_floor else ""),
        transform=ax.transAxes, ha="right", va="bottom", fontsize=8.5, color=INK)
ax.legend(frameon=False, fontsize=9, loc="upper left")
ax.set_title(f"Crowd vs analysts, pre-registered headline (A1): n = {len(h)}, {int(row.n_firms)} firms, {int(row.n_weeks)} weeks\n"
             f"Verdict: {row.verdict} (DM p {row.dm_hln_p:.3f}, week-block p {row.week_block_p:.3f};\n"
             f"both must be < 0.05). FactSet values collected by Claude, human spot-check pending",
             fontsize=9.5, loc="left", color=INK)
style(ax)
fig.tight_layout()
fig.savefig(OUT / "crowd_vs_analysts.png", dpi=300)
plt.close(fig)

# ----------------------------------------------------------------------------- CNN: log score against the class frequencies
s = pd.read_csv(TAB / "cnn" / "cnnx_scores.csv").set_index("model")
t = pd.read_csv(TAB / "cnn" / "cnnx_tests.csv")
t = t[(t.score == "log_score") & (t.model_b == "prior_class_frequencies")].set_index("model_a")
ROWS = [("features_logistic_pooled", "features, logistic (pooled)", False), ("features_gbm", "features, gradient boosting", False),
        ("cnn_scratch_company_only", "CNN from scratch", False), ("cnn_pre_all_finetuned", "HEADLINE: pre-trained + fine-tuned", False),
        ("x_c3_fine_ts", "exploratory: 3 channels, fine-tuned + temp. scaling", True), ("x_c5_fine_ts", "exploratory: 5 channels, fine-tuned + temp. scaling", True),
        ("x_c3_zero_ts", "exploratory: 3 channels, no fine-tuning", True), ("x_c5_zero_ts", "exploratory: 5 channels, no fine-tuning", True)]
prior = s.log_score["prior_class_frequencies"]
fig, ax = plt.subplots(figsize=(8.6, 4.8), facecolor=BG)
for i, (m, label, expl) in enumerate(ROWS[::-1]):
    d = s.log_score[m] - prior
    col = ORANGE if expl else BLUE
    if m in t.index:                                              # exploratory models: week-block bootstrap interval from cnnx_tests.csv
        ax.plot([t.ci_low[m], t.ci_high[m]], [i, i], color=INK, lw=1, zorder=2)
    ax.scatter([d], [i], s=60, color=col, edgecolor=BG, linewidth=1.5, zorder=3)
    ax.text(max(d, t.ci_high[m] if m in t.index else d) + 0.012, i, f"{d:+.3f}", va="center", fontsize=9, color=INK)
ax.axvline(0, color=MUTED, lw=1)
ax.text(0.002, len(ROWS) - 0.45, f"class frequencies ({prior:.3f})", fontsize=8, color=MUTED, va="bottom")
ax.set_yticks(range(len(ROWS)), [r[1] for r in ROWS[::-1]], fontsize=9)
ax.set_ylim(-0.6, len(ROWS) - 0.1)
ax.set_xlim(-0.08, 0.32)
ax.set_xlabel("log score minus the class-frequency baseline (right of zero = worse)\n166 company test events", fontsize=9, color=MUTED)
ax.scatter([], [], s=60, color=BLUE, label="pre-specified (headline run)"); ax.scatter([], [], s=60, color=ORANGE, label="exploratory run (bar: 95% week-block bootstrap)")
ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2)
ax.grid(axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
ax.set_title("No CNN beats the class frequencies on company events", fontsize=10, loc="left", color=INK)
style(ax)
fig.tight_layout()
fig.savefig(OUT / "slide_cnn_scores.png", dpi=300)
plt.close(fig)
print(sorted(p.name for p in OUT.glob("*.png")), "| analysts dots:", len(j), "crowd closer:", closer)
