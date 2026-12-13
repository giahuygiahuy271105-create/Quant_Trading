"""
src/sizing/volatility_target.py
================================
Sprint 3.4c — Volatility Targeting Position Sizing

FINANCE ESSENCE
---------------
Fixed Fractional và Kelly bet theo EDGE/return. Vol Targeting ĐẢO NGƯỢC:
bet theo RISK. Câu hỏi: "Bet bao nhiêu để giữ VOLATILITY của portfolio
ổn định ở mức mục tiêu?"

Ẩn dụ "cruise control giữ tốc độ":
    Lên dốc (vol thấp, thị trường yên) → đạp ga mạnh (bet lớn) giữ tốc độ
    Xuống dốc (vol cao, thị trường bão) → nhả ga (bet nhỏ) không mất lái
    Mục tiêu: giữ "tốc độ" (risk) không đổi bất kể địa hình (regime).

Tận dụng VOLATILITY CLUSTERING: bão theo bão, yên theo yên. Vol tăng
thường báo trước bão lớn → giảm bet TRƯỚC khi bão. Đây là 1 trong ít
"free lunch" trong quant (cải thiện Sharpe, giảm MDD thực nghiệm).

MATH SPEC
---------
    position_size_t = target_vol / current_vol_t

    target_vol      = mức vol mong muốn (annualized, Specs Q4: 15%)
    current_vol_t   = vol hiện tại của asset (annualized)

Cả 2 cùng đơn vị (annualized) → tỷ số scale-invariant.

ANNUALIZATION
-------------
current_vol_daily = EWMA_std(lagged_returns, span=60)
current_vol_annual = current_vol_daily × √252
→ position = target_vol_annual / current_vol_annual
           = target_vol_annual / (σ_daily × √252)

BẤT ĐỐI XỨNG DO CAP (Challenge Q4×Q5 — quan trọng)
---------------------------------------------------
Với target 15% + cap [-1, +1]:
    Vol cao (30%): position = 15/30 = 0.50  → OK (giảm được)
    Vol thấp (10%): position = 15/10 = 1.50 → CAP về 1.0 (KHÔNG lever up)

→ Vol Targeting bị BẤT ĐỐI XỨNG: giảm position được (khi vol cao),
  nhưng KHÔNG tăng được (khi vol thấp, bị cap).
→ Nó là "RISK REDUCER", không phải "RISK EQUALIZER".

Sprint 3.4c REPORT số bar bị cap (n_capped) để đo mức độ bất đối xứng.
Đây là 1 discovery tiềm năng: "cap [-1,+1] làm Vol Target mất nửa công dụng".
Leverage (để lever up khi vol thấp) → Sprint 3.7.

ANTI-LOOK-AHEAD (Risk 1)
------------------------
current_vol tại t dùng lagged returns (shift 1) → chỉ data tới t-1.

ƯU / NHƯỢC
----------
Ưu:
    - Risk ổn định qua regime (đúng mục tiêu)
    - Tự de-risk trước bão (vol tăng → bet giảm)
    - Cải thiện Sharpe thực nghiệm
Nhược:
    - Turnover CAO (vol đổi liên tục → position đổi liên tục → cost, Sprint 3.3)
    - Có thể "bán đáy" (vol cao nhất ở đáy crash → bet nhỏ nhất → miss recovery)
    - KHÔNG account edge (bet giống nhau dù signal mạnh/yếu)
    - Bất đối xứng với cap (chỉ giảm, không tăng)

REFERENCE
---------
- Moreira & Muir (2017), "Volatility-Managed Portfolios"
- AQR, "Volatility Targeting" white papers
- Harvey et al., "The Impact of Volatility Targeting"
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
from src.sizing.kelly import estimate_volatility_ewma


# ════════════════════════════════════════════════════════════════════
# DEFAULTS (Specs Q4)
# ════════════════════════════════════════════════════════════════════

DEFAULT_TARGET_VOL = 0.15      # 15% annualized (Specs Q4)
DEFAULT_VOL_SPAN = 60          # EWMA span (nhất quán Kelly σ)

_MIN_VOL = 1e-8                # tránh chia 0 khi vol quá nhỏ


# ════════════════════════════════════════════════════════════════════
# VOLATILITY TARGETING
# ════════════════════════════════════════════════════════════════════

def volatility_target_sizing(
    signal: pd.Series,
    price_data: pd.DataFrame,
    target_vol: float = DEFAULT_TARGET_VOL,
    vol_span: int = DEFAULT_VOL_SPAN,
    annualization: int = DEFAULT_ANNUALIZATION,
    price_col: str = PRICE_COL_DEFAULT,
) -> SizingResult:
    """
    Volatility Targeting: position = target_vol / current_vol.

    Parameters
    ----------
    signal : pd.Series
        Raw signal từ strategy, [-1, +1] ∪ {NaN}.
    price_data : pd.DataFrame
        Có cột giá để estimate current volatility.
    target_vol : float
        Vol mục tiêu (annualized). Default 0.15 (15%).
    vol_span : int
        EWMA span cho current_vol (default 60, nhất quán Kelly).
    annualization : int
        Factor annualize daily vol (default 252).
    price_col : str

    Returns
    -------
    SizingResult
        .sized_signal : signal × (target/current), cap [-1, +1]
        .raw_fraction : target/current TRƯỚC cap (>1 khi vol thấp)
        .n_capped     : số bar bị cap (đo bất đối xứng)

    Notes
    -----
    MAPPING CÔNG THỨC ↔ CODE:
        r_lagged      = compute_lagged_returns(price)          # shift(1)
        σ_daily       = estimate_volatility_ewma(r_lagged, 60) # EWMA
        σ_annual      = σ_daily × √252                         # annualize
        vol_scalar    = target_vol / σ_annual                 # Vol Target formula
        sized         = clip(signal × vol_scalar, -1, +1)      # cap
    """
    # ────────────────────────────────────────────────────────────────
    # STAGE 1: VALIDATE
    # ────────────────────────────────────────────────────────────────
    if price_data is None:
        raise ValueError(
            "volatility_target_sizing cần price_data để estimate vol."
        )
    validate_sizing_inputs(signal, price_data)

    if target_vol <= 0:
        raise ValueError(f"target_vol phải > 0, nhận: {target_vol}")

    # ────────────────────────────────────────────────────────────────
    # STAGE 2: LAGGED RETURNS (anti-look-ahead)
    # ────────────────────────────────────────────────────────────────
    lagged_returns = compute_lagged_returns(price_data, price_col)

    # ────────────────────────────────────────────────────────────────
    # STAGE 3: CURRENT VOLATILITY (EWMA, annualized)
    # ────────────────────────────────────────────────────────────────
    # σ_daily = EWMA_std(lagged, span)
    current_vol_daily = estimate_volatility_ewma(lagged_returns, span=vol_span)
    # σ_annual = σ_daily × √252
    current_vol_annual = current_vol_daily * np.sqrt(annualization)

    # ────────────────────────────────────────────────────────────────
    # STAGE 4: VOL TARGET FORMULA
    # ────────────────────────────────────────────────────────────────
    # vol_scalar = target_vol / current_vol
    # Tránh chia vol quá nhỏ → NaN (thành FLAT)
    vol_safe = current_vol_annual.where(current_vol_annual >= _MIN_VOL, np.nan)
    vol_scalar = target_vol / vol_safe

    # ────────────────────────────────────────────────────────────────
    # STAGE 5: APPLY (cap + report)
    # ────────────────────────────────────────────────────────────────
    # sized = clip(signal × vol_scalar, -1, +1)
    # raw_fraction = vol_scalar (giữ >1 để report bất đối xứng)
    sized_signal, raw_fraction = apply_fraction_to_signal(signal, vol_scalar)

    # ────────────────────────────────────────────────────────────────
    # STAGE 6: ASSEMBLE
    # ────────────────────────────────────────────────────────────────
    return SizingResult(
        sized_signal=sized_signal,
        raw_fraction=raw_fraction,
        method=f"VolTarget({target_vol:.0%})",
        params={
            "target_vol": target_vol,
            "vol_span": vol_span,
            "annualization": annualization,
        },
    )
