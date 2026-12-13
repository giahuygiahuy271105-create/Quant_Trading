"""src/backtest/metrics/tail.py — VaR/CVaR historical + mVaR Cornish-Fisher (đuôi trái)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ._core import VAR_CONFIDENCE, MIN_DATA_POINTS, COL_STRATEGY_RETURN, _validate_input


def _cornish_fisher_z(z: float, skew: float, kurt: float) -> float:
    """
    Điều chỉnh phân vị chuẩn z bằng skewness & excess kurtosis (Cornish-Fisher).

    z_CF = z + (1/6)(z²-1)S + (1/24)(z³-3z)K - (1/36)(2z³-5z)S²

    Khi S=0, K=0 -> z_CF = z (quay về parametric chuẩn). Skew âm / kurt dương
    đẩy z_CF xuống sâu hơn -> thừa nhận đuôi trái dày.
    """
    z2, z3 = z * z, z * z * z
    return (
        z
        + (1.0 / 6.0) * (z2 - 1.0) * skew
        + (1.0 / 24.0) * (z3 - 3.0 * z) * kurt
        - (1.0 / 36.0) * (2.0 * z3 - 5.0 * z) * (skew ** 2)
    )


def compute_tail_metrics(
    backtest_result: pd.DataFrame,
    confidence: float = VAR_CONFIDENCE,
) -> pd.Series:
    """
    Tail risk ở mức tin cậy `confidence` (mặc định 95%).

    Ba con số, đều dương = "mất bao nhiêu" (quy ước loss-positive):

        VaR historical  = -quantile_{1-c}(r)
            -> ngưỡng lỗ mà (1-c)% ngày tệ nhất vượt qua. Không giả định phân phối.

        CVaR historical = -E[r | r <= -VaR]
            -> lỗ TRUNG BÌNH trong những ngày đã vượt ngưỡng. "Độ sâu khi ngập".
            CVaR là coherent risk measure (McNeil Ch.2); VaR thì KHÔNG (vi phạm
            subadditivity). Đây là lý do Basel III chuyển sang Expected Shortfall.

        mVaR (Cornish-Fisher) = -(μ + z_CF·σ)
            -> parametric ĐÃ SỬA bằng skew & kurt. Thay cho parametric ngây thơ
            (vốn vô nghĩa với đuôi dày — Q4 Architect).

    ⚠️ GUARD phi-monotonic (Q4): ở kurtosis rất cao (ORCL=15.2), biến đổi CF có
    thể cho z_CF > z (đuôi bị "gấp ngược") -> mVaR < VaR historical, phi lý.
    Khi phát hiện, trả mVaR = NaN thay vì số rác. (Kiểm định monotonic đầy đủ
    để dành sprint sau.)
    """
    _validate_input(backtest_result)
    if not (0.0 < confidence < 1.0):
        raise ValueError(f"confidence phải trong (0,1), nhận {confidence}")

    returns = backtest_result[COL_STRATEGY_RETURN].dropna()
    n = len(returns)
    alpha = 1.0 - confidence            # 0.05

    if n < MIN_DATA_POINTS:
        return pd.Series({
            "var_historical": np.nan, "cvar_historical": np.nan,
            "var_modified_cf": np.nan, "n_tail_obs": 0, "cf_monotonic": True,
        })

    # ── Historical ──
    var_threshold = returns.quantile(alpha)          # phân vị 5% (giá trị âm)
    var_hist = -float(var_threshold)                 # đổi sang loss-positive
    tail = returns[returns <= var_threshold]         # các ngày tệ nhất
    cvar_hist = -float(tail.mean()) if len(tail) > 0 else np.nan

    # ── Modified (Cornish-Fisher) ──
    from scipy.stats import norm
    mu, sigma = float(returns.mean()), float(returns.std(ddof=1))
    skew = float(returns.skew())
    kurt = float(returns.kurt())
    z = float(norm.ppf(alpha))                        # ~ -1.645
    z_cf = _cornish_fisher_z(z, skew, kurt)

    # Guard monotonic: CF hợp lệ khi z_cf <= z (đuôi trái phải sâu HƠN hoặc bằng
    # chuẩn). z_cf > z nghĩa CF "gấp ngược" -> không tin.
    cf_monotonic = z_cf <= z + 1e-9
    var_mcf = -(mu + z_cf * sigma) if cf_monotonic else np.nan

    return pd.Series({
        "var_historical": var_hist,
        "cvar_historical": cvar_hist,
        "var_modified_cf": var_mcf,
        "n_tail_obs": int(len(tail)),
        "cf_monotonic": bool(cf_monotonic),
    })
