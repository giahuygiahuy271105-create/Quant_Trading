"""src/validation/ — Sprint 3.6+. Công cụ THẨM ĐỊNH kết quả backtest.

Tách khỏi src/backtest/ vì hai vai trò đối lập: backtest CHẠY chiến lược,
validation NGHI NGỜ kết quả chạy. 3.6b (DSR/PBO) và 3.6c (bootstrap) vào đây.
"""
from .splitters import Fold, generate_folds, assert_no_leakage, folds_to_frame
from .walk_forward import (
    build_param_panel, select_best, run_walk_forward,
    walk_forward_efficiency, stitch_oos_returns, returns_to_result_frame,
)

__all__ = [
    "Fold", "generate_folds", "assert_no_leakage", "folds_to_frame",
    "build_param_panel", "select_best", "run_walk_forward",
    "walk_forward_efficiency", "stitch_oos_returns", "returns_to_result_frame",
]
