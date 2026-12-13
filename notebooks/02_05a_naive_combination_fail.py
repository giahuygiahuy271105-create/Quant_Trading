"""
notebooks/02_05a_naive_combination_fail.py
==========================================
Sprint 2.5a — Live Test: Naive Combination Fails on Real Data

Mục đích:
    Chứng minh THỰC NGHIỆM rằng naive combination (Average Voting, Unanimity)
    tệ hơn từng chiến lược individual.

    Đây là "hero moment" của Sprint 2.5a — Architect sẽ thấy tận mắt:
    - Signal Cancellation
    - Correlation Illusion (đo bằng correlation matrix)
    - Naive combination performance vs individual strategies

Cách chạy:
    python -m notebooks.02_05a_naive_combination_fail
"""

from pathlib import Path
import pandas as pd
import numpy as np

from src.features.returns import compute_returns
from src.features.momentum import sma_crossover_signal, backtest_signal as sma_backtest
from src.features.mean_reversion import zscore_signal, backtest_signal_ls as mr_backtest
from src.features.rsi import rsi_signal, backtest_signal_ls as rsi_backtest
from src.features.naive_combination import (
    average_voting_signal,
    unanimity_signal,
    backtest_combined_signal,
    analyze_signal_agreement,
)


# ════════════════════════════════════════════════════════════════════
# CONFIG (consistent với 02_04_all_strategies_comparison.py)
# ════════════════════════════════════════════════════════════════════

TICKER = "ORCL"
SMA_SHORT, SMA_LONG = 20, 50
MR_WINDOW, MR_ENTRY, MR_EXIT = 20, 1.5, 0.5
RSI_WINDOW = 14
RSI_LONG_ENTRY, RSI_LONG_EXIT = 30, 40
RSI_SHORT_ENTRY, RSI_SHORT_EXIT = 70, 60
COMMISSION_PER_TRADE = 0.001


def compute_stats(signal_series, cum_return_series, commission):
    """Compute standard backtest stats."""
    n_long = int((signal_series == 1).sum())
    n_short = int((signal_series == -1).sum())
    n_flat = int((signal_series == 0).sum())
    n_nan = int(signal_series.isna().sum())
    n_trades = int((signal_series.diff().abs() > 0).sum())
    gross = cum_return_series.iloc[-1]
    commission_cost = n_trades * commission
    net = gross - commission_cost
    return {
        "n_long": n_long, "n_short": n_short, "n_flat": n_flat, "n_nan": n_nan,
        "n_trades": n_trades, "gross": gross,
        "commission": commission_cost, "net": net,
    }


def print_strategy(name, stats, total_days):
    """Print strategy stats trong format nhất quán."""
    print(f"\n  📊 {name}")
    print(f"  {'─' * 55}")
    print(f"  Days LONG          : {stats['n_long']:>4} ({stats['n_long']/total_days*100:.1f}%)")
    if stats['n_short'] > 0:
        print(f"  Days SHORT         : {stats['n_short']:>4} ({stats['n_short']/total_days*100:.1f}%)")
    print(f"  Days FLAT          : {stats['n_flat']:>4} ({stats['n_flat']/total_days*100:.1f}%)")
    print(f"  Days NaN           : {stats['n_nan']:>4} ({stats['n_nan']/total_days*100:.1f}%)")
    print(f"  Trades             : {stats['n_trades']}")
    print(f"  Return (gross)     : {stats['gross']:+.2%}")
    print(f"  Commission         : -{stats['commission']:.2%}")
    print(f"  Return (net)       : {stats['net']:+.2%}")


def main():
    print("\n" + "█" * 65)
    print(f"  🎓 EDUCATIONAL FAIL — Naive Combination on {TICKER}")
    print("█" * 65)

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 1: Load data + compute 3 individual signals
    # ──────────────────────────────────────────────────────────────
    root = Path(__file__).resolve().parent.parent
    processed_path = root / "data" / "processed" / f"{TICKER}_processed.parquet"

    if not processed_path.exists():
        raise FileNotFoundError(f"Không tìm thấy {processed_path}")

    df_raw = pd.read_parquet(processed_path)
    df = compute_returns(df_raw)
    total_days = len(df)

    print(f"\n[1] Loaded {total_days} ngày | {df.index[0].date()} → {df.index[-1].date()}")

    # Compute 3 individual signals
    print("\n[2] Computing individual signals...")
    df_sma = sma_crossover_signal(df.copy(), short_window=SMA_SHORT, long_window=SMA_LONG)
    df_mr = zscore_signal(df.copy(), window=MR_WINDOW,
                          entry_threshold=MR_ENTRY, exit_threshold=MR_EXIT)
    df_rsi = rsi_signal(df.copy(), window=RSI_WINDOW,
                        long_entry=RSI_LONG_ENTRY, long_exit=RSI_LONG_EXIT,
                        short_entry=RSI_SHORT_ENTRY, short_exit=RSI_SHORT_EXIT)

    # Combine tất cả signals vào 1 DataFrame
    combined = df.copy()
    combined["sma_signal"] = df_sma["signal"]
    combined["mr_signal"] = df_mr["signal"]
    combined["rsi_signal"] = df_rsi["signal"]
    print("    ✓ 3 individual signals ready")

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 3: Compute naive combinations
    # ──────────────────────────────────────────────────────────────
    print("\n[3] Computing naive combinations...")
    combined["avg_voting"] = average_voting_signal(combined)
    combined["unanimity"] = unanimity_signal(combined)
    print("    ✓ Average Voting + Unanimity signals ready")

    # Backtest cả 2 naive methods
    combined = backtest_combined_signal(combined, "avg_voting")
    combined = backtest_combined_signal(combined, "unanimity")

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 4: Compute stats cho tất cả 5 chiến lược
    # ──────────────────────────────────────────────────────────────
    buy_hold_cum = (1 + df["simple_return"].fillna(0)).cumprod() - 1
    final_buy_hold = buy_hold_cum.iloc[-1]

    # Individual backtests (đã có từ compute)
    df_sma = sma_backtest(df_sma)
    df_mr = mr_backtest(df_mr)
    df_rsi = rsi_backtest(df_rsi)

    stats_sma = compute_stats(df_sma["signal"], df_sma["cum_strategy"], COMMISSION_PER_TRADE)
    stats_mr = compute_stats(df_mr["signal"], df_mr["cum_strategy"], COMMISSION_PER_TRADE)
    stats_rsi = compute_stats(df_rsi["signal"], df_rsi["cum_strategy"], COMMISSION_PER_TRADE)
    stats_avg = compute_stats(combined["avg_voting"], combined["avg_voting_cum"], COMMISSION_PER_TRADE)
    stats_una = compute_stats(combined["unanimity"], combined["unanimity_cum"], COMMISSION_PER_TRADE)

    # ══════════════════════════════════════════════════════════════
    # SECTION 1: PERFORMANCE COMPARISON
    # ══════════════════════════════════════════════════════════════
    print("\n" + "═" * 65)
    print(f"  📈 PERFORMANCE — {TICKER} | {total_days} days")
    print("═" * 65)

    print(f"\n  🎯 BENCHMARK")
    print(f"  {'─' * 55}")
    print(f"  Buy & Hold                : {final_buy_hold:+.2%}")

    print("\n  ⚫ INDIVIDUAL STRATEGIES (baseline)")
    print_strategy(f"SMA Crossover ({SMA_SHORT},{SMA_LONG})", stats_sma, total_days)
    print_strategy(f"Mean Reversion Z ({MR_ENTRY}/{MR_EXIT})", stats_mr, total_days)
    print_strategy(f"RSI L/S ({RSI_WINDOW})", stats_rsi, total_days)

    print("\n  🔴 NAIVE COMBINATIONS (educational fail)")
    print_strategy("Average Voting", stats_avg, total_days)
    print_strategy("Unanimity", stats_una, total_days)

    # ══════════════════════════════════════════════════════════════
    # SECTION 2: RANKING
    # ══════════════════════════════════════════════════════════════
    print("\n" + "─" * 65)
    print("  🏆 RANKING (net return)")
    print("─" * 65)
    ranking = sorted([
        ("Buy & Hold",           final_buy_hold, 0, final_buy_hold),
        ("SMA Crossover",        stats_sma["gross"], stats_sma["n_trades"], stats_sma["net"]),
        ("Mean Reversion Z",     stats_mr["gross"],  stats_mr["n_trades"],  stats_mr["net"]),
        ("RSI Long-Short",       stats_rsi["gross"], stats_rsi["n_trades"], stats_rsi["net"]),
        ("Avg Voting (naive)",   stats_avg["gross"], stats_avg["n_trades"], stats_avg["net"]),
        ("Unanimity (naive)",    stats_una["gross"], stats_una["n_trades"], stats_una["net"]),
    ], key=lambda x: x[3], reverse=True)

    medals = ["🥇", "🥈", "🥉", "  ", "  ", "  "]
    for i, (name, gross, trades, net) in enumerate(ranking):
        print(f"  {medals[i]} {name:<22} gross:{gross:>+8.2%}  net:{net:>+8.2%}  trades:{trades}")

    # ══════════════════════════════════════════════════════════════
    # SECTION 3: SIGNAL AGREEMENT ANALYSIS (Correlation Illusion evidence)
    # ══════════════════════════════════════════════════════════════
    print("\n" + "═" * 65)
    print("  🔬 EVIDENCE 1: Correlation Illusion")
    print("═" * 65)

    agreement = analyze_signal_agreement(combined)

    print(f"\n  📊 Frequency Analysis ({agreement['total_valid_days']} valid days):")
    print(f"  {'─' * 55}")
    print(f"  All 3 agree LONG           : {agreement['all_agree_long']:>4}"
          f" ({agreement['all_agree_long']/agreement['total_valid_days']*100:.1f}%)")
    print(f"  All 3 agree SHORT          : {agreement['all_agree_short']:>4}"
          f" ({agreement['all_agree_short']/agreement['total_valid_days']*100:.1f}%)")
    print(f"  All 3 agree FLAT           : {agreement['all_agree_flat']:>4}"
          f" ({agreement['all_agree_flat']/agreement['total_valid_days']*100:.1f}%)")
    print(f"  Majority LONG (≥2/3)       : {agreement['majority_long']:>4}"
          f" ({agreement['majority_long']/agreement['total_valid_days']*100:.1f}%)")
    print(f"  Majority SHORT (≥2/3)      : {agreement['majority_short']:>4}"
          f" ({agreement['majority_short']/agreement['total_valid_days']*100:.1f}%)")
    print(f"  Conflict days (mixed)      : {agreement['conflict_days']:>4}"
          f" ({agreement['conflict_days']/agreement['total_valid_days']*100:.1f}%)")

    print(f"\n  📐 Pairwise Correlation Matrix:")
    print(f"  {'─' * 55}")
    corr = agreement['pairwise_corr']
    # Rename columns cho ngắn gọn hiển thị
    corr_display = corr.rename(
        index={"sma_signal": "SMA", "mr_signal": "MR", "rsi_signal": "RSI"},
        columns={"sma_signal": "SMA", "mr_signal": "MR", "rsi_signal": "RSI"}
    )
    print(corr_display.round(3).to_string())

    # Interpretation
    sma_mr = corr.loc["sma_signal", "mr_signal"]
    sma_rsi = corr.loc["sma_signal", "rsi_signal"]
    mr_rsi = corr.loc["mr_signal", "rsi_signal"]

    print(f"\n  🧠 Interpretation:")
    if sma_mr < -0.3:
        print(f"     SMA vs MR: NEGATIVELY correlated ({sma_mr:.2f})")
        print(f"     → SMA và MR THƯỜNG XUNG ĐỘT trong uptrend")
        print(f"     → Đây là Signal Cancellation evidence!")
    if abs(mr_rsi) > 0.5:
        print(f"     MR vs RSI: STRONGLY correlated ({mr_rsi:.2f})")
        print(f"     → MR và RSI KHÔNG independent → Correlation Illusion")

    # ══════════════════════════════════════════════════════════════
    # SECTION 4: KEY VERDICT
    # ══════════════════════════════════════════════════════════════
    print("\n" + "═" * 65)
    print("  ⚖️  VERDICT: Naive Combination vs Best Individual")
    print("═" * 65)

    best_individual_return = max(stats_sma["net"], stats_mr["net"], stats_rsi["net"])
    best_individual_name = "SMA" if stats_sma["net"] == best_individual_return else \
                          "MR" if stats_mr["net"] == best_individual_return else "RSI"

    print(f"\n  Best individual: {best_individual_name} = {best_individual_return:+.2%}")
    print(f"  Avg Voting     : {stats_avg['net']:+.2%}  "
          f"({'✅ BETTER' if stats_avg['net'] > best_individual_return else '❌ WORSE'})")
    print(f"  Unanimity      : {stats_una['net']:+.2%}  "
          f"({'✅ BETTER' if stats_una['net'] > best_individual_return else '❌ WORSE'})")

    if stats_avg["net"] < best_individual_return and stats_una["net"] < best_individual_return:
        print(f"\n  🎓 LESSON CONFIRMED: Naive combination WORSE than best individual.")
        print(f"     → 3 signals đã dùng cùng input (price) → CORRELATION ILLUSION")
        print(f"     → Combination naive = triệt tiêu signal, không add value")

    # Save output
    out_dir = root / "results" / "backtest"
    out_dir.mkdir(parents=True, exist_ok=True)
    combined.to_parquet(out_dir / f"{TICKER}_naive_combination.parquet")
    print(f"\n💾 Saved: results/backtest/{TICKER}_naive_combination.parquet")

    print("\n" + "═" * 65)
    print("  ➡️  NEXT: Sprint 2.5b — Regime-Aware Combination (proper approach)")
    print("═" * 65 + "\n")


if __name__ == "__main__":
    main()
