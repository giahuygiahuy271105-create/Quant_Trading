"""
tests/test_rsi.py
=================
Sprint 2.4 — Professional-grade tests cho RSI implementation.

Coverage:
    1. Edge cases (Method 4 in Professional guide)
    2. Reference validation against TA-Lib (Method 1)

Cách chạy (từ project root):
    python -m pytest tests/test_rsi.py -v
    hoặc
    python -m tests.test_rsi
"""

import numpy as np
import pandas as pd
import pytest

from src.features.rsi import compute_rsi, _wilders_smoothing


# ════════════════════════════════════════════════════════════════════
# METHOD 4: EDGE CASE TESTS
# ════════════════════════════════════════════════════════════════════

class TestRSIEdgeCases:
    """
    Edge cases mà mọi RSI implementation phải xử lý đúng.
    Nếu bất kỳ test nào fail → có bug ở compute_rsi.
    """

    def test_rsi_all_gains_returns_100(self):
        """14 ngày liên tiếp đều tăng → RSI = 100 (AvgLoss = 0)"""
        # Giá tăng đều 1 đơn vị mỗi ngày trong 30 ngày
        prices = pd.Series(np.arange(100, 130, dtype=float))
        rsi = compute_rsi(prices, window=14)

        # Sau burn-in period (14 ngày), RSI phải = 100
        final_rsi = rsi.iloc[-1]
        assert final_rsi == 100.0, (
            f"Expected RSI=100 for all-gains scenario, got {final_rsi}"
        )
        print(f"✅ All gains → RSI = {final_rsi}")

    def test_rsi_all_losses_returns_0(self):
        """14 ngày liên tiếp đều giảm → RSI = 0 (AvgGain = 0)"""
        prices = pd.Series(np.arange(100, 70, -1, dtype=float))
        rsi = compute_rsi(prices, window=14)

        final_rsi = rsi.iloc[-1]
        assert final_rsi == 0.0, (
            f"Expected RSI=0 for all-losses scenario, got {final_rsi}"
        )
        print(f"✅ All losses → RSI = {final_rsi}")

    def test_rsi_constant_price_returns_50(self):
        """
        Giá không đổi → AvgGain = AvgLoss = 0 → 0/0 undefined.
        Convention: RSI = 50 (không có sức mạnh nào áp đảo).
        Quan trọng: KHÔNG được raise ZeroDivisionError.
        """
        prices = pd.Series([100.0] * 30)

        # Không được crash
        try:
            rsi = compute_rsi(prices, window=14)
        except ZeroDivisionError:
            pytest.fail("compute_rsi crashed on constant price — must handle 0/0")

        # RSI phải = 50 theo convention
        # Note: Burn-in period vẫn NaN, chỉ check các giá trị non-NaN
        valid_rsi = rsi.dropna()
        if len(valid_rsi) > 0:
            assert (valid_rsi == 50.0).all(), (
                f"Expected all RSI=50 for constant price, got: {valid_rsi.unique()}"
            )
        print(f"✅ Constant price → RSI = 50 (no crash)")

    def test_rsi_burn_in_returns_nan(self):
        """N ngày đầu (burn-in) phải là NaN."""
        prices = pd.Series(np.random.uniform(100, 110, 30))
        rsi = compute_rsi(prices, window=14)

        # 14 giá trị đầu phải là NaN (không đủ data)
        # Note: giá trị thứ 14 (index 13) là burn-in cuối, index 14 là RSI đầu tiên
        for i in range(14):
            assert pd.isna(rsi.iloc[i]), (
                f"Expected NaN at index {i}, got {rsi.iloc[i]}"
            )

        # Từ index 14 trở đi, phải có giá trị
        assert not pd.isna(rsi.iloc[14]), "Expected valid RSI at index 14"
        print(f"✅ Burn-in period (14 days) → NaN, valid from day 15")

    def test_rsi_balanced_returns_near_50(self):
        """
        Gain và Loss xen kẽ đều nhau → RSI ≈ 50.
        Note: không chính xác 50 vì SMMA có initial value effect.
        """
        # Zigzag: +1, -1, +1, -1, ...
        n = 40
        changes = np.array([1 if i % 2 == 0 else -1 for i in range(n)], dtype=float)
        prices = pd.Series(100 + np.cumsum(changes))
        rsi = compute_rsi(prices, window=14)

        # RSI cuối kỳ phải gần 50 (tolerance 5)
        final_rsi = rsi.iloc[-1]
        assert 45 <= final_rsi <= 55, (
            f"Expected RSI near 50 for balanced series, got {final_rsi}"
        )
        print(f"✅ Balanced series → RSI = {final_rsi:.2f} (near 50)")

    def test_rsi_bounded_range(self):
        """RSI luôn trong [0, 100]."""
        np.random.seed(42)
        prices = pd.Series(100 + np.cumsum(np.random.normal(0, 1, 200)))
        rsi = compute_rsi(prices, window=14).dropna()

        assert (rsi >= 0).all(), f"RSI có giá trị < 0: min = {rsi.min()}"
        assert (rsi <= 100).all(), f"RSI có giá trị > 100: max = {rsi.max()}"
        print(f"✅ RSI bounded in [0, 100]: min={rsi.min():.2f}, max={rsi.max():.2f}")


# ════════════════════════════════════════════════════════════════════
# METHOD 1: TA-LIB REFERENCE VALIDATION
# ════════════════════════════════════════════════════════════════════

class TestRSIvsTALib:
    """
    Compare my RSI with TA-Lib (industry standard).
    Nếu diff > 0.5 → có bug về SMMA hoặc initial value.
    """

    def test_rsi_matches_talib_on_random_walk(self):
        """RSI của tôi phải match TA-Lib trong tolerance 0.5"""
        try:
            import talib
        except ImportError:
            pytest.skip("TA-Lib not installed, skipping reference validation")

        # Random walk dài 500 ngày
        np.random.seed(42)
        prices_np = 100 + np.cumsum(np.random.normal(0, 1, 500))
        prices = pd.Series(prices_np)

        # My implementation
        my_rsi = compute_rsi(prices, window=14)

        # TA-Lib reference
        talib_rsi = pd.Series(talib.RSI(prices_np, timeperiod=14), index=prices.index)

        # So sánh sau burn-in period
        diff = (my_rsi - talib_rsi).dropna()

        max_diff = diff.abs().max()
        mean_diff = diff.abs().mean()

        print(f"\n  📊 RSI vs TA-Lib comparison:")
        print(f"     Max abs diff : {max_diff:.4f}")
        print(f"     Mean abs diff: {mean_diff:.4f}")
        print(f"     Tolerance    : 0.5")

        assert max_diff < 0.5, (
            f"RSI implementation lệch quá lớn so với TA-Lib!\n"
            f"Max diff = {max_diff:.4f} (tolerance 0.5)\n"
            f"Có thể lỗi ở SMMA smoothing hoặc initial value."
        )

    def test_rsi_matches_talib_on_ORCL_if_exists(self):
        """Test trên dữ liệu ORCL thật nếu có sẵn"""
        try:
            import talib
        except ImportError:
            pytest.skip("TA-Lib not installed")

        from pathlib import Path
        root = Path(__file__).resolve().parent.parent
        orcl_path = root / "data" / "processed" / "ORCL_processed.parquet"

        if not orcl_path.exists():
            pytest.skip("ORCL data not found — chạy DataHandler.run_pipeline() trước")

        df = pd.read_parquet(orcl_path)
        prices = df["close"]

        my_rsi = compute_rsi(prices, window=14)
        talib_rsi = pd.Series(
            talib.RSI(prices.values, timeperiod=14),
            index=prices.index
        )

        diff = (my_rsi - talib_rsi).dropna()
        max_diff = diff.abs().max()

        print(f"\n  📊 RSI vs TA-Lib on real ORCL data:")
        print(f"     Days tested  : {len(diff)}")
        print(f"     Max abs diff : {max_diff:.4f}")

        assert max_diff < 0.5, (
            f"RSI lệch so với TA-Lib trên ORCL thật: {max_diff:.4f}"
        )


# ════════════════════════════════════════════════════════════════════
# STANDALONE RUN (nếu không dùng pytest)
# ════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("\n" + "█" * 60)
    print("  TEST SUITE: RSI Implementation (Professional-grade)")
    print("█" * 60)

    edge = TestRSIEdgeCases()
    talib_tests = TestRSIvsTALib()

    print("\n▶ Method 4: Edge Case Tests")
    print("─" * 60)
    edge.test_rsi_all_gains_returns_100()
    edge.test_rsi_all_losses_returns_0()
    edge.test_rsi_constant_price_returns_50()
    edge.test_rsi_burn_in_returns_nan()
    edge.test_rsi_balanced_returns_near_50()
    edge.test_rsi_bounded_range()

    print("\n▶ Method 1: TA-Lib Reference Validation")
    print("─" * 60)
    try:
        talib_tests.test_rsi_matches_talib_on_random_walk()
        print("✅ RSI matches TA-Lib within tolerance 0.5 (random walk)")

        try:
            talib_tests.test_rsi_matches_talib_on_ORCL_if_exists()
            print("✅ RSI matches TA-Lib on ORCL real data")
        except Exception as e:
            print(f"⚠️  ORCL test skipped: {e}")

    except ImportError:
        print("⚠️  TA-Lib not installed → skipping reference validation")
        print("    Install: conda install -c conda-forge ta-lib")

    print("\n" + "█" * 60)
    print("  ✅ TEST SUITE COMPLETED")
    print("█" * 60 + "\n")
