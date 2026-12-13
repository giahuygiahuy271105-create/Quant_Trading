"""
tests/test_wrapper.py
=====================
Sprint 3.1b — Test suite cho MultiAssetBacktestWrapper.

Test categories:
1. Contract test: wrapper output khớp engine core cho từng ticker
2. Independence test: mỗi ticker độc lập, không cross-asset interaction
3. Save test: save_to_dir tạo file đúng
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.backtest import (
    BacktestEngine,
    MultiAssetBacktestWrapper,
    run_multi_asset_backtest,
)


# ══════════════════════════════════════════════════════════════════════
# FIXTURES
# ══════════════════════════════════════════════════════════════════════

@pytest.fixture
def two_ticker_data():
    """Toy data cho 2 tickers khác nhau (khác giá, khác signals)."""
    dates = pd.date_range("2024-01-01", periods=10, freq="D")

    ticker_a = pd.DataFrame(
        {"close": [100, 110, 105, 115, 120, 110, 105, 100, 110, 120]},
        index=dates,
    )
    signal_a = pd.Series(1.0, index=dates)  # LONG mọi ngày

    ticker_b = pd.DataFrame(
        {"close": [50, 45, 55, 52, 48, 60, 55, 65, 60, 70]},
        index=dates,
    )
    signal_b = pd.Series(-1.0, index=dates)  # SHORT mọi ngày

    return {
        "AAA": (ticker_a, signal_a),
        "BBB": (ticker_b, signal_b),
    }


# ══════════════════════════════════════════════════════════════════════
# CONTRACT TESTS
# ══════════════════════════════════════════════════════════════════════

class TestWrapperContract:
    """Wrapper output phải khớp engine core khi chạy độc lập từng ticker."""

    def test_wrapper_matches_engine_per_ticker(self, two_ticker_data):
        """Wrapper.run() cho ticker A = Engine.run() cho ticker A."""
        wrapper = MultiAssetBacktestWrapper(initial_capital_per_ticker=10_000)
        engine = BacktestEngine(initial_capital=10_000)

        wrapper_results = wrapper.run(two_ticker_data)

        for ticker, (price_data, signal) in two_ticker_data.items():
            engine_result = engine.run(price_data, signal)
            pd.testing.assert_frame_equal(
                wrapper_results[ticker], engine_result,
                check_exact=True,
            )

    def test_output_has_all_tickers(self, two_ticker_data):
        """Output dict phải có key cho mọi ticker input."""
        wrapper = MultiAssetBacktestWrapper()
        results = wrapper.run(two_ticker_data)
        assert set(results.keys()) == set(two_ticker_data.keys())

    def test_output_columns_correct(self, two_ticker_data):
        """Mỗi ticker result phải có 6 cột chuẩn engine."""
        wrapper = MultiAssetBacktestWrapper()
        results = wrapper.run(two_ticker_data)

        expected_cols = {
            "signal", "position", "asset_return",
            "transaction_cost", "borrow_cost",
            "strategy_return", "equity_curve", "drawdown",
        }
        for ticker, result in results.items():
            assert set(result.columns) == expected_cols


# ══════════════════════════════════════════════════════════════════════
# INDEPENDENCE TESTS
# ══════════════════════════════════════════════════════════════════════

class TestWrapperIndependence:
    """
    Verify: mỗi ticker chạy hoàn toàn độc lập.
    Đây là guard chống bug "cross-asset leakage" ở tương lai.
    """

    def test_ticker_a_result_unchanged_when_b_removed(self, two_ticker_data):
        """
        Kết quả cho ticker A phải giống hệt dù có ticker B hay không.
        Nếu wrapper vô tình share state, remove B sẽ đổi result A.
        """
        wrapper = MultiAssetBacktestWrapper()

        # Chạy cả 2
        results_both = wrapper.run(two_ticker_data)

        # Chỉ chạy A
        only_a = {"AAA": two_ticker_data["AAA"]}
        results_only_a = wrapper.run(only_a)

        pd.testing.assert_frame_equal(
            results_both["AAA"], results_only_a["AAA"],
            check_exact=True,
        )


# ══════════════════════════════════════════════════════════════════════
# SAVE TESTS
# ══════════════════════════════════════════════════════════════════════

class TestWrapperSave:
    """Verify save_to_dir behavior."""

    def test_save_to_dir_creates_files(self, two_ticker_data, tmp_path):
        """Với save_to_dir, mỗi ticker → 1 parquet file riêng."""
        wrapper = MultiAssetBacktestWrapper()
        save_dir = tmp_path / "backtest_output"
        wrapper.run(two_ticker_data, save_to_dir=save_dir)

        assert (save_dir / "AAA_backtest.parquet").exists()
        assert (save_dir / "BBB_backtest.parquet").exists()

    def test_saved_data_round_trip(self, two_ticker_data, tmp_path):
        """Data đọc lại từ file phải khớp result in-memory.

        Note: parquet không lưu DatetimeIndex.freq, dùng check_freq=False.
        """
        wrapper = MultiAssetBacktestWrapper()
        save_dir = tmp_path / "backtest_output"
        results = wrapper.run(two_ticker_data, save_to_dir=save_dir)

        loaded = pd.read_parquet(save_dir / "AAA_backtest.parquet")
        pd.testing.assert_frame_equal(loaded, results["AAA"], check_freq=False)

    def test_no_save_when_dir_none(self, two_ticker_data, tmp_path):
        """Với save_to_dir=None, không tạo file gì."""
        wrapper = MultiAssetBacktestWrapper()
        wrapper.run(two_ticker_data, save_to_dir=None)

        # tmp_path phải rỗng (không có file nào tạo ra)
        assert list(tmp_path.iterdir()) == []


# ══════════════════════════════════════════════════════════════════════
# FUNCTIONAL API
# ══════════════════════════════════════════════════════════════════════

class TestFunctionalAPI:
    """Verify functional wrapper run_multi_asset_backtest."""

    def test_functional_matches_class(self, two_ticker_data):
        result_functional = run_multi_asset_backtest(
            two_ticker_data, initial_capital_per_ticker=10_000
        )
        wrapper = MultiAssetBacktestWrapper(initial_capital_per_ticker=10_000)
        result_class = wrapper.run(two_ticker_data)

        for ticker in two_ticker_data:
            pd.testing.assert_frame_equal(
                result_functional[ticker], result_class[ticker]
            )