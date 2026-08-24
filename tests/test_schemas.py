"""Basic schema / business-rule tests."""

from src.schemas.core import classify_grr, compute_grr_pcts, ClassificationBand


def test_classify_grr_bands():
    assert classify_grr(5.0) == ClassificationBand.HEALTHY
    assert classify_grr(9.999) == ClassificationBand.HEALTHY
    assert classify_grr(10.0) == ClassificationBand.EXPLANATION
    assert classify_grr(30.0) == ClassificationBand.EXPLANATION
    assert classify_grr(30.001) == ClassificationBand.MUST_FIX
    assert classify_grr(200.0) == ClassificationBand.MUST_FIX


def test_compute_grr_pcts_formulas():
    r = compute_grr_pcts(sigma=1.0, lsl=0.0, usl=10.0)
    assert abs(r["grr_pct_6sigma"] - 60.0) < 1e-6
    assert abs(r["grr_pct_5p15sigma"] - 51.5) < 1e-6


def test_compute_grr_pcts_missing_limits():
    r = compute_grr_pcts(sigma=1.0, lsl=None, usl=10.0)
    assert r["grr_pct_6sigma"] is None
    assert r["grr_pct_5p15sigma"] is None
