"""
src/sizing/
===========
Sprint 3.4 — Position Sizing Layer (HOÀN THÀNH)

Trả lời câu hỏi "BAO NHIÊU?" (signal layer đã trả lời "HƯỚNG NÀO?").

Kiến trúc (Specs Q0):
    Signal → [SIZING LAYER] → sized signal → Engine

Methods:
    3.4a: fixed_fractional_sizing   ✅ baseline (bet % cố định)
    3.4b: kelly_sizing              ✅ f* = μ/σ² + shrinkage (bet theo edge)
    3.4c: volatility_target_sizing  ✅ target/current (bet theo risk)
"""

from src.sizing.base import SizingResult
from src.sizing.fixed_fractional import fixed_fractional_sizing
from src.sizing.kelly import (
    kelly_sizing,
    estimate_volatility_ewma,
    estimate_mean_shrinkage,
)
from src.sizing.volatility_target import volatility_target_sizing

__all__ = [
    "SizingResult",
    "fixed_fractional_sizing",
    "kelly_sizing",
    "volatility_target_sizing",
    "estimate_volatility_ewma",
    "estimate_mean_shrinkage",
]