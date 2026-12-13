# FROZEN COPY of src/backtest/engine.py as of Sprint 3.3.
# Used only by tests/test_engine_risk.py to prove that stop_config=None
# reproduces the Sprint 3.3 engine bit-for-bit. Do not edit.
"""
src/backtest/engine.py
======================
Sprint 3.1 — Vectorized Backtest Engine (Single-Asset Core)
Sprint 3.3 — Transaction Costs (commission + slippage + borrow)

PURPOSE
-------
Unified engine để backtest MỌI strategy Module 2+ sinh ra.
Single source of truth cho việc chuyển signal → strategy_return →
equity → drawdown, VỚI transaction costs realistic.

DESIGN INVARIANTS (Sprint 3.1 Specs)
------------------------------------
Q1 → ENGINE SHIFT: strategy trả về signal thô, engine tự shift.
Q2 → SIMPLE RETURN canonical.
Q3 → CONTINUOUS DOMAIN [-1, +1].
Q4 → SINGLE-ASSET CORE (multi-asset là wrapper).
Q5 → OPTIONAL SAVE.

COST MODEL (Sprint 3.3 Specs — REFACTORED, no cost_per_trade)
-------------------------------------------------------------
Ba loại cost, HAI cơ chế:

1. TRANSACTION COST (per-execution) = (commission + slippage) × |Δ position|
   - commission: phí broker, default 0.001 (0.1%)
   - slippage: trượt giá, default 0.0005 (0.05%)
   - Tính mỗi khi position thay đổi (trade_size = |Δ position|)
   - Flip full (+1 → -1): trade_size = 2 → cost gấp đôi (2× slippage + 2× commission)

2. BORROW COST (per-time) = (borrow_rate / 252) × |position khi SHORT|
   - borrow_rate: phí vay cổ phiếu SHORT/năm, default 0.03 (3%)
   - Chỉ áp dụng khi position < 0 (đang SHORT)
   - Proportional với short size: position -0.5 → nửa borrow cost
   - Per-bar tự cộng dồn → tổng = per-holding-period (elegant)

REFACTOR NOTE (Sprint 3.3)
--------------------------
Bỏ HOÀN TOÀN `cost_per_trade` (Sprint 3.1-3.2 legacy param).
Thay bằng 3 params rõ ràng: commission, slippage, borrow_rate.
Lý do: `cost_per_trade` + commission + slippage tạo double-counting
ambiguity. Refactor sạch, single source of truth cho mỗi loại cost.

MATH SPEC
---------
Given: price P_t, raw signal S_t ∈ [-1, +1] ∪ {NaN}

    position_t     = clip(shift1(S)_t, -1, +1), NaN → 0
    asset_return_t = (P_t - P_{t-1}) / P_{t-1}
    trade_size_t   = |position_t - position_{t-1}|

    transaction_cost_t = (commission + slippage) × trade_size_t
    borrow_cost_t      = (borrow_rate / 252) × max(0, -position_t)

    strategy_return_t = position_t × asset_return_t
                      - transaction_cost_t
                      - borrow_cost_t

    equity_t   = initial_capital × Π(1 + strategy_return_i)
    drawdown_t = (equity_t - cummax(equity)_t) / cummax(equity)_t

FUTURE WORK
-----------
- Volatility-based slippage (Module 4)
- Tiered commission (Module 4)
- Multi-asset native (Sprint 4.x)
"""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Optional, Union

import numpy as np
import pandas as pd


# ════════════════════════════════════════════════════════════════════
# CONSTANTS
# ════════════════════════════════════════════════════════════════════

DEFAULT_INITIAL_CAPITAL = 10_000.0

# Cost defaults (Sprint 3.3 Specs)
DEFAULT_COMMISSION = 0.0      # default 0 để backward-compat behavior (no cost)
DEFAULT_SLIPPAGE = 0.0        # notebooks set explicit khi cần cost
DEFAULT_BORROW_RATE = 0.0     # annual, default 0

DEFAULT_NAN_WARNING_THRESHOLD = 0.30
DEFAULT_ANNUALIZATION = 252   # cho borrow cost daily conversion

POSITION_MIN = -1.0
POSITION_MAX = +1.0
PRICE_COL_DEFAULT = "close"


# ════════════════════════════════════════════════════════════════════
# CORE ENGINE
# ════════════════════════════════════════════════════════════════════

class BacktestEngine:
    """
    Vectorized single-asset backtest engine với transaction costs.

    Usage
    -----
    >>> # Frictionless (Sprint 3.1-3.2 behavior)
    >>> engine = BacktestEngine(initial_capital=10_000)
    >>> result = engine.run(price_data=df, signal=signal)

    >>> # Với cost (Sprint 3.3)
    >>> engine = BacktestEngine(
    ...     initial_capital=10_000,
    ...     commission=0.001,      # 0.1%
    ...     slippage=0.0005,       # 0.05%
    ...     borrow_rate=0.03,      # 3%/năm cho SHORT
    ... )
    >>> result = engine.run(price_data=df, signal=signal)

    Parameters
    ----------
    initial_capital : float
        Vốn khởi đầu. Chỉ scale equity_curve, không ảnh hưởng returns/drawdown.
    commission : float
        Phí broker mỗi execution (fraction). 0.001 = 0.1%. Default 0.0.
    slippage : float
        Trượt giá mỗi execution (fraction). 0.0005 = 0.05%. Default 0.0.
    borrow_rate : float
        Phí vay SHORT hàng năm (fraction). 0.03 = 3%/năm. Default 0.0.
        Chỉ áp dụng khi position < 0. Chia 252 thành daily.
    nan_warning_threshold : float
        Tỉ lệ NaN trong signal mà nếu vượt sẽ WARN. Default 0.30.
    annualization_factor : int
        Số period/năm để convert borrow_rate → daily. Default 252.
    """

    def __init__(
        self,
        initial_capital: float = DEFAULT_INITIAL_CAPITAL,
        commission: float = DEFAULT_COMMISSION,
        slippage: float = DEFAULT_SLIPPAGE,
        borrow_rate: float = DEFAULT_BORROW_RATE,
        nan_warning_threshold: float = DEFAULT_NAN_WARNING_THRESHOLD,
        annualization_factor: int = DEFAULT_ANNUALIZATION,
    ) -> None:
        if initial_capital <= 0:
            raise ValueError(f"initial_capital phải > 0, nhận: {initial_capital}")
        if commission < 0:
            raise ValueError(f"commission phải ≥ 0, nhận: {commission}")
        if slippage < 0:
            raise ValueError(f"slippage phải ≥ 0, nhận: {slippage}")
        if borrow_rate < 0:
            raise ValueError(f"borrow_rate phải ≥ 0, nhận: {borrow_rate}")
        if not (0.0 <= nan_warning_threshold <= 1.0):
            raise ValueError(
                f"nan_warning_threshold ∈ [0, 1], nhận: {nan_warning_threshold}"
            )
        if annualization_factor <= 0:
            raise ValueError(
                f"annualization_factor phải > 0, nhận: {annualization_factor}"
            )

        self.initial_capital = float(initial_capital)
        self.commission = float(commission)
        self.slippage = float(slippage)
        self.borrow_rate = float(borrow_rate)
        self.nan_warning_threshold = float(nan_warning_threshold)
        self.annualization_factor = int(annualization_factor)

    # ────────────────────────────────────────────────────────────────
    # PUBLIC API
    # ────────────────────────────────────────────────────────────────

    def run(
        self,
        price_data: pd.DataFrame,
        signal: pd.Series,
        price_col: str = PRICE_COL_DEFAULT,
        save_to: Optional[Union[str, Path]] = None,
    ) -> pd.DataFrame:
        """
        Chạy backtest cho 1 asset với 1 signal series.

        Returns
        -------
        pd.DataFrame với các cột:
            signal, position, asset_return,
            transaction_cost, borrow_cost,     ← MỚI Sprint 3.3
            strategy_return, equity_curve, drawdown

        strategy_return đã TRỪ cả transaction_cost và borrow_cost.
        transaction_cost và borrow_cost expose riêng để traceability.
        """
        # STAGE 1: VALIDATE
        self._validate_inputs(price_data, signal, price_col)

        # STAGE 2: POSITION (anti-look-ahead)
        position = signal.shift(1).fillna(0.0).clip(POSITION_MIN, POSITION_MAX)

        # STAGE 3: ASSET RETURN
        asset_return = price_data[price_col].pct_change(fill_method=None)

        # STAGE 4a: TRANSACTION COST (per-execution)
        # trade_size = |Δ position|; flip full (+1→-1) = 2
        trade_size = position.diff().abs().fillna(0.0)
        transaction_cost = (self.commission + self.slippage) * trade_size

        # STAGE 4b: BORROW COST (per-time, chỉ khi SHORT)
        # borrow_daily = borrow_rate / 252
        # short_exposure = max(0, -position) = |position| khi position < 0, else 0
        # Proportional với short size (không binary)
        borrow_rate_daily = self.borrow_rate / self.annualization_factor
        short_exposure = (-position).clip(lower=0.0)  # = max(0, -position)
        borrow_cost = borrow_rate_daily * short_exposure

        # STAGE 5: STRATEGY RETURN (đã trừ cost)
        strategy_return = (
            position * asset_return
            - transaction_cost
            - borrow_cost
        )

        # STAGE 6: EQUITY CURVE
        equity_curve = self.initial_capital * (1.0 + strategy_return.fillna(0.0)).cumprod()

        # STAGE 7: DRAWDOWN
        peak = equity_curve.cummax()
        drawdown = (equity_curve - peak) / peak

        # STAGE 8: ASSEMBLE (thêm 2 cột cost cho traceability)
        result = pd.DataFrame({
            "signal": signal,
            "position": position,
            "asset_return": asset_return,
            "transaction_cost": transaction_cost,
            "borrow_cost": borrow_cost,
            "strategy_return": strategy_return,
            "equity_curve": equity_curve,
            "drawdown": drawdown,
        })

        # STAGE 9: OPTIONAL SAVE
        if save_to is not None:
            save_path = Path(save_to)
            save_path.parent.mkdir(parents=True, exist_ok=True)
            result.to_parquet(save_path)

        return result

    # ────────────────────────────────────────────────────────────────
    # PRIVATE: VALIDATION
    # ────────────────────────────────────────────────────────────────

    def _validate_inputs(
        self,
        price_data: pd.DataFrame,
        signal: pd.Series,
        price_col: str,
    ) -> None:
        if not isinstance(price_data, pd.DataFrame):
            raise TypeError(
                f"price_data phải là pd.DataFrame, nhận: {type(price_data).__name__}"
            )
        if not isinstance(signal, pd.Series):
            raise TypeError(
                f"signal phải là pd.Series, nhận: {type(signal).__name__}"
            )
        if price_col not in price_data.columns:
            raise KeyError(
                f"Cột '{price_col}' không tồn tại trong price_data. "
                f"Có sẵn: {list(price_data.columns)}"
            )
        if len(price_data) == 0:
            raise ValueError("price_data rỗng.")
        if len(signal) == 0:
            raise ValueError("signal rỗng.")
        if not signal.index.equals(price_data.index):
            raise ValueError(
                "Index của signal không khớp price_data. "
                "Strategy Layer chịu trách nhiệm đồng bộ timestamp. "
                f"len(signal)={len(signal)}, len(price_data)={len(price_data)}."
            )
        if not price_data.index.is_monotonic_increasing:
            raise ValueError("price_data.index phải sort tăng dần theo thời gian.")

        # NaN warning
        nan_ratio = float(signal.isna().sum()) / len(signal)
        if nan_ratio > self.nan_warning_threshold:
            warnings.warn(
                f"Signal có {nan_ratio:.1%} NaN "
                f"(threshold: {self.nan_warning_threshold:.1%}). "
                "Kiểm tra strategy layer: burn-in period quá dài, "
                "hoặc gap data không mong muốn?",
                UserWarning,
                stacklevel=3,
            )

        # Domain warning
        signal_no_nan = signal.dropna()
        if len(signal_no_nan) > 0:
            out_of_domain = (
                (signal_no_nan < POSITION_MIN) | (signal_no_nan > POSITION_MAX)
            ).sum()
            if out_of_domain > 0:
                warnings.warn(
                    f"Signal có {out_of_domain} giá trị ngoài [-1, +1]. "
                    "Engine sẽ clip. Kiểm tra strategy layer nếu unexpected.",
                    UserWarning,
                    stacklevel=3,
                )


# ════════════════════════════════════════════════════════════════════
# CONVENIENCE FUNCTION
# ════════════════════════════════════════════════════════════════════

def run_backtest(
    price_data: pd.DataFrame,
    signal: pd.Series,
    initial_capital: float = DEFAULT_INITIAL_CAPITAL,
    commission: float = DEFAULT_COMMISSION,
    slippage: float = DEFAULT_SLIPPAGE,
    borrow_rate: float = DEFAULT_BORROW_RATE,
    price_col: str = PRICE_COL_DEFAULT,
    save_to: Optional[Union[str, Path]] = None,
) -> pd.DataFrame:
    """Functional wrapper cho BacktestEngine.run()."""
    engine = BacktestEngine(
        initial_capital=initial_capital,
        commission=commission,
        slippage=slippage,
        borrow_rate=borrow_rate,
    )
    return engine.run(price_data, signal, price_col=price_col, save_to=save_to)