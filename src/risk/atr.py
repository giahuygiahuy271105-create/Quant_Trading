"""
src/risk/atr.py — Average True Range (Sprint 3.5)

Vai trò: đo "nhịp thở bình thường" của tài sản, dùng làm đơn vị đo khoảng cách
cho stop-loss (thay vì % cố định, vốn mù volatility).

CÔNG THỨC (Specs Sprint 3.5, Bước 1 Theory):

    TR_t  = max( H_t - L_t ,  |H_t - C_{t-1}| ,  |L_t - C_{t-1}| )
    ATR_t = SMA(TR, N)                                  # method='sma' (canonical theo Specs)
    ATR_t = Wilder-smoothing(TR, N)                     # method='wilder' (đối chiếu TA-Lib)

CONVENTIONS (binding, kế thừa Module 1-3):
    - NaN (KHÔNG phải zero) cho mọi edge case / warm-up.
    - snake_case.
    - Không tự shift ở đây. Anti-look-ahead do CALLER chịu trách nhiệm:
      stops.py chỉ đọc ATR tại t-1 khi đặt stop cho vị thế mở tại t.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def compute_true_range(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
) -> pd.Series:
    """
    True Range — biên độ dao động THỰC của một bar, có tính tới gap qua đêm.

    MAPPING công thức <-> code:
        H_t - L_t            -> tr_high_low
        |H_t - C_{t-1}|      -> tr_high_prevclose
        |L_t - C_{t-1}|      -> tr_low_prevclose
        max(.,.,.)           -> .max(axis=1)

    Tại sao 3 vế? Vế 1 là biên độ trong ngày. Vế 2 & 3 bắt trường hợp GAP:
    nếu giá mở gap xuống sâu, biên độ thực tính từ close hôm trước mới đúng.

    Edge case:
        - Bar đầu tiên không có C_{t-1} -> TR = NaN (không dùng H-L để lấp,
          khác TA-Lib; xem docstring compute_atr).
    """
    prev_close = close.shift(1)

    tr_high_low = high - low                          # H_t - L_t
    tr_high_prevclose = (high - prev_close).abs()     # |H_t - C_{t-1}|
    tr_low_prevclose = (low - prev_close).abs()       # |L_t - C_{t-1}|

    true_range = pd.concat(
        [tr_high_low, tr_high_prevclose, tr_low_prevclose], axis=1
    ).max(axis=1)                                     # max(...)

    # Bar đầu: không có prev_close -> NaN theo convention (không lấp bằng H-L).
    true_range.iloc[0] = np.nan
    true_range.name = "true_range"
    return true_range


def compute_atr(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    n: int = 14,
    method: str = "sma",
) -> pd.Series:
    """
    ATR — trung bình của True Range trên N bar.

    MAPPING:
        ATR_t = SMA(TR, N)  -> true_range.rolling(n, min_periods=n).mean()
        Wilder recursion:
            ATR_n     = mean(TR_1..TR_n)                 -> seed
            ATR_t     = ATR_{t-1} + (TR_t - ATR_{t-1})/N -> vòng lặp recursive

    method:
        'sma'    — đúng Specs Sprint 3.5 (mặc định).
        'wilder' — smoothing gốc của Wilder, dùng để đối chiếu TA-Lib.
                   LƯU Ý: TA-Lib đặt TR[0] = H[0]-L[0], còn ta để NaN.
                   Do đó sai số nhỏ ở vài bar đầu là KỲ VỌNG, không phải bug.

    Edge case:
        - t < n            -> NaN (warm-up, min_periods=n).
        - n <= 0           -> ValueError.
        - toàn bộ TR NaN   -> ATR NaN (không crash).
    """
    if n <= 0:
        raise ValueError(f"n phải > 0, nhận n={n}")
    if method not in ("sma", "wilder"):
        raise ValueError(f"method phải là 'sma' hoặc 'wilder', nhận '{method}'")

    true_range = compute_true_range(high, low, close)

    if method == "sma":
        atr = true_range.rolling(window=n, min_periods=n).mean()
    else:
        atr = _wilder_smooth(true_range, n)

    atr.name = f"atr_{n}"
    return atr


def _wilder_smooth(true_range: pd.Series, n: int) -> pd.Series:
    """
    Wilder smoothing: ATR_t = ATR_{t-1} + (TR_t - ATR_{t-1}) / N
    Seed bằng SMA của N giá trị TR hợp lệ đầu tiên.
    """
    values = true_range.to_numpy(dtype=float)
    out = np.full_like(values, np.nan)

    valid_idx = np.flatnonzero(~np.isnan(values))
    if valid_idx.size < n:
        return pd.Series(out, index=true_range.index)

    seed_end = valid_idx[n - 1]                       # vị trí TR hợp lệ thứ N
    out[seed_end] = np.nanmean(values[: seed_end + 1])  # ATR_n = mean(TR_1..TR_n)

    for t in range(seed_end + 1, len(values)):
        tr_t = values[t]
        prev = out[t - 1]
        if np.isnan(tr_t) or np.isnan(prev):
            out[t] = prev
        else:
            out[t] = prev + (tr_t - prev) / n         # recursion Wilder

    return pd.Series(out, index=true_range.index)
