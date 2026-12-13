"""
src/features/returns.py
========================
Sprint 2.1 — Foundations: Returns, Log Returns & Stationarity

PURPOSE
-------
Chuyển hóa raw price thành "ngôn ngữ chung" của Quant: returns.
Đây là module nền móng cho toàn bộ Module 2 (Alpha Generation) và Module 3 (Backtest).

CONVENTION (đã thống nhất với Architect ở Sprint 2.1):
- simple_return → primary unit cho portfolio aggregation (Module 3+) & báo cáo P/L
- log_return    → primary unit cho phân tích chuỗi thời gian (Module 2: alpha, signal)

CÔNG THỨC TOÁN HỌC
------------------
Simple Return:  R_t = (P_t / P_{t-1}) - 1
Log Return:     r_t = ln(P_t / P_{t-1}) = ln(P_t) - ln(P_{t-1})

Trong đó:
    P_t     = giá close tại thời điểm t
    P_{t-1} = giá close tại thời điểm liền trước
"""

from __future__ import annotations

import numpy as np
import pandas as pd


# ════════════════════════════════════════════════════════════════════
# CORE FUNCTION
# ════════════════════════════════════════════════════════════════════

def compute_returns(
    df: pd.DataFrame,
    price_col: str = "close",
) -> pd.DataFrame:
    """
    Bổ sung 2 cột `simple_return` và `log_return` vào DataFrame.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame phải có cột giá (mặc định là 'close'), index là DatetimeIndex
        đã được sort tăng dần theo thời gian.
    price_col : str
        Tên cột giá dùng để tính returns. Mặc định 'close'.

    Returns
    -------
    pd.DataFrame
        Bản sao của df, có thêm 2 cột: 'simple_return', 'log_return'.
        Row đầu tiên sẽ có giá trị NaN ở 2 cột này (không có P_{t-1}).
    """

    # ──────────────────────────────────────────────────────────────
    # GUARD CLAUSES — bảo vệ pipeline khỏi input lỗi
    # ──────────────────────────────────────────────────────────────
    if price_col not in df.columns:
        raise KeyError(
            f"Cột '{price_col}' không tồn tại. Có sẵn: {list(df.columns)}"
        )

    if not df.index.is_monotonic_increasing:
        raise ValueError(
            "Index phải sort tăng dần theo thời gian. "
            "Gọi df.sort_index() trước khi tính returns."
        )

    # Copy để không mutate input — best practice cho data pipeline
    out = df.copy()
    prices = out[price_col]

    # ──────────────────────────────────────────────────────────────
    # EDGE CASE — giá <= 0 hoặc NaN
    # ──────────────────────────────────────────────────────────────
    # Lý do: log(0) = -inf, log(âm) = NaN. Giá bằng 0 trong stock data
    # gần như luôn là lỗi nguồn dữ liệu (suspended, delisted, bad tick).
    # Ta convert chúng thành NaN để mọi tính toán phía sau tự propagate NaN
    # (an toàn hơn là tạo ra -inf và làm hỏng các phép thống kê sau này).
    prices_clean = prices.where(prices > 0, np.nan)

    # ──────────────────────────────────────────────────────────────
    # SIMPLE RETURN
    # Công thức: R_t = (P_t / P_{t-1}) - 1
    # ──────────────────────────────────────────────────────────────
    # pct_change() = (P_t - P_{t-1}) / P_{t-1} = (P_t / P_{t-1}) - 1
    # Tự động trả NaN ở row đầu tiên (không có P_{t-1}).
    out["simple_return"] = prices_clean.pct_change(fill_method=None)

    # ──────────────────────────────────────────────────────────────
    # LOG RETURN
    # Công thức: r_t = ln(P_t / P_{t-1})
    # ──────────────────────────────────────────────────────────────
    # np.log(prices / prices.shift(1)) = ln(P_t / P_{t-1})
    #   • prices         tương ứng P_t
    #   • prices.shift(1) tương ứng P_{t-1}
    #   • np.log          là logarit tự nhiên (ln)
    # Row đầu shift(1) là NaN → log(NaN) = NaN → đúng như kỳ vọng.
    out["log_return"] = np.log(prices_clean / prices_clean.shift(1))

    return out


# ════════════════════════════════════════════════════════════════════
# STATIONARITY VERIFICATION (giáo dục — verify lại lý thuyết)
# ════════════════════════════════════════════════════════════════════

def verify_stationarity(
    series: pd.Series,
    name: str = "series",
    alpha: float = 0.05,
) -> dict:
    """
    Chạy Augmented Dickey-Fuller (ADF) test để kiểm tra stationarity.

    Lý thuyết:
        H0 (null): chuỗi có unit root → KHÔNG stationary
        H1 (alt) : chuỗi stationary
        Nếu p-value < alpha → bác bỏ H0 → kết luận stationary.

    Mục đích trong Sprint 2.1:
        Verify trực quan lý thuyết — raw price KHÔNG stationary,
        nhưng returns thì stationary. Đây là lý do ta phải biến đổi
        giá thành returns trước khi áp dụng bất kỳ công thức thống kê nào.

    Parameters
    ----------
    series : pd.Series
        Chuỗi cần test (giá hoặc returns).
    name : str
        Tên để in trong report.
    alpha : float
        Ngưỡng ý nghĩa, mặc định 0.05 (5%).

    Returns
    -------
    dict
        Kết quả test: adf_stat, p_value, is_stationary, n_obs.
    """
    # Import cục bộ — chỉ cần khi verify, không bắt buộc dependency cho core
    from statsmodels.tsa.stattools import adfuller

    # Bỏ NaN — adfuller không xử lý được NaN
    clean = series.dropna()

    if len(clean) < 20:
        raise ValueError(
            f"Quá ít observations ({len(clean)}) để chạy ADF test. Cần ≥ 20."
        )

    # adfuller trả về tuple: (adf_stat, p_value, used_lag, n_obs, critical_values, icbest)
    adf_stat, p_value, _, n_obs, crit_values, _ = adfuller(clean, autolag="AIC")

    is_stationary = p_value < alpha

    print(f"\n{'═' * 60}")
    print(f"ADF Test — {name}")
    print(f"{'─' * 60}")
    print(f"  ADF Statistic   : {adf_stat:>10.4f}")
    print(f"  p-value         : {p_value:>10.4f}")
    print(f"  # Observations  : {n_obs:>10d}")
    print(f"  Critical Values :")
    for level, cv in crit_values.items():
        print(f"      {level:>3}          : {cv:>10.4f}")
    verdict = "✅ STATIONARY" if is_stationary else "❌ NON-STATIONARY"
    print(f"  Kết luận        : {verdict}  (α = {alpha})")
    print(f"{'═' * 60}")

    return {
        "name": name,
        "adf_stat": adf_stat,
        "p_value": p_value,
        "is_stationary": is_stationary,
        "n_obs": n_obs,
    }


# ════════════════════════════════════════════════════════════════════
# DEMO — chạy như script: python returns.py
# ════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    """
    Demo block cho Architect verify trực quan.
    Sinh giá AAPL giả lập (geometric Brownian motion) để demo độc lập,
    không phụ thuộc vào pipeline Module 1.

    Trong thực tế, Architect sẽ thay block này bằng:
        df = pd.read_parquet("data/processed/AAPL.parquet")
        df = compute_returns(df)
        df.to_parquet("data/processed/AAPL.parquet")
    """

    print("\n" + "█" * 60)
    print("  DEMO: Sprint 2.1 — Returns Computation")
    print("█" * 60)

    # ── Sinh giá giả lập (GBM) — chỉ để demo ──
    np.random.seed(42)
    n_days = 500
    dates = pd.date_range("2023-01-01", periods=n_days, freq="B")  # business days
    # GBM: P_t = P_{t-1} * exp(drift + vol*Z), Z ~ N(0,1)
    daily_returns_true = np.random.normal(loc=0.0005, scale=0.015, size=n_days)
    prices = 150.0 * np.exp(np.cumsum(daily_returns_true))

    df = pd.DataFrame({"close": prices}, index=dates)
    df.index.name = "date"

    # ── Tính returns ──
    df_with_returns = compute_returns(df)

    # ── In 5 dòng đầu để Architect thẩm định trực quan ──
    print("\n--- 5 dòng đầu (chú ý row đầu tiên: returns = NaN) ---")
    print(df_with_returns.head().to_string())

    print("\n--- Thống kê mô tả ---")
    print(df_with_returns[["simple_return", "log_return"]].describe().to_string())

    # ── So sánh simple vs log return ──
    # Lý thuyết: với return nhỏ, log ≈ simple. Sai số tăng khi return lớn.
    diff = (df_with_returns["simple_return"] - df_with_returns["log_return"]).abs()
    print(f"\n--- Sai số |simple - log| ---")
    print(f"  Mean : {diff.mean():.6f}")
    print(f"  Max  : {diff.max():.6f}")
    print(f"  → Sai số nhỏ vì daily returns ~ 1-2% (trong vùng xấp xỉ)")

    # ── ADF test: verify lý thuyết stationarity ──
    print("\n\n" + "█" * 60)
    print("  STATIONARITY CHECK — verify lý thuyết")
    print("█" * 60)
    print("\nLý thuyết dự đoán:")
    print("  • Raw price       → NON-stationary (giá đi lang thang, không quay về mean)")
    print("  • Log return      → STATIONARY     (dao động quanh mean cố định)")
    print("  • Simple return   → STATIONARY     (tương tự log return)")

    verify_stationarity(df_with_returns["close"], name="Raw Price (close)")
    verify_stationarity(df_with_returns["simple_return"], name="Simple Return")
    verify_stationarity(df_with_returns["log_return"], name="Log Return")

    print("\n✅ Sprint 2.1 demo hoàn tất.")
    print("   Architect có thể tích hợp compute_returns() vào pipeline Module 1.\n")
