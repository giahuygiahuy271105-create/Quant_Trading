"""
src/backtest/wrapper.py
========================
Sprint 3.1b — Multi-Asset Wrapper (Naive N-Independent Backtest)
Sprint 3.3 — Updated với cost params mới

PURPOSE
-------
Chạy engine core (single-asset) qua N tickers, mỗi ticker độc lập.
KHÔNG aggregate cross-asset.

COST PARAMS (Sprint 3.3)
------------------------
Pass-through commission, slippage, borrow_rate xuống engine core.
Refactored: bỏ cost_per_trade (Sprint 3.1-3.2 legacy).
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Union

import pandas as pd

from src.backtest.engine import (
    BacktestEngine,
    DEFAULT_INITIAL_CAPITAL,
    DEFAULT_COMMISSION,
    DEFAULT_SLIPPAGE,
    DEFAULT_BORROW_RATE,
    PRICE_COL_DEFAULT,
)


class MultiAssetBacktestWrapper:
    """
    Naive N-independent multi-asset wrapper.
    Loop qua N tickers, gọi engine core mỗi ticker, return dict of DataFrames.
    KHÔNG aggregate.
    """

    def __init__(
        self,
        initial_capital_per_ticker: float = DEFAULT_INITIAL_CAPITAL,
        commission: float = DEFAULT_COMMISSION,
        slippage: float = DEFAULT_SLIPPAGE,
        borrow_rate: float = DEFAULT_BORROW_RATE,
    ) -> None:
        self.engine = BacktestEngine(
            initial_capital=initial_capital_per_ticker,
            commission=commission,
            slippage=slippage,
            borrow_rate=borrow_rate,
        )

    def run(
        self,
        strategies_by_ticker: dict[str, tuple[pd.DataFrame, pd.Series]],
        price_col: str = PRICE_COL_DEFAULT,
        save_to_dir: Optional[Union[str, Path]] = None,
    ) -> dict[str, pd.DataFrame]:
        """Chạy backtest cho N tickers. Return dict[ticker → DataFrame]."""
        results: dict[str, pd.DataFrame] = {}

        save_dir = Path(save_to_dir) if save_to_dir else None
        if save_dir is not None:
            save_dir.mkdir(parents=True, exist_ok=True)

        for ticker, (price_data, signal) in strategies_by_ticker.items():
            save_path = (
                save_dir / f"{ticker}_backtest.parquet"
                if save_dir else None
            )
            results[ticker] = self.engine.run(
                price_data=price_data,
                signal=signal,
                price_col=price_col,
                save_to=save_path,
            )

        return results


def run_multi_asset_backtest(
    strategies_by_ticker: dict[str, tuple[pd.DataFrame, pd.Series]],
    initial_capital_per_ticker: float = DEFAULT_INITIAL_CAPITAL,
    commission: float = DEFAULT_COMMISSION,
    slippage: float = DEFAULT_SLIPPAGE,
    borrow_rate: float = DEFAULT_BORROW_RATE,
    price_col: str = PRICE_COL_DEFAULT,
    save_to_dir: Optional[Union[str, Path]] = None,
) -> dict[str, pd.DataFrame]:
    """Functional wrapper."""
    wrapper = MultiAssetBacktestWrapper(
        initial_capital_per_ticker=initial_capital_per_ticker,
        commission=commission,
        slippage=slippage,
        borrow_rate=borrow_rate,
    )
    return wrapper.run(
        strategies_by_ticker=strategies_by_ticker,
        price_col=price_col,
        save_to_dir=save_to_dir,
    )