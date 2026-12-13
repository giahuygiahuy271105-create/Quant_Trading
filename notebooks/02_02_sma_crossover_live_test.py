"""
notebooks/02_02_sma_crossover_live_test.py
==========================================
Sprint 2.2 — Live Test on Real Data (ORCL)

Mục đích: Verify SMA Crossover (20, 50) trên dữ liệu ORCL thật từ Module 1.
Output: So sánh Buy & Hold vs SMA Crossover + ước tính ảnh hưởng phí giao dịch.

Cách chạy (từ project root <project-root>):
    python -m notebooks.02_02_sma_crossover_live_test

Yêu cầu trước khi chạy:
    1. Đã chạy DataHandler.run_pipeline() → có processed/ORCL_processed.parquet
    2. compute_returns() và sma_crossover_signal() đã sẵn sàng trong src/features/
"""

from pathlib import Path
import pandas as pd

from src.features.returns import compute_returns
from src.features.momentum import sma_crossover_signal, backtest_signal


# ════════════════════════════════════════════════════════════════════
# CONFIG
# ════════════════════════════════════════════════════════════════════

TICKER = "ORCL"
SHORT_WINDOW = 20
LONG_WINDOW = 50
COMMISSION_PER_TRADE = 0.001   # 0.1% mỗi lệnh — giả định retail US broker


def main():
    print("\n" + "█" * 60)
    print(f"  LIVE TEST: SMA Crossover ({SHORT_WINDOW}, {LONG_WINDOW}) — {TICKER}")
    print("█" * 60)

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 1: Load processed data (OHLCV thuần từ Module 1)
    # ──────────────────────────────────────────────────────────────
    root = Path(__file__).resolve().parent.parent
    processed_path = root / "data" / "processed" / f"{TICKER}_processed.parquet"

    if not processed_path.exists():
        raise FileNotFoundError(
            f"Không tìm thấy {processed_path}. "
            f"Hãy chạy DataHandler.run_pipeline() trước."
        )

    df = pd.read_parquet(processed_path)
    print(f"\n[1] Loaded {len(df)} ngày từ {processed_path.name}")
    print(f"    Range: {df.index[0].date()} → {df.index[-1].date()}")
    print(f"    Cột   : {list(df.columns)}")

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 2: Compute returns (Sprint 2.1)
    # ──────────────────────────────────────────────────────────────
    df = compute_returns(df)
    print(f"\n[2] Tính returns xong. Cột mới: simple_return, log_return")

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 3: Compute signal (Sprint 2.2)
    # ──────────────────────────────────────────────────────────────
    df = sma_crossover_signal(df, short_window=SHORT_WINDOW, long_window=LONG_WINDOW)
    print(f"\n[3] Tính signal xong. Cột mới: sma_short, sma_long, signal")

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 4: Backtest (anti look-ahead)
    # ──────────────────────────────────────────────────────────────
    df = backtest_signal(df)
    print(f"\n[4] Backtest xong. Cột mới: strategy_return, cum_strategy")

    # ──────────────────────────────────────────────────────────────
    # KẾT QUẢ
    # ──────────────────────────────────────────────────────────────
    # Buy & Hold cumulative return
    buy_hold_cum = (1 + df["simple_return"].fillna(0)).cumprod() - 1
    final_buy_hold = buy_hold_cum.iloc[-1]
    final_strategy = df["cum_strategy"].iloc[-1]

    # Đếm crossover events
    state_changes = df["signal"].diff().abs()
    n_crossovers = int((state_changes > 0).sum())

    # Tính phí giao dịch ước tính
    total_commission = n_crossovers * COMMISSION_PER_TRADE
    strategy_after_fees = final_strategy - total_commission

    # Phân bố trạng thái
    n_long = int((df["signal"] == 1).sum())
    n_flat = int((df["signal"] == 0).sum())
    n_nan = int(df["signal"].isna().sum())

    print("\n" + "═" * 60)
    print(f"  KẾT QUẢ — {TICKER} | SMA({SHORT_WINDOW}, {LONG_WINDOW})")
    print("═" * 60)
    print(f"  Total days        : {len(df)}")
    print(f"  Days LONG         : {n_long}  ({n_long/len(df)*100:.1f}%)")
    print(f"  Days FLAT         : {n_flat}  ({n_flat/len(df)*100:.1f}%)")
    print(f"  Days NaN (burn-in): {n_nan}   ({n_nan/len(df)*100:.1f}%)")
    print()
    print(f"  Crossover events  : {n_crossovers}")
    print()
    print("─" * 60)
    print(f"  Buy & Hold return            : {final_buy_hold:+.2%}")
    print(f"  SMA Crossover return (gross) : {final_strategy:+.2%}")
    print(f"  Total commission ({COMMISSION_PER_TRADE*100:.2f}%/trade) : -{total_commission:.2%}")
    print(f"  SMA Crossover return (net)   : {strategy_after_fees:+.2%}")
    print("─" * 60)

    # ──────────────────────────────────────────────────────────────
    # PHÂN TÍCH SƠ BỘ
    # ──────────────────────────────────────────────────────────────
    print("\n--- Phân tích sơ bộ ---")
    if final_strategy > final_buy_hold:
        diff = final_strategy - final_buy_hold
        print(f"  ✅ SMA Crossover vượt Buy & Hold {diff:+.2%} (gross)")
    else:
        diff = final_buy_hold - final_strategy
        print(f"  ❌ SMA Crossover thua Buy & Hold {diff:.2%} (gross)")

    if strategy_after_fees < 0:
        print(f"  ⚠️  Net return ÂM sau phí — chiến lược không bền vững")
    elif strategy_after_fees < final_buy_hold:
        print(f"  ⚠️  Net return vẫn thua Buy & Hold — phải xem lại tham số")

    # ──────────────────────────────────────────────────────────────
    # SAVE OUTPUT cho phân tích thêm
    # ──────────────────────────────────────────────────────────────
    out_dir = root / "results" / "backtest"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{TICKER}_sma_{SHORT_WINDOW}_{LONG_WINDOW}.parquet"
    df.to_parquet(out_path)
    print(f"\n💾 Saved full backtest data → {out_path.relative_to(root)}")

    # ──────────────────────────────────────────────────────────────
    # TAIL preview
    # ──────────────────────────────────────────────────────────────
    print("\n--- 5 dòng cuối (cho Architect verify) ---")
    cols = ["close", "sma_short", "sma_long", "signal", "strategy_return", "cum_strategy"]
    print(df[cols].tail(5).to_string())


if __name__ == "__main__":
    main()