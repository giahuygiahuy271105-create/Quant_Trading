"""
src/risk/ — Risk Controls layer (Module 3, Sprint 3.5)

Phạm vi Sprint 3.5: stop-loss cấp VỊ THẾ (ATR-fixed + trailing).
Circuit breaker cấp TÀI KHOẢN (cần equity path) -> Sprint 3.7.
"""

from .atr import compute_atr, compute_true_range
from .stops import StopConfig, apply_stops, summarize_stops

__all__ = [
    "compute_atr",
    "compute_true_range",
    "StopConfig",
    "apply_stops",
    "summarize_stops",
]
