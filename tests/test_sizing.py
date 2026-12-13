"""
tests/test_sizing.py
====================
Sprint 3.4a — Test suite cho Sizing Layer.

TEST CATEGORIES
---------------
1. GOLDEN — Fixed Fractional với known answer
2. CONTRACT — SizingResult structure, index preservation
3. DIRECTION — sizing KHÔNG đảo hướng signal
4. ANTI-LOOK-AHEAD — utilities shift đúng (CRITICAL, Risk 1)
5. EDGE CASES — NaN, zero signal, validation
6. CAPPING — raw_fraction vs sized_signal, n_capped

Chạy: pytest tests/test_sizing.py -v
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.sizing import SizingResult, fixed_fractional_sizing
from src.sizing.base import (
    apply_fraction_to_signal,
    compute_lagged_returns,
    validate_sizing_inputs,
)


# ════════════════════════════════════════════════════════════════════
# FIXTURES
# ════════════════════════════════════════════════════════════════════

@pytest.fixture
def simple_signal():
    """Signal đơn giản: long, short, flat."""
    dates = pd.date_range("2020-01-01", periods=6, freq="D")
    return pd.Series([1.0, 1.0, -1.0, -1.0, 0.0, 1.0], index=dates)


@pytest.fixture
def price_with_spike():
    """
    Giá có SPIKE ở bar 5 — dùng test anti-look-ahead.
    Nếu sizing tại bar 5 bị ảnh hưởng bởi spike bar 5 → LOOK-AHEAD BUG.
    """
    dates = pd.date_range("2020-01-01", periods=10, freq="D")
    prices = [100.0, 101.0, 102.0, 101.0, 102.0,
              150.0,  # ← SPIKE +47% ở bar 5
              151.0, 150.0, 151.0, 152.0]
    return pd.DataFrame({"close": prices}, index=dates)


# ════════════════════════════════════════════════════════════════════
# 1. GOLDEN TESTS — Fixed Fractional known answers
# ════════════════════════════════════════════════════════════════════

class TestGoldenFixedFractional:
    """Fixed Fractional có analytical answer — verify chính xác."""

    def test_half_fraction_exact(self, simple_signal):
        """
        GOLDEN 1: f=0.5, signal +1 → sized +0.5 (exact).
        Công thức: sized_t = signal_t × f
        """
        result = fixed_fractional_sizing(simple_signal, fraction=0.5)
        expected = [0.5, 0.5, -0.5, -0.5, 0.0, 0.5]
        assert result.sized_signal.tolist() == expected

    def test_quarter_fraction_exact(self, simple_signal):
        """GOLDEN 2: f=0.25 → sized = signal × 0.25."""
        result = fixed_fractional_sizing(simple_signal, fraction=0.25)
        expected = [0.25, 0.25, -0.25, -0.25, 0.0, 0.25]
        assert result.sized_signal.tolist() == expected

    def test_full_fraction_identity(self, simple_signal):
        """
        GOLDEN 3: f=1.0 → sized = signal (identity).
        Đây là baseline "no sizing" = behavior Sprint 3.1-3.3.
        """
        result = fixed_fractional_sizing(simple_signal, fraction=1.0)
        pd.testing.assert_series_equal(
            result.sized_signal, simple_signal, check_names=False
        )

    def test_never_capped(self, simple_signal):
        """
        GOLDEN 4: Fixed Fractional với f ≤ 1 KHÔNG BAO GIỜ bị cap.
        Vì |signal| ≤ 1 và f ≤ 1 → |sized| ≤ 1.
        """
        for f in [0.25, 0.5, 1.0]:
            result = fixed_fractional_sizing(simple_signal, fraction=f)
            assert result.n_capped == 0, f"f={f} không nên bị cap"
            assert result.max_raw_fraction <= 1.0


# ════════════════════════════════════════════════════════════════════
# 2. CONTRACT TESTS
# ════════════════════════════════════════════════════════════════════

class TestSizingContract:
    """SizingResult phải đúng structure và preserve index."""

    def test_returns_sizing_result(self, simple_signal):
        result = fixed_fractional_sizing(simple_signal, fraction=0.5)
        assert isinstance(result, SizingResult)
        assert isinstance(result.sized_signal, pd.Series)
        assert isinstance(result.raw_fraction, pd.Series)
        assert isinstance(result.method, str)

    def test_index_preserved(self, simple_signal):
        """Index output phải khớp input — engine cần align."""
        result = fixed_fractional_sizing(simple_signal, fraction=0.5)
        pd.testing.assert_index_equal(
            result.sized_signal.index, simple_signal.index
        )
        pd.testing.assert_index_equal(
            result.raw_fraction.index, simple_signal.index
        )

    def test_params_recorded(self, simple_signal):
        """Params phải được ghi lại để reproduce."""
        result = fixed_fractional_sizing(simple_signal, fraction=0.3)
        assert result.params["fraction"] == 0.3
        assert "0.3" in result.method


# ════════════════════════════════════════════════════════════════════
# 3. DIRECTION TESTS — sizing KHÔNG đảo hướng
# ════════════════════════════════════════════════════════════════════

class TestDirectionPreservation:
    """
    QUY TẮC CỐT LÕI: sizing quyết ĐỘ LỚN, KHÔNG quyết HƯỚNG.
    Strategy layer quyết hướng. Sizing đảo hướng = vượt quyền.
    """

    def test_long_stays_long(self, simple_signal):
        """Signal dương → sized dương (hoặc 0), không bao giờ âm."""
        result = fixed_fractional_sizing(simple_signal, fraction=0.5)
        long_mask = simple_signal > 0
        assert (result.sized_signal[long_mask] > 0).all()

    def test_short_stays_short(self, simple_signal):
        """Signal âm → sized âm (hoặc 0), không bao giờ dương."""
        result = fixed_fractional_sizing(simple_signal, fraction=0.5)
        short_mask = simple_signal < 0
        assert (result.sized_signal[short_mask] < 0).all()

    def test_flat_stays_flat(self, simple_signal):
        """Signal = 0 → sized = 0 luôn."""
        result = fixed_fractional_sizing(simple_signal, fraction=0.5)
        flat_mask = simple_signal == 0
        assert (result.sized_signal[flat_mask] == 0).all()

    def test_negative_fraction_becomes_flat_not_flipped(self):
        """
        CRITICAL: fraction âm (VD Kelly với μ<0 = "no edge")
        → size = 0 (FLAT), KHÔNG đảo signal long thành short.

        Test qua apply_fraction_to_signal trực tiếp (Kelly sẽ dùng).
        """
        dates = pd.date_range("2020-01-01", periods=3, freq="D")
        signal = pd.Series([1.0, 1.0, 1.0], index=dates)      # toàn LONG
        fraction = pd.Series([0.5, -0.3, 0.2], index=dates)   # bar 1 ÂM

        sized, raw = apply_fraction_to_signal(signal, fraction)

        # Bar 1: fraction âm → sized = 0, KHÔNG phải -0.3
        assert sized.iloc[1] == 0.0, "fraction âm phải cho FLAT, không flip"
        # raw_fraction vẫn giữ giá trị âm để diagnose
        assert raw.iloc[1] == -0.3


# ════════════════════════════════════════════════════════════════════
# 4. ANTI-LOOK-AHEAD TESTS (CRITICAL — Risk 1)
# ════════════════════════════════════════════════════════════════════

class TestAntiLookAhead:
    """
    CRITICAL: μ, σ tại bar t chỉ được dùng data tới t-1.
    Đây là invariant Sprint 3.1 mở rộng sang sizing layer.
    """

    def test_lagged_returns_shifted(self, price_with_spike):
        """
        GOLDEN ANTI-LOOK-AHEAD:
        compute_lagged_returns tại bar t phải = return của bar t-1.

        Giá có spike +47% ở bar 5.
        → return[5] ≈ +0.47
        → lagged_returns[5] phải = return[4], KHÔNG phải return[5]
        → lagged_returns[6] mới = return[5] = +0.47
        """
        lagged = compute_lagged_returns(price_with_spike)
        raw_returns = price_with_spike["close"].pct_change(fill_method=None)

        # Spike ở bar 5 trong raw returns
        assert raw_returns.iloc[5] > 0.4, "Setup: bar 5 phải có spike"

        # lagged tại bar 5 KHÔNG được thấy spike (đó là look-ahead!)
        assert lagged.iloc[5] < 0.1, (
            "LOOK-AHEAD BUG: lagged_returns[5] thấy được spike của bar 5!"
        )

        # lagged tại bar 6 mới thấy spike (đúng — spike đã là quá khứ)
        assert lagged.iloc[6] > 0.4, "lagged[6] phải = return[5] (spike)"

    def test_lagged_returns_equals_shifted_returns(self, price_with_spike):
        """Verify chính xác: lagged[t] == returns[t-1] cho mọi t."""
        lagged = compute_lagged_returns(price_with_spike)
        raw = price_with_spike["close"].pct_change(fill_method=None)
        expected = raw.shift(1)
        pd.testing.assert_series_equal(lagged, expected, check_names=False)

    def test_rolling_on_lagged_excludes_current_bar(self, price_with_spike):
        """
        Rolling mean trên lagged returns tại bar t KHÔNG chứa return[t].

        Đây là cách Kelly (3.4b) và VolTarget (3.4c) sẽ estimate μ, σ.
        """
        lagged = compute_lagged_returns(price_with_spike)
        rolling_mean = lagged.rolling(window=3, min_periods=1).mean()

        # Tại bar 5: rolling window = lagged[3,4,5] = returns[2,3,4]
        # KHÔNG chứa returns[5] (spike)
        manual = price_with_spike["close"].pct_change(fill_method=None)
        expected_at_5 = manual.iloc[2:5].mean()  # returns[2],[3],[4]

        assert abs(rolling_mean.iloc[5] - expected_at_5) < 1e-10, (
            "Rolling trên lagged phải loại trừ bar hiện tại"
        )


# ════════════════════════════════════════════════════════════════════
# 5. EDGE CASES
# ════════════════════════════════════════════════════════════════════

class TestEdgeCases:

    def test_nan_signal_becomes_flat(self):
        """NaN signal (burn-in) → sized = 0 (FLAT, an toàn)."""
        dates = pd.date_range("2020-01-01", periods=4, freq="D")
        signal = pd.Series([np.nan, np.nan, 1.0, -1.0], index=dates)
        result = fixed_fractional_sizing(signal, fraction=0.5)

        assert result.sized_signal.iloc[0] == 0.0
        assert result.sized_signal.iloc[1] == 0.0
        assert result.sized_signal.iloc[2] == 0.5

    def test_invalid_fraction_zero_raises(self, simple_signal):
        with pytest.raises(ValueError, match=r"fraction phải ∈ \(0, 1\]"):
            fixed_fractional_sizing(simple_signal, fraction=0.0)

    def test_invalid_fraction_negative_raises(self, simple_signal):
        with pytest.raises(ValueError, match=r"fraction phải ∈ \(0, 1\]"):
            fixed_fractional_sizing(simple_signal, fraction=-0.5)

    def test_leverage_fraction_raises(self, simple_signal):
        """fraction > 1 (leverage) → raise, deferred Sprint 3.7."""
        with pytest.raises(ValueError, match="Sprint 3.7"):
            fixed_fractional_sizing(simple_signal, fraction=2.0)

    def test_non_series_signal_raises(self):
        with pytest.raises(TypeError, match="signal phải là pd.Series"):
            fixed_fractional_sizing([1.0, 0.0, -1.0], fraction=0.5)

    def test_empty_signal_raises(self):
        with pytest.raises(ValueError, match="signal rỗng"):
            fixed_fractional_sizing(pd.Series([], dtype=float), fraction=0.5)

    def test_index_mismatch_raises(self, simple_signal):
        """signal index ≠ price_data index → raise."""
        bad_prices = pd.DataFrame(
            {"close": [100.0] * 6},
            index=pd.date_range("2021-01-01", periods=6, freq="D"),
        )
        with pytest.raises(ValueError, match="Index của signal không khớp"):
            validate_sizing_inputs(simple_signal, bad_prices)


# ════════════════════════════════════════════════════════════════════
# 6. CAPPING TESTS (chuẩn bị cho Kelly 3.4b)
# ════════════════════════════════════════════════════════════════════

class TestCapping:
    """
    Verify raw_fraction (trước cap) vs sized_signal (sau cap).
    Đây là cơ chế giải quyết Challenge Q3×Q5 — report Kelly trước cap.
    """

    def test_raw_fraction_preserved_above_cap(self):
        """
        raw_fraction giữ giá trị > 1, sized_signal bị cap về 1.
        Đây là cách Kelly (3.4b) report "muốn bet 3.55 → cap 1.0".
        """
        dates = pd.date_range("2020-01-01", periods=3, freq="D")
        signal = pd.Series([1.0, 1.0, 1.0], index=dates)
        fraction = pd.Series([0.5, 3.55, 2.0], index=dates)  # 2 bar > 1

        sized, raw = apply_fraction_to_signal(signal, fraction)

        # sized bị cap
        assert sized.iloc[1] == 1.0, "sized phải cap về 1.0"
        assert sized.iloc[2] == 1.0
        # raw giữ nguyên để report
        assert raw.iloc[1] == 3.55, "raw_fraction phải giữ 3.55"
        assert raw.iloc[2] == 2.0

    def test_n_capped_counts_correctly(self):
        """n_capped đếm đúng số bar |raw| > 1."""
        dates = pd.date_range("2020-01-01", periods=5, freq="D")
        signal = pd.Series(1.0, index=dates)
        fraction = pd.Series([0.5, 1.5, 0.8, 2.3, 1.0], index=dates)

        sized, raw = apply_fraction_to_signal(signal, fraction)
        result = SizingResult(
            sized_signal=sized, raw_fraction=raw, method="test"
        )

        # 1.5 và 2.3 vượt cap (1.0 không vượt vì dùng >)
        assert result.n_capped == 2
        assert result.max_raw_fraction == 2.3

    def test_short_side_capped_at_negative_one(self):
        """SHORT cũng bị cap ở -1.0."""
        dates = pd.date_range("2020-01-01", periods=2, freq="D")
        signal = pd.Series([-1.0, -1.0], index=dates)
        fraction = pd.Series([0.5, 3.0], index=dates)

        sized, _ = apply_fraction_to_signal(signal, fraction)
        assert sized.iloc[0] == -0.5
        assert sized.iloc[1] == -1.0, "SHORT phải cap ở -1.0"
