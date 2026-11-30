"""Kalshi-style palette for the figures. Importing this module also sets the matplotlib defaults (plotting only)."""
import matplotlib

MAIN = "#00B67A"      # crowd / main series
SECOND = "#014737"    # fitted lines, 2nd series, highlighted firm
BASE = "#8A948F"      # benchmarks, analysts, baselines, reference lines
INK = "#050D0A"       # text and axes
BG = "#FFFFFF"        # background
GRID = "#E1E7E3"      # gridlines

matplotlib.rcParams.update({
    "figure.facecolor": BG, "axes.facecolor": BG, "savefig.facecolor": BG,
    "text.color": INK, "axes.labelcolor": INK, "axes.titlecolor": INK, "axes.edgecolor": INK,
    "xtick.color": INK, "ytick.color": INK,
    "axes.grid": True, "axes.grid.axis": "y", "axes.axisbelow": True, "grid.color": GRID, "grid.linewidth": 0.6,
})
