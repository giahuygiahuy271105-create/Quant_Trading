"""
src/backtest/
=============
Sprint 3 — Backtest & Risk Management module.

Sprint 3.1: BacktestEngine (single-asset core) + MultiAssetWrapper
Sprint 3.2: Performance metrics
Sprint 3.3: Transaction costs (commission + slippage + borrow)
"""

from src.backtest.engine import BacktestEngine, run_backtest
from src.backtest.wrapper import (
    MultiAssetBacktestWrapper,
    run_multi_asset_backtest,
)
from src.backtest.metrics import (
    compute_metrics,
    compute_batch_metrics,
)

__all__ = [
    "BacktestEngine",
    "run_backtest",
    "MultiAssetBacktestWrapper",
    "run_multi_asset_backtest",
    "compute_metrics",
    "compute_batch_metrics",
]