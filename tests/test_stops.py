"""
tests/test_stops.py — Sprint 3.5
Golden test pattern: mỗi test kiểm chứng MỘT mệnh đề trong Specs.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.risk.atr import compute_atr, compute_true_range
from src.risk.stops import StopConfig, apply_stops, summarize_stops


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


# ─────────────── ATR ───────────────
def test_true_range_first_bar_is_nan():
    df = make_ohlc([10, 11, 12])
    tr = compute_true_range(df["high"], df["low"], df["close"])
    assert np.isnan(tr.iloc[0])


def test_true_range_captures_gap():
    # Close hôm trước 100, hôm sau gap xuống mở 90, range trong ngày hẹp
    df = pd.DataFrame({
        "open": [100.0, 90.0], "high": [100.5, 91.0],
        "low": [99.5, 89.0], "close": [100.0, 90.0],
    }, index=pd.date_range("2020-01-01", periods=2, freq="B"))
    tr = compute_true_range(df["high"], df["low"], df["close"])
    # H-L = 2.0 nhưng |L - C_prev| = |89 - 100| = 11.0 -> TR phải bắt được gap
    assert tr.iloc[1] == pytest.approx(11.0)


def test_atr_warmup_is_nan_then_valid():
    df = make_ohlc(np.linspace(100, 120, 30))
    atr = compute_atr(df["high"], df["low"], df["close"], n=14)
    assert atr.iloc[:14].isna().all()
    assert not np.isnan(atr.iloc[14])


def test_atr_constant_range_equals_range():
    # Mỗi bar dao động đúng 2.0, không gap -> ATR phải hội tụ về 2.0
    c = np.full(40, 100.0)
    df = make_ohlc(c, spread=1.0)  # high=101, low=99 -> TR=2
    atr = compute_atr(df["high"], df["low"], df["close"], n=14)
    assert atr.iloc[-1] == pytest.approx(2.0)


def test_atr_invalid_params():
    df = make_ohlc([1, 2, 3])
    with pytest.raises(ValueError):
        compute_atr(df["high"], df["low"], df["close"], n=0)
    with pytest.raises(ValueError):
        compute_atr(df["high"], df["low"], df["close"], method="bogus")


# ─────────────── STOP: cơ chế lõi ───────────────
def test_no_stop_when_price_never_touches():
    df = make_ohlc(np.linspace(100, 140, 60))
    pos = pd.Series(1.0, index=df.index)
    res = apply_stops(df, pos, StopConfig(k=1.5, n=14, mode="atr_fixed"))
    assert res["stopped"].sum() == 0


def test_stop_triggers_on_drop():
    c = np.concatenate([np.full(30, 100.0), np.linspace(100, 70, 30)])
    df = make_ohlc(c)
    pos = pd.Series(1.0, index=df.index)
    res = apply_stops(df, pos, StopConfig(k=1.5, n=14, mode="atr_fixed"))
    assert res["stopped"].sum() >= 1
    assert (res["exit_reason"] == "stop_atr").any()


def test_stop_level_formula_long():
    """F3: S = Close_{t-1} - k*ATR_{t-1}"""
    c = np.full(40, 100.0)
    df = make_ohlc(c)
    pos = pd.Series(0.0, index=df.index)
    pos.iloc[20:] = 1.0                       # vào lệnh tại bar 20
    cfg = StopConfig(k=1.5, n=14)
    atr = compute_atr(df["high"], df["low"], df["close"], n=14)
    res = apply_stops(df, pos, cfg, atr=atr)
    expected = df["close"].iloc[19] - 1.5 * atr.iloc[19]
    assert res["stop_level"].iloc[20] == pytest.approx(expected)


def test_gap_fill_is_worse_than_stop_level():
    """F6: gap thủng stop -> fill tại Open, KHÔNG phải tại stop level."""
    c = list(np.full(30, 100.0)) + [80.0]     # bar cuối sập
    o = list(np.full(30, 100.0)) + [80.0]     # mở cửa đã gap xuống 80
    h = list(np.full(30, 101.0)) + [80.5]
    l = list(np.full(30, 99.0)) + [79.0]
    df = make_ohlc(c, opens=o, highs=h, lows=l)
    pos = pd.Series(1.0, index=df.index)
    res = apply_stops(df, pos, StopConfig(k=1.5, n=14))
    last = res.iloc[-1]
    assert last["stopped"]
    assert last["exit_price"] == pytest.approx(80.0)      # = Open, tệ hơn stop
    assert last["exit_price"] < last["stop_level"]
    assert last["override_asset_return"] == pytest.approx(80.0 / 100.0 - 1)


# ─────────────── STOP: trailing ───────────────
def test_trailing_level_never_decreases():
    rng = np.random.default_rng(42)
    c = 100 + np.cumsum(rng.normal(0.1, 1.0, 200))
    df = make_ohlc(c)
    pos = pd.Series(1.0, index=df.index)
    res = apply_stops(df, pos, StopConfig(k=1.5, n=14, mode="trailing"))
    for _, grp in res.groupby((res["stopped"].shift(1).fillna(False)).cumsum()):
        lv = grp["stop_level"].dropna()
        assert (lv.diff().dropna() >= -1e-9).all(), "trailing stop đã LÙI"


def test_trailing_exits_earlier_than_fixed_in_uptrend_reversal():
    """Trailing khoá lời -> phải thoát SỚM hơn fixed khi giá lên rồi sập."""
    c = np.concatenate([np.linspace(100, 160, 60), np.linspace(160, 120, 20)])
    df = make_ohlc(c)
    pos = pd.Series(1.0, index=df.index)
    r_tr = apply_stops(df, pos, StopConfig(k=1.5, n=14, mode="trailing"))
    r_fx = apply_stops(df, pos, StopConfig(k=1.5, n=14, mode="atr_fixed"))
    assert r_tr["stopped"].sum() >= r_fx["stopped"].sum()


# ─────────────── STOP: re-entry lock (F8) ───────────────
def test_signal_reset_lock_blocks_immediate_reentry():
    c = list(np.linspace(100, 100, 30)) + [70.0] + list(np.full(20, 70.0))
    df = make_ohlc(c)
    pos = pd.Series(1.0, index=df.index)      # signal +1 SUỐT, không reset
    res = apply_stops(df, pos, StopConfig(k=1.5, n=14))
    stop_idx = int(np.flatnonzero(res["stopped"].to_numpy())[0])
    after = res.iloc[stop_idx + 1:]
    assert (after["position_out"] == 0).all(), "đã vào lại khi chưa reset signal"
    assert (after["exit_reason"] == "locked").any()
    assert res["stopped"].sum() == 1          # chỉ stop đúng 1 lần


def test_lock_released_after_signal_goes_flat():
    c = list(np.full(30, 100.0)) + [70.0] + list(np.full(30, 70.0))
    df = make_ohlc(c)
    pos = pd.Series(1.0, index=df.index)
    stop_bar = 30
    pos.iloc[stop_bar + 1: stop_bar + 5] = 0.0   # signal reset về 0
    res = apply_stops(df, pos, StopConfig(k=1.5, n=14))
    tail = res.iloc[stop_bar + 5:]
    assert (tail["position_out"] != 0).any(), "lock không được mở sau khi signal reset"


# ─────────────── Anti-look-ahead ───────────────
def test_future_data_does_not_change_past_decisions():
    """Cắt đuôi chuỗi -> mọi quyết định trước điểm cắt phải GIỐNG HỆT."""
    rng = np.random.default_rng(7)
    c = 100 + np.cumsum(rng.normal(0, 1.2, 300))
    df = make_ohlc(c)
    pos = pd.Series(1.0, index=df.index)
    cfg = StopConfig(k=1.5, n=14, mode="trailing")
    full = apply_stops(df, pos, cfg)
    cut = 200
    trunc = apply_stops(df.iloc[:cut], pos.iloc[:cut], cfg)
    cols = ["position_out", "stop_level", "stopped"]
    pd.testing.assert_frame_equal(
        full[cols].iloc[:cut], trunc[cols], check_dtype=False
    )


def test_no_position_during_atr_warmup():
    df = make_ohlc(np.linspace(100, 120, 40))
    pos = pd.Series(1.0, index=df.index)
    res = apply_stops(df, pos, StopConfig(k=1.5, n=14, require_atr=True))
    assert (res["position_out"].iloc[:14] == 0).all()
    assert (res["exit_reason"].iloc[1:14] == "no_atr").all()


# ─────────────── Edge cases ───────────────
def test_nan_signal_propagates_as_nan():
    df = make_ohlc(np.linspace(100, 120, 40))
    pos = pd.Series(1.0, index=df.index)
    pos.iloc[:5] = np.nan
    res = apply_stops(df, pos, StopConfig(k=1.5, n=14))
    assert res["position_out"].iloc[:5].isna().all()


def test_sizing_magnitude_preserved():
    """Stop điều chỉnh HƯỚNG/thoát, không đụng tới ĐỘ LỚN của sizing."""
    df = make_ohlc(np.linspace(100, 130, 50))
    pos = pd.Series(0.37, index=df.index)
    res = apply_stops(df, pos, StopConfig(k=1.5, n=14))
    held = res["position_out"].dropna()
    held = held[held != 0]
    assert np.allclose(held.to_numpy(), 0.37)


def test_short_position_stop_above_entry():
    c = np.full(40, 100.0)
    df = make_ohlc(c)
    pos = pd.Series(0.0, index=df.index)
    pos.iloc[20:] = -1.0
    atr = compute_atr(df["high"], df["low"], df["close"], n=14)
    res = apply_stops(df, pos, StopConfig(k=1.5, n=14), atr=atr)
    expected = df["close"].iloc[19] + 1.5 * atr.iloc[19]
    assert res["stop_level"].iloc[20] == pytest.approx(expected)


def test_index_mismatch_raises():
    df = make_ohlc([1, 2, 3])
    pos = pd.Series([1.0, 1.0], index=df.index[:2])
    with pytest.raises(ValueError):
        apply_stops(df, pos)


def test_invalid_config_raises():
    df = make_ohlc([1, 2, 3])
    pos = pd.Series(1.0, index=df.index)
    with pytest.raises(ValueError):
        apply_stops(df, pos, StopConfig(k=-1))
    with pytest.raises(ValueError):
        apply_stops(df, pos, StopConfig(mode="bogus"))


def test_summarize_returns_expected_keys():
    df = make_ohlc(np.linspace(100, 60, 80))
    pos = pd.Series(1.0, index=df.index)
    res = apply_stops(df, pos, StopConfig(k=1.5, n=14))
    s = summarize_stops(res)
    assert set(s) == {
        "n_stop_events", "n_bars_in_position",
        "stop_rate_per_bar_in_pos", "n_bars_locked_out", "worst_stop_return",
    }
