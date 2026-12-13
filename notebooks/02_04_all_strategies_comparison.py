"""
notebooks/02_04_all_strategies_comparison.py
============================================
Sprint 2.4 — Aggregated Comparison of Module 2 Strategies on ORCL

Mục đích:
    So sánh trực tiếp 4 chiến lược trên cùng dataset ORCL 2020-2024:
      1. Buy & Hold (benchmark)
      2. SMA Crossover (Sprint 2.2 — Momentum)
      3. Mean Reversion Z-score (Sprint 2.3 — Mean Reversion trên giá)
      4. RSI Long-Short (Sprint 2.4 — Mean Reversion trên momentum)

    Đây là "state of the union" cuối Module 2 — preview cho Sprint 2.5 Combination.

Cách chạy:
    python -m notebooks.02_04_all_strategies_comparison
"""

from pathlib import Path
import pandas as pd

from src.features.returns import compute_returns
from src.features.momentum import sma_crossover_signal, backtest_signal
from src.features.mean_reversion import zscore_signal, backtest_signal_ls as mr_backtest
from src.features.rsi import rsi_signal, backtest_signal_ls as rsi_backtest


# ════════════════════════════════════════════════════════════════════
# CONFIG (đồng bộ với Specs từng Sprint)
# ════════════════════════════════════════════════════════════════════

TICKER = "AMZN"  # ORCL, AMZN, AAPL, TSLA, MSFT, NVDA   

# SMA Crossover (Sprint 2.2)
SMA_SHORT = 20
SMA_LONG = 50

# Mean Reversion Z-score (Sprint 2.3)
MR_WINDOW = 20
MR_ENTRY = 1.5
MR_EXIT = 0.5

# RSI (Sprint 2.4)
RSI_WINDOW = 14
RSI_LONG_ENTRY = 30
RSI_LONG_EXIT = 40
RSI_SHORT_ENTRY = 70
RSI_SHORT_EXIT = 60

# Commission (consistent với các live tests trước)
COMMISSION_PER_TRADE = 0.001   # 0.1% mỗi lệnh


def compute_strategy_stats(df, signal_col, return_col, commission):
    """Compute standard stats cho 1 chiến lược."""
    signal = df[signal_col]
    n_long = int((signal == 1).sum())
    n_short = int((signal == -1).sum())
    n_flat = int((signal == 0).sum())
    n_nan = int(signal.isna().sum())
    n_trades = int((signal.diff().abs() > 0).sum())
    gross_return = df["cum_strategy"].iloc[-1]
    total_commission = n_trades * commission
    net_return = gross_return - total_commission

    return {
        "n_long": n_long,
        "n_short": n_short,
        "n_flat": n_flat,
        "n_nan": n_nan,
        "n_trades": n_trades,
        "gross_return": gross_return,
        "commission": total_commission,
        "net_return": net_return,
    }


def print_strategy_block(name, stats, total_days):
    """In stats của 1 chiến lược theo format nhất quán."""
    print(f"\n  📊 {name}")
    print(f"  {'─' * 55}")
    print(f"  Days LONG          : {stats['n_long']:>4} ({stats['n_long']/total_days*100:.1f}%)")
    if stats['n_short'] > 0:
        print(f"  Days SHORT         : {stats['n_short']:>4} ({stats['n_short']/total_days*100:.1f}%)")
    print(f"  Days FLAT          : {stats['n_flat']:>4} ({stats['n_flat']/total_days*100:.1f}%)")
    print(f"  Days NaN (burn-in) : {stats['n_nan']:>4} ({stats['n_nan']/total_days*100:.1f}%)")
    print(f"  Trades             : {stats['n_trades']}")
    print(f"  Return (gross)     : {stats['gross_return']:+.2%}")
    print(f"  Commission         : -{stats['commission']:.2%}")
    print(f"  Return (net)       : {stats['net_return']:+.2%}")


def main():
    print("\n" + "█" * 65)
    print(f"  ALL STRATEGIES COMPARISON — {TICKER} (2020-2024)")
    print("█" * 65)

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 1: Load data + compute returns
    # ──────────────────────────────────────────────────────────────
    root = Path(__file__).resolve().parent.parent
    processed_path = root / "data" / "processed" / f"{TICKER}_processed.parquet"

    if not processed_path.exists():
        raise FileNotFoundError(f"Không tìm thấy {processed_path}")

    df_raw = pd.read_parquet(processed_path)
    df = compute_returns(df_raw)
    total_days = len(df)

    print(f"\n[1] Loaded {total_days} ngày | Range: {df.index[0].date()} → {df.index[-1].date()}")

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 2: Chạy 3 chiến lược song song
    # ──────────────────────────────────────────────────────────────
    print(f"\n[2] Running 3 strategies...")

    # SMA Crossover
    df_sma = sma_crossover_signal(df.copy(), short_window=SMA_SHORT, long_window=SMA_LONG)
    df_sma = backtest_signal(df_sma)
    print(f"    ✓ SMA Crossover ({SMA_SHORT},{SMA_LONG})")

    # Mean Reversion Z-score
    df_mr = zscore_signal(df.copy(), window=MR_WINDOW, entry_threshold=MR_ENTRY, exit_threshold=MR_EXIT)
    df_mr = mr_backtest(df_mr)
    print(f"    ✓ Mean Reversion Z-score ({MR_ENTRY}/{MR_EXIT})")

    # RSI Long-Short (Sprint 2.4 — new)
    df_rsi = rsi_signal(
        df.copy(),
        window=RSI_WINDOW,
        long_entry=RSI_LONG_ENTRY, long_exit=RSI_LONG_EXIT,
        short_entry=RSI_SHORT_ENTRY, short_exit=RSI_SHORT_EXIT,
    )
    df_rsi = rsi_backtest(df_rsi)
    print(f"    ✓ RSI Long-Short ({RSI_LONG_ENTRY}/{RSI_LONG_EXIT}, {RSI_SHORT_ENTRY}/{RSI_SHORT_EXIT})")

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 3: Compute stats
    # ──────────────────────────────────────────────────────────────
    # Buy & Hold benchmark
    buy_hold_cum = (1 + df["simple_return"].fillna(0)).cumprod() - 1
    final_buy_hold = buy_hold_cum.iloc[-1]

    stats_sma = compute_strategy_stats(df_sma, "signal", "simple_return", COMMISSION_PER_TRADE)
    stats_mr = compute_strategy_stats(df_mr, "signal", "simple_return", COMMISSION_PER_TRADE)
    stats_rsi = compute_strategy_stats(df_rsi, "signal", "simple_return", COMMISSION_PER_TRADE)

    # ──────────────────────────────────────────────────────────────
    # BÁO CÁO
    # ──────────────────────────────────────────────────────────────
    print("\n" + "═" * 65)
    print(f"  RESULTS — {TICKER} | {total_days} days")
    print("═" * 65)

    print(f"\n  🎯 BENCHMARK")
    print(f"  {'─' * 55}")
    print(f"  Buy & Hold                : {final_buy_hold:+.2%}")

    print_strategy_block(f"SMA Crossover ({SMA_SHORT},{SMA_LONG}) — Sprint 2.2", stats_sma, total_days)
    print_strategy_block(f"Mean Reversion Z-score ({MR_ENTRY}/{MR_EXIT}) — Sprint 2.3", stats_mr, total_days)
    print_strategy_block(f"RSI Long-Short ({RSI_WINDOW}) — Sprint 2.4", stats_rsi, total_days)

    # ──────────────────────────────────────────────────────────────
    # BẢNG XẾP HẠNG
    # ──────────────────────────────────────────────────────────────
    print("\n" + "─" * 65)
    print("  🏆 RANKING (theo Net Return)")
    print("─" * 65)
    ranking = sorted([
        ("Buy & Hold",           final_buy_hold, 0,             final_buy_hold),
        ("SMA Crossover",        stats_sma["gross_return"], stats_sma["n_trades"], stats_sma["net_return"]),
        ("Mean Reversion Z",     stats_mr["gross_return"],  stats_mr["n_trades"],  stats_mr["net_return"]),
        ("RSI Long-Short",       stats_rsi["gross_return"], stats_rsi["n_trades"], stats_rsi["net_return"]),
    ], key=lambda x: x[3], reverse=True)

    medals = ["🥇", "🥈", "🥉", "  "]
    for i, (name, gross, trades, net) in enumerate(ranking):
        medal = medals[i] if i < 4 else "  "
        print(f"  {medal} {name:<22} gross: {gross:>+8.2%}  net: {net:>+8.2%}  trades: {trades}")

    # ──────────────────────────────────────────────────────────────
    # HEAD-TO-HEAD: RSI vs Z-score MR (câu hỏi phụ Dimension 1)
    # ──────────────────────────────────────────────────────────────
    print("\n" + "─" * 65)
    print("  🥊 HEAD-TO-HEAD: RSI vs Z-score MR")
    print("─" * 65)
    diff_gross = stats_rsi["gross_return"] - stats_mr["gross_return"]
    diff_net = stats_rsi["net_return"] - stats_mr["net_return"]
    diff_trades = stats_rsi["n_trades"] - stats_mr["n_trades"]

    if diff_net > 0:
        print(f"  ✅ RSI TỐT HƠN Z-score MR: net diff = {diff_net:+.2%}")
    else:
        print(f"  ❌ RSI TỆ HƠN Z-score MR: net diff = {diff_net:+.2%}")

    print(f"     Gross diff       : {diff_gross:+.2%}")
    print(f"     Trades diff      : {diff_trades:+d}   (RSI có {stats_rsi['n_trades']} vs MR {stats_mr['n_trades']})")

    # RSI SHORT/LONG ratio
    if stats_rsi["n_long"] > 0:
        ratio = stats_rsi["n_short"] / stats_rsi["n_long"]
        print(f"\n  🎯 Phân bố RSI:")
        print(f"     SHORT/LONG ratio : {ratio:.2f}× (Sprint 2.3 MR = 1.48×)")

    # ──────────────────────────────────────────────────────────────
    # KEY INSIGHT — Chuẩn bị cho Sprint 2.5 Combination
    # ──────────────────────────────────────────────────────────────
    print("\n" + "═" * 65)
    print("  💡 INSIGHT CHUẨN BỊ SPRINT 2.5 (COMBINATION)")
    print("═" * 65)
    print(f"  ORCL 2020-2024 là STRONG UPTREND regime.")
    print(f"  SMA (Momentum) : {stats_sma['net_return']:+.2%}  ← designed for this regime")
    print(f"  MR Z-score     : {stats_mr['net_return']:+.2%}  ← designed AGAINST this regime")
    print(f"  RSI L/S        : {stats_rsi['net_return']:+.2%}  ← also MR-based, similar fate")
    print()
    print(f"  ❓ Câu hỏi Sprint 2.5: Có cách nào KẾT HỢP để bù lỗ hổng?")
    print(f"     - Chỉ apply MR/RSI khi thị trường THỰC SỰ mean-reverting?")
    print(f"     - Dùng SMA làm 'regime filter' cho MR?")
    print(f"     - Hay chỉ là 'kết hợp trung bình' → không tốt hơn?")

    # ──────────────────────────────────────────────────────────────
    # SAVE OUTPUT
    # ──────────────────────────────────────────────────────────────
    out_dir = root / "results" / "backtest"
    out_dir.mkdir(parents=True, exist_ok=True)

    df_rsi.to_parquet(out_dir / f"{TICKER}_rsi_{RSI_WINDOW}.parquet")
    print(f"\n💾 Saved: results/backtest/{TICKER}_rsi_{RSI_WINDOW}.parquet")

    # Bonus: RSI extreme values sample
    print("\n" + "─" * 65)
    print("  🔍 RSI EXTREME VALUES (sample)")
    print("─" * 65)
    top_rsi = df_rsi.nlargest(3, "rsi")
    bot_rsi = df_rsi.nsmallest(3, "rsi")
    print("Top 3 RSI cao nhất (overbought — SHORT trigger):")
    print(top_rsi[["close", "rsi", "signal"]].to_string())
    print("\nTop 3 RSI thấp nhất (oversold — LONG trigger):")
    print(bot_rsi[["close", "rsi", "signal"]].to_string())

    print("\n⚠️  Backtest chưa tính borrow cost + dividend liability (Long-Short strategies)")
    print("✅ Sprint 2.4 comparison hoàn tất.\n")


if __name__ == "__main__":
    main()
