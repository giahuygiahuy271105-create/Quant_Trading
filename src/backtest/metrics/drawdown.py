"""src/backtest/metrics/drawdown.py — Ulcer/Martin/TIM/cagr_per_exposure (hình dạng hố)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ._core import (
    MIN_TIM_FLOOR, COL_EQUITY, COL_DRAWDOWN, COL_POSITION,
    _validate_input, _compute_cagr,
)


def compute_ulcer_index(drawdown: pd.Series) -> float:
    """
    UI = sqrt( mean( (100 × d_t)^2 ) )

    MAPPING:
        100 × d_t   -> dd_pct   (đổi sang đơn vị %)
        (.)^2       -> dd_pct ** 2      (phạt hố sâu NẶNG hơn tuyến tính)
        mean(...)   -> .mean()          (cộng dồn trên TOÀN BỘ thời gian
                                         -> hố kéo dài bị phạt thêm)
        sqrt(...)   -> np.sqrt

    Diễn giải: UI = 5 nghĩa là trung bình bình phương, ta ở dưới đỉnh cũ ~5%.
    Càng nhỏ càng tốt. UI = 0 -> equity chưa bao giờ rời đỉnh.
    """
    dd = drawdown.dropna()
    if len(dd) == 0:
        return np.nan
    return float(np.sqrt(((100.0 * dd) ** 2).mean()))


def compute_time_in_market(position: pd.Series) -> float:
    """TIM = (số bar position ≠ 0) / tổng số bar. NaN coi là FLAT."""
    if len(position) == 0:
        return np.nan
    return float((position.fillna(0.0) != 0).sum() / len(position))


def compute_drawdown_shape_metrics(
    backtest_result: pd.DataFrame,
) -> pd.Series:
    """
    4 metrics bổ sung Sprint 3.5. KHÔNG trùng lặp compute_metrics():
    cagr và max_drawdown đã có ở đó, ở đây chỉ dùng làm đầu vào.

    Returns
    -------
    pd.Series: ulcer_index, martin_ratio, time_in_market, cagr_per_exposure

    Notes
    -----
    NaN over zero (convention Module 3):
        - UI = 0 (không có drawdown)  -> martin_ratio = NaN
        - TIM = 0 (không bao giờ vào lệnh) -> cagr_per_exposure = NaN
        - thiếu cột 'position'        -> TIM và cagr_per_exposure = NaN
    """
    _validate_input(backtest_result)

    cagr = _compute_cagr(backtest_result[COL_EQUITY], backtest_result.index)
    ulcer_index = compute_ulcer_index(backtest_result[COL_DRAWDOWN])

    # martin_ratio = (100 × cagr) / UI  — nhân 100 để cùng đơn vị % với UI
    if not np.isfinite(ulcer_index) or ulcer_index == 0 or not np.isfinite(cagr):
        martin_ratio = np.nan
    else:
        martin_ratio = 100.0 * cagr / ulcer_index

    if COL_POSITION in backtest_result.columns:
        time_in_market = compute_time_in_market(backtest_result[COL_POSITION])
    else:
        time_in_market = np.nan

    # Q2 (Sprint 3.2b): TIM floor. cagr_per_exposure nổ khi TIM -> 0 (mẫu số nhỏ).
    # RSI_longonly TIM=3% khiến CAGR bị nhân 33 lần. Chặn: TIM < MIN_TIM_FLOOR -> NaN
    # RIÊNG cho cagr_per_exposure; các metric khác vẫn tính + gắn cờ low_sample.
    low_sample = bool(np.isfinite(time_in_market) and time_in_market < MIN_TIM_FLOOR)

    if (
        np.isfinite(cagr)
        and np.isfinite(time_in_market)
        and time_in_market >= MIN_TIM_FLOOR      # <-- đổi từ > 0 thành >= floor
    ):
        cagr_per_exposure = cagr / time_in_market
    else:
        cagr_per_exposure = np.nan               # TIM quá nhỏ -> không đáng tin

    return pd.Series({
        "ulcer_index": ulcer_index,
        "martin_ratio": martin_ratio,
        "time_in_market": time_in_market,
        "cagr_per_exposure": cagr_per_exposure,
        "low_sample": low_sample,
    })


# ════════════════════════════════════════════════════════════════════
# SPRINT 3.2b — ORTHOGONAL METRICS
# ════════════════════════════════════════════════════════════════════
#
# Sharpe chỉ nhìn moment 1-2 (mean, variance). Nhóm hàm dưới đo những chiều
# TRỰC GIAO mà Sharpe mù:
#   distribution : moment 3-4 (skewness = hướng lệch, kurtosis = độ dày đuôi)
#   tail         : VaR/CVaR/mVaR (đuôi trái = thảm hoạ sâu bao nhiêu)
#   orthogonality: ma trận tương quan giữa các metric (meta-metric)
#
# THỨ TỰ PHỤ THUỘC (quan trọng): mVaR Cornish-Fisher CẦN skewness & kurtosis,
# nên distribution phải tính TRƯỚC tail.
