"""
notebooks/03_01a_engine_validation.py
======================================
Sprint 3.1a — VALIDATION: Chạy BacktestEngine trên ORCL và đối chiếu
với bảng 7-row results từ Module 2 (Handover Note Section 5).

MỤC TIÊU
--------
Verify engine mới cho ra kết quả KHỚP với bảng Module 2 cũ. Nếu:
  • KHỚP (± 0.5%): engine validated → Sprint 3.1a DONE.
  • LỆCH nhỏ (0.5% - 2%): có thể do rounding, cần điều tra convention.
  • LỆCH lớn (> 2%): DISCOVERY QUAN TRỌNG — 1 trong 2 có bug:
      (a) Engine mới sai (ưu tiên debug engine trước)
      (b) Module 2 backtest cũ có bug (validate engine kỹ trước khi kết luận)

REFERENCE (từ Handover Note)
─────────────────────────────
| Strategy                  | Gross    | Net       | Trades |
|---------------------------|----------|-----------|--------|
| Buy & Hold                | +234.20% | +234.20%  |     0  |
| SMA Crossover (20,50)     |  +54.57% |  +51.77%  |    28  |
| RSI Long-Short (14)       |  +38.84% |  +33.04%  |    58  |
| Regime-Aware V2 (Loose)   |  +14.10% |  +12.70%  |    14  |
| Naive Avg Voting          |  +13.92% |   +8.52%  |    54  |
| Regime-Aware V1 (Strict)  |   +8.12% |   +6.92%  |    12  |
| Mean Reversion Z (1.5/0.5)|  -15.29% |  -27.59%  |   123  |

Note: "Gross" = không cost, "Net" = có cost. Engine Sprint 3.1 chạy
      cost_per_trade=0.0 → so sánh với cột GROSS.

CÁCH CHẠY
─────────
$ cd <project-root>
$ python -m notebooks.03_01a_engine_validation

Output sẽ in ra terminal + save vào results/backtest/*.parquet
Architect copy TOÀN BỘ output console gửi lại cho Senior Dev review.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

# ══════════════════════════════════════════════════════════════════════
# IMPORTS — theo structure <project-root>
# ══════════════════════════════════════════════════════════════════════
# Cần chạy từ project root: python -m notebooks.03_01a_engine_validation
# (nếu chạy trực tiếp file, sys.path cần adjust)

from src.backtest import BacktestEngine
from src.features.returns import compute_returns
from src.features.momentum import sma_crossover_signal
from src.features.mean_reversion import zscore_signal
from src.features.rsi import rsi_signal
from src.features.naive_combination import (
    average_voting_signal,
    unanimity_signal,
)
from src.features.regime_aware_combination import (
    regime_aware_v1_signal,
    regime_aware_v2_signal,
)


# ══════════════════════════════════════════════════════════════════════
# CONFIG
# ══════════════════════════════════════════════════════════════════════

PROJECT_ROOT = Path(__file__).resolve().parent.parent  # <project-root>
DATA_PATH = PROJECT_ROOT / "data" / "processed" / "ORCL_processed.parquet"
RESULTS_DIR = PROJECT_ROOT / "results" / "backtest"

INITIAL_CAPITAL = 10_000.0
COST_PER_TRADE = 0.0  # Sprint 3.1: frictionless → so với cột GROSS Module 2

# Reference results từ Handover Note (GROSS = không cost)
MODULE_2_REFERENCE = {
    "buy_hold":           {"gross_return": 234.20, "trades":   0},
    "sma_crossover":      {"gross_return":  54.57, "trades":  28},
    "rsi_long_short":     {"gross_return":  38.84, "trades":  58},
    "regime_v2_loose":    {"gross_return":  14.10, "trades":  14},
    "naive_avg_voting":   {"gross_return":  13.92, "trades":  54},
    "regime_v1_strict":   {"gross_return":   8.12, "trades":  12},
    "mean_reversion":     {"gross_return": -15.29, "trades": 123},
}


# ══════════════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════════════

def print_header(title: str, char: str = "═", width: int = 70) -> None:
    print(f"\n{char * width}")
    print(f"  {title}")
    print(f"{char * width}")


def compute_trades(position: pd.Series) -> int:
    """
    Đếm số trades = số lần position đổi (không tính bar đầu NaN→0).

    Consistent với Module 2 convention:
        n_trades = (signal.diff().abs() > 0).sum()
    """
    return int((position.diff().abs() > 0).sum())


def run_and_report(
    strategy_name: str,
    df_with_signal: pd.DataFrame,
    engine: BacktestEngine,
    reference_key: str,
    save_artifact: bool = True,
) -> dict:
    """
    Chạy engine cho 1 strategy, in report, so với Module 2 reference.

    Returns
    -------
    dict với keys: strategy, gross_return, trades, ref_gross, ref_trades, diff
    """
    # Chạy engine
    save_path = (
        RESULTS_DIR / f"03_01a_{strategy_name}_orcl_backtest.parquet"
        if save_artifact else None
    )

    result = engine.run(
        price_data=df_with_signal,
        signal=df_with_signal["signal"],
        save_to=save_path,
    )

    # Compute metrics
    final_equity = result["equity_curve"].iloc[-1]
    gross_return_pct = (final_equity / INITIAL_CAPITAL - 1) * 100
    n_trades = compute_trades(result["position"])
    max_dd_pct = result["drawdown"].min() * 100

    # Reference comparison
    ref = MODULE_2_REFERENCE[reference_key]
    diff_return = gross_return_pct - ref["gross_return"]
    diff_trades = n_trades - ref["trades"]

    # Verdict
    abs_diff = abs(diff_return)
    if abs_diff < 0.5:
        verdict = "✅ MATCH (< 0.5%)"
    elif abs_diff < 2.0:
        verdict = "⚠️  MINOR DIFF (0.5% - 2%)"
    else:
        verdict = "🔴 MAJOR DIFF (> 2%) — INVESTIGATE"

    print(f"\n  {strategy_name}")
    print(f"  {'─' * 50}")
    print(f"    Engine Gross Return : {gross_return_pct:+7.2f}%")
    print(f"    Module 2 Reference  : {ref['gross_return']:+7.2f}%")
    print(f"    Difference          : {diff_return:+7.2f}%")
    print(f"    ")
    print(f"    Engine Trades       : {n_trades:>4}")
    print(f"    Module 2 Reference  : {ref['trades']:>4}")
    print(f"    Difference          : {diff_trades:+4}")
    print(f"    ")
    print(f"    Max Drawdown        : {max_dd_pct:+7.2f}%")
    print(f"    Verdict             : {verdict}")

    return {
        "strategy": strategy_name,
        "gross_return": gross_return_pct,
        "trades": n_trades,
        "ref_gross": ref["gross_return"],
        "ref_trades": ref["trades"],
        "diff_return": diff_return,
        "diff_trades": diff_trades,
        "max_drawdown": max_dd_pct,
        "verdict": verdict,
    }


# ══════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════

def main() -> None:
    print_header("Sprint 3.1a — Engine Validation on ORCL", "█")
    print(f"  Project root : {PROJECT_ROOT}")
    print(f"  Data file    : {DATA_PATH}")
    print(f"  Results dir  : {RESULTS_DIR}")

    # ──────────────────────────────────────────────────────────────
    # STEP 1: Load ORCL processed data
    # ──────────────────────────────────────────────────────────────
    if not DATA_PATH.exists():
        print(f"\n🔴 ERROR: {DATA_PATH} không tồn tại.")
        print("   Chạy Module 1 pipeline để generate ORCL_processed.parquet trước.")
        sys.exit(1)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    print_header("Loading ORCL data", "─")
    df_raw = pd.read_parquet(DATA_PATH)
    print(f"  Shape        : {df_raw.shape}")
    print(f"  Columns      : {list(df_raw.columns)}")
    print(f"  Date range   : {df_raw.index[0]}  →  {df_raw.index[-1]}")
    print(f"  Total bars   : {len(df_raw)}")

    # ──────────────────────────────────────────────────────────────
    # STEP 2: Compute returns (Sprint 2.1 layer)
    # ──────────────────────────────────────────────────────────────
    df = compute_returns(df_raw)
    print(f"\n  After compute_returns:")
    print(f"    Columns    : {list(df.columns)}")
    print(f"    NaN simple : {df['simple_return'].isna().sum()}")

    # ──────────────────────────────────────────────────────────────
    # STEP 3: Setup engine
    # ──────────────────────────────────────────────────────────────
    engine = BacktestEngine(
        initial_capital=INITIAL_CAPITAL,
        cost_per_trade=COST_PER_TRADE,
    )

    all_results: list[dict] = []

    # ──────────────────────────────────────────────────────────────
    # STEP 4: BUY & HOLD (baseline reference)
    # ──────────────────────────────────────────────────────────────
    print_header("Strategy 1/7: Buy & Hold", "═")
    df_bh = df.copy()
    df_bh["signal"] = 1.0  # LONG mọi ngày
    all_results.append(
        run_and_report("buy_hold", df_bh, engine, "buy_hold")
    )

    # ──────────────────────────────────────────────────────────────
    # STEP 5: SMA CROSSOVER (Sprint 2.2)
    # ──────────────────────────────────────────────────────────────
    print_header("Strategy 2/7: SMA Crossover (20, 50)", "═")
    df_sma = sma_crossover_signal(df.copy(), short_window=20, long_window=50)
    all_results.append(
        run_and_report("sma_crossover", df_sma, engine, "sma_crossover")
    )

    # ──────────────────────────────────────────────────────────────
    # STEP 6: MEAN REVERSION Z-SCORE (Sprint 2.3)
    # ──────────────────────────────────────────────────────────────
    print_header("Strategy 3/7: Mean Reversion Z-Score (1.5, 0.5)", "═")
    df_mr = zscore_signal(
        df.copy(), window=20, entry_threshold=1.5, exit_threshold=0.5,
    )
    all_results.append(
        run_and_report("mean_reversion", df_mr, engine, "mean_reversion")
    )

    # ──────────────────────────────────────────────────────────────
    # STEP 7: RSI LONG-SHORT (Sprint 2.4)
    # ──────────────────────────────────────────────────────────────
    print_header("Strategy 4/7: RSI Long-Short (14, 30/40/60/70)", "═")
    df_rsi = rsi_signal(
        df.copy(), window=14,
        long_entry=30, long_exit=40,
        short_entry=70, short_exit=60,
    )
    all_results.append(
        run_and_report("rsi_long_short", df_rsi, engine, "rsi_long_short")
    )

    # ──────────────────────────────────────────────────────────────
    # STEP 8: NAIVE AVG VOTING (Sprint 2.5a)
    # ──────────────────────────────────────────────────────────────
    # Cần sinh 3 signals riêng trước, rồi combine
    print_header("Strategy 5/7: Naive Average Voting", "═")
    df_combo = df.copy()

    # Sub-signals
    df_sma_sub = sma_crossover_signal(df_combo, 20, 50)
    df_combo["sma_signal"] = df_sma_sub["signal"]

    df_mr_sub = zscore_signal(df_combo, 20, 1.5, 0.5)
    df_combo["mr_signal"] = df_mr_sub["signal"]

    df_rsi_sub = rsi_signal(df_combo, 14, 30, 40, 70, 60)
    df_combo["rsi_signal"] = df_rsi_sub["signal"]

    # Combine
    df_combo["signal"] = average_voting_signal(df_combo)

    all_results.append(
        run_and_report("naive_avg_voting", df_combo, engine, "naive_avg_voting")
    )

    # ──────────────────────────────────────────────────────────────
    # STEP 9: REGIME-AWARE V1 STRICT (Sprint 2.5b)
    # ──────────────────────────────────────────────────────────────
    print_header("Strategy 6/7: Regime-Aware V1 Strict", "═")
    df_v1 = regime_aware_v1_signal(df.copy())
    all_results.append(
        run_and_report("regime_v1_strict", df_v1, engine, "regime_v1_strict")
    )

    # ──────────────────────────────────────────────────────────────
    # STEP 10: REGIME-AWARE V2 LOOSE (Sprint 2.5b)
    # ──────────────────────────────────────────────────────────────
    print_header("Strategy 7/7: Regime-Aware V2 Loose", "═")
    df_v2 = regime_aware_v2_signal(df.copy())
    all_results.append(
        run_and_report("regime_v2_loose", df_v2, engine, "regime_v2_loose")
    )

    # ──────────────────────────────────────────────────────────────
    # FINAL: SUMMARY TABLE
    # ──────────────────────────────────────────────────────────────
    print_header("SUMMARY — Engine vs Module 2 Reference", "█")

    summary_df = pd.DataFrame(all_results)
    summary_df = summary_df[[
        "strategy", "gross_return", "ref_gross", "diff_return",
        "trades", "ref_trades", "diff_trades", "verdict"
    ]]

    # Sort theo gross return giảm dần (giống bảng Handover Note)
    summary_df = summary_df.sort_values("gross_return", ascending=False)

    print(f"\n{summary_df.to_string(index=False)}")

    # ── Verdict tổng ──
    n_match = sum(1 for r in all_results if "MATCH" in r["verdict"])
    n_minor = sum(1 for r in all_results if "MINOR" in r["verdict"])
    n_major = sum(1 for r in all_results if "MAJOR" in r["verdict"])

    print_header("VERDICT", "═")
    print(f"  ✅ MATCH  ( < 0.5% diff): {n_match}/7 strategies")
    print(f"  ⚠️  MINOR  (0.5-2% diff): {n_minor}/7 strategies")
    print(f"  🔴 MAJOR  (   > 2% diff): {n_major}/7 strategies")

    if n_major == 0 and n_minor == 0:
        print("\n  🎉 ENGINE VALIDATED: All strategies match Module 2 reference.")
        print("     → Sprint 3.1a DONE. Ready for Sprint 3.1b (multi-asset).")
    elif n_major == 0:
        print("\n  ⚠️  MINOR DIFFERENCES: Investigate convention differences.")
        print("     Có thể do: rounding, NaN handling khác, hoặc trade counting.")
        print("     → Gửi output này cho Senior Dev review.")
    else:
        print("\n  🔴 MAJOR DIFFERENCES DETECTED — DO NOT PROCEED TO SPRINT 3.1b")
        print("     → Gửi TOÀN BỘ output này cho Senior Dev để debug.")

    # ── Save summary
    summary_path = RESULTS_DIR / "03_01a_validation_summary.parquet"
    summary_df.to_parquet(summary_path)
    print(f"\n  Summary saved: {summary_path}")


if __name__ == "__main__":
    main()
