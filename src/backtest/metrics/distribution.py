"""src/backtest/metrics/distribution.py — Skewness/Kurtosis (moment 3-4). Trực giao Sharpe."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ._core import COL_STRATEGY_RETURN, _validate_input


def compute_distribution_metrics(
    backtest_result: pd.DataFrame,
) -> pd.Series:
    """
    Moment 3-4 của phân phối strategy_return.

    MAPPING công thức <-> code:
        Skew = E[((r-μ)/σ)^3]           -> returns.skew()      (Fisher-Pearson)
        ExcessKurt = E[((r-μ)/σ)^4] - 3 -> returns.kurt()      (pandas trừ sẵn 3)

    Vì sao mũ LẺ (skew) giữ dấu -> đo HƯỚNG lệch; mũ CHẴN (kurt) xoá dấu -> đo
    ĐỘ DÀY đuôi bất kể trái/phải. Cả hai độc lập với mean/variance -> trực giao
    theo định nghĩa với Sharpe.

    ⚠️ Đây là 2 metric NHIỄU NHẤT (Meta-15: μ sai số 512%; moment 3-4 còn tệ hơn).
    Báo cáo kèm n_obs để người đọc tự cân nhắc độ tin cậy.

    Edge case: < 4 quan sát -> NaN (không đủ để định nghĩa moment bậc 4).
    """
    _validate_input(backtest_result)
    returns = backtest_result[COL_STRATEGY_RETURN].dropna()
    n = len(returns)

    if n < 4 or returns.std(ddof=1) == 0:
        skew = np.nan
        excess_kurt = np.nan
    else:
        skew = float(returns.skew())          # Fisher-Pearson, bias-corrected
        excess_kurt = float(returns.kurt())   # pandas: đã là EXCESS (trừ 3)

    return pd.Series({
        "skewness": skew,
        "excess_kurtosis": excess_kurt,
        "n_obs": int(n),
    })
