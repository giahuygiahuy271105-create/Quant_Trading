"""
src/features/naive_combination.py
==================================
Sprint 2.5a — The Overfitting Trap: Naive Combination Methods

⚠️  EDUCATIONAL PURPOSE ONLY ⚠️
This module implements 2 naive combination methods that are DELIBERATELY BAD.
Purpose: demonstrate why "combining signals" naively fails.

DO NOT USE IN PRODUCTION. See ADR-2.5 for regime-aware combination (proper approach).

REFERENCE
---------
- Grinold (1989) "The Fundamental Law of Active Management" — Information Ratio formula
- Lopez de Prado (2018) Ch. 7: The Dangers of Backtest Overfitting
- Historical failures: LTCM 1998, Amaranth 2006 (naive multi-strategy combination)

METHODS IMPLEMENTED
-------------------
Method 1 — Average Voting:
    Signal = round((SMA + MR + RSI) / 3) → {-1, 0, +1}
    Rationale claim: "3 signals better than 1"
    Reality: signal cancellation + correlation illusion

Method 2 — Unanimity:
    LONG only if all 3 signals agree LONG (=1)
    SHORT only if all 3 signals agree SHORT (=-1)
    FLAT otherwise
    Rationale claim: "Only trade when high confidence"
    Reality: excessive caution → miss all opportunities

4 CƠ CHẾ FAIL (đã thảo luận Sprint 2.5a Theory):
1. Signal Cancellation — signals xung đột triệt tiêu nhau
2. Correlation Illusion — 3 signals từ cùng input (price) → không independent
3. Regime Dependency Compounding — cần regime thỏa mãn cho cả 3
4. Overfitting Amplification — thêm params = thêm dimensions overfitting
"""

from __future__ import annotations

import numpy as np
import pandas as pd


# ════════════════════════════════════════════════════════════════════
# METHOD 1: AVERAGE VOTING
# ════════════════════════════════════════════════════════════════════

def average_voting_signal(
    df: pd.DataFrame,
    sma_signal_col: str = "sma_signal",
    mr_signal_col: str = "mr_signal",
    rsi_signal_col: str = "rsi_signal",
) -> pd.Series:
    """
    Naive Method 1: Average of 3 signals, rounded to {-1, 0, +1}.

    Logic:
        avg = (SMA + MR + RSI) / 3
        if avg > 0.5:  LONG (+1)
        if avg < -0.5: SHORT (-1)
        else:          FLAT (0)

    Threshold ±0.5 là "majority" threshold — cần ít nhất 2/3 signals cùng direction
    để trigger trade.

    NHẬN THỨC RÕ: Method này KHÔNG phải "smart combination". Nó là cách naive
    mà junior quant thường thử đầu tiên. Purpose ở đây: dạy bài học fail.
    """
    # Nếu bất kỳ signal nào NaN → kết quả NaN (giữ vị thế cũ tại backtest layer)
    signals_df = df[[sma_signal_col, mr_signal_col, rsi_signal_col]]
    avg = signals_df.mean(axis=1)

    # Round về {-1, 0, +1} với threshold ±0.5
    combined = pd.Series(0.0, index=df.index)
    combined[avg > 0.5] = 1.0    # majority LONG
    combined[avg < -0.5] = -1.0  # majority SHORT

    # Giữ NaN nếu bất kỳ input signal là NaN (burn-in period)
    any_nan = signals_df.isna().any(axis=1)
    combined[any_nan] = np.nan

    return combined


# ════════════════════════════════════════════════════════════════════
# METHOD 2: UNANIMITY
# ════════════════════════════════════════════════════════════════════

def unanimity_signal(
    df: pd.DataFrame,
    sma_signal_col: str = "sma_signal",
    mr_signal_col: str = "mr_signal",
    rsi_signal_col: str = "rsi_signal",
) -> pd.Series:
    """
    Naive Method 2: All 3 signals must agree for trade.

    Logic:
        LONG (+1)  chỉ khi SMA=1  AND MR=1  AND RSI=1
        SHORT (-1) chỉ khi SMA=-1 AND MR=-1 AND RSI=-1
        FLAT (0)   otherwise

    Rationale claim: "Trade only when high confidence (all agree)"
    Reality: 3 signals hiếm khi cùng đồng ý → gần như luôn FLAT →
             miss all opportunities.

    Trong ORCL uptrend:
      - SMA hầu như luôn LONG (+1)
      - MR/RSI hầu như luôn SHORT hoặc FLAT
      - → Unanimity rất hiếm → chiến lược gần như không trade
    """
    signals_df = df[[sma_signal_col, mr_signal_col, rsi_signal_col]]

    combined = pd.Series(0.0, index=df.index)

    # LONG: cả 3 = 1
    long_mask = (signals_df == 1).all(axis=1)
    combined[long_mask] = 1.0

    # SHORT: cả 3 = -1
    short_mask = (signals_df == -1).all(axis=1)
    combined[short_mask] = -1.0

    # NaN if any input NaN
    any_nan = signals_df.isna().any(axis=1)
    combined[any_nan] = np.nan

    return combined


# ════════════════════════════════════════════════════════════════════
# BACKTEST (consistent với sprint 2.3, 2.4)
# ════════════════════════════════════════════════════════════════════

def backtest_combined_signal(
    df: pd.DataFrame,
    signal_col: str,
    return_col: str = "simple_return",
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
    
    Backtest Long-Short signal với anti look-ahead.
    Consistent với backtest_signal_ls từ Sprint 2.3, 2.4.
    """
    if signal_col not in df.columns:
        raise KeyError(f"Missing signal column '{signal_col}'")

    out = df.copy()
    # Anti look-ahead: signal(t-1) × return(t)
    out[f"{signal_col}_strategy_return"] = out[signal_col].shift(1) * out[return_col]
    out[f"{signal_col}_cum"] = (
        1 + out[f"{signal_col}_strategy_return"].fillna(0)
    ).cumprod() - 1

    return out


# ════════════════════════════════════════════════════════════════════
# ANALYSIS HELPER — Signal Agreement Matrix
# ════════════════════════════════════════════════════════════════════

def analyze_signal_agreement(
    df: pd.DataFrame,
    sma_col: str = "sma_signal",
    mr_col: str = "mr_signal",
    rsi_col: str = "rsi_signal",
) -> dict:
    """
    Phân tích tần suất các signals đồng ý / xung đột.

    Đây là bằng chứng số học cho "Correlation Illusion" và "Signal Cancellation".

    Returns dict với:
        - all_agree_long   : số ngày cả 3 = +1
        - all_agree_short  : số ngày cả 3 = -1
        - all_agree_flat   : số ngày cả 3 = 0
        - majority_long    : số ngày ≥2 signals = +1
        - majority_short   : số ngày ≥2 signals = -1
        - conflict_days    : số ngày có ít nhất 1 signal đi ngược 2 cái còn lại
        - pairwise_corr    : correlation matrix giữa 3 signals
    """
    signals = df[[sma_col, mr_col, rsi_col]].dropna()

    all_agree_long = int((signals == 1).all(axis=1).sum())
    all_agree_short = int((signals == -1).all(axis=1).sum())
    all_agree_flat = int((signals == 0).all(axis=1).sum())

    long_count = (signals == 1).sum(axis=1)
    short_count = (signals == -1).sum(axis=1)

    majority_long = int((long_count >= 2).sum())
    majority_short = int((short_count >= 2).sum())

    # Conflict: có ít nhất 1 signal đối lập với majority
    has_long = long_count >= 1
    has_short = short_count >= 1
    conflict_days = int((has_long & has_short).sum())

    pairwise_corr = signals.corr()

    return {
        "total_valid_days": len(signals),
        "all_agree_long": all_agree_long,
        "all_agree_short": all_agree_short,
        "all_agree_flat": all_agree_flat,
        "majority_long": majority_long,
        "majority_short": majority_short,
        "conflict_days": conflict_days,
        "pairwise_corr": pairwise_corr,
    }


# ════════════════════════════════════════════════════════════════════
# DEMO — chạy trên toy data để verify logic
# ════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("\n" + "█" * 65)
    print("  DEMO: Sprint 2.5a — Naive Combination (Educational Fail)")
    print("█" * 65)

    # Toy signals để verify logic
    demo = pd.DataFrame({
        "sma_signal":  [1,  1,  1, -1, -1, 0,  1, 1, np.nan],
        "mr_signal":   [1, -1,  0, -1,  1, 0, -1, 1, np.nan],
        "rsi_signal":  [1,  1, -1, -1,  0, 0, -1, 1, np.nan],
    })

    demo["avg_voting"] = average_voting_signal(demo)
    demo["unanimity"] = unanimity_signal(demo)

    print("\n--- Verify logic trên toy data ---")
    print(demo.to_string())

    print("\n--- Kỳ vọng ---")
    print("Row 0: SMA=1, MR=1, RSI=1  → avg=1.0     → avg_voting=+1, unanimity=+1")
    print("Row 1: SMA=1, MR=-1, RSI=1 → avg=0.33    → avg_voting=0 (< 0.5), unanimity=0")
    print("Row 2: SMA=1, MR=0, RSI=-1 → avg=0.0     → avg_voting=0, unanimity=0")
    print("Row 3: SMA=-1, MR=-1, RSI=-1 → avg=-1.0  → avg_voting=-1, unanimity=-1")
    print("Row 4: SMA=-1, MR=1, RSI=0 → avg=0.0     → avg_voting=0, unanimity=0")
    print("Row 8: NaN                                → all NaN")

    print("\n✅ Sprint 2.5a module ready.\n")
