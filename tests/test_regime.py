"""tests/test_regime.py — Sprint 3.5b Regime Detection"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.features.regime import (
    detect_trend_regime, detect_vol_regime, detect_regime_2d,
    summarize_regimes, count_regime_episodes,
    TREND_UP, TREND_SIDE, TREND_DOWN, VOL_LOW, VOL_HIGH,
    REGIME_NAMES, MIN_REGIME_BARS,
)

def make_ohlc(close, atr_pct=0.01):
    idx = pd.bdate_range("2010-01-01", periods=len(close))
    c = pd.Series(close, index=idx, dtype=float)
    return pd.DataFrame({"open": c, "high": c*(1+atr_pct), "low": c*(1-atr_pct), "close": c})

# ── Trục hướng ──
def test_strong_uptrend_labeled_up():
    n = 600
    c = 100 * np.exp(np.linspace(0, 1.2, n))     # tăng đều, mạnh
    r = detect_trend_regime(make_ohlc(c))
    tail = r.dropna().tail(100)
    assert (tail == TREND_UP).mean() > 0.9

def test_strong_downtrend_labeled_down():
    n = 600
    c = 100 * np.exp(np.linspace(0, -1.2, n))
    r = detect_trend_regime(make_ohlc(c))
    tail = r.dropna().tail(100)
    assert (tail == TREND_DOWN).mean() > 0.9

def test_flat_market_labeled_sideway():
    n = 600
    c = np.full(n, 100.0) + np.sin(np.arange(n)/20)*0.3   # đi ngang, dao động nhỏ
    r = detect_trend_regime(make_ohlc(c, atr_pct=0.01))
    tail = r.dropna().tail(100)
    assert (tail == TREND_SIDE).mean() > 0.8

def test_warmup_is_nan():
    c = 100 + np.arange(600)*0.1
    r = detect_trend_regime(make_ohlc(c))
    assert r.iloc[:199].isna().all()     # chưa đủ SMA_200

def test_atr_normalisation_scales_with_volatility():
    """Cùng gap SMA, cổ phiếu ATR lớn hơn -> dễ bị coi là sideway hơn."""
    n = 600
    c = 100 + np.arange(n)*0.02          # gap SMA nhỏ và giống nhau
    quiet = detect_trend_regime(make_ohlc(c, atr_pct=0.002))   # ATR nhỏ
    noisy = detect_trend_regime(make_ohlc(c, atr_pct=0.05))    # ATR lớn
    side_quiet = (quiet.dropna() == TREND_SIDE).mean()
    side_noisy = (noisy.dropna() == TREND_SIDE).mean()
    assert side_noisy > side_quiet       # ATR lớn -> nhiều sideway hơn

# ── Trục vol ──
def test_vol_regime_flags_high_vol_period():
    n = 800
    rng = np.random.default_rng(0)
    base = np.concatenate([rng.normal(0, 0.005, 600), rng.normal(0, 0.05, 200)])
    c = 100*np.cumprod(1+base)
    df = make_ohlc(c, atr_pct=0.01)
    # dựng high/low phản ánh vol thật
    df["high"] = df["close"]*(1+np.abs(base)*2)
    df["low"] = df["close"]*(1-np.abs(base)*2)
    v = detect_vol_regime(df)
    # Kiểm ở ĐẦU cơn bão (bar 600-680), không phải cuối — xem test kế tiếp.
    assert (v.iloc[600:680] == VOL_HIGH).mean() > 0.9


def test_percentile_acclimatises_to_prolonged_storm():
    """
    HẠN CHẾ ĐÃ BIẾT của vol regime kiểu percentile: khi bão KÉO DÀI gần bằng
    cửa sổ tham chiếu, chính cơn bão trở thành "bình thường mới" -> rank tụt
    về dưới 70th -> hệ thống báo "vol thấp" GIỮA cơn bão.

    Đây là bản chất của mọi thước đo TƯƠNG ĐỐI, không phải bug. Test này KHOÁ
    hành vi đó lại để không ai vô tình "sửa" nó mà không hiểu đánh đổi.
    """
    n = 800
    rng = np.random.default_rng(0)
    base = np.concatenate([rng.normal(0, 0.005, 600), rng.normal(0, 0.05, 200)])
    c = 100*np.cumprod(1+base)
    df = make_ohlc(c, atr_pct=0.01)
    df["high"] = df["close"]*(1+np.abs(base)*2)
    df["low"] = df["close"]*(1-np.abs(base)*2)
    v = detect_vol_regime(df)
    early = (v.iloc[600:680] == VOL_HIGH).mean()    # đầu bão
    late = (v.iloc[720:800] == VOL_HIGH).mean()     # cuối bão
    assert early > late, "quen dần với bão: tỷ lệ HIGH phải GIẢM về cuối"

def test_vol_regime_binary_only():
    c = 100 + np.arange(700)*0.05
    v = detect_vol_regime(make_ohlc(c)).dropna()
    assert set(v.unique()).issubset({VOL_LOW, VOL_HIGH})

def test_vol_window_longer_than_20_needed():
    """Window 252 phải cho warm-up dài hơn window 20 (bằng chứng dùng đúng window)."""
    c = 100 + np.arange(700)*0.05
    df = make_ohlc(c)
    n252 = detect_vol_regime(df, window=252).isna().sum()
    n20 = detect_vol_regime(df, window=20).isna().sum()
    assert n252 > n20

# ── Kết hợp 2D ──
def test_regime_2d_labels_valid():
    n = 800
    c = 100*np.exp(np.linspace(0, 0.8, n))
    out = detect_regime_2d(make_ohlc(c))
    labels = out["regime_name"].dropna().unique()
    assert set(labels).issubset(set(REGIME_NAMES.values()))
    assert {"trend_regime","vol_regime","regime_name"} == set(out.columns)

def test_summarize_flags_low_sample():
    n = 800
    c = 100*np.exp(np.linspace(0, 0.8, n))
    s = summarize_regimes(detect_regime_2d(make_ohlc(c)))
    assert len(s) == 6                               # đủ 6 ô kể cả ô rỗng
    assert s["low_regime_sample"].dtype == bool
    for label, row in s.iterrows():
        assert row["low_regime_sample"] == (row["n_bars"] < MIN_REGIME_BARS)

def test_episodes_detect_whipsaw():
    """Nhãn nhấp nháy -> số đoạn nhiều hơn nhãn ổn định."""
    idx = pd.bdate_range("2010-01-01", periods=100)
    stable = pd.DataFrame({"regime_name": ["bull_calm"]*50 + ["bear_calm"]*50}, index=idx)
    flicker = pd.DataFrame({"regime_name": ["bull_calm","bear_calm"]*50}, index=idx)
    assert count_regime_episodes(stable).sum() == 2
    assert count_regime_episodes(flicker).sum() == 100

# ── Anti-look-ahead ──
def test_future_data_does_not_change_past_labels():
    n = 900
    rng = np.random.default_rng(7)
    c = 100*np.cumprod(1+rng.normal(0.0003, 0.012, n))
    df_full = make_ohlc(c)
    df_cut = df_full.iloc[:700]
    full = detect_regime_2d(df_full).iloc[:700]
    cut = detect_regime_2d(df_cut)
    pd.testing.assert_frame_equal(full, cut)
