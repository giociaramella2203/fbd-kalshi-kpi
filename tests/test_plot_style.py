import matplotlib
from matplotlib.colors import is_color_like

from kpi import plot_style as ps


def test_palette_and_defaults():
    assert all(is_color_like(c) for c in (ps.MAIN, ps.SECOND, ps.BASE, ps.INK, ps.BG, ps.GRID))
    assert matplotlib.rcParams["grid.color"] == ps.GRID
    assert matplotlib.rcParams["text.color"] == ps.INK
