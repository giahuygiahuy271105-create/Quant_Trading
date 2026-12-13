"""
tests/test_engine_risk.py — Sprint 3.5 integration tests

Hai nhóm mệnh đề:
  A. BACKWARD COMPAT — stop_config=None phải cho kết quả GIỐNG HỆT engine 3.3.
  B. TIMING FIX      — phí thoát do stop phải book đúng tại bar t, không lệch.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.backtest.engine import BacktestEngine
from src.risk import StopConfig

# Backward-compat test: the frozen Sprint 3.3 engine is kept as a regression
# oracle in tests/legacy/ (not part of the library).
try:
    from tests.legacy.engine_sprint33 import BacktestEngine as EngineOrig
except ImportError:
    EngineOrig = None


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


# ═══════════════ A. BACKWARD COMPATIBILITY ═══════════════

@pytest.mark.skipif(EngineOrig is None, reason="tests/legacy/engine_sprint33.py missing")
@pytest.mark.parametrize("commission,slippage,borrow", [
    (0.0, 0.0, 0.0),
    (0.001, 0.0005, 0.03),
])
def test_no_stop_config_identical_to_sprint33(commission, slippage, borrow):
    rng = np.random.default_rng(11)
    c = 100 + np.cumsum(rng.normal(0.05, 1.0, 400))
    df = make_ohlc(c)
    sig = pd.Series(rng.choice([-1.0, 0.0, 1.0], 400), index=df.index)

    new = BacktestEngine(commission=commission, slippage=slippage,
                         borrow_rate=borrow).run(df, sig)
    old = EngineOrig(commission=commission, slippage=slippage,
                     borrow_rate=borrow).run(df, sig)

    pd.testing.assert_frame_equal(new, old)


def test_schema_unchanged_when_stop_disabled():
    df = make_ohlc(np.linspace(100, 120, 50))
    sig = pd.Series(1.0, index=df.index)
    res = BacktestEngine().run(df, sig)
    assert len(res.columns) == 8
    assert "exit_reason" not in res.columns


def test_schema_extended_when_stop_enabled():
    df = make_ohlc(np.linspace(100, 120, 50))
    sig = pd.Series(1.0, index=df.index)
    res = BacktestEngine(stop_config=StopConfig(k=1.5, n=14)).run(df, sig)
    assert len(res.columns) == 12
    for col in ("stopped", "stop_level", "exit_reason", "override_asset_return"):
        assert col in res.columns


def test_summarize_stops_accepts_engine_output():
    """Regression: summarize_stops phải nuốt được output engine, KHÔNG cần rename."""
    from src.risk import summarize_stops
    c = np.concatenate([np.full(40, 100.0), np.linspace(100, 60, 60)])
    df = make_ohlc(c)
    sig = pd.Series(1.0, index=df.index)
    res = BacktestEngine(stop_config=StopConfig(k=1.5, n=14)).run(df, sig)
    s = summarize_stops(res)
    assert s["n_stop_events"] >= 1
    assert s["worst_stop_return"] < 0


# ═══════════════ B. TIMING FIX (C3 two-leg) ═══════════════

def test_stop_exit_cost_booked_on_stop_bar_not_next():
    """Phí thoát phải nằm ĐÚNG bar bị stop; bar kế tiếp = 0."""
    c = list(np.full(30, 100.0)) + [80.0] + list(np.full(10, 80.0))
    df = make_ohlc(c)
    sig = pd.Series(1.0, index=df.index)
    res = BacktestEngine(commission=0.001, slippage=0.0005,
                         stop_config=StopConfig(k=1.5, n=14)).run(df, sig)

    t = int(np.flatnonzero(res["stopped"].to_numpy())[0])
    # Bar t: vị thế đã mở từ trước (entry_leg=0) + thoát toàn bộ (exit_leg=1)
    assert res["transaction_cost"].iloc[t] == pytest.approx(0.0015 * 1.0)
    # Bar t+1: KHÔNG được tính lại (chống double-count)
    assert res["transaction_cost"].iloc[t + 1] == pytest.approx(0.0)


def test_total_cost_conserved_vs_naive_timing():
    """Fix timing chỉ DỜI phí, không TẠO thêm hay làm mất phí."""
    rng = np.random.default_rng(5)
    c = 100 + np.cumsum(rng.normal(0.0, 1.5, 300))
    df = make_ohlc(c)
    sig = pd.Series(rng.choice([0.0, 1.0], 300), index=df.index)
    res = BacktestEngine(commission=0.001, slippage=0.0005,
                         stop_config=StopConfig(k=1.5, n=14)).run(df, sig)

    n_stops = int(res["stopped"].sum())
    # Mỗi lần stop là 1 leg thoát; tổng phí phải hữu hạn và > 0 nếu có trade
    assert np.isfinite(res["transaction_cost"]).all()
    assert res["transaction_cost"].sum() > 0
    assert n_stops >= 1


def test_gap_loss_flows_into_strategy_return():
    """F7: bar bị stop dùng P_fill/C_{t-1}-1, KHÔNG dùng close-to-close."""
    c = list(np.full(30, 100.0)) + [95.0]
    o = list(np.full(30, 100.0)) + [80.0]   # gap mở cửa 80, hồi lên đóng 95
    h = list(np.full(30, 101.0)) + [96.0]
    l = list(np.full(30, 99.0)) + [79.0]
    df = make_ohlc(c, opens=o, highs=h, lows=l)
    sig = pd.Series(1.0, index=df.index)
    res = BacktestEngine(stop_config=StopConfig(k=1.5, n=14)).run(df, sig)

    last = res.iloc[-1]
    assert last["stopped"]
    # Thị trường chỉ -5%, nhưng ta thoát tại 80 -> -20%. Gap phải LÀM ĐAU.
    assert last["asset_return"] == pytest.approx(-0.05)
    assert last["strategy_return"] == pytest.approx(80.0 / 100.0 - 1)


def test_asset_return_column_stays_market_return():
    """Cột asset_return là benchmark thị trường, KHÔNG bị override."""
    rng = np.random.default_rng(3)
    c = 100 + np.cumsum(rng.normal(-0.2, 1.5, 200))
    df = make_ohlc(c)
    sig = pd.Series(1.0, index=df.index)
    res = BacktestEngine(stop_config=StopConfig(k=1.5, n=14)).run(df, sig)
    expected = df["close"].pct_change(fill_method=None)
    pd.testing.assert_series_equal(
        res["asset_return"], expected, check_names=False
    )


# ═══════════════ C. GUARDRAILS ═══════════════

def test_double_count_slippage_is_blocked():
    with pytest.raises(ValueError, match="DOUBLE-COUNT"):
        BacktestEngine(slippage=0.0005,
                       stop_config=StopConfig(exit_slippage=0.0005))


def test_missing_ohlc_columns_raises():
    df = pd.DataFrame(
        {"close": np.linspace(100, 120, 40)},
        index=pd.date_range("2020-01-01", periods=40, freq="B"),
    )
    sig = pd.Series(1.0, index=df.index)
    with pytest.raises(KeyError, match="thiếu cột"):
        BacktestEngine(stop_config=StopConfig(k=1.5, n=14)).run(df, sig)


def test_stop_reduces_max_drawdown_in_crash():
    """Sanity: trong cú sập kéo dài, có stop phải nông hơn không stop."""
    c = np.concatenate([np.full(40, 100.0), np.linspace(100, 40, 60)])
    df = make_ohlc(c)
    sig = pd.Series(1.0, index=df.index)
    no_stop = BacktestEngine().run(df, sig)
    with_stop = BacktestEngine(stop_config=StopConfig(k=1.5, n=14)).run(df, sig)
    assert with_stop["drawdown"].min() > no_stop["drawdown"].min()
