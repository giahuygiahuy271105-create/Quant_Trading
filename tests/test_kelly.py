"""
tests/test_kelly.py
===================
Sprint 3.4b — Test suite cho Kelly Criterion sizing.

TEST CATEGORIES
---------------
1. GOLDEN — f* = μ/σ² với μ, σ biết trước (known answer)
2. FRACTIONAL — full/half/quarter multiplier đúng tỷ lệ
3. SHRINKAGE — δ shrink μ đúng công thức
4. ANTI-LOOK-AHEAD — estimation không dùng future data
5. DIRECTION — μ<0 → FLAT, không flip
6. CAP & REPORT — raw_fraction > 1 được giữ để report
7. EDGE — vol=0, NaN burn-in, validation

Chạy: pytest tests/test_kelly.py -v
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.sizing.kelly import (
    estimate_mean_shrinkage,
    estimate_volatility_ewma,
    kelly_sizing,
)
from src.sizing.base import compute_lagged_returns


# ════════════════════════════════════════════════════════════════════
# FIXTURES
# ════════════════════════════════════════════════════════════════════

@pytest.fixture
def constant_vol_prices():
    """
    Giá với return có μ, σ ổn định để test Kelly formula.
    Dùng geometric random walk với drift + vol biết trước.
    """
    np.random.seed(42)
    n = 300
    dates = pd.date_range("2020-01-01", periods=n, freq="D")
    daily_mu = 0.0005
    daily_sigma = 0.015
    returns = np.random.normal(daily_mu, daily_sigma, n)
    prices = 100 * np.cumprod(1 + returns)
    return pd.DataFrame({"close": prices}, index=dates)


@pytest.fixture
def long_signal(constant_vol_prices):
    """Signal toàn LONG để test sizing."""
    return pd.Series(1.0, index=constant_vol_prices.index)


@pytest.fixture
def price_with_spike():
    """Giá có spike ở bar 150 — test anti-look-ahead cho Kelly."""
    np.random.seed(1)
    n = 300
    dates = pd.date_range("2020-01-01", periods=n, freq="D")
    returns = np.random.normal(0.0003, 0.012, n)
    returns[150] = 0.50  # spike +50% ở bar 150
    prices = 100 * np.cumprod(1 + returns)
    return pd.DataFrame({"close": prices}, index=dates)


# ════════════════════════════════════════════════════════════════════
# 1. GOLDEN — f* = μ/σ² known answer
# ════════════════════════════════════════════════════════════════════

class TestGoldenKellyFormula:
    """Verify f* = μ/σ² với μ, σ tính tay."""

    def test_kelly_formula_manual(self):
        """
        GOLDEN 1: Verify f* = μ/σ² EXACT bằng cách tính μ, σ độc lập.

        Không assert giá trị cụ thể (vì μ hội tụ chậm → noisy),
        mà verify QUAN HỆ: raw_fraction = μ_estimate / σ²_estimate.
        Đây là golden test đúng nghĩa — kiểm tra công thức, không phải số.
        """
        n = 400
        dates = pd.date_range("2020-01-01", periods=n, freq="D")
        np.random.seed(7)
        returns = np.random.normal(0.001, 0.02, n)
        prices = 100 * np.cumprod(1 + returns)
        price_data = pd.DataFrame({"close": prices}, index=dates)
        signal = pd.Series(1.0, index=dates)

        result = kelly_sizing(
            signal, price_data,
            kelly_multiplier=1.0,   # full → raw = f* trực tiếp
            shrinkage=0.0,          # no shrinkage
            vol_span=60, mu_window=120,
        )

        # Tính μ, σ độc lập theo đúng cách kelly.py làm
        lagged = compute_lagged_returns(price_data)
        mu = estimate_mean_shrinkage(lagged, window=120, shrinkage=0.0)
        sigma = estimate_volatility_ewma(lagged, span=60)
        expected_f_star = mu / (sigma ** 2)

        # raw_fraction phải = μ/σ² EXACT (full Kelly, no shrinkage)
        pd.testing.assert_series_equal(
            result.raw_fraction, expected_f_star,
            check_names=False,
        )

    def test_mu_estimation_is_noisy_lesson(self):
        """
        Bài học Sprint 3.4: μ ước lượng CỰC noisy.
        Cùng data μ_true=0.001, nhưng rolling estimate dao động lớn.
        Đây là lý do Fractional Kelly + shrinkage tồn tại.
        """
        n = 400
        dates = pd.date_range("2020-01-01", periods=n, freq="D")
        np.random.seed(7)
        returns = np.random.normal(0.001, 0.02, n)  # μ_true = 0.001
        prices = 100 * np.cumprod(1 + returns)
        price_data = pd.DataFrame({"close": prices}, index=dates)

        lagged = compute_lagged_returns(price_data)
        mu_est = estimate_mean_shrinkage(lagged, window=120, shrinkage=0.0)

        # μ estimate dao động RẤT rộng quanh μ_true=0.001
        valid = mu_est.dropna()
        # Std của estimate lớn so với true value → noisy
        assert valid.std() > 0.0003, (
            "μ estimate phải noisy (bài học: μ khó ước lượng)"
        )

    def test_kelly_positive_edge_gives_positive_fraction(self, constant_vol_prices, long_signal):
        """Edge dương (μ>0) → Kelly fraction dương."""
        result = kelly_sizing(
            long_signal, constant_vol_prices,
            kelly_multiplier=0.5, shrinkage=0.0,
        )
        # Sau burn-in, fraction phần lớn dương (μ>0)
        valid = result.raw_fraction.dropna()
        assert valid.median() > 0, "Edge dương phải cho fraction dương"


# ════════════════════════════════════════════════════════════════════
# 2. FRACTIONAL — multiplier đúng tỷ lệ
# ════════════════════════════════════════════════════════════════════

class TestFractionalKelly:
    """full/half/quarter phải đúng tỷ lệ 1 : 0.5 : 0.25."""

    def test_half_is_half_of_full(self, constant_vol_prices, long_signal):
        """
        GOLDEN 2: half Kelly raw = 0.5 × full Kelly raw (exact).
        Cùng μ, σ → chỉ khác multiplier.
        """
        full = kelly_sizing(long_signal, constant_vol_prices,
                            kelly_multiplier=1.0, shrinkage=0.0)
        half = kelly_sizing(long_signal, constant_vol_prices,
                            kelly_multiplier=0.5, shrinkage=0.0)

        # half.raw = 0.5 × full.raw tại mọi bar (bỏ NaN)
        ratio = (half.raw_fraction / full.raw_fraction).dropna()
        assert np.allclose(ratio, 0.5, atol=1e-9), (
            "Half Kelly phải = 0.5 × full Kelly exact"
        )

    def test_quarter_is_quarter_of_full(self, constant_vol_prices, long_signal):
        """Quarter Kelly raw = 0.25 × full."""
        full = kelly_sizing(long_signal, constant_vol_prices,
                            kelly_multiplier=1.0, shrinkage=0.0)
        quarter = kelly_sizing(long_signal, constant_vol_prices,
                              kelly_multiplier=0.25, shrinkage=0.0)
        ratio = (quarter.raw_fraction / full.raw_fraction).dropna()
        assert np.allclose(ratio, 0.25, atol=1e-9)


# ════════════════════════════════════════════════════════════════════
# 3. SHRINKAGE — δ đúng công thức
# ════════════════════════════════════════════════════════════════════

class TestShrinkage:
    """Shrinkage μ_used = (1-δ) × μ_raw."""

    def test_shrinkage_reduces_mu(self):
        """
        GOLDEN 3: μ với shrinkage δ=0.3 = 0.7 × μ không shrinkage.
        """
        n = 200
        dates = pd.date_range("2020-01-01", periods=n, freq="D")
        np.random.seed(3)
        returns = np.random.normal(0.001, 0.015, n)
        prices = 100 * np.cumprod(1 + returns)
        price_data = pd.DataFrame({"close": prices}, index=dates)
        lagged = compute_lagged_returns(price_data)

        mu_no_shrink = estimate_mean_shrinkage(lagged, window=120, shrinkage=0.0)
        mu_shrink_03 = estimate_mean_shrinkage(lagged, window=120, shrinkage=0.3)

        # μ_shrink = 0.7 × μ_no_shrink
        ratio = (mu_shrink_03 / mu_no_shrink).dropna()
        assert np.allclose(ratio, 0.7, atol=1e-9), (
            "Shrinkage δ=0.3 phải cho μ = 0.7 × raw"
        )

    def test_full_shrinkage_gives_zero_mu(self):
        """δ=1 → μ=0 → Kelly tắt (fraction=0)."""
        n = 200
        dates = pd.date_range("2020-01-01", periods=n, freq="D")
        np.random.seed(4)
        returns = np.random.normal(0.001, 0.015, n)
        prices = 100 * np.cumprod(1 + returns)
        price_data = pd.DataFrame({"close": prices}, index=dates)
        lagged = compute_lagged_returns(price_data)

        mu_full_shrink = estimate_mean_shrinkage(lagged, window=120, shrinkage=1.0)
        valid = mu_full_shrink.dropna()
        assert np.allclose(valid, 0.0, atol=1e-12), "δ=1 phải cho μ=0"

    def test_shrinkage_out_of_range_raises(self):
        n = 50
        dates = pd.date_range("2020-01-01", periods=n, freq="D")
        lagged = pd.Series(np.random.normal(0, 0.01, n), index=dates)
        with pytest.raises(ValueError, match=r"shrinkage δ phải ∈"):
            estimate_mean_shrinkage(lagged, shrinkage=1.5)


# ════════════════════════════════════════════════════════════════════
# 4. ANTI-LOOK-AHEAD (CRITICAL)
# ════════════════════════════════════════════════════════════════════

class TestKellyAntiLookAhead:
    """Kelly estimation KHÔNG được dùng future data."""

    def test_spike_not_seen_until_next_bar(self, price_with_spike):
        """
        GOLDEN ANTI-LOOK-AHEAD:
        Spike +50% ở bar 150. Kelly σ tại bar 150 KHÔNG được thấy spike.
        σ chỉ jump SAU bar 150 (khi spike đã thành quá khứ).
        """
        signal = pd.Series(1.0, index=price_with_spike.index)
        result = kelly_sizing(signal, price_with_spike,
                             kelly_multiplier=0.5, shrinkage=0.0)

        lagged = compute_lagged_returns(price_with_spike)
        sigma = estimate_volatility_ewma(lagged, span=60)

        # σ tại bar 150 KHÔNG chứa spike (spike ở return[150],
        # nhưng lagged[150] = return[149])
        sigma_at_150 = sigma.iloc[150]
        sigma_at_155 = sigma.iloc[155]  # sau spike

        # σ sau spike phải LỚN hơn (spike đã vào window)
        assert sigma_at_155 > sigma_at_150, (
            "σ phải tăng SAU spike, không phải tại bar spike (look-ahead)"
        )

    def test_estimation_uses_lagged_returns(self, constant_vol_prices):
        """Verify estimation dùng lagged (shift 1) không phải raw returns."""
        lagged = compute_lagged_returns(constant_vol_prices)
        raw = constant_vol_prices["close"].pct_change(fill_method=None)
        # lagged[t] = raw[t-1]
        expected = raw.shift(1)
        pd.testing.assert_series_equal(lagged, expected, check_names=False)


# ════════════════════════════════════════════════════════════════════
# 5. DIRECTION — μ<0 → FLAT không flip
# ════════════════════════════════════════════════════════════════════

class TestKellyDirection:

    def test_negative_edge_becomes_flat(self):
        """
        μ < 0 (downtrend) → f* < 0 → sizing FLAT (0), KHÔNG flip long→short.
        """
        n = 300
        dates = pd.date_range("2020-01-01", periods=n, freq="D")
        np.random.seed(9)
        # Downtrend: μ âm
        returns = np.random.normal(-0.001, 0.015, n)
        prices = 100 * np.cumprod(1 + returns)
        price_data = pd.DataFrame({"close": prices}, index=dates)
        signal = pd.Series(1.0, index=dates)  # LONG signal

        result = kelly_sizing(signal, price_data,
                             kelly_multiplier=0.5, shrinkage=0.0)

        # Với μ<0, f* âm → sized phải = 0 (FLAT), KHÔNG âm (flip)
        # raw_fraction âm (để diagnose), sized = 0
        sized_valid = result.sized_signal.dropna()
        assert (sized_valid >= 0).all(), (
            "μ<0 phải cho FLAT (0), không flip LONG signal thành SHORT"
        )
        # raw vẫn âm để report
        assert result.raw_fraction.dropna().median() < 0


# ════════════════════════════════════════════════════════════════════
# 6. CAP & REPORT (Challenge Q3×Q5)
# ════════════════════════════════════════════════════════════════════

class TestKellyCapReport:

    def test_full_kelly_gets_capped(self):
        """
        Full Kelly với strong edge → f* > 1 → sized cap 1.0,
        nhưng raw_fraction giữ giá trị thật để report.
        """
        n = 400
        dates = pd.date_range("2020-01-01", periods=n, freq="D")
        np.random.seed(11)
        # Strong edge: μ cao, σ thấp → f* lớn
        returns = np.random.normal(0.0015, 0.012, n)
        prices = 100 * np.cumprod(1 + returns)
        price_data = pd.DataFrame({"close": prices}, index=dates)
        signal = pd.Series(1.0, index=dates)

        result = kelly_sizing(signal, price_data,
                             kelly_multiplier=1.0, shrinkage=0.0)

        # Full Kelly nên đòi bet > 1 (bị cap)
        assert result.max_raw_fraction > 1.0, (
            "Full Kelly strong edge phải đòi bet > 1"
        )
        assert result.n_capped > 0, "Phải có bar bị cap"
        # sized không vượt 1
        assert result.sized_signal.max() <= 1.0
        # raw giữ giá trị thật
        assert result.raw_fraction.max() > 1.0

    def test_quarter_kelly_less_capped_than_full(self):
        """Quarter Kelly bị cap ÍT hơn full (bet nhỏ hơn)."""
        n = 400
        dates = pd.date_range("2020-01-01", periods=n, freq="D")
        np.random.seed(11)
        returns = np.random.normal(0.0015, 0.012, n)
        prices = 100 * np.cumprod(1 + returns)
        price_data = pd.DataFrame({"close": prices}, index=dates)
        signal = pd.Series(1.0, index=dates)

        full = kelly_sizing(signal, price_data, kelly_multiplier=1.0, shrinkage=0.0)
        quarter = kelly_sizing(signal, price_data, kelly_multiplier=0.25, shrinkage=0.0)

        assert quarter.n_capped <= full.n_capped, (
            "Quarter Kelly phải bị cap ít hơn full"
        )


# ════════════════════════════════════════════════════════════════════
# 7. EDGE CASES
# ════════════════════════════════════════════════════════════════════

class TestKellyEdgeCases:

    def test_burn_in_is_flat(self, constant_vol_prices, long_signal):
        """Bar đầu (burn-in, chưa đủ data estimate) → sized = 0."""
        result = kelly_sizing(long_signal, constant_vol_prices,
                             kelly_multiplier=0.5)
        # Bar 0 chắc chắn NaN estimate → sized 0
        assert result.sized_signal.iloc[0] == 0.0

    def test_zero_multiplier_raises(self, constant_vol_prices, long_signal):
        with pytest.raises(ValueError, match="kelly_multiplier phải > 0"):
            kelly_sizing(long_signal, constant_vol_prices, kelly_multiplier=0.0)

    def test_missing_price_data_raises(self, long_signal):
        with pytest.raises((TypeError, ValueError)):
            kelly_sizing(long_signal, None)

    def test_index_preserved(self, constant_vol_prices, long_signal):
        result = kelly_sizing(long_signal, constant_vol_prices)
        pd.testing.assert_index_equal(
            result.sized_signal.index, long_signal.index
        )

    def test_flat_signal_stays_flat(self, constant_vol_prices):
        """Signal = 0 → sized = 0 bất kể Kelly fraction."""
        flat = pd.Series(0.0, index=constant_vol_prices.index)
        result = kelly_sizing(flat, constant_vol_prices, kelly_multiplier=0.5)
        assert (result.sized_signal == 0).all()
