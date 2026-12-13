"""src/backtest/metrics/batch.py — gộp metrics nhiều backtest (Specs Q6)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ._core import DEFAULT_RISK_FREE_RATE, DEFAULT_ANNUALIZATION
from .ratios import compute_metrics
from .drawdown import compute_drawdown_shape_metrics


def compute_batch_metrics(
    results: dict[str, pd.DataFrame],
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
    annualization_factor: int = DEFAULT_ANNUALIZATION,
    include_drawdown_shape: bool = False,   # Sprint 3.5, default False = schema cũ
) -> pd.DataFrame:
    """
    Tính metrics cho nhiều backtest results, gộp thành 1 DataFrame.

    Parameters
    ----------
    results : dict[str → pd.DataFrame]
        Generic label → backtest result. Label có thể là ticker
        ("ORCL"), strategy ("SMA"), hoặc combo ("SMA_ORCL") — batch
        function không quan tâm, chỉ dùng làm row index.
    risk_free_rate, annualization_factor : như compute_metrics

    Returns
    -------
    pd.DataFrame:
        - rows = labels (từ dict keys)
        - columns = 7 metrics
    """
    metrics_by_label = {}
    for label, backtest_result in results.items():
        row = compute_metrics(
            backtest_result,
            risk_free_rate=risk_free_rate,
            annualization_factor=annualization_factor,
        )
        if include_drawdown_shape:   # Sprint 3.5
            row = pd.concat([row, compute_drawdown_shape_metrics(backtest_result)])
        metrics_by_label[label] = row

    # Gộp: mỗi Series thành 1 row → DataFrame
    #   .T để transpose (labels thành rows, metrics thành columns)
    return pd.DataFrame(metrics_by_label).T


# ════════════════════════════════════════════════════════════════════
# PRIVATE: VALIDATION
# ════════════════════════════════════════════════════════════════════
