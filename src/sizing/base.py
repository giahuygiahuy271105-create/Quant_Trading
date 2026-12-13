"""
src/sizing/base.py
==================
Sprint 3.4 — Position Sizing Layer: Shared Contract & Utilities

PURPOSE
-------
Định nghĩa contract chung cho mọi sizing method + utilities dùng chung
(anti-look-ahead estimation, validation, capping).

KIẾN TRÚC (Specs Q0 — Option A)
--------------------------------
    Signal Layer (Module 2)     → raw signal {-1, 0, +1}
            ↓
    SIZING LAYER (Sprint 3.4)   → sized signal [-1, +1] continuous
            ↓
    Engine Layer (Sprint 3.1)   → position = shift(1) → PnL

Sizing transform signal TRƯỚC khi vào engine. Engine KHÔNG biết về sizing.
Đây là lý do Sprint 3.1 Q3 chọn continuous domain [-1, +1] — để sizing
output fractional mà không cần refactor engine.

CONTRACT CHUNG
--------------
Mọi sizing function tuân thủ:

    def xxx_sizing(signal, price_data, **params) -> SizingResult

    Input:
        signal     : pd.Series, raw signal từ strategy layer
        price_data : pd.DataFrame, có cột giá (cho methods cần returns)
    Output:
        SizingResult với:
            .sized_signal  : pd.Series đã cap [-1, +1] → đưa vào engine
            .raw_fraction  : pd.Series TRƯỚC cap → để report/diagnose
            .n_capped      : int, số bar bị cap
            .method        : str, tên method

RAW_FRACTION — Vì sao expose? (Challenge Q3×Q5 — Specs Q5)
-----------------------------------------------------------
Full Kelly với daily data thường ra f* = 2-5 (vì σ² daily rất nhỏ).
Cap [-1,+1] sẽ clip về 1.0 → full Kelly SAU CAP = Fixed Fractional f=1.
→ Không thấy được sự aggressive của full Kelly qua equity curve.

Giải pháp: expose raw_fraction TRƯỚC cap. Notebook report:
    "Kelly muốn bet 355% → bị cap về 100%, 847/1257 bars bị cap"
Educational value đến từ CON SỐ, không cần leverage.

Leverage thật (thấy full Kelly đốt tài khoản qua equity curve)
→ deferred Sprint 3.7 (Leverage & Risk of Ruin).

ANTI-LOOK-AHEAD (Risk 1 — Architect confirmed)
----------------------------------------------
CRITICAL: μ, σ tại bar t chỉ được dùng data tới t-1.

    SAI:  sigma[t] = returns[t-59 : t+1].std()   ← bao gồm return t!
    ĐÚNG: sigma[t] = returns[t-60 : t].std()     ← chỉ tới t-1

Implementation: shift(1) returns TRƯỚC khi rolling/ewm.
Đây là invariant Sprint 3.1 (engine owns shift) mở rộng sang sizing layer.
Golden test verify điều này.

CONVENTIONS
-----------
- NaN over zero: burn-in period → sized_signal = 0 (FLAT, an toàn)
- Sizing KHÔNG đảo hướng signal: nếu fraction < 0 → size = 0, không flip
  (strategy quyết hướng, sizing chỉ quyết ĐỘ LỚN — separation of concerns)
- Cap [-1, +1] (Specs Q5, no leverage)
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


# ════════════════════════════════════════════════════════════════════
# CONSTANTS
# ════════════════════════════════════════════════════════════════════

POSITION_MIN = -1.0
POSITION_MAX = +1.0
PRICE_COL_DEFAULT = "close"
DEFAULT_ANNUALIZATION = 252


# ════════════════════════════════════════════════════════════════════
# OUTPUT CONTRACT
# ════════════════════════════════════════════════════════════════════

@dataclass
class SizingResult:
    """
    Kết quả của 1 sizing method.

    Attributes
    ----------
    sized_signal : pd.Series
        Signal đã nhân fraction VÀ cap [-1, +1]. Đây là cái đưa vào engine.
    raw_fraction : pd.Series
        Fraction TRƯỚC cap. Dùng để diagnose (VD "Kelly muốn bet 3.55").
        Với Fixed Fractional, raw = sized vì f ≤ 1 luôn.
    method : str
        Tên method (để label trong report/plot).
    params : dict
        Params đã dùng (để reproduce).
    """
    sized_signal: pd.Series
    raw_fraction: pd.Series
    method: str
    params: dict = field(default_factory=dict)

    @property
    def n_capped(self) -> int:
        """Số bar bị cap (|raw_fraction| > 1)."""
        return int((self.raw_fraction.abs() > POSITION_MAX).sum())

    @property
    def pct_capped(self) -> float:
        """Tỉ lệ bar bị cap."""
        valid = self.raw_fraction.notna().sum()
        return self.n_capped / valid if valid > 0 else 0.0

    @property
    def max_raw_fraction(self) -> float:
        """Fraction lớn nhất Kelly/VolTarget ĐÒI (trước cap)."""
        return float(self.raw_fraction.abs().max())

    def summary(self) -> str:
        """Dòng summary để print trong notebook."""
        return (
            f"{self.method}: max_raw={self.max_raw_fraction:.3f}, "
            f"capped {self.n_capped} bars ({self.pct_capped:.1%})"
        )


# ════════════════════════════════════════════════════════════════════
# SHARED UTILITIES
# ════════════════════════════════════════════════════════════════════

def compute_lagged_returns(
    price_data: pd.DataFrame,
    price_col: str = PRICE_COL_DEFAULT,
) -> pd.Series:
    """
    Tính returns ĐÃ SHIFT — anti-look-ahead cho sizing estimation.

    MATH SPEC
    ---------
        r_t          = (P_t - P_{t-1}) / P_{t-1}
        r_lagged_t   = r_{t-1}          ← shift(1)

    Khi rolling/ewm trên r_lagged tại bar t, ta chỉ dùng
    {r_{t-1}, r_{t-2}, ...} — KHÔNG bao gồm r_t. Anti-look-ahead.

    Đây là invariant Sprint 3.1 (anti look-ahead) mở rộng sang sizing.
    """
    if price_col not in price_data.columns:
        raise KeyError(
            f"Cột '{price_col}' không có trong price_data. "
            f"Có sẵn: {list(price_data.columns)}"
        )
    returns = price_data[price_col].pct_change(fill_method=None)
    # CRITICAL: shift(1) → estimation tại t chỉ dùng data tới t-1
    return returns.shift(1)


def validate_sizing_inputs(
    signal: pd.Series,
    price_data: pd.DataFrame | None = None,
) -> None:
    """Validate input chung cho mọi sizing method."""
    if not isinstance(signal, pd.Series):
        raise TypeError(
            f"signal phải là pd.Series, nhận: {type(signal).__name__}"
        )
    if len(signal) == 0:
        raise ValueError("signal rỗng.")

    if price_data is not None:
        if not isinstance(price_data, pd.DataFrame):
            raise TypeError(
                f"price_data phải là pd.DataFrame, "
                f"nhận: {type(price_data).__name__}"
            )
        if not signal.index.equals(price_data.index):
            raise ValueError(
                "Index của signal không khớp price_data. "
                "Strategy Layer chịu trách nhiệm đồng bộ timestamp."
            )


def apply_fraction_to_signal(
    signal: pd.Series,
    fraction: pd.Series | float,
) -> tuple[pd.Series, pd.Series]:
    """
    Áp fraction vào signal, trả về (sized_signal, raw_fraction).

    MATH SPEC
    ---------
        raw_fraction_t = fraction_t                       (có thể > 1)
        f_positive_t   = max(0, fraction_t)               (không đảo hướng)
        sized_t        = clip(signal_t × f_positive_t, -1, +1)

    QUY TẮC "KHÔNG ĐẢO HƯỚNG"
    -------------------------
    Nếu fraction < 0 (VD Kelly với μ âm = "no edge"), sizing KHÔNG được
    đảo signal từ long → short. Thay vào đó set size = 0 (FLAT).

    Lý do: separation of concerns. Strategy layer quyết HƯỚNG,
    sizing layer chỉ quyết ĐỘ LỚN. Sizing đảo hướng = vượt quyền.

    NaN handling: NaN fraction (burn-in) → sized = 0 (FLAT, an toàn).
    """
    if isinstance(fraction, (int, float)):
        fraction = pd.Series(float(fraction), index=signal.index)

    # raw giữ nguyên (kể cả > 1 hoặc < 0) để report
    raw_fraction = fraction.copy()

    # Không đảo hướng: fraction âm → 0
    f_positive = fraction.clip(lower=0.0)

    # Áp vào signal, NaN → 0 (FLAT)
    sized = (signal * f_positive).fillna(0.0)

    # Cap [-1, +1] (Specs Q5, no leverage)
    sized = sized.clip(POSITION_MIN, POSITION_MAX)

    return sized, raw_fraction
