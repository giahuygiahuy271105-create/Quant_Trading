"""
src/sizing/kelly.py
===================
Sprint 3.4b — Kelly Criterion Position Sizing

FINANCE ESSENCE
---------------
Kelly trả lời: "Bet bao nhiêu % để TỐI ĐA tăng trưởng compound dài hạn?"
Không phải max lợi nhuận 1 ván (đó là all-in → phá sản).
Mà max tốc độ tăng trưởng qua VÔ SỐ ván.

Ẩn dụ "đỉnh đường cong":
    Bet 0%      → tăng trưởng 0
    Bet tăng    → tăng trưởng tăng → ĐỈNH tại f* (Kelly)
    Bet > f*    → tăng trưởng GIẢM (variance ăn mòn)
    Bet quá cao → tăng trưởng ÂM (phá sản)
    Kelly = đỉnh của đường cong này.

MATH SPEC
---------
Kelly fraction cho continuous returns:

    f* = μ / σ²

    μ = expected return (drift)
    σ² = variance của return

Fractional Kelly (Specs Q3a — test full/half/quarter):

    f_used = kelly_multiplier × f*

    kelly_multiplier = 1.00 (full), 0.50 (half), 0.25 (quarter)

Tại sao Fractional? Full Kelly giả định BIẾT CHÍNH XÁC μ. Thực tế μ có
sai số lớn (verify: 60-day window → μ sai số ~512%!). Sai μ → sai f lớn
→ "hiệu ứng cánh bướm" → đốt tài khoản. Half Kelly giữ 75% growth nhưng
chỉ 25% variance (đã verify Monte Carlo).

ƯỚC LƯỢNG μ, σ (Specs Q3b)
---------------------------
σ (volatility):
    - EWMA span=60 trên lagged returns
    - σ hội tụ NHANH → EWMA 60 đủ tin cậy
    - Nhất quán với Vol Targeting (3.4c)

μ (drift):
    - Rolling window=120 (dài hơn σ vì μ hội tụ CHẬM)
    - + Shrinkage về 0 với δ=0.3 (Specs Q3b)
    - Shrinkage: μ_used = (1-δ)×μ_raw + δ×0 = (1-δ)×μ_raw
    - δ=0.3 → shrink 30%, đủ giảm noise nhưng GIỮ tính adaptive
      (nếu δ quá cao → Kelly ≈ Fixed Fractional, mất bản chất)
    - Test cả có/không shrinkage (Specs Q3c)

ANTI-LOOK-AHEAD (Risk 1 — CRITICAL)
------------------------------------
μ, σ tại bar t chỉ dùng returns tới t-1.
→ compute_lagged_returns() shift(1) TRƯỚC khi rolling/ewm.
Golden test verify bằng spike test.

CAP & REPORT (Specs Q5 — Challenge Q3×Q5)
------------------------------------------
Full Kelly daily thường ra f* = 2-5 → cap [-1,+1] clip về 1.0.
→ raw_fraction (trước cap) được EXPOSE để report "Kelly đòi bet 3.55".
Educational qua con số. Leverage thật → Sprint 3.7.

KHÔNG ĐẢO HƯỚNG (base.py convention):
    Nếu μ < 0 → f* < 0 → sizing set = 0 (FLAT), KHÔNG flip signal.
    Strategy quyết hướng, sizing quyết độ lớn.

ANNUALIZATION NOTE
------------------
f* = μ/σ² là scale-invariant theo annualization NẾU μ và σ² cùng scale.
Ta dùng DAILY μ và DAILY σ² (không annualize) → f* nhất quán.
Lý do: sizing áp per-bar, dùng daily magnitude tự nhiên nhất.

REFERENCE
---------
- Kelly (1956), "A New Interpretation of Information Rate"
- Thorp, "The Kelly Criterion in Blackjack, Sports Betting, and the Stock Market"
- MacLean, Thorp, Ziemba, "The Kelly Capital Growth Investment Criterion"
- Lopez de Prado, "Advances in Financial ML" Ch. 10 (bet sizing)
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.sizing.base import (
    DEFAULT_ANNUALIZATION,
    PRICE_COL_DEFAULT,
    SizingResult,
    apply_fraction_to_signal,
    compute_lagged_returns,
    validate_sizing_inputs,
)


# ════════════════════════════════════════════════════════════════════
# DEFAULTS (Specs Q3b)
# ════════════════════════════════════════════════════════════════════

DEFAULT_VOL_SPAN = 60          # EWMA span cho σ
DEFAULT_MU_WINDOW = 120        # rolling window cho μ (dài hơn vì μ chậm hội tụ)
DEFAULT_SHRINKAGE = 0.3        # δ shrinkage cho μ (moderate, giữ adaptive)
DEFAULT_KELLY_MULTIPLIER = 0.5  # half Kelly (an toàn hơn full)

# Tránh chia 0 khi σ² quá nhỏ
_MIN_VARIANCE = 1e-12


# ════════════════════════════════════════════════════════════════════
# ESTIMATION HELPERS
# ════════════════════════════════════════════════════════════════════

def estimate_volatility_ewma(
    lagged_returns: pd.Series,
    span: int = DEFAULT_VOL_SPAN,
) -> pd.Series:
    """
    Ước lượng σ bằng EWMA trên lagged returns.

    MATH SPEC
    ---------
        σ_t = sqrt( EWMA_variance(r_lagged, span) )

    EWMA weight gần đây nhiều hơn → adaptive với regime.
    Input đã lagged → anti-look-ahead.
    """
    ewm_var = lagged_returns.ewm(span=span, min_periods=span // 2).var()
    return np.sqrt(ewm_var)


def estimate_mean_shrinkage(
    lagged_returns: pd.Series,
    window: int = DEFAULT_MU_WINDOW,
    shrinkage: float = DEFAULT_SHRINKAGE,
) -> pd.Series:
    """
    Ước lượng μ bằng rolling mean + shrinkage về 0.

    MATH SPEC
    ---------
        μ_raw_t  = rolling_mean(r_lagged, window)_t
        μ_used_t = (1 - δ) × μ_raw_t + δ × 0
                 = (1 - δ) × μ_raw_t

    δ = shrinkage intensity ∈ [0, 1]:
        δ = 0   → μ raw (no shrinkage)
        δ = 0.3 → shrink 30% về 0 (default, giữ adaptive)
        δ = 1   → μ = 0 (hoàn toàn, Kelly tắt)

    Shrink về 0 vì "no edge" là prior an toàn. Khi μ_raw chủ yếu noise
    (edge thật nhỏ), shrink giảm MSE (~giảm mạnh, đã verify).
    """
    if not (0.0 <= shrinkage <= 1.0):
        raise ValueError(f"shrinkage δ phải ∈ [0, 1], nhận: {shrinkage}")

    mu_raw = lagged_returns.rolling(window=window, min_periods=window // 2).mean()
    # Shrinkage về 0: μ_used = (1-δ) × μ_raw
    mu_used = (1.0 - shrinkage) * mu_raw
    return mu_used


# ════════════════════════════════════════════════════════════════════
# KELLY SIZING
# ════════════════════════════════════════════════════════════════════

def kelly_sizing(
    signal: pd.Series,
    price_data: pd.DataFrame,
    kelly_multiplier: float = DEFAULT_KELLY_MULTIPLIER,
    vol_span: int = DEFAULT_VOL_SPAN,
    mu_window: int = DEFAULT_MU_WINDOW,
    shrinkage: float = DEFAULT_SHRINKAGE,
    price_col: str = PRICE_COL_DEFAULT,
) -> SizingResult:
    """
    Kelly Criterion sizing: f* = μ/σ², với fractional multiplier + shrinkage.

    Parameters
    ----------
    signal : pd.Series
        Raw signal từ strategy, [-1, +1] ∪ {NaN}.
    price_data : pd.DataFrame
        Có cột giá để estimate μ, σ.
    kelly_multiplier : float
        Fractional Kelly (Specs Q3a):
        - 1.00 = full Kelly (aggressive, nguy hiểm)
        - 0.50 = half Kelly (default, sweet spot)
        - 0.25 = quarter Kelly (conservative)
    vol_span : int
        EWMA span cho σ (default 60).
    mu_window : int
        Rolling window cho μ (default 120).
    shrinkage : float
        δ shrinkage cho μ về 0 (default 0.3). Set 0 để tắt shrinkage.
    price_col : str

    Returns
    -------
    SizingResult
        .sized_signal : signal × f_used, cap [-1, +1]
        .raw_fraction : f_used TRƯỚC cap (có thể 2-5!) → report

    Notes
    -----
    MAPPING CÔNG THỨC ↔ CODE:
        r_lagged   = compute_lagged_returns(price)           # shift(1)
        σ_t        = estimate_volatility_ewma(r_lagged)      # EWMA
        μ_t        = estimate_mean_shrinkage(r_lagged)       # rolling+shrink
        f*_t       = μ_t / σ²_t                              # Kelly formula
        f_used_t   = kelly_multiplier × f*_t                 # fractional
        sized_t    = clip(signal_t × max(0,f_used_t), -1,+1) # cap, no flip
    """
    # ────────────────────────────────────────────────────────────────
    # STAGE 1: VALIDATE
    # ────────────────────────────────────────────────────────────────
    if price_data is None:
        raise ValueError(
            "kelly_sizing cần price_data để estimate μ, σ (không được None)."
        )
    validate_sizing_inputs(signal, price_data)

    if kelly_multiplier <= 0:
        raise ValueError(
            f"kelly_multiplier phải > 0, nhận: {kelly_multiplier}"
        )

    # ────────────────────────────────────────────────────────────────
    # STAGE 2: LAGGED RETURNS (anti-look-ahead)
    # ────────────────────────────────────────────────────────────────
    # r_lagged_t = r_{t-1} → estimation tại t chỉ dùng data tới t-1
    lagged_returns = compute_lagged_returns(price_data, price_col)

    # ────────────────────────────────────────────────────────────────
    # STAGE 3: ESTIMATE σ (EWMA) và μ (rolling + shrinkage)
    # ────────────────────────────────────────────────────────────────
    sigma = estimate_volatility_ewma(lagged_returns, span=vol_span)
    mu = estimate_mean_shrinkage(
        lagged_returns, window=mu_window, shrinkage=shrinkage
    )

    # ────────────────────────────────────────────────────────────────
    # STAGE 4: KELLY FORMULA f* = μ / σ²
    # ────────────────────────────────────────────────────────────────
    variance = sigma ** 2
    # Tránh chia 0/ chia số quá nhỏ → NaN (sẽ thành FLAT)
    variance_safe = variance.where(variance >= _MIN_VARIANCE, np.nan)
    f_star = mu / variance_safe

    # ────────────────────────────────────────────────────────────────
    # STAGE 5: FRACTIONAL KELLY
    # ────────────────────────────────────────────────────────────────
    # f_used = kelly_multiplier × f*
    f_used = kelly_multiplier * f_star

    # ────────────────────────────────────────────────────────────────
    # STAGE 6: APPLY (cap + no flip + raw report)
    # ────────────────────────────────────────────────────────────────
    # sized = clip(signal × max(0, f_used), -1, +1)
    # raw_fraction = f_used (giữ giá trị > 1 để report Challenge Q3×Q5)
    sized_signal, raw_fraction = apply_fraction_to_signal(signal, f_used)

    # ────────────────────────────────────────────────────────────────
    # STAGE 7: ASSEMBLE
    # ────────────────────────────────────────────────────────────────
    mult_label = {1.0: "full", 0.5: "half", 0.25: "quarter"}.get(
        kelly_multiplier, f"{kelly_multiplier}x"
    )
    shrink_label = f"shrink{shrinkage}" if shrinkage > 0 else "noshrink"

    return SizingResult(
        sized_signal=sized_signal,
        raw_fraction=raw_fraction,
        method=f"Kelly({mult_label},{shrink_label})",
        params={
            "kelly_multiplier": kelly_multiplier,
            "vol_span": vol_span,
            "mu_window": mu_window,
            "shrinkage": shrinkage,
        },
    )
