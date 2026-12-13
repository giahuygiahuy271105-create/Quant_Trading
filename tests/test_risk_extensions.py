"""
tests/test_risk_extensions.py — Sprint 3.5 (mở rộng sau vòng review của Huy)

Ba nhóm mệnh đề:
  A. trigger = 'intrabar' vs 'close'
  B. lock_after_stop = True/False
  C. Ulcer Index / Martin ratio / time-in-market
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.backtest.metrics import (
    compute_drawdown_shape_metrics,
    compute_metrics,
    compute_time_in_market,
    compute_ulcer_index,
)
from src.backtest.engine import BacktestEngine
from src.risk import StopConfig, apply_stops


def make_ohlc(closes, spread=1.0, opens=None, lows=None, highs=None):
    n = len(closes)
    c = np.asarray(closes, dtype=float)
    o = np.asarray(opens, dtype=float) if opens is not None else c.copy()
    h = np.asarray(highs, dtype=float) if highs is not None else np.maximum(o, c) + spread
    l = np.asarray(lows, dtype=float) if lows is not None else np.minimum(o, c) - spread
    return pd.DataFrame(
        {"open": o, "high": h, "low": l, "close": c},
        index=pd.date_range("2020-01-01", periods=n, freq="B"),
    )


# ═══════════ A. TRIGGER ═══════════

def test_close_trigger_ignores_wick():
    """Râu nến thủng stop nhưng close hồi lại -> 'close' KHÔNG cắt, 'intrabar' CẮT."""
    n = 40
    c = list(np.full(n, 100.0))
    o = list(np.full(n, 100.0))
    h = list(np.full(n, 101.0))
    l = list(np.full(n, 99.0))
    l[35] = 90.0          # râu nến đâm sâu
    df = make_ohlc(c, opens=o, highs=h, lows=l)
    pos = pd.Series(1.0, index=df.index)

    r_intra = apply_stops(df, pos, StopConfig(k=1.5, n=14, trigger="intrabar"))
    r_close = apply_stops(df, pos, StopConfig(k=1.5, n=14, trigger="close"))

    assert r_intra["stopped"].sum() >= 1, "intrabar phải bị râu nến quét"
    assert r_close["stopped"].sum() == 0, "close không được phản ứng với râu nến"


def test_close_trigger_fills_at_close():
    """trigger='close' -> giá khớp đúng bằng Close_t (market-on-close)."""
    c = list(np.full(30, 100.0)) + [90.0] + list(np.full(9, 90.0))
    df = make_ohlc(c)
    pos = pd.Series(1.0, index=df.index)
    res = apply_stops(df, pos, StopConfig(k=1.5, n=14, trigger="close"))
    t = int(np.flatnonzero(res["stopped"].to_numpy())[0])
    assert res["exit_price"].iloc[t] == pytest.approx(df["close"].iloc[t])


def test_close_trigger_more_exposed_to_gap():
    """Cú sập cả phiên: close-trigger thoát TỆ HƠN hoặc bằng intrabar."""
    c = list(np.full(30, 100.0)) + [85.0]
    o = list(np.full(30, 100.0)) + [99.0]     # mở gần 100 rồi rơi cả ngày
    h = list(np.full(30, 101.0)) + [99.5]
    l = list(np.full(30, 99.0)) + [84.0]
    df = make_ohlc(c, opens=o, highs=h, lows=l)
    pos = pd.Series(1.0, index=df.index)
    r_intra = apply_stops(df, pos, StopConfig(k=1.5, n=14, trigger="intrabar"))
    r_close = apply_stops(df, pos, StopConfig(k=1.5, n=14, trigger="close"))
    assert r_close["exit_price"].iloc[-1] < r_intra["exit_price"].iloc[-1]


def test_invalid_trigger_raises():
    df = make_ohlc([1, 2, 3])
    pos = pd.Series(1.0, index=df.index)
    with pytest.raises(ValueError, match="trigger"):
        apply_stops(df, pos, StopConfig(trigger="bogus"))


# ═══════════ B. LOCK ═══════════

def test_lock_disabled_allows_immediate_reentry():
    c = list(np.full(30, 100.0)) + list(np.linspace(100, 60, 40))
    df = make_ohlc(c)
    pos = pd.Series(1.0, index=df.index)

    locked = apply_stops(df, pos, StopConfig(k=1.5, n=14, lock_after_stop=True))
    free = apply_stops(df, pos, StopConfig(k=1.5, n=14, lock_after_stop=False))

    assert (free["exit_reason"] == "locked").sum() == 0
    # Không khoá -> vào lại nhiều lần -> bị quét nhiều lần hơn
    assert free["stopped"].sum() > locked["stopped"].sum()


def test_lock_disabled_increases_time_in_market():
    c = list(np.full(30, 100.0)) + list(np.linspace(100, 70, 60))
    df = make_ohlc(c)
    sig = pd.Series(1.0, index=df.index)
    tim_locked = compute_time_in_market(
        BacktestEngine(
            stop_config=StopConfig(k=1.5, n=14, lock_after_stop=True)
        ).run(df, sig)["position"]
    )
    tim_free = compute_time_in_market(
        BacktestEngine(
            stop_config=StopConfig(k=1.5, n=14, lock_after_stop=False)
        ).run(df, sig)["position"]
    )
    assert tim_free > tim_locked


# ═══════════ C. DRAWDOWN METRICS ═══════════

def _dd_from_equity(eq):
    peak = eq.cummax()
    return (eq - peak) / peak


def test_ulcer_zero_when_monotonic_up():
    eq = pd.Series(np.linspace(100, 200, 50))
    assert compute_ulcer_index(_dd_from_equity(eq)) == pytest.approx(0.0)


def test_ulcer_penalises_long_drawdown_more_than_short():
    """Cùng độ sâu 40%, hố DÀI phải có UI cao hơn hố NGẮN."""
    short = pd.Series([100] * 5 + [60] + [100] * 44, dtype=float)
    long_ = pd.Series([100] * 5 + [60] * 40 + [100] * 5, dtype=float)
    assert compute_ulcer_index(_dd_from_equity(long_)) > compute_ulcer_index(
        _dd_from_equity(short)
    )


def test_ulcer_penalises_depth():
    shallow = pd.Series([100] * 5 + [90] * 20 + [100] * 5, dtype=float)
    deep = pd.Series([100] * 5 + [60] * 20 + [100] * 5, dtype=float)
    assert compute_ulcer_index(_dd_from_equity(deep)) > compute_ulcer_index(
        _dd_from_equity(shallow)
    )


def test_martin_nan_when_no_drawdown():
    """UI = 0 -> không chia cho 0 (convention NaN over zero)."""
    idx = pd.date_range("2020-01-01", periods=50, freq="B")
    eq = pd.Series(np.linspace(100, 200, 50), index=idx)
    res = pd.DataFrame({
        "strategy_return": eq.pct_change(fill_method=None),
        "equity_curve": eq,
        "drawdown": _dd_from_equity(eq),
        "position": 1.0,
    }, index=idx)
    assert np.isnan(compute_drawdown_shape_metrics(res)["martin_ratio"])


def test_time_in_market_counts_nonzero_only():
    pos = pd.Series([0.0, 0.5, np.nan, -1.0, 0.0])
    assert compute_time_in_market(pos) == pytest.approx(2 / 5)


def test_drawdown_metrics_keys_and_exposure_normalisation():
    rng = np.random.default_rng(9)
    c = 100 + np.cumsum(rng.normal(0.05, 1.2, 300))
    df = make_ohlc(c)
    sig = pd.Series(1.0, index=df.index)
    res = BacktestEngine(stop_config=StopConfig(k=1.5, n=14)).run(df, sig)
    m = compute_drawdown_shape_metrics(res)
    # Sprint 3.2b thêm cột 'low_sample' (Q2 — TIM floor).
    assert set(m.index) == {
        "ulcer_index", "martin_ratio", "time_in_market",
        "cagr_per_exposure", "low_sample",
    }
    assert 0.0 <= m["time_in_market"] <= 1.0
    # TIM ở đây = 100% (>10%) nên KHÔNG bị gắn cờ low_sample
    assert m["low_sample"] == False
    # CAGR phải KHỚP metrics.py — chỉ MỘT định nghĩa duy nhất
    cagr = compute_metrics(res)["cagr"]
    assert m["cagr_per_exposure"] == pytest.approx(cagr / m["time_in_market"])
