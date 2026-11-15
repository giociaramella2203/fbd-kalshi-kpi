"""Tests for kpi.cnn.scores (numpy) and kpi.cnn.model (skipped where torch is not installed)."""
import numpy as np
import pytest

from kpi.cnn import scores as sc


def test_scores_known_values():
    y = np.array([0, 1, 2])
    perfect = np.eye(3)[y]
    assert sc.log_score(perfect, y).sum() == 0 and sc.brier(perfect, y).sum() == 0 and sc.rps(perfect, y).sum() == 0
    flat = np.full((3, 3), 1 / 3)
    assert sc.log_score(flat, y) == pytest.approx(np.log(3)) and sc.brier(flat, y) == pytest.approx(2 / 3)
    p = np.array([[0.25, 0.5, 0.25]])
    assert sc.rps(p, np.array([0]))[0] == pytest.approx((0.75**2 + 0.25**2) / 2)      # cumulative 0.25, 0.75 against 1, 1
    near, far = np.array([[0.0, 1.0, 0.0]]), np.array([[0.0, 0.0, 1.0]])
    assert sc.rps(near, np.array([0]))[0] < sc.rps(far, np.array([0]))[0]              # a near miss costs less
    assert sc.brier(near, np.array([0]))[0] == sc.brier(far, np.array([0]))[0] == 2    # Brier does not see the order


def test_compare_finds_the_better_forecaster():
    rng = np.random.default_rng(0)
    weeks = rng.integers(0, 15, 150)
    good, bad = rng.normal(1.0, 0.1, 150), rng.normal(1.2, 0.1, 150)
    r = sc.compare(good, bad, weeks, n=499)
    assert r["mean_diff"] == pytest.approx(-0.2, abs=0.03) and r["dm_hln_p"] < 0.001 and r["ci_high"] < 0 and r["n_weeks"] == 15
    same = sc.compare(good, good + rng.normal(0, 0.1, 150), weeks, n=499)
    assert same["ci_low"] < 0 < same["ci_high"]


def synthetic(n, seed):
    """Images whose class is visible: the exceedance channel drifts up (class 2) or down (class 0) over time."""
    rng = np.random.default_rng(seed)
    y = rng.integers(0, 3, n)
    x = rng.normal(0.5, 0.05, (n, 3, 16, 30)).astype(np.float32)
    x[:, 0] += ((y - 1)[:, None, None] * np.linspace(0, 0.4, 30)[None, None, :]).astype(np.float32)
    return x, np.full(n, 100.0), y, np.array([0.1, 0.5, 0.9])[y]


def test_cnn_learns_a_visible_pattern_and_freezing_works():
    torch = pytest.importorskip("torch")
    from kpi.cnn import model as md
    x, life, y, u = synthetic(300, 1)
    xv, lv, yv, uv = synthetic(100, 2)
    net = md.BeliefCNN()
    log = md.fit(net, md.tensors(x, life, y, u), md.tensors(xv, lv, yv, uv), epochs=15, seed=0)
    p, u_hat = md.predict(net, xv, lv)
    assert p.shape == (100, 3) and np.allclose(p.sum(1), 1, atol=1e-5) and (p.argmax(1) == yv).mean() > 0.9
    assert np.corrcoef(u_hat, uv)[0, 1] > 0.8 and len(log) <= 15
    conv_before = [t.clone() for t in net.conv.parameters()]
    head_before = net.class_head.weight.clone()
    md.fit(net, md.tensors(x[:50], life[:50], y[:50], u[:50]), epochs=2, head_only=True)
    assert all(torch.equal(a, b) for a, b in zip(conv_before, net.conv.parameters()))      # frozen blocks did not move
    assert not torch.equal(head_before, net.class_head.weight)
    cam = md.grad_cam(net, xv[0], lv[0], int(yv[0]))
    assert cam.shape == (16, 30) and 0 <= cam.min() and cam.max() <= 1 + 1e-6
    a = md.predict(md.BeliefCNN(), xv, lv)[0]
    torch.manual_seed(0); n1 = md.BeliefCNN(); torch.manual_seed(0); n2 = md.BeliefCNN()
    assert np.array_equal(md.predict(n1, xv, lv)[0], md.predict(n2, xv, lv)[0])            # same seed, same network


def test_five_channel_network_runs():
    import torch
    from kpi.cnn import model as md
    net = md.BeliefCNN(channels=5)
    logits, u = net(torch.zeros(2, 5, 16, 30), torch.zeros(2))
    assert logits.shape == (2, 3) and u.shape == (2,)


def test_temperature_scaling_recovers_overconfidence():
    from kpi.cnn import model as md
    rng = np.random.default_rng(0)
    z = rng.normal(size=(20000, 3)) * 1.5
    p = md.softmax(z)
    y = (p.cumsum(1) < rng.random((20000, 1))).sum(1)    # labels drawn from the logits: z is calibrated
    t = md.fit_temperature(3 * z, y)                     # ... made three times too confident
    assert t == pytest.approx(3, rel=0.15)
    assert md.softmax(3 * z, t).sum(1) == pytest.approx(np.ones(20000))
