"""
src/backtest/metrics/_core.py — nền tảng dùng chung.

⚠️ _compute_cagr = SINGLE SOURCE OF TRUTH cho CAGR (Meta-17).
   KHÔNG định nghĩa CAGR ở file nào khác.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

DEFAULT_RISK_FREE_RATE = 0.0
DEFAULT_ANNUALIZATION = 252
MIN_DATA_POINTS = 30
MIN_TIM_FLOOR = 0.10
VAR_CONFIDENCE = 0.95
CORR_FLAG_YELLOW = 0.80
CORR_FLAG_RED = 0.90
COL_STRATEGY_RETURN = "strategy_return"
COL_EQUITY = "equity_curve"
COL_DRAWDOWN = "drawdown"
COL_POSITION = "position"


def _validate_input(backtest_result: pd.DataFrame) -> None:
    """Validate backtest_result có đủ cột cần thiết."""
    if not isinstance(backtest_result, pd.DataFrame):
        raise TypeError(
            f"backtest_result phải là pd.DataFrame, "
            f"nhận: {type(backtest_result).__name__}"
        )

    required_cols = {COL_STRATEGY_RETURN, COL_EQUITY, COL_DRAWDOWN}
    missing = required_cols - set(backtest_result.columns)
    if missing:
        raise KeyError(
            f"backtest_result thiếu cột: {missing}. "
            f"Có sẵn: {list(backtest_result.columns)}. "
            "Cần output từ BacktestEngine.run()."
        )

    if len(backtest_result) == 0:
        raise ValueError("backtest_result rỗng.")

    if not isinstance(backtest_result.index, pd.DatetimeIndex):
        raise TypeError(
            "backtest_result.index phải là DatetimeIndex "
            "(cần cho CAGR calendar-based years)."
        )


def _compute_cagr(equity: pd.Series, index: pd.Index) -> float:
    """
    CAGR calendar-based — SINGLE SOURCE OF TRUTH (Challenge Q1 Option C).

    MAPPING:
        years = (date_last - date_first).days / 365.25  -> years
        cagr  = (E_last / E_first)^(1/years) - 1        -> equity_ratio ** (1/years)

    365.25 để account cho leap years. Dùng CALENDAR chứ không phải số bar,
    để CAGR không phụ thuộc burn-in period của strategy.
    """
    days_elapsed = (index[-1] - index[0]).days
    years = days_elapsed / 365.25
    if years <= 0:
        return np.nan
    equity_ratio = equity.iloc[-1] / equity.iloc[0]
    return equity_ratio ** (1.0 / years) - 1.0
