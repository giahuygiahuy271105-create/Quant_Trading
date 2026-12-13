"""
src/backtest/metrics/ — Performance & Risk Metrics (package)
============================================================
Tách từ metrics.py (một-file, 621 dòng) thành package theo TRỤC ĐO phân phối:
    _core         nền: hằng số, validate, CAGR (single source of truth)
    ratios        moment 1-2 — thân phân phối (Sharpe/Sortino/Calmar)
    distribution  moment 3-4 — hình dạng (skew, kurt)
    tail          đuôi trái — VaR/CVaR/mVaR
    drawdown      đường đi — hố sâu & dài (Ulcer/Martin/TIM)
    orthogonality meta — ma trận tương quan giữa các metric
    batch         gộp nhiều backtest

Sprint 3.6 bổ sung `compute_sharpe_arithmetic` vào `ratios` — Sharpe SỐ HỌC,
bất biến theo độ dài cửa sổ, dùng khi so sánh các cửa sổ KHÁC ĐỘ DÀI
(walk-forward IS vs OOS). `compute_metrics` giữ nguyên schema 7 metric.

⚠️ __init__ re-export MỌI symbol công khai + HẰNG SỐ để mọi import cũ không gãy.
   (test_metrics.py import MIN_DATA_POINTS → phải có ở đây.)
"""
from ._core import (
    DEFAULT_RISK_FREE_RATE, DEFAULT_ANNUALIZATION, MIN_DATA_POINTS,
    MIN_TIM_FLOOR, VAR_CONFIDENCE, CORR_FLAG_YELLOW, CORR_FLAG_RED,
    COL_STRATEGY_RETURN, COL_EQUITY, COL_DRAWDOWN, COL_POSITION,
    _validate_input, _compute_cagr,
)
from .ratios import compute_metrics, compute_sharpe_arithmetic
from .drawdown import (
    compute_ulcer_index, compute_time_in_market, compute_drawdown_shape_metrics,
)
from .distribution import compute_distribution_metrics
from .tail import compute_tail_metrics, _cornish_fisher_z
from .orthogonality import compute_metric_correlation_matrix
from .batch import compute_batch_metrics

__all__ = [
    "compute_metrics", "compute_sharpe_arithmetic", "compute_batch_metrics",
    "compute_ulcer_index", "compute_time_in_market", "compute_drawdown_shape_metrics",
    "compute_distribution_metrics",
    "compute_tail_metrics",
    "compute_metric_correlation_matrix",
    "DEFAULT_RISK_FREE_RATE", "DEFAULT_ANNUALIZATION", "MIN_DATA_POINTS",
    "MIN_TIM_FLOOR", "VAR_CONFIDENCE", "CORR_FLAG_YELLOW", "CORR_FLAG_RED",
    "COL_STRATEGY_RETURN", "COL_EQUITY", "COL_DRAWDOWN", "COL_POSITION",
]
