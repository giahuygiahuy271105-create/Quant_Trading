"""src/backtest/metrics/ratios.py — Sharpe/Sortino/Calmar (moment 1-2: thân)."""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from ._core import (
    DEFAULT_RISK_FREE_RATE, DEFAULT_ANNUALIZATION, MIN_DATA_POINTS,
    COL_STRATEGY_RETURN, COL_EQUITY, COL_DRAWDOWN,
    _validate_input, _compute_cagr,
)


def compute_metrics(
    backtest_result: pd.DataFrame,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
    annualization_factor: int = DEFAULT_ANNUALIZATION,
) -> pd.Series:
    """
    Tính 6 core metrics từ 1 backtest result (output của BacktestEngine).

    Parameters
    ----------
    backtest_result : pd.DataFrame
        Output của BacktestEngine.run(). Phải có các cột:
        'strategy_return', 'equity_curve', 'drawdown'.
        Index = DatetimeIndex.
    risk_free_rate : float
        Annual risk-free rate. Default 0.0 (Specs Q2).
    annualization_factor : int
        Số period trong 1 năm. Default 252 (daily, Specs Q3).

    Returns
    -------
    pd.Series với 7 metrics (index = tên metric đầy đủ):
        total_return, cagr, annual_volatility, max_drawdown,
        sharpe_ratio, sortino_ratio, calmar_ratio

    Notes
    -----
    NaN handling (Specs Q4 + convention Module 2 "NaN over zero"):
        - annual_vol = 0 → sharpe = NaN
        - no downside returns → sortino = NaN
        - max_drawdown = 0 → calmar = NaN
    """
    # ────────────────────────────────────────────────────────────────
    # STAGE 1: VALIDATE INPUT
    # ────────────────────────────────────────────────────────────────
    _validate_input(backtest_result)

    strategy_return = backtest_result[COL_STRATEGY_RETURN]
    equity = backtest_result[COL_EQUITY]
    drawdown = backtest_result[COL_DRAWDOWN]

    # Drop NaN cho các phép tính statistical (burn-in period)
    returns_valid = strategy_return.dropna()

    # Warning nếu quá ít data (Risk 3)
    if len(returns_valid) < MIN_DATA_POINTS:
        warnings.warn(
            f"Chỉ có {len(returns_valid)} valid data points "
            f"(< {MIN_DATA_POINTS}). Metrics có thể không đáng tin về mặt "
            "statistical. Cân nhắc period dài hơn.",
            UserWarning,
            stacklevel=2,
        )

    # ────────────────────────────────────────────────────────────────
    # STAGE 2: TOTAL RETURN
    # ────────────────────────────────────────────────────────────────
    # total_return = E_last / E_first - 1
    #   equity[0] = initial_capital (từ engine)
    total_return = equity.iloc[-1] / equity.iloc[0] - 1.0

    # ────────────────────────────────────────────────────────────────
    # STAGE 3: CAGR (calendar-based years — Challenge Q1 Option C)
    # ────────────────────────────────────────────────────────────────
    # years = (date_last - date_first).days / 365.25
    #   365.25 để account cho leap years
    cagr = _compute_cagr(equity, backtest_result.index)

    # ────────────────────────────────────────────────────────────────
    # STAGE 4: ANNUALIZED VOLATILITY
    # ────────────────────────────────────────────────────────────────
    # annual_vol = std(daily_returns) × √252
    #   ddof=1: sample std (chia N-1), consistent với pandas default
    #   √252: square root of time rule (variance additivity)
    daily_vol = returns_valid.std(ddof=1)
    annual_volatility = daily_vol * np.sqrt(annualization_factor)

    # ────────────────────────────────────────────────────────────────
    # STAGE 5: MAX DRAWDOWN (re-expose từ engine)
    # ────────────────────────────────────────────────────────────────
    # max_drawdown = min(drawdown series)   (≤ 0)
    max_drawdown = drawdown.min()

    # ────────────────────────────────────────────────────────────────
    # STAGE 6: DOWNSIDE DEVIATION (cho Sortino)
    # ────────────────────────────────────────────────────────────────
    # downside_dev = std(returns | returns < 0) × √252
    #   Threshold = 0 (Specs Q4): chỉ tính returns âm
    downside_returns = returns_valid[returns_valid < 0]

    if len(downside_returns) == 0:
        # No downside → Sortino undefined (Specs Q4)
        downside_deviation = np.nan
    else:
        downside_deviation = downside_returns.std(ddof=1) * np.sqrt(annualization_factor)

    # ────────────────────────────────────────────────────────────────
    # STAGE 7: RISK-ADJUSTED RATIOS
    # ────────────────────────────────────────────────────────────────
    # Sharpe = (cagr - r_f) / annual_vol
    #   annual_vol = 0 → NaN (NaN over zero)
    if annual_volatility == 0 or np.isnan(annual_volatility):
        sharpe_ratio = np.nan
    else:
        sharpe_ratio = (cagr - risk_free_rate) / annual_volatility

    # Sortino = (cagr - r_f) / downside_dev
    #   downside_dev NaN (no downside) → Sortino NaN
    if np.isnan(downside_deviation) or downside_deviation == 0:
        sortino_ratio = np.nan
    else:
        sortino_ratio = (cagr - risk_free_rate) / downside_deviation

    # Calmar = cagr / |max_drawdown|
    #   max_drawdown = 0 → NaN (NaN over zero)
    if max_drawdown == 0 or np.isnan(max_drawdown):
        calmar_ratio = np.nan
    else:
        calmar_ratio = cagr / abs(max_drawdown)

    # ────────────────────────────────────────────────────────────────
    # STAGE 8: ASSEMBLE OUTPUT (pd.Series, naming đầy đủ — Specs Q5)
    # ────────────────────────────────────────────────────────────────
    return pd.Series({
        "total_return": total_return,
        "cagr": cagr,
        "annual_volatility": annual_volatility,
        "max_drawdown": max_drawdown,
        "sharpe_ratio": sharpe_ratio,
        "sortino_ratio": sortino_ratio,
        "calmar_ratio": calmar_ratio,
    })


# ════════════════════════════════════════════════════════════════════
# SPRINT 3.5 — DRAWDOWN-SHAPE METRICS
# ════════════════════════════════════════════════════════════════════


# ════════════════════════════════════════════════════════════════════
# SPRINT 3.6 — SHARPE SỐ HỌC (cho Walk-Forward)
# ════════════════════════════════════════════════════════════════════


def compute_sharpe_arithmetic(
    backtest_result: pd.DataFrame,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
    annualization_factor: int = DEFAULT_ANNUALIZATION,
    min_data_points: int = MIN_DATA_POINTS,
) -> float:
    """
    Sharpe SỐ HỌC — chuẩn ngành, KHÔNG đi qua CAGR.

    VÌ SAO CẦN HÀM NÀY (Sprint 3.6, Challenge C3)
    ---------------------------------------------
    `compute_metrics` ở trên định nghĩa sharpe_ratio = (CAGR - r_f) / annual_vol.
    CAGR = (E_last/E_first)^(1/years) - 1: số mũ 1/years NÉN kết quả, và mức nén
    phụ thuộc ĐỘ DÀI cửa sổ.

    Ở walk-forward ta chia hai đại lượng cho nhau:
        Degradation = Sharpe(test) / Sharpe(train)
    Train dài 4 năm (mũ 1/4, nén mạnh), test dài 1 năm (mũ 1/1, không nén). Với
    anchored, train còn DÀI DẦN theo fold (mũ 1/4 -> 1/17) nên mức nén ở mẫu số
    TĂNG theo fold => Degradation có xu hướng giả theo thời gian, thuần tuý do cơ
    học phép mũ. "Cây thước co lại theo từng năm đo."

    Sharpe số học BẤT BIẾN theo độ dài cửa sổ => tử và mẫu dùng CHUNG một thước.
    Nó cũng cho phép so sánh fold cụt (fold 14 = 245 bar) với fold đủ (252 bar).
    Và đây là định nghĩa mà Deflated Sharpe Ratio (Sprint 3.6b, Bailey &
    Lopez de Prado 2014) giả định.

    ⚠️ HÀM NÀY KHÔNG THAY THẾ `compute_metrics`. Hai định nghĩa Sharpe cùng tồn
       tại có chủ đích: `compute_metrics` giữ nguyên schema cho mọi ADR 3.1-3.5,
       hàm này chỉ dùng khi so sánh giữa các cửa sổ ĐỘ DÀI KHÁC NHAU. Ghi rõ
       trong ADR đang dùng định nghĩa nào (bài học Meta-17: hai module hiểu khác
       nhau về cùng một khái niệm mà 153 test vẫn xanh).

    MAPPING CÔNG THỨC -> CODE
    -------------------------
        r        = backtest_result['strategy_return'].dropna()   -> returns
        r_bar    = mean(r)                                       -> mean_daily
        sigma    = std(r, ddof=1)                                -> std_daily
        r_f_ngày = r_f / A                                       -> rf_daily
        Sharpe   = (r_bar - r_f_ngày) / sigma * sqrt(A)          -> return

    r_f được quy về NHỊP NGÀY trước khi trừ, rồi mới nhân sqrt(A) để annualize —
    thứ tự này giữ tính bất biến theo độ dài cửa sổ. (Dự án dùng r_f = 0 nên hai
    cách tương đương, nhưng viết đúng để không thành bẫy sau.)

    EDGE CASES — "NaN over zero", không dùng 0 làm giá trị mặc định
    ---------------------------------------------------------------
        - len(r) < min_data_points  -> NaN  (mẫu quá nhỏ, không đáng tin)
        - sigma == 0 hoặc NaN       -> NaN  (không vào lệnh nào trong cả cửa sổ)
        - toàn bộ r là NaN          -> NaN  (dropna làm rỗng -> rơi vào case 1)

    Khác với `compute_metrics`, hàm này KHÔNG warn khi mẫu nhỏ mà trả thẳng NaN:
    ở walk-forward nó được gọi 119 x 14 lần, warn sẽ ngập terminal. NaN được
    `select_best` xử lý tường minh (Q14).

    Returns
    -------
    float — Sharpe đã annualize, hoặc np.nan.
    """
    _validate_input(backtest_result)

    returns = backtest_result[COL_STRATEGY_RETURN].dropna()

    # EDGE 1: mẫu quá nhỏ (bao gồm cả trường hợp toàn NaN -> len = 0)
    if len(returns) < min_data_points:
        return np.nan

    mean_daily = returns.mean()
    std_daily = returns.std(ddof=1)

    # EDGE 2: không có biến động -> Sharpe vô nghĩa (NaN, KHÔNG phải 0)
    if std_daily == 0 or np.isnan(std_daily):
        return np.nan

    rf_daily = risk_free_rate / annualization_factor
    return (mean_daily - rf_daily) / std_daily * np.sqrt(annualization_factor)
