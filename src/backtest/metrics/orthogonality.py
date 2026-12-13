"""src/backtest/metrics/orthogonality.py — meta-metric: ma trận tương quan + cờ. Meta-lesson 7."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ._core import CORR_FLAG_YELLOW, CORR_FLAG_RED


def compute_metric_correlation_matrix(
    metrics_df: pd.DataFrame,
    columns: list[str] | None = None,
    method: str = "spearman",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    META-METRIC: đo mức TRỰC GIAO giữa các metric trên nhiều cấu hình.

    Trả về (corr_matrix, flag_matrix):
        corr_matrix : ma trận |ρ| giữa từng cặp metric
        flag_matrix : ''=an toàn, 'yellow'=|ρ|≥0.80, 'red'=|ρ|≥0.90

    Vì sao Spearman (mặc định) chứ không Pearson: metric ratio có phân phối lệch
    và outlier; Spearman đo tương quan HẠNG, bền hơn với outlier — hợp với việc
    "hai metric có xếp hạng chiến lược giống nhau không".

    Dùng để trả lời Meta-lesson 7 ("metric independence là empirical"): khối metric
    đỏ với nhau = đo cùng 1 thứ = robustness giả. Đây là công cụ tự động hoá phát
    hiện Discovery 9 (Sharpe-Calmar ρ=0.915).
    """
    numeric = metrics_df.select_dtypes(include=[np.number])
    if columns is not None:
        numeric = numeric[[c for c in columns if c in numeric.columns]]

    corr = numeric.corr(method=method).abs()

    def _flag(v: float) -> str:
        if np.isnan(v) or v >= 1.0 - 1e-9:
            return ""                              # đường chéo / NaN
        if v >= CORR_FLAG_RED:
            return "red"
        if v >= CORR_FLAG_YELLOW:
            return "yellow"
        return ""

    flags = corr.map(_flag)
    return corr, flags


# ════════════════════════════════════════════════════════════════════
# BATCH METRICS (Specs Q6 — generic label)
# ════════════════════════════════════════════════════════════════════
