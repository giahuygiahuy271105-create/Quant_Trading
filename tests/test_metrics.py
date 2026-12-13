"""
tests/test_metrics.py
=====================
Sprint 3.2 — Test suite cho performance metrics.

TEST CATEGORIES
---------------
1. GOLDEN TESTS: metrics có analytical answer
    - Zero return series → Sharpe NaN, Vol 0, MDD 0
    - Known series với Sharpe tính tay
    - Constant positive return → known CAGR

2. EDGE CASES: NaN handling, no downside, insufficient data

3. BATCH: multi-label metrics table

Chạy: pytest tests/test_metrics.py -v
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import pytest

from src.backtest.engine import BacktestEngine
from src.backtest.metrics import (
    compute_metrics,
    compute_batch_metrics,
    MIN_DATA_POINTS,
)


# ════════════════════════════════════════════════════════════════════
# FIXTURES
# ════════════════════════════════════════════════════════════════════

@pytest.fixture
def flat_equity_result():
    """
    Backtest result với strategy_return = 0 mọi ngày.
    Equity không đổi, không có drawdown.
    """
    dates = pd.date_range("2020-01-01", periods=100, freq="D")
    return pd.DataFrame({
        "strategy_return": [0.0] * 100,
        "equity_curve": [10_000.0] * 100,
        "drawdown": [0.0] * 100,
    }, index=dates)


@pytest.fixture
def constant_positive_result():
    """
    Strategy return = +0.1% mỗi ngày, đúng 1 năm (365 days).
    Equity tăng đều, không drawdown.
    """
    dates = pd.date_range("2020-01-01", periods=366, freq="D")  # 365 days elapsed
    daily_return = 0.001
    equity = 10_000.0 * (1 + daily_return) ** np.arange(366)
    return pd.DataFrame({
        "strategy_return": [np.nan] + [daily_return] * 365,
        "equity_curve": equity,
        "drawdown": [0.0] * 366,
    }, index=dates)


# ════════════════════════════════════════════════════════════════════
# GOLDEN TESTS
# ════════════════════════════════════════════════════════════════════

class TestGoldenZeroReturn:
    """Strategy return = 0 → metrics phải có giá trị analytical rõ ràng."""

    def test_zero_return_metrics(self, flat_equity_result):
        metrics = compute_metrics(flat_equity_result)

        # Total return = 0 (equity không đổi)
        assert abs(metrics["total_return"]) < 1e-10

        # CAGR = 0
        assert abs(metrics["cagr"]) < 1e-10

        # Annual vol = 0 (không biến động)
        assert abs(metrics["annual_volatility"]) < 1e-10

        # Max drawdown = 0
        assert abs(metrics["max_drawdown"]) < 1e-10

        # Sharpe = NaN (vol = 0, chia 0 → NaN over zero)
        assert np.isnan(metrics["sharpe_ratio"])

        # Sortino = NaN (no downside)
        assert np.isnan(metrics["sortino_ratio"])

        # Calmar = NaN (MDD = 0)
        assert np.isnan(metrics["calmar_ratio"])


class TestGoldenConstantReturn:
    """Constant positive return → CAGR tính được analytically."""

    def test_constant_return_cagr(self, constant_positive_result):
        metrics = compute_metrics(constant_positive_result)

        # Daily return 0.1%, 365 days
        # Total return = (1.001)^365 - 1
        expected_total = (1.001) ** 365 - 1
        assert abs(metrics["total_return"] - expected_total) < 1e-6

        # CAGR: equity ratio ^ (1/years) - 1
        # years = 365/365.25 ≈ 0.9993
        # CAGR ≈ total return (vì ~1 năm)
        assert metrics["cagr"] > 0.4  # (1.001)^365 ≈ 1.44 → ~44%

        # No downside → Sortino NaN
        assert np.isnan(metrics["sortino_ratio"])

        # No drawdown → Calmar NaN
        assert np.isnan(metrics["calmar_ratio"])


class TestGoldenKnownSharpe:
    """Series với Sharpe tính tay để verify."""

    def test_known_sharpe_manual(self):
        """
        Tạo series returns có mean và std biết trước.
        returns đa dạng để downside có variance (không constant).
        """
        dates = pd.date_range("2020-01-01", periods=253, freq="D")

        # 252 returns (bar 0 NaN): cycle qua 4 giá trị để có variance
        # cả upside lẫn downside đều có nhiều mức khác nhau
        cycle = [0.02, -0.01, 0.03, -0.02]  # 2 up, 2 down, khác nhau
        returns = [np.nan]
        for i in range(252):
            returns.append(cycle[i % 4])

        # Build equity từ returns
        equity = [10_000.0]
        for r in returns[1:]:
            equity.append(equity[-1] * (1 + r))

        # Drawdown
        equity_series = pd.Series(equity, index=dates)
        peak = equity_series.cummax()
        drawdown = (equity_series - peak) / peak

        result = pd.DataFrame({
            "strategy_return": returns,
            "equity_curve": equity,
            "drawdown": drawdown.values,
        }, index=dates)

        metrics = compute_metrics(result, risk_free_rate=0.0)

        # Manual: returns cycle [0.02, -0.01, 0.03, -0.02] × 63
        returns_arr = np.array([0.02, -0.01, 0.03, -0.02] * 63)
        expected_daily_std = returns_arr.std(ddof=1)
        expected_annual_vol = expected_daily_std * np.sqrt(252)

        assert abs(metrics["annual_volatility"] - expected_annual_vol) < 1e-6

        # Sharpe phải dương (mean return dương: (0.02-0.01+0.03-0.02)/4 = 0.5%)
        assert metrics["sharpe_ratio"] > 0

        # Downside returns = [-0.01, -0.02] có variance → Sortino không NaN
        assert not np.isnan(metrics["sortino_ratio"])

        # Verify downside deviation tính đúng
        downside_arr = returns_arr[returns_arr < 0]  # [-0.01, -0.02] × 63
        expected_downside_dev = downside_arr.std(ddof=1) * np.sqrt(252)
        # Sortino = (cagr - 0) / downside_dev
        expected_sortino = metrics["cagr"] / expected_downside_dev
        assert abs(metrics["sortino_ratio"] - expected_sortino) < 1e-6


# ════════════════════════════════════════════════════════════════════
# INTEGRATION VỚI ENGINE
# ════════════════════════════════════════════════════════════════════

class TestEngineIntegration:
    """Metrics tính trên output thật của BacktestEngine."""

    def test_metrics_on_engine_output(self):
        """Chạy engine → tính metrics → verify structure."""
        dates = pd.date_range("2020-01-01", periods=300, freq="D")
        np.random.seed(42)
        prices = 100 * np.cumprod(1 + np.random.normal(0.0005, 0.01, 300))
        price_data = pd.DataFrame({"close": prices}, index=dates)
        signal = pd.Series(1.0, index=dates)  # Buy & Hold

        engine = BacktestEngine(initial_capital=10_000)
        result = engine.run(price_data, signal)

        metrics = compute_metrics(result)

        # Structure check: 7 metrics
        expected_keys = {
            "total_return", "cagr", "annual_volatility", "max_drawdown",
            "sharpe_ratio", "sortino_ratio", "calmar_ratio",
        }
        assert set(metrics.index) == expected_keys

        # Buy & Hold: total_return phải khớp price ratio
        expected_total = prices[-1] / prices[0] - 1
        assert abs(metrics["total_return"] - expected_total) < 1e-6


# ════════════════════════════════════════════════════════════════════
# EDGE CASES
# ════════════════════════════════════════════════════════════════════

class TestEdgeCases:

    def test_missing_column_raises(self):
        """Thiếu cột required → KeyError."""
        dates = pd.date_range("2020-01-01", periods=50, freq="D")
        bad_result = pd.DataFrame({"foo": [1.0] * 50}, index=dates)
        with pytest.raises(KeyError, match="thiếu cột"):
            compute_metrics(bad_result)

    def test_non_datetime_index_raises(self):
        """Index không phải DatetimeIndex → TypeError."""
        bad_result = pd.DataFrame({
            "strategy_return": [0.01] * 50,
            "equity_curve": [10_000.0] * 50,
            "drawdown": [0.0] * 50,
        })  # default RangeIndex
        with pytest.raises(TypeError, match="DatetimeIndex"):
            compute_metrics(bad_result)

    def test_insufficient_data_warns(self):
        """< 30 data points → UserWarning."""
        dates = pd.date_range("2020-01-01", periods=10, freq="D")
        result = pd.DataFrame({
            "strategy_return": [np.nan] + [0.01] * 9,
            "equity_curve": [10_000.0 * (1.01 ** i) for i in range(10)],
            "drawdown": [0.0] * 10,
        }, index=dates)

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            compute_metrics(result)
            data_warnings = [w for w in caught if "data points" in str(w.message)]
            assert len(data_warnings) > 0

    def test_no_downside_sortino_nan(self):
        """Không có return âm → Sortino NaN (không phải inf)."""
        dates = pd.date_range("2020-01-01", periods=100, freq="D")
        result = pd.DataFrame({
            "strategy_return": [np.nan] + [0.01] * 99,  # toàn dương
            "equity_curve": [10_000.0 * (1.01 ** i) for i in range(100)],
            "drawdown": [0.0] * 100,
        }, index=dates)

        metrics = compute_metrics(result)
        assert np.isnan(metrics["sortino_ratio"])
        assert not np.isinf(metrics["sortino_ratio"])


# ════════════════════════════════════════════════════════════════════
# BATCH METRICS
# ════════════════════════════════════════════════════════════════════

class TestBatchMetrics:

    def test_batch_produces_dataframe(self, flat_equity_result, constant_positive_result):
        """Batch → DataFrame với rows = labels, columns = metrics."""
        results = {
            "flat": flat_equity_result,
            "growth": constant_positive_result,
        }
        batch = compute_batch_metrics(results)

        # Structure: 2 rows (labels), 7 columns (metrics)
        assert batch.shape == (2, 7)
        assert set(batch.index) == {"flat", "growth"}
        assert "sharpe_ratio" in batch.columns

    def test_batch_generic_label(self, constant_positive_result):
        """Label generic — có thể là bất kỳ string gì (Specs Q6)."""
        results = {
            "SMA_ORCL": constant_positive_result,
            "RSI_JPM": constant_positive_result,
        }
        batch = compute_batch_metrics(results)
        assert set(batch.index) == {"SMA_ORCL", "RSI_JPM"}

    def test_batch_matches_single(self, constant_positive_result):
        """Batch của 1 result = single compute_metrics."""
        single = compute_metrics(constant_positive_result)
        batch = compute_batch_metrics({"x": constant_positive_result})

        pd.testing.assert_series_equal(
            batch.loc["x"], single, check_names=False,
        )
