"""tests/test_orthogonal_metrics.py — Sprint 3.2b"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.backtest.metrics import (
    compute_distribution_metrics, compute_tail_metrics,
    compute_metric_correlation_matrix, compute_drawdown_shape_metrics,
    _cornish_fisher_z, MIN_TIM_FLOOR,
)

def make_result(returns, positions=None):
    idx = pd.date_range("2020-01-01", periods=len(returns), freq="B")
    r = pd.Series(returns, index=idx, dtype=float)
    eq = 10_000 * (1 + r.fillna(0)).cumprod()
    dd = (eq - eq.cummax()) / eq.cummax()
    pos = pd.Series(1.0 if positions is None else positions, index=idx)
    return pd.DataFrame({"strategy_return": r, "equity_curve": eq,
                         "drawdown": dd, "position": pos})

# ── Distribution ──
def test_positive_skew_detected():
    rng = np.random.default_rng(1)
    r = np.concatenate([rng.normal(-0.001, 0.005, 200), [0.15]])  # 1 cú thắng lớn
    m = compute_distribution_metrics(make_result(r))
    assert m["skewness"] > 0

def test_negative_skew_detected():
    rng = np.random.default_rng(2)
    r = np.concatenate([rng.normal(0.001, 0.005, 200), [-0.15]])  # 1 cú thua lớn
    m = compute_distribution_metrics(make_result(r))
    assert m["skewness"] < 0

def test_fat_tail_higher_kurtosis():
    rng = np.random.default_rng(3)
    normal = rng.normal(0, 0.01, 500)
    fat = np.concatenate([rng.normal(0, 0.005, 490), rng.normal(0, 0.05, 10)])
    kn = compute_distribution_metrics(make_result(normal))["excess_kurtosis"]
    kf = compute_distribution_metrics(make_result(fat))["excess_kurtosis"]
    assert kf > kn

def test_distribution_too_few_obs():
    m = compute_distribution_metrics(make_result([0.01, 0.02, -0.01]))
    assert np.isnan(m["skewness"])

# ── Tail ──
def test_var_cvar_positive_and_ordered():
    rng = np.random.default_rng(4)
    r = rng.normal(0, 0.02, 500)
    m = compute_tail_metrics(make_result(r))
    assert m["var_historical"] > 0
    assert m["cvar_historical"] >= m["var_historical"]  # CVaR luôn >= VaR

def test_cvar_deeper_for_fat_left_tail():
    rng = np.random.default_rng(5)
    mild = rng.normal(0, 0.01, 500)
    nasty = mild.copy(); nasty[:10] = -0.20  # 10 ngày thảm hoạ
    c_mild = compute_tail_metrics(make_result(mild))["cvar_historical"]
    c_nasty = compute_tail_metrics(make_result(nasty))["cvar_historical"]
    assert c_nasty > c_mild

def test_cf_reduces_to_normal_when_symmetric():
    z = -1.645
    assert _cornish_fisher_z(z, 0.0, 0.0) == pytest.approx(z)

def test_cf_negative_skew_pushes_deeper():
    z = -1.645
    z_cf = _cornish_fisher_z(z, -1.5, 3.0)
    assert z_cf < z  # đuôi trái sâu hơn

def test_tail_insufficient_data():
    m = compute_tail_metrics(make_result([0.01] * 10))
    assert np.isnan(m["var_historical"])

# ── TIM floor (Q2) ──
def test_tim_floor_nans_cagr_per_exposure():
    n = 400
    pos = np.zeros(n); pos[:8] = 1.0  # TIM = 2% < 10%
    r = np.zeros(n); r[:8] = 0.01
    m = compute_drawdown_shape_metrics(make_result(r, pos))
    assert np.isnan(m["cagr_per_exposure"])
    assert m["low_sample"] == True
    assert np.isfinite(m["ulcer_index"])  # metric khác VẪN tính

def test_tim_above_floor_computes_normally():
    n = 400
    pos = np.ones(n)  # TIM = 100%
    rng = np.random.default_rng(6)
    r = rng.normal(0.0005, 0.01, n)
    m = compute_drawdown_shape_metrics(make_result(r, pos))
    assert m["low_sample"] == False
    assert np.isfinite(m["cagr_per_exposure"])

# ── Correlation matrix (meta) ──
def test_correlation_flags_yellow_red():
    rng = np.random.default_rng(7)
    base = rng.normal(0, 1, 50)
    df = pd.DataFrame({
        "a": base,
        "b": base + rng.normal(0, 0.05, 50),   # ~ρ 0.99 với a -> red
        "c": base + rng.normal(0, 0.8, 50),    # ρ vừa
        "d": rng.normal(0, 1, 50),             # độc lập
    })
    corr, flags = compute_metric_correlation_matrix(df)
    assert flags.loc["a", "b"] == "red"
    assert flags.loc["a", "a"] == ""           # đường chéo không gắn cờ
