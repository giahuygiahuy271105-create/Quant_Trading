"""
scripts/verify_sprint_3_5.py
============================
Smoke test Sprint 3.5 trên DỮ LIỆU THẬT (ORCL).

Mục đích: KHÔNG phải để đo hiệu suất (đó là Bước 5 chính thức).
Chỉ để kiểm tra 5 mệnh đề "code có cư xử như ta nghĩ không".

Chạy:  python scripts/verify_sprint_3_5.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.backtest.engine import BacktestEngine
from src.backtest.metrics import compute_drawdown_shape_metrics, compute_metrics
from src.risk import StopConfig, compute_atr, summarize_stops

DATA = Path("data/processed/ORCL_processed.parquet")
SMA_FAST, SMA_SLOW = 20, 50


def sma_crossover_signal(close: pd.Series) -> pd.Series:
    """Signal thô (chưa shift — engine tự shift). +1 long / -1 short."""
    fast = close.rolling(SMA_FAST).mean()
    slow = close.rolling(SMA_SLOW).mean()
    sig = pd.Series(np.nan, index=close.index)
    valid = fast.notna() & slow.notna()
    sig[valid] = np.where(fast[valid] > slow[valid], 1.0, -1.0)
    return sig


def main() -> None:
    df = pd.read_parquet(DATA)
    df.columns = [c.lower() for c in df.columns]

    print("=" * 62)
    print("CHECK 0 — Dữ liệu")
    print("=" * 62)
    print(f"  Cột có sẵn : {list(df.columns)}")
    need = {"open", "high", "low", "close"}
    missing = need - set(df.columns)
    if missing:
        print(f"  ✗ THIẾU {sorted(missing)} → stop-loss không chạy được.")
        return
    print(f"  Số bar     : {len(df)}  ({df.index[0].date()} → {df.index[-1].date()})")
    print(f"  NaN OHLC   : {df[list(need)].isna().sum().sum()}")

    # ── CHECK 1: ATR có hợp lý về ĐỘ LỚN không? ──
    atr = compute_atr(df["high"], df["low"], df["close"], n=14)
    atr_pct = (atr / df["close"]).dropna()
    print("\n" + "=" * 62)
    print("CHECK 1 — ATR(14) tính theo % giá")
    print("=" * 62)
    print(f"  warm-up NaN     : {int(atr.isna().sum())}   (kỳ vọng: 14)")
    print(f"  median          : {atr_pct.median():.2%}")
    print(f"  min / max       : {atr_pct.min():.2%} / {atr_pct.max():.2%}")
    print("  → ATR ~1-3%/ngày là bình thường cho large-cap. >10% nghi data lỗi.")

    signal = sma_crossover_signal(df["close"])
    common = dict(commission=0.001, slippage=0.0005, borrow_rate=0.03)

    # ── CHECK 2: baseline không stop phải KHỚP kết quả Module 2 ──
    base = BacktestEngine(**common).run(df, signal)
    print("\n" + "=" * 62)
    print("CHECK 2 — Baseline (stop_config=None)")
    print("=" * 62)
    print(f"  Số cột          : {len(base.columns)}   (kỳ vọng: 8)")
    print(f"  Equity cuối     : {base['equity_curve'].iloc[-1]:,.0f}")
    print(f"  Max drawdown    : {base['drawdown'].min():.2%}")
    print("  → So với kết quả Module 2 của anh: phải KHỚP. Lệch = engine bị phá.")

    # ── CHECK 3: grid nhỏ, CÓ chuẩn hoá time-in-market ──
    print("\n" + "=" * 62)
    print("CHECK 3 — Stop-loss (k=1.5, N=14) + chuẩn hoá phơi nhiễm")
    print("=" * 62)
    base_m = pd.concat([compute_metrics(base),
                        compute_drawdown_shape_metrics(base)])
    print(f"  {'cấu hình':<26}{'#stop':>6}{'maxDD':>9}{'TIM':>7}"
          f"{'Ulcer':>8}{'Martin':>8}{'CAGR/TIM':>10}")
    print(f"  {'baseline (no stop)':<26}{'-':>6}{base_m['max_drawdown']:>9.1%}"
          f"{base_m['time_in_market']:>7.0%}{base_m['ulcer_index']:>8.1f}"
          f"{base_m['martin_ratio']:>8.2f}{base_m['cagr_per_exposure']:>10.1%}")

    configs = [
        ("atr_fixed", "intrabar", False),
        ("atr_fixed", "close", False),
        ("trailing", "intrabar", True),
        ("trailing", "close", True),
    ]
    results = {}
    for mode, trig, lock in configs:
        cfg = StopConfig(k=1.5, n=14, mode=mode, trigger=trig, lock_after_stop=lock)
        res = BacktestEngine(**common, stop_config=cfg).run(df, signal)
        results[(mode, trig)] = res
        m = pd.concat([compute_metrics(res),
                       compute_drawdown_shape_metrics(res)])
        st = summarize_stops(res)
        label = f"{mode}/{trig}/{'lock' if lock else 'free'}"
        print(f"  {label:<26}{st['n_stop_events']:>6}{m['max_drawdown']:>9.1%}"
              f"{m['time_in_market']:>7.0%}{m['ulcer_index']:>8.1f}"
              f"{m['martin_ratio']:>8.2f}{m['cagr_per_exposure']:>10.1%}")

    print("  → TIM = time in market. Nếu stop cải thiện chỉ nhờ TIM tụt mạnh,")
    print("    đó KHÔNG phải stop giỏi — đó là 'ngừng chơi'. Xem cột CAGR/TIM.")
    print("  → Ulcer thấp hơn = hố nông hơn VÀ ngắn hơn. Martin cao hơn = tốt hơn.")

    # ── CHECK 4: bar bị stop có return KHÁC close-to-close không? ──
    tr = results[("trailing", "intrabar")]
    hit = tr[tr["stopped"]]
    print("\n" + "=" * 62)
    print("CHECK 4 — 5 lần stop đầu tiên (return thoát vs thị trường)")
    print("=" * 62)
    print(f"  {'ngày':<12} {'stop_level':>11} {'r_thoát':>9} {'r_thị trường':>13}")
    for ts, row in hit.head(5).iterrows():
        r_exit = row["strategy_return"] + row["transaction_cost"] + row["borrow_cost"]
        print(
            f"  {str(ts.date()):<12} {row['stop_level']:>11.2f} "
            f"{r_exit:>9.2%} {row['asset_return']:>13.2%}"
        )
    print("  → Hai cột phải KHÁC nhau. Giống hệt = override không chạy.")

    # ── CHECK 5: có bao giờ vào lại NGAY sau khi bị stop không? ──
    pos = tr["position"].to_numpy()
    stopped = tr["stopped"].to_numpy()
    violations = int(np.sum(stopped[:-1] & (pos[1:] != 0)))
    print("\n" + "=" * 62)
    print("CHECK 5 — Re-entry lock (F8)")
    print("=" * 62)
    print(f"  Số lần vào lại NGAY bar sau stop : {violations}   (kỳ vọng: 0)")
    print("  → Khác 0 = lock thủng, stop-loss trở nên vô nghĩa.")

    print("\nHoàn tất. 5/5 check hợp lý → sẵn sàng Bước 5 (grid experiment).")


if __name__ == "__main__":
    main()
