"""
src/features/momentum.py
========================
Sprint 2.2 — MOMENTUM: SMA Crossover Strategy

PURPOSE
-------
Tạo tín hiệu giao dịch dựa trên giả thuyết Momentum:
"Cái gì đang tăng (xu hướng ngắn vượt xu hướng dài) sẽ tăng tiếp."

SPECS (đã chốt với Architect ở Sprint 2.2):
- Lookback: SMA_short = 20, SMA_long = 50
- Signal type: State-based, Long-only (+1 / 0)
- Anti look-ahead: signal.shift(1) trước khi tính P/L
- Edge cases: NaN cho burn-in period; dấu `>` cho so sánh (không `>=`)

CÔNG THỨC TOÁN HỌC
------------------
SMA_N(t) = (P_t + P_{t-1} + ... + P_{t-N+1}) / N

Signal(t) = 1  nếu SMA_short(t) > SMA_long(t)
            0  nếu ngược lại
            NaN nếu chưa đủ data (t < SMA_long window)

Strategy Return(t) = Signal(t-1) × Daily Return(t)
                     ─────────┬─────────
                     ANTI LOOK-AHEAD: signal hôm qua quyết định P/L hôm nay
"""

from __future__ import annotations

import numpy as np
import pandas as pd


# ════════════════════════════════════════════════════════════════════
# CORE FUNCTIONS
# ════════════════════════════════════════════════════════════════════

def compute_sma(prices: pd.Series, window: int) -> pd.Series:
    """
    Tính Simple Moving Average với lookback window cho trước.

    Parameters
    ----------
    prices : pd.Series
        Chuỗi giá (mặc định là close price).
    window : int
        Lookback window (ví dụ 20, 50).

    Returns
    -------
    pd.Series
        SMA. Các giá trị đầu (chưa đủ window) sẽ là NaN.

    Notes
    -----
    Dùng min_periods=window để BẮT BUỘC đủ dữ liệu mới tính.
    Nếu để mặc định (min_periods=1), pandas sẽ tính SMA "partial"
    với ít quan sát hơn — đây là một dạng inconsistency cần tránh.
    """
    if window <= 0:
        raise ValueError(f"Window phải > 0, nhận được: {window}")

    # rolling(window).mean() = (P_t + P_{t-1} + ... + P_{t-N+1}) / N
    #   • window               tương ứng N
    #   • min_periods=window   bắt buộc đủ N quan sát, nếu không trả NaN
    return prices.rolling(window=window, min_periods=window).mean()


def sma_crossover_signal(
    df: pd.DataFrame,
    short_window: int = 20,
    long_window: int = 50,
    price_col: str = "close",
) -> pd.DataFrame:
    """
    Sinh tín hiệu Long-only state-based từ SMA Crossover.

    Parameters
    ----------
    df : pd.DataFrame
        Phải có cột `price_col` (mặc định 'close').
    short_window : int
        Lookback cho SMA ngắn (mặc định 20).
    long_window : int
        Lookback cho SMA dài (mặc định 50).
    price_col : str
        Tên cột giá. Mặc định 'close'.

    Returns
    -------
    pd.DataFrame
        Bản sao của df, thêm 3 cột:
            • sma_short  : SMA ngắn (NaN trong burn-in)
            • sma_long   : SMA dài  (NaN trong burn-in)
            • signal     : 1 (LONG) / 0 (FLAT) / NaN (chưa đủ data)
    """

    # ──────────────────────────────────────────────────────────────
    # GUARD CLAUSES
    # ──────────────────────────────────────────────────────────────
    if price_col not in df.columns:
        raise KeyError(
            f"Cột '{price_col}' không tồn tại. Có sẵn: {list(df.columns)}"
        )
    if short_window >= long_window:
        raise ValueError(
            f"short_window ({short_window}) phải < long_window ({long_window}). "
            "Nếu short ≥ long thì crossover concept không còn ý nghĩa."
        )
    if not df.index.is_monotonic_increasing:
        raise ValueError("Index phải sort tăng dần theo thời gian.")

    out = df.copy()
    prices = out[price_col]

    # ──────────────────────────────────────────────────────────────
    # TÍNH HAI ĐƯỜNG SMA
    # ──────────────────────────────────────────────────────────────
    out["sma_short"] = compute_sma(prices, short_window)
    out["sma_long"] = compute_sma(prices, long_window)

    # ──────────────────────────────────────────────────────────────
    # SINH SIGNAL — STATE-BASED, LONG-ONLY
    # ──────────────────────────────────────────────────────────────
    # Logic theo Specs:
    #   • SMA_short > SMA_long  → Signal = 1   (LONG)
    #   • SMA_short ≤ SMA_long  → Signal = 0   (FLAT)
    #   • Bất kỳ SMA nào là NaN → Signal = NaN (burn-in period)
    #
    # Edge case C đã chốt: dùng dấu `>` (KHÔNG `>=`).
    #   → Khi SMA_short == SMA_long, kết quả là False → signal = 0.
    #   → Đây là quy ước nhất quán: chỉ LONG khi short THỰC SỰ trên long.
    # ──────────────────────────────────────────────────────────────

    # Bước 1: so sánh raw → bool series (NaN propagate thành False trong pandas,
    #         nên ta xử lý NaN riêng ở bước 2)
    is_long = out["sma_short"] > out["sma_long"]

    # Bước 2: convert sang float để chứa được NaN cho burn-in period
    #         (bool series không chứa NaN, nhưng float64 thì có)
    signal = is_long.astype(float)

    # Bước 3: mask burn-in period thành NaN
    #         Khi 1 trong 2 SMA chưa tính được → signal phải là NaN
    burn_in_mask = out["sma_short"].isna() | out["sma_long"].isna()
    signal[burn_in_mask] = np.nan

    out["signal"] = signal

    return out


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
    
    Apply signal vào return để tính strategy return.

    ⚠️ CORE ANTI LOOK-AHEAD LOGIC:
    Strategy return(t) = Signal(t-1) × Return(t)

    Vì sao? Vì signal(t) chỉ biết được SAU khi đóng cửa ngày t (cần giá close
    để tính SMA). Do đó signal(t) chỉ có thể áp dụng cho giao dịch ngày t+1.

    Parameters
    ----------
    df : pd.DataFrame
        Phải có cột return và signal.
    return_col : str
        Cột return dùng để tính P/L. Mặc định 'simple_return' (theo
        convention Sprint 2.1: simple cho portfolio/P&L, log cho phân tích).
    signal_col : str
        Cột signal. Mặc định 'signal'.

    Returns
    -------
    pd.DataFrame
        Thêm 2 cột:
            • strategy_return  : Return của chiến lược mỗi ngày
            • cum_strategy     : Cộng dồn (1 + strategy_return).cumprod() - 1
                                 → "Nếu bỏ $1 vào ngày đầu, hôm nay có $X"
    """
    if return_col not in df.columns:
        raise KeyError(f"Thiếu cột '{return_col}'. Cần chạy compute_returns trước.")
    if signal_col not in df.columns:
        raise KeyError(f"Thiếu cột '{signal_col}'. Cần chạy sma_crossover_signal trước.")

    out = df.copy()

    # ──────────────────────────────────────────────────────────────
    # APPLY ANTI LOOK-AHEAD
    # ──────────────────────────────────────────────────────────────
    # signal.shift(1): dùng signal CỦA NGÀY HÔM QUA, không phải hôm nay.
    #   → Mapping công thức: Signal(t-1) × Return(t)
    #
    # Ví dụ trực quan:
    #   Ngày    Signal   Signal.shift(1)   Daily_Return   Strategy_Return
    #   t=1     1        NaN               2%             NaN  (chưa có signal trước)
    #   t=2     1        1                 -1%            -1% (LONG ngày qua, hôm nay giảm)
    #   t=3     0        1                 3%             3%  (vẫn còn LONG từ hôm qua)
    #   t=4     0        0                 1%             0%  (đã FLAT, không ăn return)
    # ──────────────────────────────────────────────────────────────
    out["strategy_return"] = out[signal_col].shift(1) * out[return_col]

    # ──────────────────────────────────────────────────────────────
    # CUMULATIVE RETURN
    # ──────────────────────────────────────────────────────────────
    # Công thức: (1 + r_1)(1 + r_2)...(1 + r_n) - 1
    # Đây là cách đúng để cộng dồn simple returns theo thời gian
    # (vì simple return CỘNG QUA TÀI SẢN, NHÂN QUA THỜI GIAN — đã thảo luận Sprint 2.1).
    #
    # fillna(0) cho riêng phép cumprod: nếu để NaN, cumprod sẽ NaN-poison
    # tất cả các giá trị sau đó. Ta coi ngày NaN = "đứng ngoài, return = 0".
    out["cum_strategy"] = (1 + out["strategy_return"].fillna(0)).cumprod() - 1

    return out


# ════════════════════════════════════════════════════════════════════
# DEMO BLOCK
# ════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    """
    Demo độc lập — sinh giá giả lập để verify logic không phụ thuộc Module 1.

    Trong thực tế, Architect sẽ chạy:
        from src.data.data_handler import DataHandler
        from src.features.returns import compute_returns
        from src.features.momentum import sma_crossover_signal, backtest_signal

        df = DataHandler().run_pipeline()        # OHLCV thuần
        df = compute_returns(df)                 # thêm returns
        df = sma_crossover_signal(df, 20, 50)    # thêm signal
        df = backtest_signal(df)                 # thêm strategy_return
    """

    # Import returns từ Sprint 2.1 (package-relative import)
    from .returns import compute_returns

    print("\n" + "█" * 60)
    print("  DEMO: Sprint 2.2 — SMA Crossover Momentum")
    print("█" * 60)

    # ── Sinh giá giả lập có TREND để demo momentum bắt được xu hướng ──
    np.random.seed(42)
    n_days = 500
    dates = pd.date_range("2023-01-01", periods=n_days, freq="B")

    # Tạo 3 giai đoạn: uptrend → sideways → downtrend
    # để thấy SMA Crossover phản ứng thế nào
    drift = np.concatenate([
        np.full(200, 0.0015),   # uptrend mạnh
        np.full(150, 0.0),      # sideways
        np.full(150, -0.0010),  # downtrend
    ])
    noise = np.random.normal(0, 0.015, size=n_days)
    daily_log_returns = drift + noise
    prices = 100.0 * np.exp(np.cumsum(daily_log_returns))

    df = pd.DataFrame({"close": prices}, index=dates)
    df.index.name = "date"

    # ── Pipeline đầy đủ: returns → signal → backtest ──
    df = compute_returns(df)
    df = sma_crossover_signal(df, short_window=20, long_window=50)
    df = backtest_signal(df)

    # ── Verify ngày đầu/cuối ──
    print("\n--- 3 dòng đầu tiên có signal hợp lệ (sau burn-in 50 ngày) ---")
    first_valid_idx = df["signal"].first_valid_index()
    print(df.loc[first_valid_idx:].head(3)[
        ["close", "sma_short", "sma_long", "signal"]
    ].to_string())

    print("\n--- 5 dòng cuối ---")
    print(df.tail(5)[
        ["close", "sma_short", "sma_long", "signal", "strategy_return", "cum_strategy"]
    ].to_string())

    # ── Đếm số sự kiện ──
    print("\n--- Phân bố Signal ---")
    print(df["signal"].value_counts(dropna=False).to_string())

    # ── Đếm số lần crossover (chuyển trạng thái) ──
    state_changes = df["signal"].diff().abs()
    n_crossovers = int((state_changes > 0).sum())
    print(f"\n--- Số lần đổi trạng thái (crossover events): {n_crossovers}")

    # ── So sánh Buy & Hold vs SMA Crossover ──
    buy_hold_cum = (1 + df["simple_return"].fillna(0)).cumprod() - 1
    final_buy_hold = buy_hold_cum.iloc[-1]
    final_strategy = df["cum_strategy"].iloc[-1]

    print("\n" + "─" * 60)
    print("  KẾT QUẢ BACKTEST (toy data, 500 ngày)")
    print("─" * 60)
    print(f"  Buy & Hold     : {final_buy_hold:+.2%}")
    print(f"  SMA Crossover  : {final_strategy:+.2%}")
    print(f"  Số ngày LONG   : {int((df['signal'] == 1).sum())} / {len(df)}")
    print(f"  Số ngày FLAT   : {int((df['signal'] == 0).sum())} / {len(df)}")
    print(f"  Số ngày NaN    : {int(df['signal'].isna().sum())} / {len(df)}")
    print("─" * 60)
    print("\n⚠️  LƯU Ý: Đây là toy data có drift được thiết kế sẵn.")
    print("    KHÔNG kết luận chiến lược hiệu quả từ kết quả này.")
    print("    Backtest thực sẽ chạy ở Module 3 với dữ liệu thật + metrics đầy đủ.")
    print("\n✅ Sprint 2.2 demo hoàn tất.\n")