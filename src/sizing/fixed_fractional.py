"""
src/sizing/fixed_fractional.py
==============================
Sprint 3.4a — Fixed Fractional Position Sizing

FINANCE ESSENCE
---------------
Fixed Fractional là phương pháp sizing đơn giản nhất: luôn bet 1 tỷ lệ %
CỐ ĐỊNH của vốn hiện tại.

Ẩn dụ "luôn ăn 1/5 cái bánh":
    Bạn có cái bánh (vốn). Mỗi lần đói (có signal), ăn đúng 1/5 bánh còn lại.
    - Bánh to → miếng to (vốn tăng, bet tăng) → compound khi thắng
    - Bánh nhỏ → miếng nhỏ (vốn giảm, bet giảm) → tự bảo vệ khi thua

Đây là ANTI-MARTINGALE — ngược với "gấp đôi khi thua" (con đường phá sản).

Tính chất tự nhiên: vì engine tính equity theo compound
(equity_t = capital × Π(1 + r_i)), việc giữ position = f constant
tự động cho ra "bet f% của vốn HIỆN TẠI" mỗi bar.

MATH SPEC
---------
    sized_signal_t = clip(signal_t × f, -1, +1)

    f ∈ (0, 1] : fraction cố định (Specs Q2 test f ∈ {0.25, 0.5, 1.0})

Với f = 1.0 → sized = signal (baseline "no sizing", behavior Sprint 3.1-3.3)

ƯU / NHƯỢC
----------
Ưu:
    - Cực đơn giản, dễ hiểu, dễ audit
    - Tự compound khi thắng, tự bảo vệ khi thua
    - Không bao giờ phá sản hoàn toàn (luôn giữ (1-f) vốn)
    - Turnover THẤP (fraction constant → position chỉ đổi khi signal đổi)

Nhược:
    - f là "magic number" — chọn thế nào? (đây là lý do có Kelly)
    - KHÔNG account edge (bet giống nhau dù signal mạnh/yếu)
    - KHÔNG account volatility (bet giống nhau dù thị trường yên/bão)

VAI TRÒ TRONG SPRINT 3.4
------------------------
Đây là BASELINE để so sánh với Kelly (3.4b) và Vol Targeting (3.4c).
Nếu Kelly/VolTarget không beat được Fixed Fractional, chúng không đáng
độ phức tạp thêm.

REFERENCE
---------
- Ernest Chan, "Quantitative Trading" Ch. 6 (money management)
- Ralph Vince, "The Mathematics of Money Management" (fixed fractional gốc)
"""

from __future__ import annotations

import pandas as pd

from src.sizing.base import (
    SizingResult,
    apply_fraction_to_signal,
    validate_sizing_inputs,
)


DEFAULT_FRACTION = 0.5


def fixed_fractional_sizing(
    signal: pd.Series,
    fraction: float = DEFAULT_FRACTION,
) -> SizingResult:
    """
    Fixed Fractional sizing: nhân signal với 1 fraction cố định.

    Parameters
    ----------
    signal : pd.Series
        Raw signal từ strategy layer, domain [-1, +1] ∪ {NaN}.
    fraction : float
        Tỷ lệ vốn cố định mỗi bet. Phải ∈ (0, 1].
        - 1.00 = full position (baseline, = behavior Sprint 3.1-3.3)
        - 0.50 = half position
        - 0.25 = quarter position

    Returns
    -------
    SizingResult
        .sized_signal : signal × fraction, cap [-1, +1]
        .raw_fraction : fraction constant (= sized vì f ≤ 1 luôn)

    Examples
    --------
    >>> signal = pd.Series([1.0, -1.0, 0.0])
    >>> result = fixed_fractional_sizing(signal, fraction=0.5)
    >>> result.sized_signal.tolist()
    [0.5, -0.5, 0.0]

    Notes
    -----
    MAPPING CÔNG THỨC ↔ CODE:
        sized_t = clip(signal_t × f, -1, +1)
        → apply_fraction_to_signal(signal, fraction)

    Vì f ∈ (0, 1] và signal ∈ [-1, +1], kết quả LUÔN trong [-1, +1]
    → không bao giờ bị cap. n_capped sẽ = 0.
    """
    # ────────────────────────────────────────────────────────────────
    # STAGE 1: VALIDATE
    # ────────────────────────────────────────────────────────────────
    validate_sizing_inputs(signal)

    if not isinstance(fraction, (int, float)):
        raise TypeError(
            f"fraction phải là số, nhận: {type(fraction).__name__}"
        )
    if not (0.0 < fraction <= 1.0):
        raise ValueError(
            f"fraction phải ∈ (0, 1], nhận: {fraction}. "
            "Leverage (fraction > 1) deferred Sprint 3.7."
        )

    # ────────────────────────────────────────────────────────────────
    # STAGE 2: APPLY FRACTION
    # ────────────────────────────────────────────────────────────────
    # sized_t = clip(signal_t × f, -1, +1)
    sized_signal, raw_fraction = apply_fraction_to_signal(signal, fraction)

    # ────────────────────────────────────────────────────────────────
    # STAGE 3: ASSEMBLE RESULT
    # ────────────────────────────────────────────────────────────────
    return SizingResult(
        sized_signal=sized_signal,
        raw_fraction=raw_fraction,
        method=f"FixedFractional(f={fraction})",
        params={"fraction": fraction},
    )
