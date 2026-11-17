"""Offline checks of the Kaggle downloader's sampling and config logic (no network)."""
import importlib.util
from pathlib import Path

KDIR = Path(__file__).parents[1] / "kaggle" / "kalshi_download"


def load(name):
    spec = importlib.util.spec_from_file_location(name, KDIR / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


kd, push = load("kalshi_download"), load("push")


def test_series_cap_is_equal_and_respects_total():
    sizes = [500, 40, 3, 3]
    c = kd.series_cap(sizes, 100)
    assert c == 54                                    # 54 + 40 + 3 + 3 = 100; 55 would give 101
    assert kd.series_cap(sizes, None) is None         # economics: take everything
    assert kd.series_cap([2, 2], 100) == 2            # cap never exceeds the largest series


def test_shuffle_is_reproducible_and_not_sorted():
    ev = [f"E-{i:03d}" for i in range(50)]
    a, b = kd.shuffled("SER", ev), kd.shuffled("SER", list(reversed(ev)))
    assert a == b and sorted(a) == ev and a != ev
    assert kd.shuffled("OTHER", ev) != a


def test_shards_partition_events():
    ev = [f"E-{i}" for i in range(200)]
    kd.N_SHARDS, hits = 4, []
    for kd.SHARD in range(4):
        hits += [e for e in ev if kd.in_shard(e)]
    kd.SHARD, kd.N_SHARDS = 0, 1
    assert sorted(hits) == sorted(ev)


def test_candle_interval():
    day = 86400
    assert kd.candle_interval(90 * day, company=True) == 60
    assert kd.candle_interval(2 * 3600, company=True) == 60
    assert kd.candle_interval(30 * day, company=False) == 1440
    assert kd.candle_interval(29 * day, company=False) == 60
    assert kd.candle_interval(3 * 3600, company=False) == 1


def test_flat():
    assert kd.flat({"end_period_ts": 1, "price": {"close": 5, "x": {"y": 2}}}) == {
        "end_period_ts": 1, "price_close": 5, "price_x_y": 2}


def test_push_fills_config():
    code = push.configured((KDIR / "kalshi_download.py").read_text(encoding="utf-8"), "pretrain", 3, 4)
    assert 'MODE = "pretrain"' in code and "SHARD, N_SHARDS = 3, 4" in code


def test_push_fills_company_new_and_open():
    code = (KDIR / "kalshi_download.py").read_text(encoding="utf-8")
    new = push.configured(code, "company_new", 0, 1, settled_after="2026-11-17")
    assert 'MODE = "company_new"' in new and "SETTLED_AFTER = '2026-11-17'" in new
    assert "SETTLED_AFTER = None" in push.configured(code, "company_open", 0, 1)


def test_closes_after():
    ms = [{"close_time": "2026-11-16T20:00:00Z"}, {"close_time": "2026-11-18T01:00:00Z"}]
    assert kd.closes_after(ms, "2026-11-17") and not kd.closes_after(ms, "2026-11-19")
    assert not kd.closes_after([{"close_time": None}], "2026-11-17")
