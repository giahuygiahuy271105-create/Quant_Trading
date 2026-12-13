"""
src/backtest/engine.py
======================
Sprint 3.1 — Vectorized Backtest Engine (Single-Asset Core)
Sprint 3.3 — Transaction Costs (commission + slippage + borrow)
Sprint 3.5 — Risk Controls (stop-loss cấp vị thế)   ← MỚI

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
1. TRANSACTION COST (per-execution) = (commission + slippage) × trade_size
2. BORROW COST (per-time) = (borrow_rate / 252) × |position khi SHORT|

════════════════════════════════════════════════════════════════════
SPRINT 3.5 — RISK CONTROLS (chỉ hoạt động khi truyền stop_config)
════════════════════════════════════════════════════════════════════
Ba thay đổi, tất cả đều NO-OP khi stop_config=None (backward compatible):

(C1) POSITION OVERRIDE
     position (sau shift) đi qua src.risk.apply_stops() → position_out.
     Engine VẪN sở hữu .shift(1); risk layer chỉ nhận vị thế ĐÃ shift.

(C2) RETURN OVERRIDE tại bar bị stop
     Bar bình thường:  r_t = (P_t - P_{t-1}) / P_{t-1}         (close-to-close)
     Bar bị stop:      r_t = P_fill / P_{t-1} - 1              (thoát giữa bar)
     Cột `asset_return` GIỮ NGUYÊN là return thị trường (benchmark);
     P&L chiến lược dùng `effective_return` nội bộ.

(C3) TRADE-SIZE TWO-LEG  ← fix timing cost lệch 1 bar (Huy duyệt)
     Cũ:  trade_size_t = |position_t - position_{t-1}|
          → lệnh thoát do stop giữa bar t bị tính phí ở bar t+1. SAI THỜI ĐIỂM.
     Mới: tách vị thế ĐẦU bar và CUỐI bar:
          position_start_t = position_out_t
          position_end_t   = 0 nếu bị stop tại t, ngược lại = position_start_t

          trade_size_t = |position_start_t - position_end_{t-1}|   (leg VÀO)
                       + |position_end_t   - position_start_t|     (leg RA do stop)

          Bar bình thường  -> leg 2 = 0 -> trùng khớp công thức cũ.
          Bar bị stop      -> cả 2 leg tính TẠI bar t, và bar t+1 tự động = 0
                              (vì position_end_t đã là 0) -> KHÔNG double-count.

SLIPPAGE — CHỐNG DOUBLE-COUNT (Huy quyết định)
----------------------------------------------
Slippage do ENGINE lo, qua (commission + slippage) × trade_size.
StopConfig.exit_slippage PHẢI để 0.0. Engine sẽ raise nếu khác 0.

MATH SPEC (cập nhật)
--------------------
    position_t         = clip(shift1(S)_t, -1, +1), NaN → 0
    position_out       = apply_stops(ohlc, position)          [C1]
    asset_return_t     = (P_t - P_{t-1}) / P_{t-1}
    effective_return_t = override nếu stopped_t, else asset_return_t   [C2]
    trade_size_t       = two-leg, xem (C3)
    transaction_cost_t = (commission + slippage) × trade_size_t
    borrow_cost_t      = (borrow_rate / 252) × max(0, -position_out_t)
    strategy_return_t  = position_out_t × effective_return_t
                       - transaction_cost_t - borrow_cost_t
    equity_t           = initial_capital × Π(1 + strategy_return_i)
    drawdown_t         = (equity_t - cummax(equity)_t) / cummax(equity)_t

FUTURE WORK
-----------
- Circuit breaker cấp tài khoản (cần equity path)  → Sprint 3.7
- Volatility-based slippage, tiered commission     → Module 4
"""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Optional, Union

import numpy as np
import pandas as pd

from ..risk import StopConfig, apply_stops


# ════════════════════════════════════════════════════════════════════
# CONSTANTS
# ════════════════════════════════════════════════════════════════════

DEFAULT_INITIAL_CAPITAL = 10_000.0

DEFAULT_COMMISSION = 0.0
DEFAULT_SLIPPAGE = 0.0
DEFAULT_BORROW_RATE = 0.0

DEFAULT_NAN_WARNING_THRESHOLD = 0.30
DEFAULT_ANNUALIZATION = 252

POSITION_MIN = -1.0
POSITION_MAX = +1.0
PRICE_COL_DEFAULT = "close"

OHLC_COLS = ("open", "high", "low", "close")   # Sprint 3.5: bắt buộc khi bật stop


# ════════════════════════════════════════════════════════════════════
# CORE ENGINE
# ════════════════════════════════════════════════════════════════════

class BacktestEngine:
    """
    Vectorized single-asset backtest engine với transaction costs
    và (tuỳ chọn) stop-loss cấp vị thế.

    Usage
    -----
    >>> # Frictionless (Sprint 3.1-3.2 behavior) — KHÔNG đổi
    >>> engine = BacktestEngine(initial_capital=10_000)
    >>> result = engine.run(price_data=df, signal=signal)

    >>> # Với cost (Sprint 3.3) — KHÔNG đổi
    >>> engine = BacktestEngine(commission=0.001, slippage=0.0005, borrow_rate=0.03)

    >>> # Với stop-loss (Sprint 3.5) — MỚI
    >>> from src.risk import StopConfig
    >>> engine = BacktestEngine(
    ...     commission=0.001, slippage=0.0005,
    ...     stop_config=StopConfig(k=1.5, n=14, mode="trailing"),
    ... )
    >>> result = engine.run(price_data=ohlc_df, signal=signal)
    >>> result[["exit_reason", "stop_level"]].head()

    Parameters
    ----------
    initial_capital : float
    commission : float      Phí broker mỗi execution (fraction).
    slippage : float        Trượt giá mỗi execution (fraction).
    borrow_rate : float     Phí vay SHORT hàng năm (fraction).
    stop_config : StopConfig | None      ← Sprint 3.5
        None  → engine hành xử y hệt Sprint 3.3 (không thêm cột nào).
        Có   → bật stop-loss; price_data PHẢI có đủ open/high/low/close;
               kết quả có thêm 4 cột: stopped, stop_level,
               exit_reason, override_asset_return.
    nan_warning_threshold : float
    annualization_factor : int
    """

    def __init__(
        self,
        initial_capital: float = DEFAULT_INITIAL_CAPITAL,
        commission: float = DEFAULT_COMMISSION,
        slippage: float = DEFAULT_SLIPPAGE,
        borrow_rate: float = DEFAULT_BORROW_RATE,
        stop_config: Optional[StopConfig] = None,          # ← Sprint 3.5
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

        # ── Sprint 3.5: chốt chặn DOUBLE-COUNT slippage ──
        if stop_config is not None:
            stop_config.validate()
            if stop_config.exit_slippage != 0.0:
                raise ValueError(
                    "DOUBLE-COUNT: engine đã tính slippage qua "
                    "(commission + slippage) × trade_size. "
                    "StopConfig.exit_slippage phải = 0.0 "
                    f"(nhận {stop_config.exit_slippage}). "
                    "Chỉ dùng exit_slippage khi engine slippage = 0."
                )

        self.initial_capital = float(initial_capital)
        self.commission = float(commission)
        self.slippage = float(slippage)
        self.borrow_rate = float(borrow_rate)
        self.stop_config = stop_config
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
        pd.DataFrame với 8 cột:
            signal, position, asset_return,
            transaction_cost, borrow_cost,
            strategy_return, equity_curve, drawdown

        Nếu stop_config được bật, có thêm 4 cột (Sprint 3.5):
            stopped, stop_level, exit_reason, override_asset_return
        """
        # STAGE 1: VALIDATE
        self._validate_inputs(price_data, signal, price_col)

        # STAGE 2: POSITION (anti-look-ahead — engine OWNS shift(1))
        position = signal.shift(1).fillna(0.0).clip(POSITION_MIN, POSITION_MAX)

        # STAGE 3: ASSET RETURN (return thị trường, luôn là close-to-close)
        asset_return = price_data[price_col].pct_change(fill_method=None)

        # ═══ STAGE 3.5: RISK CONTROLS (Sprint 3.5) ═══════════════════
        # C1: position override; C2: return override tại bar bị stop
        if self.stop_config is not None:
            stop_result = apply_stops(
                ohlc=price_data[list(OHLC_COLS)],
                position=position,
                config=self.stop_config,
            )
            position = stop_result["position_out"].fillna(0.0)
            stopped = stop_result["stopped"]
            effective_return = asset_return.where(
                ~stopped, stop_result["override_asset_return"]
            )
        else:
            stop_result = None
            stopped = pd.Series(False, index=price_data.index)
            effective_return = asset_return

        # STAGE 4a: TRANSACTION COST — two-leg (C3, fix timing lệch 1 bar)
        position_start = position                                   # đầu bar t
        position_end = position_start.where(~stopped, 0.0)          # cuối bar t
        prev_end = position_end.shift(1).fillna(0.0)

        entry_leg = (position_start - prev_end).abs()               # vào/đổi vị thế
        stop_exit_leg = (position_end - position_start).abs()       # thoát do stop
        trade_size = entry_leg + stop_exit_leg
        transaction_cost = (self.commission + self.slippage) * trade_size

        # STAGE 4b: BORROW COST (per-time, chỉ khi SHORT)
        # Bar bị stop vẫn tính đủ 1 bar borrow (conservative: ta không biết
        # thời điểm chính xác trong bar mà lệnh khớp).
        borrow_rate_daily = self.borrow_rate / self.annualization_factor
        short_exposure = (-position_start).clip(lower=0.0)
        borrow_cost = borrow_rate_daily * short_exposure

        # STAGE 5: STRATEGY RETURN (đã trừ cost)
        strategy_return = (
            position_start * effective_return
            - transaction_cost
            - borrow_cost
        )

        # STAGE 6: EQUITY CURVE
        equity_curve = self.initial_capital * (
            1.0 + strategy_return.fillna(0.0)
        ).cumprod()

        # STAGE 7: DRAWDOWN
        peak = equity_curve.cummax()
        drawdown = (equity_curve - peak) / peak

        # STAGE 8: ASSEMBLE
        result = pd.DataFrame({
            "signal": signal,
            "position": position_start,
            "asset_return": asset_return,
            "transaction_cost": transaction_cost,
            "borrow_cost": borrow_cost,
            "strategy_return": strategy_return,
            "equity_curve": equity_curve,
            "drawdown": drawdown,
        })

        # Sprint 3.5: 3 cột risk CHỈ xuất hiện khi bật stop (giữ schema cũ nguyên vẹn)
        if stop_result is not None:
            result["stopped"] = stop_result["stopped"]
            result["stop_level"] = stop_result["stop_level"]
            result["exit_reason"] = stop_result["exit_reason"]
            result["override_asset_return"] = stop_result["override_asset_return"]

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

        # ── Sprint 3.5: stop-loss cần đủ OHLC ──
        if self.stop_config is not None:
            missing = [c for c in OHLC_COLS if c not in price_data.columns]
            if missing:
                raise KeyError(
                    f"stop_config được bật nhưng price_data thiếu cột: {missing}. "
                    f"Stop-loss cần đủ {list(OHLC_COLS)} để phát hiện chạm stop "
                    "(Low/High) và mô phỏng gap (Open)."
                )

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
    stop_config: Optional[StopConfig] = None,      # ← Sprint 3.5
    price_col: str = PRICE_COL_DEFAULT,
    save_to: Optional[Union[str, Path]] = None,
) -> pd.DataFrame:
    """Functional wrapper cho BacktestEngine.run()."""
    engine = BacktestEngine(
        initial_capital=initial_capital,
        commission=commission,
        slippage=slippage,
        borrow_rate=borrow_rate,
        stop_config=stop_config,
    )
    return engine.run(price_data, signal, price_col=price_col, save_to=save_to)
