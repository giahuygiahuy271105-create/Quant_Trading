"""
notebooks/02_05b_regime_aware_live_test.py
==========================================
Sprint 2.5b — Regime-Aware Combination Live Test on ORCL

Mục đích:
    Compare Regime-Aware v1 (Strict) và v2 (Loose) với:
    - Buy & Hold
    - SMA Crossover (Sprint 2.2)
    - RSI baseline (Sprint 2.4)
    - Naive Average Voting (Sprint 2.5a)
    
    Đây là backtest QUAN TRỌNG NHẤT Module 2 — quyết định regime-aware
    có thực sự tốt hơn naive combination không.

Câu hỏi cần trả lời:
    H1: V1 (strict) vs RSI baseline?
    H2: V2 (loose) vs V1 (strict)?
    H3: Có method nào cuối cùng thắng Buy & Hold?

Cách chạy:
    python -m notebooks.02_05b_regime_aware_live_test
"""

from pathlib import Path
import pandas as pd
import numpy as np

from src.features.returns import compute_returns
from src.features.momentum import sma_crossover_signal, backtest_signal as sma_backtest
from src.features.rsi import rsi_signal, backtest_signal_ls as rsi_backtest
from src.features.naive_combination import (
    average_voting_signal,
    backtest_combined_signal,
)
from src.features.regime_aware_combination import (
    regime_aware_v1_signal,
    regime_aware_v2_signal,
    backtest_signal as ra_backtest,
    detect_regime_golden_cross,
)
from src.features.mean_reversion import zscore_signal, backtest_signal_ls as mr_backtest


# ════════════════════════════════════════════════════════════════════
# CONFIG (consistent với tất cả previous live tests)
# ════════════════════════════════════════════════════════════════════

TICKER = "ORCL"
COMMISSION_PER_TRADE = 0.001

# SMA Crossover
SMA_SHORT_ENTRY, SMA_LONG_ENTRY = 20, 50

# RSI
RSI_WINDOW = 14
RSI_LONG_ENTRY, RSI_LONG_EXIT = 30, 40
RSI_SHORT_ENTRY, RSI_SHORT_EXIT = 70, 60

# Regime detection
REGIME_SHORT = 50
REGIME_LONG = 200

# V2 strict thresholds
V2_SHORT_ENTRY_STRICT = 85.0
V2_LONG_ENTRY_STRICT = 15.0


def compute_stats(signal, cum_return, commission):
    """Standard stats."""
    n_long = int((signal == 1).sum())
    n_short = int((signal == -1).sum())
    n_flat = int((signal == 0).sum())
    n_nan = int(signal.isna().sum())
    n_trades = int((signal.diff().abs() > 0).sum())
    gross = cum_return.iloc[-1]
    commission_cost = n_trades * commission
    net = gross - commission_cost
    return {
        "n_long": n_long, "n_short": n_short, "n_flat": n_flat, "n_nan": n_nan,
        "n_trades": n_trades, "gross": gross,
        "commission": commission_cost, "net": net,
    }


def print_strategy(name, stats, total_days):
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
    print(f"  🎯 SPRINT 2.5b — Regime-Aware Combination on {TICKER}")
    print("█" * 65)

    root = Path(__file__).resolve().parent.parent
    processed_path = root / "data" / "processed" / f"{TICKER}_processed.parquet"

    if not processed_path.exists():
        raise FileNotFoundError(f"Không tìm thấy {processed_path}")

    df_raw = pd.read_parquet(processed_path)
    df = compute_returns(df_raw)
    total_days = len(df)

    print(f"\n[1] Loaded {total_days} ngày | {df.index[0].date()} → {df.index[-1].date()}")

    # ══════════════════════════════════════════════════════════════
    # ANALYZE REGIME DISTRIBUTION ON ORCL
    # ══════════════════════════════════════════════════════════════
    print(f"\n[2] Analyzing regime distribution...")

    regime = detect_regime_golden_cross(df["close"], REGIME_SHORT, REGIME_LONG)
    n_uptrend = int((regime == 1).sum())
    n_downtrend = int((regime == -1).sum())
    n_neutral = int((regime == 0).sum())
    n_nan = int(regime.isna().sum())

    print(f"\n  📈 Regime distribution (Golden Cross):")
    print(f"     Uptrend   (SMA_50 > SMA_200) : {n_uptrend:>4} days ({n_uptrend/total_days*100:.1f}%)")
    print(f"     Downtrend (SMA_50 < SMA_200) : {n_downtrend:>4} days ({n_downtrend/total_days*100:.1f}%)")
    print(f"     Neutral                       : {n_neutral:>4} days ({n_neutral/total_days*100:.1f}%)")
    print(f"     Burn-in (< 200 days)          : {n_nan:>4} days ({n_nan/total_days*100:.1f}%)")

    # Find regime change points
    regime_changes = regime[regime != regime.shift(1)].dropna()
    print(f"\n  🔄 Regime changes detected: {len(regime_changes)}")
    if len(regime_changes) <= 10:
        for date, val in regime_changes.items():
            regime_name = "UPTREND" if val == 1 else ("DOWNTREND" if val == -1 else "NEUTRAL")
            print(f"     {date.date()}: → {regime_name}")

    # ══════════════════════════════════════════════════════════════
    # RUN ALL STRATEGIES
    # ══════════════════════════════════════════════════════════════
    print(f"\n[3] Running all strategies...")

    # SMA Crossover
    df_sma = sma_crossover_signal(df.copy(), SMA_SHORT_ENTRY, SMA_LONG_ENTRY)
    df_sma = sma_backtest(df_sma)
    print("    ✓ SMA Crossover")

    # RSI baseline
    df_rsi = rsi_signal(
        df.copy(), window=RSI_WINDOW,
        long_entry=RSI_LONG_ENTRY, long_exit=RSI_LONG_EXIT,
        short_entry=RSI_SHORT_ENTRY, short_exit=RSI_SHORT_EXIT,
    )
    df_rsi = rsi_backtest(df_rsi)
    print("    ✓ RSI baseline")

    # MR + Naive Average (từ Sprint 2.5a)
    df_mr = zscore_signal(df.copy(), window=20, entry_threshold=1.5, exit_threshold=0.5)
    df_mr = mr_backtest(df_mr)

    combined = df.copy()
    combined["sma_signal"] = df_sma["signal"]
    combined["mr_signal"] = df_mr["signal"]
    combined["rsi_signal"] = df_rsi["signal"]
    combined["avg_voting"] = average_voting_signal(combined)
    combined = backtest_combined_signal(combined, "avg_voting")
    print("    ✓ Naive Average Voting")

    # Regime-Aware V1 (Strict)
    df_v1 = regime_aware_v1_signal(
        df.copy(),
        rsi_window=RSI_WINDOW,
        rsi_long_entry=RSI_LONG_ENTRY, rsi_long_exit=RSI_LONG_EXIT,
        rsi_short_entry=RSI_SHORT_ENTRY, rsi_short_exit=RSI_SHORT_EXIT,
        regime_short=REGIME_SHORT, regime_long=REGIME_LONG,
    )
    df_v1 = ra_backtest(df_v1)
    print("    ✓ Regime-Aware V1 (Strict)")

    # Regime-Aware V2 (Loose)
    df_v2 = regime_aware_v2_signal(
        df.copy(),
        rsi_window=RSI_WINDOW,
        rsi_long_entry_normal=RSI_LONG_ENTRY,
        rsi_short_entry_normal=RSI_SHORT_ENTRY,
        rsi_long_entry_strict=V2_LONG_ENTRY_STRICT,
        rsi_short_entry_strict=V2_SHORT_ENTRY_STRICT,
        rsi_long_exit=RSI_LONG_EXIT, rsi_short_exit=RSI_SHORT_EXIT,
        regime_short=REGIME_SHORT, regime_long=REGIME_LONG,
    )
    df_v2 = ra_backtest(df_v2)
    print("    ✓ Regime-Aware V2 (Loose)")

    # ══════════════════════════════════════════════════════════════
    # COMPUTE STATS
    # ══════════════════════════════════════════════════════════════
    buy_hold_cum = (1 + df["simple_return"].fillna(0)).cumprod() - 1
    final_buy_hold = buy_hold_cum.iloc[-1]

    stats_sma = compute_stats(df_sma["signal"], df_sma["cum_strategy"], COMMISSION_PER_TRADE)
    stats_rsi = compute_stats(df_rsi["signal"], df_rsi["cum_strategy"], COMMISSION_PER_TRADE)
    stats_avg = compute_stats(combined["avg_voting"], combined["avg_voting_cum"], COMMISSION_PER_TRADE)
    stats_v1 = compute_stats(df_v1["signal"], df_v1["cum_strategy"], COMMISSION_PER_TRADE)
    stats_v2 = compute_stats(df_v2["signal"], df_v2["cum_strategy"], COMMISSION_PER_TRADE)

    # ══════════════════════════════════════════════════════════════
    # PERFORMANCE REPORT
    # ══════════════════════════════════════════════════════════════
    print("\n" + "═" * 65)
    print(f"  📈 PERFORMANCE — {TICKER} | {total_days} days")
    print("═" * 65)

    print(f"\n  🎯 BENCHMARK")
    print(f"  {'─' * 55}")
    print(f"  Buy & Hold                : {final_buy_hold:+.2%}")

    print("\n  ⚫ BASELINE STRATEGIES")
    print_strategy("SMA Crossover (Sprint 2.2)", stats_sma, total_days)
    print_strategy("RSI Long-Short (Sprint 2.4)", stats_rsi, total_days)
    print_strategy("Naive Average Voting (Sprint 2.5a)", stats_avg, total_days)

    print("\n  🎓 REGIME-AWARE (Sprint 2.5b — NEW)")
    print_strategy("V1 Strict (block counter-trend)", stats_v1, total_days)
    print_strategy("V2 Loose (asymmetric threshold)", stats_v2, total_days)

    # ══════════════════════════════════════════════════════════════
    # RANKING
    # ══════════════════════════════════════════════════════════════
    print("\n" + "─" * 65)
    print("  🏆 RANKING (net return)")
    print("─" * 65)
    ranking = sorted([
        ("Buy & Hold",           final_buy_hold, 0, final_buy_hold),
        ("SMA Crossover",        stats_sma["gross"], stats_sma["n_trades"], stats_sma["net"]),
        ("RSI Baseline",         stats_rsi["gross"], stats_rsi["n_trades"], stats_rsi["net"]),
        ("Naive Avg Voting",     stats_avg["gross"], stats_avg["n_trades"], stats_avg["net"]),
        ("Regime-Aware V1",      stats_v1["gross"],  stats_v1["n_trades"],  stats_v1["net"]),
        ("Regime-Aware V2",      stats_v2["gross"],  stats_v2["n_trades"],  stats_v2["net"]),
    ], key=lambda x: x[3], reverse=True)

    medals = ["🥇", "🥈", "🥉", "  ", "  ", "  "]
    for i, (name, gross, trades, net) in enumerate(ranking):
        print(f"  {medals[i]} {name:<22} gross:{gross:>+8.2%}  net:{net:>+8.2%}  trades:{trades}")

    # ══════════════════════════════════════════════════════════════
    # HYPOTHESIS TESTING
    # ══════════════════════════════════════════════════════════════
    print("\n" + "═" * 65)
    print("  🔬 HYPOTHESIS TESTING")
    print("═" * 65)

    # H1: V1 vs RSI baseline
    diff_v1_rsi = stats_v1["net"] - stats_rsi["net"]
    print(f"\n  H1: V1 (Strict) vs RSI baseline")
    print(f"      V1 net       : {stats_v1['net']:+.2%}")
    print(f"      RSI baseline : {stats_rsi['net']:+.2%}")
    if diff_v1_rsi > 0:
        print(f"      Result: ✅ V1 TỐT HƠN RSI ({diff_v1_rsi:+.2%})")
    else:
        print(f"      Result: ❌ V1 TỆ HƠN RSI ({diff_v1_rsi:+.2%})")
        print(f"      → Confirm dự đoán Architect (Dimension 1c: miss opportunities)")

    # H2: V2 vs V1
    diff_v2_v1 = stats_v2["net"] - stats_v1["net"]
    print(f"\n  H2: V2 (Loose) vs V1 (Strict)")
    print(f"      V2 net       : {stats_v2['net']:+.2%}")
    print(f"      V1 net       : {stats_v1['net']:+.2%}")
    if diff_v2_v1 > 0:
        print(f"      Result: ✅ V2 TỐT HƠN V1 ({diff_v2_v1:+.2%})")
    else:
        print(f"      Result: ❌ V2 TỆ HƠN V1 ({diff_v2_v1:+.2%})")

    # H3: Có method nào thắng Buy & Hold?
    best_strategy_net = max(
        stats_sma["net"], stats_rsi["net"],
        stats_avg["net"], stats_v1["net"], stats_v2["net"]
    )
    print(f"\n  H3: Có method nào thắng Buy & Hold?")
    print(f"      Buy & Hold        : {final_buy_hold:+.2%}")
    print(f"      Best strategy net : {best_strategy_net:+.2%}")
    if best_strategy_net > final_buy_hold:
        print(f"      Result: ✅ CÓ (bonus insight!)")
    else:
        print(f"      Result: ❌ KHÔNG — confirm Architect Dimension 3(b)")
        print(f"      → Buy & Hold trong strong uptrend hầu như không thể đánh bại")

    # ══════════════════════════════════════════════════════════════
    # V1 vs V2 DETAILED COMPARISON — Dimension 2 verification
    # ══════════════════════════════════════════════════════════════
    print("\n" + "─" * 65)
    print("  🔍 V1 vs V2 DETAILED (Dimension 2 insight)")
    print("─" * 65)
    print(f"\n  V1 (Strict):")
    print(f"     SHORT days: {stats_v1['n_short']}")
    print(f"     LONG days : {stats_v1['n_long']}")
    print(f"  V2 (Loose):")
    print(f"     SHORT days: {stats_v2['n_short']}")
    print(f"     LONG days : {stats_v2['n_long']}")

    print(f"\n  💡 Insight của Architect (Dimension 2):")
    print(f"     'V1 cấm short chứ không phải không tạo ra signal short'")
    print(f"     → V2 nên có ÍT signals ngược trend hơn V1")

    # Verify insight
    if stats_v2["n_short"] < stats_v1["n_short"]:
        diff_short = stats_v1["n_short"] - stats_v2["n_short"]
        print(f"     ✅ CONFIRMED: V2 có {stats_v2['n_short']} SHORT vs V1 {stats_v1['n_short']} SHORT (diff -{diff_short})")
    else:
        print(f"     ⚠️  V2 SHORT ≥ V1 SHORT: cần phân tích thêm")

    # Save
    out_dir = root / "results" / "backtest"
    out_dir.mkdir(parents=True, exist_ok=True)
    df_v1.to_parquet(out_dir / f"{TICKER}_regime_aware_v1.parquet")
    df_v2.to_parquet(out_dir / f"{TICKER}_regime_aware_v2.parquet")
    print(f"\n💾 Saved: results/backtest/{TICKER}_regime_aware_v1.parquet")
    print(f"💾 Saved: results/backtest/{TICKER}_regime_aware_v2.parquet")

    print("\n" + "═" * 65)
    print("  ➡️  NEXT: Sprint 2.5c — Module 2 Wrap-up + ADR-002")
    print("═" * 65 + "\n")


if __name__ == "__main__":
    main()
