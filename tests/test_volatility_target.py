"""
tests/test_volatility_target.py
================================
Sprint 3.4c — Test suite cho Volatility Targeting.

TEST CATEGORIES
---------------
1. GOLDEN — position = target/current với vol biết trước
2. INVERSE — vol cao → bet nhỏ, vol thấp → bet lớn
3. ASYMMETRIC CAP — Challenge Q4×Q5 (chỉ giảm, không tăng do cap)
4. ANTI-LOOK-AHEAD — vol estimate không dùng future
5. DIRECTION — preserve hướng signal
6. EDGE — vol=0, NaN, validation

Chạy: pytest tests/test_volatility_target.py -v
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.sizing.volatility_target import volatility_target_sizing
from src.sizing.base import compute_lagged_returns
from src.sizing.kelly import estimate_volatility_ewma


# ════════════════════════════════════════════════════════════════════
# FIXTURES
# ════════════════════════════════════════════════════════════════════

@pytest.fixture
def low_vol_prices():
    """Giá vol THẤP (~10% annual) → Vol Target muốn lever up → cap."""
    np.random.seed(42)
    n = 300
    dates = pd.date_range("2020-01-01", periods=n, freq="D")
    daily_vol = 0.10 / np.sqrt(252)  # 10% annual
    returns = np.random.normal(0.0002, daily_vol, n)
    prices = 100 * np.cumprod(1 + returns)
    return pd.DataFrame({"close": prices}, index=dates)


@pytest.fixture
def high_vol_prices():
    """Giá vol CAO (~40% annual) → Vol Target giảm bet."""
    np.random.seed(43)
    n = 300
    dates = pd.date_range("2020-01-01", periods=n, freq="D")
    daily_vol = 0.40 / np.sqrt(252)  # 40% annual
    returns = np.random.normal(0.0002, daily_vol, n)
    prices = 100 * np.cumprod(1 + returns)
    return pd.DataFrame({"close": prices}, index=dates)


@pytest.fixture
def regime_change_prices():
    """Giá đổi regime: yên (bar 0-149) → bão (bar 150-299)."""
    np.random.seed(7)
    n = 300
    dates = pd.date_range("2020-01-01", periods=n, freq="D")
    calm = np.random.normal(0.0003, 0.008, 150)   # vol thấp
    storm = np.random.normal(-0.0005, 0.030, 150)  # vol cao
    returns = np.concatenate([calm, storm])
    prices = 100 * np.cumprod(1 + returns)
    return pd.DataFrame({"close": prices}, index=dates)


# ════════════════════════════════════════════════════════════════════
# 1. GOLDEN — position = target/current
# ════════════════════════════════════════════════════════════════════

class TestGoldenVolTarget:

    def test_formula_matches_manual(self, high_vol_prices):
        """
        GOLDEN 1: raw_fraction = target_vol / current_vol_annual (exact).
        Verify công thức bằng cách tính current_vol độc lập.
        """
        signal = pd.Series(1.0, index=high_vol_prices.index)
        target = 0.15
        result = volatility_target_sizing(
            signal, high_vol_prices, target_vol=target, vol_span=60
        )

        # Tính current_vol độc lập
        lagged = compute_lagged_returns(high_vol_prices)
        vol_daily = estimate_volatility_ewma(lagged, span=60)
        vol_annual = vol_daily * np.sqrt(252)
        expected_raw = target / vol_annual

        pd.testing.assert_series_equal(
            result.raw_fraction, expected_raw, check_names=False
        )

    def test_vol_equals_target_gives_position_one(self):
        """
        GOLDEN 2: khi current_vol = target_vol → position = 1.0.
        Tạo data có vol đúng 15% annual.
        """
        np.random.seed(100)
        n = 500
        dates = pd.date_range("2020-01-01", periods=n, freq="D")
        target = 0.15
        daily_vol = target / np.sqrt(252)
        returns = np.random.normal(0.0, daily_vol, n)
        prices = 100 * np.cumprod(1 + returns)
        price_data = pd.DataFrame({"close": prices}, index=dates)
        signal = pd.Series(1.0, index=dates)

        result = volatility_target_sizing(
            signal, price_data, target_vol=target, vol_span=60
        )
        # raw_fraction nên gần 1.0 (current ≈ target)
        raw_median = result.raw_fraction.dropna().median()
        assert 0.7 < raw_median < 1.4, (
            f"Khi vol≈target, position nên gần 1.0, got {raw_median:.3f}"
        )


# ════════════════════════════════════════════════════════════════════
# 2. INVERSE — vol cao → bet nhỏ
# ════════════════════════════════════════════════════════════════════

class TestInverseRelationship:

    def test_high_vol_smaller_bet_than_low_vol(self, low_vol_prices, high_vol_prices):
        """
        GOLDEN 3: vol cao → bet NHỎ hơn vol thấp (inverse relationship).
        Đây là bản chất Vol Targeting.
        """
        signal_low = pd.Series(1.0, index=low_vol_prices.index)
        signal_high = pd.Series(1.0, index=high_vol_prices.index)

        result_low = volatility_target_sizing(signal_low, low_vol_prices, target_vol=0.15)
        result_high = volatility_target_sizing(signal_high, high_vol_prices, target_vol=0.15)

        # Vol thấp → raw_fraction lớn; vol cao → raw_fraction nhỏ
        raw_low = result_low.raw_fraction.dropna().median()
        raw_high = result_high.raw_fraction.dropna().median()

        assert raw_low > raw_high, (
            "Vol thấp phải cho bet LỚN hơn vol cao (inverse)"
        )

    def test_regime_change_reduces_position(self, regime_change_prices):
        """
        Khi chuyển từ yên sang bão, position phải GIẢM.
        """
        signal = pd.Series(1.0, index=regime_change_prices.index)
        result = volatility_target_sizing(signal, regime_change_prices, target_vol=0.15)

        # Position giai đoạn yên (bar 100-149) vs bão (bar 250-299)
        calm_pos = result.sized_signal.iloc[100:150].mean()
        storm_pos = result.sized_signal.iloc[250:300].mean()

        assert storm_pos < calm_pos, (
            "Position phải giảm khi vào regime bão (vol cao)"
        )


# ════════════════════════════════════════════════════════════════════
# 3. ASYMMETRIC CAP (Challenge Q4×Q5 — discovery)
# ════════════════════════════════════════════════════════════════════

class TestAsymmetricCap:
    """
    Vol Targeting với cap [-1,+1] BẤT ĐỐI XỨNG:
    giảm được (vol cao), không tăng được (vol thấp, bị cap).
    """

    def test_low_vol_gets_capped(self, low_vol_prices):
        """
        Vol thấp (10%) + target 15% → muốn bet 1.5 → CAP về 1.0.
        n_capped > 0 chứng minh bất đối xứng.
        """
        signal = pd.Series(1.0, index=low_vol_prices.index)
        result = volatility_target_sizing(signal, low_vol_prices, target_vol=0.15)

        # Vol thấp → raw > 1 → bị cap
        assert result.max_raw_fraction > 1.0, (
            "Vol thấp phải khiến Vol Target muốn bet > 1"
        )
        assert result.n_capped > 0, (
            "Phải có bar bị cap (bằng chứng bất đối xứng)"
        )

    def test_high_vol_not_capped(self, high_vol_prices):
        """
        Vol cao (40%) + target 15% → bet 0.375 → KHÔNG cap.
        Chứng minh phía "giảm" hoạt động bình thường.
        """
        signal = pd.Series(1.0, index=high_vol_prices.index)
        result = volatility_target_sizing(signal, high_vol_prices, target_vol=0.15)

        # Vol cao → raw < 1 → không cap
        assert result.n_capped == 0, (
            "Vol cao không nên bị cap (phía giảm hoạt động OK)"
        )
        assert result.max_raw_fraction < 1.0


# ════════════════════════════════════════════════════════════════════
# 4. ANTI-LOOK-AHEAD
# ════════════════════════════════════════════════════════════════════

class TestVolTargetAntiLookAhead:

    def test_regime_shift_delayed(self, regime_change_prices):
        """
        Vol jump ở bar 150 (yên→bão). current_vol tại bar 150
        KHÔNG được thấy ngay (dùng lagged) — chỉ tăng SAU đó.
        """
        lagged = compute_lagged_returns(regime_change_prices)
        vol = estimate_volatility_ewma(lagged, span=60)

        # Vol tại đúng bar 150 chưa phản ánh đầy đủ bão
        # Vol tại bar 170 (sau 20 bar) phải cao hơn rõ
        vol_at_150 = vol.iloc[150]
        vol_at_180 = vol.iloc[180]
        assert vol_at_180 > vol_at_150, "Vol phải tăng dần SAU regime shift"

    def test_uses_lagged_returns(self, high_vol_prices):
        lagged = compute_lagged_returns(high_vol_prices)
        raw = high_vol_prices["close"].pct_change(fill_method=None)
        pd.testing.assert_series_equal(lagged, raw.shift(1), check_names=False)


# ════════════════════════════════════════════════════════════════════
# 5. DIRECTION
# ════════════════════════════════════════════════════════════════════

class TestVolTargetDirection:

    def test_short_signal_stays_short(self, high_vol_prices):
        """Signal short → sized short (scale nhưng không flip)."""
        signal = pd.Series(-1.0, index=high_vol_prices.index)
        result = volatility_target_sizing(signal, high_vol_prices, target_vol=0.15)
        sized_valid = result.sized_signal.dropna()
        # Short → sized ≤ 0
        assert (sized_valid <= 0).all()

    def test_flat_stays_flat(self, high_vol_prices):
        signal = pd.Series(0.0, index=high_vol_prices.index)
        result = volatility_target_sizing(signal, high_vol_prices, target_vol=0.15)
        assert (result.sized_signal == 0).all()


# ════════════════════════════════════════════════════════════════════
# 6. EDGE CASES
# ════════════════════════════════════════════════════════════════════

class TestVolTargetEdge:

    def test_burn_in_flat(self, high_vol_prices):
        signal = pd.Series(1.0, index=high_vol_prices.index)
        result = volatility_target_sizing(signal, high_vol_prices, target_vol=0.15)
        assert result.sized_signal.iloc[0] == 0.0

    def test_invalid_target_raises(self, high_vol_prices):
        signal = pd.Series(1.0, index=high_vol_prices.index)
        with pytest.raises(ValueError, match="target_vol phải > 0"):
            volatility_target_sizing(signal, high_vol_prices, target_vol=0.0)

    def test_none_price_raises(self, high_vol_prices):
        signal = pd.Series(1.0, index=high_vol_prices.index)
        with pytest.raises(ValueError, match="cần price_data"):
            volatility_target_sizing(signal, None, target_vol=0.15)

    def test_index_preserved(self, high_vol_prices):
        signal = pd.Series(1.0, index=high_vol_prices.index)
        result = volatility_target_sizing(signal, high_vol_prices, target_vol=0.15)
        pd.testing.assert_index_equal(result.sized_signal.index, signal.index)
