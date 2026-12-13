"""
src/features/regime_aware_combination.py
=========================================
Sprint 2.5b — Regime-Aware Combination: Golden Cross Filter for RSI

CHIẾN LƯỢC:
    Thay vì "combine 3 signals bình đẳng" (naive), ta:
    1. Detect regime bằng Golden Cross (SMA_50 vs SMA_200)
    2. Chỉ allow RSI signals phù hợp với regime

TRIẾT LÝ:
    "Trade with the primary trend" — nguyên tắc kinh điển
    của Ed Seykota (Turtle Traders), Bill Dunn.

REFERENCE
---------
- Grinold (1989) "Fundamental Law of Active Management"
- Turtle Trading Rules (Curtis Faith, 2007)
- Trend-following meta-analysis (AQR, 2012)

2 VERSIONS
----------
V1 — Strict Filter:
    Uptrend  (SMA_50 > SMA_200): RSI SHORT signals → FLAT
    Downtrend (SMA_50 < SMA_200): RSI LONG signals → FLAT
    
V2 — Loose Filter (Asymmetric Threshold):
    Uptrend:
        RSI LONG entry: 30 (bình thường)
        RSI SHORT entry: 85 (khắt khe — chỉ trade extreme moves)
    Downtrend:
        RSI SHORT entry: 70 (bình thường)
        RSI LONG entry: 15 (khắt khe)

KEY DISTINCTION (Architect insight — Dimension 2):
    - RSI signal generation KHÔNG đổi trong V1 (vẫn compute SHORT signals)
    - V1 chỉ BLOCK EXECUTION của SHORT khi uptrend
    - V2 CHANGES signal generation (threshold khác nhau)
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.features.rsi import compute_rsi


# ════════════════════════════════════════════════════════════════════
# REGIME DETECTION
# ════════════════════════════════════════════════════════════════════

def detect_regime_golden_cross(
    prices: pd.Series,
    short_window: int = 50,
    long_window: int = 200,
) -> pd.Series:
    """
    Detect market regime bằng Golden Cross / Death Cross.

    Returns
    -------
    pd.Series với values:
         +1 : uptrend confirmed (Golden Cross state — SMA_50 > SMA_200)
         -1 : downtrend confirmed (Death Cross state)
          0 : neutral (rất hiếm với 2 SMA — thường chỉ tại crossover moment)
        NaN : burn-in period (chưa đủ 200 ngày)

    Parameters
    ----------
    prices : pd.Series
        Close prices.
    short_window : int (default 50)
    long_window : int (default 200)
    """
    if short_window >= long_window:
        raise ValueError(f"short ({short_window}) phải < long ({long_window})")

    sma_short = prices.rolling(window=short_window, min_periods=short_window).mean()
    sma_long = prices.rolling(window=long_window, min_periods=long_window).mean()

    # Regime = sign of (SMA_short - SMA_long)
    regime = pd.Series(np.nan, index=prices.index)
    regime[sma_short > sma_long] = 1.0    # Golden Cross state (uptrend)
    regime[sma_short < sma_long] = -1.0   # Death Cross state (downtrend)
    regime[sma_short == sma_long] = 0.0   # Rare exact equality

    return regime


# ════════════════════════════════════════════════════════════════════
# VERSION 1: STRICT FILTER
# ════════════════════════════════════════════════════════════════════

def regime_aware_v1_signal(
    df: pd.DataFrame,
    rsi_window: int = 14,
    rsi_long_entry: float = 30.0,
    rsi_long_exit: float = 40.0,
    rsi_short_entry: float = 70.0,
    rsi_short_exit: float = 60.0,
    regime_short: int = 50,
    regime_long: int = 200,
    price_col: str = "close",
) -> pd.DataFrame:
    """
    Version 1: Strict Filter — CẤM signals ngược trend.

    Logic:
    ─────────────────────────────────────────────────
    Step 1: Compute RSI signals (unchanged from Sprint 2.4)
    Step 2: Compute regime (Golden Cross)
    Step 3: Filter signals based on regime:
        - Uptrend + LONG signal   → EXECUTE LONG
        - Uptrend + SHORT signal  → BLOCKED (FLAT)
        - Downtrend + SHORT signal → EXECUTE SHORT
        - Downtrend + LONG signal → BLOCKED
        - Regime NaN → follow raw RSI signal
    
    Returns DataFrame với các cột:
        rsi, regime, raw_signal (RSI trước filter), signal (sau filter)
    """
    if price_col not in df.columns:
        raise KeyError(f"Missing '{price_col}'")

    out = df.copy()

    # ──────────────────────────────────────────────────────────────
    # STEP 1: Compute RSI signals (identical to Sprint 2.4 logic)
    # ──────────────────────────────────────────────────────────────
    out["rsi"] = compute_rsi(out[price_col], window=rsi_window)

    # State machine cho RSI (giống Sprint 2.4)
    raw_signal = np.zeros(len(out), dtype=float)
    prev_state = 0.0

    for i, rsi_val in enumerate(out["rsi"].values):
        if np.isnan(rsi_val):
            raw_signal[i] = prev_state
            continue

        if prev_state == 0.0:                     # FLAT
            if rsi_val < rsi_long_entry:
                new_state = +1.0
            elif rsi_val > rsi_short_entry:
                new_state = -1.0
            else:
                new_state = 0.0
        elif prev_state == +1.0:                  # LONG
            if rsi_val >= rsi_long_exit:
                new_state = 0.0
            else:
                new_state = +1.0
        else:                                     # SHORT
            if rsi_val <= rsi_short_exit:
                new_state = 0.0
            else:
                new_state = -1.0

        raw_signal[i] = new_state
        prev_state = new_state

    out["raw_signal"] = pd.Series(raw_signal, index=out.index)

    # Mask burn-in period
    first_valid_rsi = out["rsi"].first_valid_index()
    if first_valid_rsi is not None:
        out.loc[out.index < first_valid_rsi, "raw_signal"] = np.nan

    # ──────────────────────────────────────────────────────────────
    # STEP 2: Compute regime
    # ──────────────────────────────────────────────────────────────
    out["regime"] = detect_regime_golden_cross(
        out[price_col],
        short_window=regime_short,
        long_window=regime_long,
    )

    # ──────────────────────────────────────────────────────────────
    # STEP 3: Filter signals based on regime
    # ──────────────────────────────────────────────────────────────
    # Rule matrix:
    #   Regime=+1 (uptrend), raw_signal=+1 (LONG)  → +1 (allow)
    #   Regime=+1 (uptrend), raw_signal=-1 (SHORT) →  0 (BLOCK)
    #   Regime=-1 (downtrend), raw_signal=+1      →  0 (BLOCK)
    #   Regime=-1 (downtrend), raw_signal=-1      → -1 (allow)
    #   Regime=NaN → follow raw_signal (fallback khi regime chưa xác định)
    # ──────────────────────────────────────────────────────────────

    filtered = out["raw_signal"].copy()

    # Block SHORT trong uptrend
    uptrend_short_mask = (out["regime"] == 1.0) & (out["raw_signal"] == -1.0)
    filtered[uptrend_short_mask] = 0.0

    # Block LONG trong downtrend
    downtrend_long_mask = (out["regime"] == -1.0) & (out["raw_signal"] == 1.0)
    filtered[downtrend_long_mask] = 0.0

    # Nếu regime là NaN (burn-in của SMA_200), signal cũng NaN
    # (Conservative: khi chưa xác định regime, không trade)
    filtered[out["regime"].isna()] = np.nan

    out["signal"] = filtered

    return out


# ════════════════════════════════════════════════════════════════════
# VERSION 2: LOOSE FILTER (ASYMMETRIC THRESHOLD)
# ════════════════════════════════════════════════════════════════════

def regime_aware_v2_signal(
    df: pd.DataFrame,
    rsi_window: int = 14,
    # Normal thresholds (aligned với direction of regime)
    rsi_long_entry_normal: float = 30.0,
    rsi_short_entry_normal: float = 70.0,
    # Strict thresholds (against regime)
    rsi_long_entry_strict: float = 15.0,
    rsi_short_entry_strict: float = 85.0,
    # Exits
    rsi_long_exit: float = 40.0,
    rsi_short_exit: float = 60.0,
    regime_short: int = 50,
    regime_long: int = 200,
    price_col: str = "close",
) -> pd.DataFrame:
    """
    Version 2: Loose Filter with Asymmetric Threshold.

    Không CẤM signals ngược trend, chỉ TĂNG threshold để trade ít hơn.

    Uptrend:
        LONG entry: 30 (normal) - align với trend
        SHORT entry: 85 (strict) - chỉ trade extreme cases

    Downtrend:
        SHORT entry: 70 (normal) - align với trend
        LONG entry: 15 (strict) - chỉ trade extreme cases
    """
    if price_col not in df.columns:
        raise KeyError(f"Missing '{price_col}'")

    out = df.copy()
    out["rsi"] = compute_rsi(out[price_col], window=rsi_window)
    out["regime"] = detect_regime_golden_cross(
        out[price_col],
        short_window=regime_short,
        long_window=regime_long,
    )

    # State machine với dynamic thresholds
    signal_arr = np.zeros(len(out), dtype=float)
    prev_state = 0.0

    rsi_vals = out["rsi"].values
    regime_vals = out["regime"].values

    for i in range(len(out)):
        rsi_val = rsi_vals[i]
        regime_val = regime_vals[i]

        # Edge case: RSI hoặc regime NaN
        if np.isnan(rsi_val) or np.isnan(regime_val):
            signal_arr[i] = prev_state if not np.isnan(prev_state) else np.nan
            continue

        # Determine thresholds based on regime
        if regime_val == 1.0:  # uptrend
            long_entry = rsi_long_entry_normal      # 30 (easy)
            short_entry = rsi_short_entry_strict    # 85 (strict)
        elif regime_val == -1.0:  # downtrend
            long_entry = rsi_long_entry_strict      # 15 (strict)
            short_entry = rsi_short_entry_normal    # 70 (easy)
        else:  # neutral
            long_entry = rsi_long_entry_normal      # 30
            short_entry = rsi_short_entry_normal    # 70

        # State machine (như Sprint 2.4 nhưng threshold dynamic)
        if prev_state == 0.0:
            if rsi_val < long_entry:
                new_state = +1.0
            elif rsi_val > short_entry:
                new_state = -1.0
            else:
                new_state = 0.0
        elif prev_state == +1.0:
            if rsi_val >= rsi_long_exit:
                new_state = 0.0
            else:
                new_state = +1.0
        else:  # prev_state == -1.0
            if rsi_val <= rsi_short_exit:
                new_state = 0.0
            else:
                new_state = -1.0

        signal_arr[i] = new_state
        prev_state = new_state

    # Mask burn-in
    signal_series = pd.Series(signal_arr, index=out.index)
    first_valid_rsi = out["rsi"].first_valid_index()
    first_valid_regime = out["regime"].first_valid_index()

    # Signal chỉ valid khi CẢ RSI và regime đều valid
    first_valid = max(first_valid_rsi, first_valid_regime) if (
        first_valid_rsi and first_valid_regime
    ) else None

    if first_valid is not None:
        signal_series[signal_series.index < first_valid] = np.nan

    out["signal"] = signal_series

    return out


# ════════════════════════════════════════════════════════════════════
# BACKTEST (consistent với Sprint 2.3, 2.4, 2.5a)
# ════════════════════════════════════════════════════════════════════

def backtest_signal(
    df: pd.DataFrame,
    return_col: str = "simple_return",
    signal_col: str = "signal",
) -> pd.DataFrame:
    """
    ⚠️ DEPRECATED (Sprint 3.1): Use src.backtest.BacktestEngine instead.
    ─────────────────────────────────────────────────────────────────
    Sprint 3.1 established unified engine as single source of truth for
    backtesting. This function kept for backward reference với notebooks
    Module 2 cũ, KHÔNG dùng cho code mới.

    Migration path:
        from src.backtest import BacktestEngine
        engine = BacktestEngine(initial_capital=10_000)
        result = engine.run(price_data=df, signal=df['signal'])

    Reason: Engine layer chịu trách nhiệm anti look-ahead (.shift(1)),
    tách bạch khỏi Strategy layer. Xem ADR-3.1 for design rationale.
    ─────────────────────────────────────────────────────────────────
    
    Backtest với anti look-ahead: strategy_return(t) = signal(t-1) × return(t)
    """
    if return_col not in df.columns:
        raise KeyError(f"Missing '{return_col}'")
    if signal_col not in df.columns:
        raise KeyError(f"Missing '{signal_col}'")

    out = df.copy()
    out["strategy_return"] = out[signal_col].shift(1) * out[return_col]
    out["cum_strategy"] = (1 + out["strategy_return"].fillna(0)).cumprod() - 1
    return out


# ════════════════════════════════════════════════════════════════════
# DEMO
# ════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import matplotlib
    matplotlib.use("Agg")

    from src.features.returns import compute_returns

    print("\n" + "█" * 65)
    print("  DEMO: Sprint 2.5b — Regime-Aware Combination")
    print("█" * 65)

    # Toy data: 500 days with clear regime shift
    np.random.seed(42)
    n_days = 500
    dates = pd.date_range("2023-01-01", periods=n_days, freq="B")

    # Phase 1 (250 days): DOWNTREND
    downtrend_returns = np.random.normal(-0.001, 0.015, 250)
    downtrend_prices = 100 * np.exp(np.cumsum(downtrend_returns))

    # Phase 2 (250 days): UPTREND
    uptrend_returns = np.random.normal(0.001, 0.015, 250)
    uptrend_prices = downtrend_prices[-1] * np.exp(np.cumsum(uptrend_returns))

    prices = np.concatenate([downtrend_prices, uptrend_prices])
    df = pd.DataFrame({
        "close": prices,
        "volume": np.random.randint(1_000_000, 5_000_000, size=n_days),
    }, index=dates)

    df = compute_returns(df)

    # Test V1 và V2
    df_v1 = regime_aware_v1_signal(df.copy())
    df_v1 = backtest_signal(df_v1)

    df_v2 = regime_aware_v2_signal(df.copy())
    df_v2 = backtest_signal(df_v2)

    # Stats
    for name, dfx in [("V1 Strict", df_v1), ("V2 Loose", df_v2)]:
        n_long = int((dfx["signal"] == 1).sum())
        n_short = int((dfx["signal"] == -1).sum())
        n_flat = int((dfx["signal"] == 0).sum())
        n_trades = int((dfx["signal"].diff().abs() > 0).sum())
        cum = dfx["cum_strategy"].iloc[-1]
        print(f"\n  {name}:")
        print(f"    LONG={n_long}, SHORT={n_short}, FLAT={n_flat}, Trades={n_trades}")
        print(f"    Return: {cum:+.2%}")

    # Regime distribution
    print(f"\n  Regime distribution (V1):")
    print(df_v1["regime"].value_counts(dropna=False).to_string())

    print("\n✅ Sprint 2.5b module ready.\n")
