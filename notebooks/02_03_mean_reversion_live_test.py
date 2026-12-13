"""
notebooks/02_03_mean_reversion_live_test.py
===========================================
Sprint 2.3 — Mean Reversion Live Test trên ORCL

Mục đích:
    Chạy chiến lược Mean Reversion Z-Score (Long-Short) trên ORCL 2020-2024.
    So sánh với:
      - Buy & Hold
      - SMA Crossover (Sprint 2.2) — để thấy chiến lược Momentum vs Mean
        Reversion trên CÙNG dataset.

Cách chạy (từ project root <project-root>):
    python -m notebooks.02_03_mean_reversion_live_test

Yêu cầu:
    1. data/processed/ORCL_processed.parquet đã tồn tại
    2. src/features/returns.py, momentum.py, mean_reversion.py đã sẵn sàng
"""

from pathlib import Path
import pandas as pd

from src.features.returns import compute_returns
from src.features.momentum import sma_crossover_signal, backtest_signal
from src.features.mean_reversion import zscore_signal, backtest_signal_ls


# ════════════════════════════════════════════════════════════════════
# CONFIG (đồng bộ với Specs Sprint 2.3 đã chốt)
# ════════════════════════════════════════════════════════════════════

TICKER = "ORCL"

# Mean Reversion params (Sprint 2.3 Specs)
MR_WINDOW = 20
MR_ENTRY = 2
MR_EXIT = 0.5

# SMA Crossover params (Sprint 2.2 Specs) — để so sánh
SMA_SHORT = 20
SMA_LONG = 50

# Commission giả định (đồng bộ với Sprint 2.2 live test)
COMMISSION_PER_TRADE = 0.001   # 0.1% mỗi lệnh


def main():
    print("\n" + "█" * 65)
    print(f"  LIVE TEST: Mean Reversion Z-Score ({MR_ENTRY}/{MR_EXIT}) — {TICKER}")
    print("█" * 65)

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 1: Load processed data
    # ──────────────────────────────────────────────────────────────
    root = Path(__file__).resolve().parent.parent
    processed_path = root / "data" / "processed" / f"{TICKER}_processed.parquet"

    if not processed_path.exists():
        raise FileNotFoundError(
            f"Không tìm thấy {processed_path}. Chạy DataHandler.run_pipeline() trước."
        )

    df_raw = pd.read_parquet(processed_path)
    print(f"\n[1] Loaded {len(df_raw)} ngày từ {processed_path.name}")
    print(f"    Range: {df_raw.index[0].date()} → {df_raw.index[-1].date()}")

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 2: Tính returns (Sprint 2.1)
    # ──────────────────────────────────────────────────────────────
    df = compute_returns(df_raw)
    print(f"\n[2] Tính returns xong")

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 3: Tính Mean Reversion signal (Sprint 2.3)
    # ──────────────────────────────────────────────────────────────
    df_mr = zscore_signal(
        df,
        window=MR_WINDOW,
        entry_threshold=MR_ENTRY,
        exit_threshold=MR_EXIT,
    )
    df_mr = backtest_signal_ls(df_mr)
    print(f"\n[3] Mean Reversion: backtest xong")

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 4: Tính SMA Crossover signal (Sprint 2.2) — để so sánh
    # ──────────────────────────────────────────────────────────────
    df_sma = sma_crossover_signal(
        df.copy(),
        short_window=SMA_SHORT,
        long_window=SMA_LONG,
    )
    df_sma = backtest_signal(df_sma)
    print(f"\n[4] SMA Crossover (Sprint 2.2): backtest xong — để so sánh")

    # ══════════════════════════════════════════════════════════════
    # PHÂN TÍCH KẾT QUẢ
    # ══════════════════════════════════════════════════════════════

    # ── Buy & Hold benchmark ──
    buy_hold_cum = (1 + df["simple_return"].fillna(0)).cumprod() - 1
    final_buy_hold = buy_hold_cum.iloc[-1]

    # ── Mean Reversion stats ──
    mr_signal = df_mr["signal"]
    mr_long = int((mr_signal == 1).sum())
    mr_short = int((mr_signal == -1).sum())
    mr_flat = int((mr_signal == 0).sum())
    mr_nan = int(mr_signal.isna().sum())
    mr_trades = int((mr_signal.diff().abs() > 0).sum())
    mr_return_gross = df_mr["cum_strategy"].iloc[-1]
    mr_commission = mr_trades * COMMISSION_PER_TRADE
    mr_return_net = mr_return_gross - mr_commission

    # ── SMA Crossover stats ──
    sma_signal = df_sma["signal"]
    sma_long_days = int((sma_signal == 1).sum())
    sma_flat = int((sma_signal == 0).sum())
    sma_trades = int((sma_signal.diff().abs() > 0).sum())
    sma_return_gross = df_sma["cum_strategy"].iloc[-1]
    sma_commission = sma_trades * COMMISSION_PER_TRADE
    sma_return_net = sma_return_gross - sma_commission

    # ──────────────────────────────────────────────────────────────
    # BÁO CÁO CHÍNH
    # ──────────────────────────────────────────────────────────────
    print("\n" + "═" * 65)
    print(f"  KẾT QUẢ — {TICKER} | 2020-01-02 → 2024-12-30 ({len(df)} ngày)")
    print("═" * 65)

    print(f"\n  📊 BENCHMARK")
    print(f"  Buy & Hold                              : {final_buy_hold:+.2%}")

    print(f"\n  📈 MEAN REVERSION (Sprint 2.3)")
    print(f"  Days LONG  (+1)                         : {mr_long:>4} ({mr_long/len(df)*100:.1f}%)")
    print(f"  Days SHORT (-1)                         : {mr_short:>4} ({mr_short/len(df)*100:.1f}%)")
    print(f"  Days FLAT  ( 0)                         : {mr_flat:>4} ({mr_flat/len(df)*100:.1f}%)")
    print(f"  Days NaN                                : {mr_nan:>4} ({mr_nan/len(df)*100:.1f}%)")
    print(f"  Trades                                  : {mr_trades}")
    print(f"  Return (gross)                          : {mr_return_gross:+.2%}")
    print(f"  Commission ({COMMISSION_PER_TRADE*100:.2f}%/trade)             : -{mr_commission:.2%}")
    print(f"  Return (net)                            : {mr_return_net:+.2%}")

    print(f"\n  📉 SMA CROSSOVER (Sprint 2.2) — để so sánh")
    print(f"  Days LONG                               : {sma_long_days:>4} ({sma_long_days/len(df)*100:.1f}%)")
    print(f"  Days FLAT                               : {sma_flat:>4} ({sma_flat/len(df)*100:.1f}%)")
    print(f"  Trades                                  : {sma_trades}")
    print(f"  Return (gross)                          : {sma_return_gross:+.2%}")
    print(f"  Commission                              : -{sma_commission:.2%}")
    print(f"  Return (net)                            : {sma_return_net:+.2%}")

    print("\n" + "─" * 65)
    print("  📋 BẢNG XẾP HẠNG (theo Net Return)")
    print("─" * 65)
    ranking = sorted([
        ("Buy & Hold",       final_buy_hold,  0,           final_buy_hold),
        ("SMA Crossover",    sma_return_gross, sma_trades,  sma_return_net),
        ("Mean Reversion",   mr_return_gross,  mr_trades,   mr_return_net),
    ], key=lambda x: x[3], reverse=True)
    for rank, (name, gross, trades, net) in enumerate(ranking, 1):
        emoji = "🥇" if rank == 1 else ("🥈" if rank == 2 else "🥉")
        print(f"  {emoji}  {name:<20}  gross: {gross:>+8.2%}  net: {net:>+8.2%}  trades: {trades}")

    # ──────────────────────────────────────────────────────────────
    # ĐỊNH LƯỢNG SHORT vs LONG (Dimension 3 của dự đoán)
    # ──────────────────────────────────────────────────────────────
    print("\n" + "─" * 65)
    print("  🎯 PHÂN TÍCH SHORT vs LONG (Dimension 3)")
    print("─" * 65)
    if mr_long > mr_short:
        diff = mr_long - mr_short
        print(f"  LONG ({mr_long}) NHIỀU HƠN SHORT ({mr_short}) — chênh lệch {diff} ngày")
    elif mr_short > mr_long:
        diff = mr_short - mr_long
        print(f"  SHORT ({mr_short}) NHIỀU HƠN LONG ({mr_long}) — chênh lệch {diff} ngày")
    else:
        print(f"  LONG = SHORT = {mr_long}")

    # Trong các ngày active (không FLAT, không NaN), Z-score trung bình bao nhiêu?
    active_z = df_mr.loc[df_mr["signal"].abs() == 1, "zscore"]
    if len(active_z) > 0:
        print(f"  Z-score trung bình khi active: {active_z.mean():+.3f}")
        print(f"  Z-score median khi active   : {active_z.median():+.3f}")

    # ──────────────────────────────────────────────────────────────
    # SAVE OUTPUT
    # ──────────────────────────────────────────────────────────────
    out_dir = root / "results" / "backtest"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{TICKER}_meanrev_z_{MR_ENTRY}_{MR_EXIT}.parquet"
    df_mr.to_parquet(out_path)
    print(f"\n💾 Saved: {out_path.relative_to(root)}")

    # ──────────────────────────────────────────────────────────────
    # SAMPLE: các đoạn LONG và SHORT đầu tiên
    # ──────────────────────────────────────────────────────────────
    print("\n--- 3 đoạn SHORT đầu tiên (Z > +1.5) ---")
    short_samples = df_mr[df_mr["signal"] == -1].head(3)
    if len(short_samples) > 0:
        print(short_samples[["close", "sma_20", "std_20", "zscore", "signal"]].to_string())
    else:
        print("  (Không có ngày nào SHORT)")

    print("\n--- 3 đoạn LONG đầu tiên (Z < -1.5) ---")
    long_samples = df_mr[df_mr["signal"] == 1].head(3)
    if len(long_samples) > 0:
        print(long_samples[["close", "sma_20", "std_20", "zscore", "signal"]].to_string())
    else:
        print("  (Không có ngày nào LONG)")

    print("\n⚠️  Backtest chưa tính borrow cost + dividend liability → optimistic.\n")


if __name__ == "__main__":
    main()