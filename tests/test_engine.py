"""
tests/test_engine.py
====================
Sprint 3.1 — Test suite cho BacktestEngine.

TEST CATEGORIES
---------------
1. GOLDEN TESTS (3): validate engine đúng bằng scenarios có analytical answer
    Golden 1 — Perfect Foresight: sanity check anti look-ahead + PnL logic
    Golden 2 — Buy & Hold Reference: equity phải khớp price ratio
    Golden 3 — Module 2 SMA Reference: skipped ở đây, chạy ở Step 4 với data ORCL

2. CONTINUOUS POSITION TESTS: verify domain [-1, +1] không phải chỉ discrete
    (Chuẩn bị cho Sprint 3.4 Kelly/Vol Target)

3. EDGE CASES: index mismatch, NaN handling, domain violation, cost mechanics

Chạy: pytest tests/test_engine.py -v
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import pytest

from src.backtest.engine import BacktestEngine, run_backtest


# ════════════════════════════════════════════════════════════════════
# FIXTURES
# ════════════════════════════════════════════════════════════════════

@pytest.fixture
def sample_prices():
    """
    10 ngày dữ liệu giá đơn giản. Không có randomness → reproducible.
    Giá: 100 → 110 → 105 → 115 → 120 → 110 → 105 → 100 → 110 → 120
    Simple returns tương ứng: NaN, +10%, -4.55%, +9.52%, +4.35%, -8.33%, ...
    """
    dates = pd.date_range("2024-01-01", periods=10, freq="D")
    prices = [100.0, 110.0, 105.0, 115.0, 120.0, 110.0, 105.0, 100.0, 110.0, 120.0]
    return pd.DataFrame({"close": prices}, index=dates)


@pytest.fixture
def flat_signal(sample_prices):
    """Signal = 0 mọi ngày (always FLAT)."""
    return pd.Series(0.0, index=sample_prices.index, name="signal")


@pytest.fixture
def buy_and_hold_signal(sample_prices):
    """Signal = +1 mọi ngày (always LONG full size)."""
    return pd.Series(1.0, index=sample_prices.index, name="signal")


# ════════════════════════════════════════════════════════════════════
# GOLDEN TEST 1 — PERFECT FORESIGHT
# ════════════════════════════════════════════════════════════════════

class TestGoldenPerfectForesight:
    """
    Perfect Foresight test:
        Nếu signal(t) = sign(asset_return(t+1)) — tức "biết trước tương lai" —
        thì strategy phải LUÔN LÃI (equity monotonic tăng, drawdown ≤ 0).

    Ý nghĩa:
        1. Verify anti look-ahead: nếu engine sai (không shift), test này sẽ
           lệch vì signal(t) đại diện cho quyết định "sau khi biết" return(t).
        2. Verify PnL logic: position × return phải cho profit khi position
           cùng dấu với return đã shifted.

    Lưu ý quan trọng — cách construct perfect foresight signal đúng:
        signal[t] = sign(asset_return[t+1])
        → sau khi engine shift(1): position[t+1] = signal[t] = sign(return[t+1])
        → strategy_return[t+1] = sign(return[t+1]) × return[t+1] = |return[t+1]| ≥ 0
    """

    def test_perfect_foresight_monotonic_equity(self, sample_prices):
        # Compute asset_return trước để build perfect signal
        asset_return = sample_prices["close"].pct_change(fill_method=None)

        # Perfect signal: signal(t) = sign(return(t+1))
        # Vì engine sẽ shift(1) → position(t+1) = signal(t) = sign(return(t+1))
        perfect_signal = np.sign(asset_return.shift(-1)).fillna(0.0)

        engine = BacktestEngine(initial_capital=10_000)
        result = engine.run(sample_prices, perfect_signal)

        # Assertion 1: strategy_return ≥ 0 mọi ngày có trading
        #   (loại bỏ NaN ở bar đầu vì chưa có position)
        strategy_returns = result["strategy_return"].dropna()
        assert (strategy_returns >= -1e-10).all(), (
            "Perfect foresight phải cho strategy_return ≥ 0. "
            f"Có {(strategy_returns < 0).sum()} ngày lỗ."
        )

        # Assertion 2: equity_curve monotonic non-decreasing
        equity = result["equity_curve"].dropna()
        assert (equity.diff().dropna() >= -1e-10).all(), (
            "Equity curve phải monotonic tăng với perfect foresight."
        )

        # Assertion 3: drawdown ≡ 0 (không bao giờ dưới peak)
        drawdown = result["drawdown"].dropna()
        assert (drawdown >= -1e-10).all(), (
            f"Drawdown phải ≥ 0 với perfect foresight. Min: {drawdown.min()}"
        )


# ════════════════════════════════════════════════════════════════════
# GOLDEN TEST 2 — BUY AND HOLD REFERENCE
# ════════════════════════════════════════════════════════════════════

class TestGoldenBuyAndHold:
    """
    Buy & Hold test:
        signal = +1 mọi ngày → position (sau shift) = +1 từ bar 2 trở đi
        → strategy_return từ bar 2 = 1 × asset_return = asset_return
        → equity_curve từ bar 2 phải tăng/giảm CHÍNH XÁC theo price ratio.

    Analytical check:
        equity_curve[T] / equity_curve[0] = price[T] / price[1]
        (không phải price[0] vì bar đầu chưa có position — position[0] = 0)

    Ý nghĩa:
        Nếu equity != price ratio → return computation sai.
    """

    def test_buy_hold_matches_price_ratio(
        self, sample_prices, buy_and_hold_signal
    ):
        engine = BacktestEngine(initial_capital=10_000, commission=0.0, slippage=0.0)
        result = engine.run(sample_prices, buy_and_hold_signal)

        # Bar 0: position = 0 (shift NaN → fillna 0), strategy_return = 0
        # Bar 1 trở đi: position = 1, strategy_return = asset_return
        # → equity[T] = initial × Π(1 + asset_return[1..T])
        #             = initial × (price[T] / price[0])
        # Vì (1+r_1)(1+r_2)...(1+r_T) = P_T/P_0 với simple returns

        final_equity = result["equity_curve"].iloc[-1]
        initial_price = sample_prices["close"].iloc[0]
        final_price = sample_prices["close"].iloc[-1]
        expected_final_equity = 10_000 * (final_price / initial_price)

        assert abs(final_equity - expected_final_equity) < 1e-6, (
            f"Buy & Hold equity {final_equity} != expected "
            f"{expected_final_equity} (price ratio × initial capital)"
        )

    def test_buy_hold_position_correct(
        self, sample_prices, buy_and_hold_signal
    ):
        """Position ở bar 0 phải là 0 (NaN sau shift, fillna(0)); bar 1+ phải là 1."""
        engine = BacktestEngine()
        result = engine.run(sample_prices, buy_and_hold_signal)

        assert result["position"].iloc[0] == 0.0, (
            "Bar đầu tiên position phải = 0 (shift NaN → fillna 0)"
        )
        assert (result["position"].iloc[1:] == 1.0).all(), (
            "Bar 1+ position phải = 1.0 với Buy & Hold"
        )


# ════════════════════════════════════════════════════════════════════
# GOLDEN TEST 3 — MODULE 2 SMA REFERENCE
# ════════════════════════════════════════════════════════════════════
# Test này CẦN data ORCL processed từ Module 1 → chạy ở Step 4 (Sprint 3.1a
# validation), không chạy ở test suite này.
#
# Reference target: SMA Crossover (20, 50) trên ORCL 2020-2024 phải cho
# net return ≈ +51.77% (từ Handover Note Section 5).
#
# Nếu lệch:
#   - Đúng: có bug ở engine mới hoặc ở Module 2 backtest cũ
#   - Đúng: convention khác (bar 0 position=0 vs NaN handling khác)
# → Debug ở Step 4.
# ════════════════════════════════════════════════════════════════════


# ════════════════════════════════════════════════════════════════════
# CONTINUOUS POSITION TESTS
# ════════════════════════════════════════════════════════════════════

class TestContinuousPositions:
    """
    Verify engine handle continuous positions ∈ [-1, +1] đúng.
    Module 2 dùng discrete {-1, 0, +1} nhưng engine phải sẵn sàng cho
    Sprint 3.4 (Kelly, Vol Target trả về continuous).
    """

    def test_half_position(self, sample_prices):
        """Position = 0.5 → strategy_return = 0.5 × asset_return."""
        signal = pd.Series(0.5, index=sample_prices.index)
        engine = BacktestEngine()
        result = engine.run(sample_prices, signal)

        asset_return = sample_prices["close"].pct_change(fill_method=None)

        # Bar 1+ (bar 0 position=0 sau shift)
        expected_return = 0.5 * asset_return.iloc[1]
        actual_return = result["strategy_return"].iloc[1]
        assert abs(actual_return - expected_return) < 1e-10, (
            f"Half position: expected {expected_return}, got {actual_return}"
        )

    def test_mixed_continuous_signal(self, sample_prices):
        """
        Signal = [0.5, 0.3, -0.7, 0, 0.8, -0.5, 1.0, -1.0, 0, 0.5]
        Verify strategy_return chính xác cho mỗi bar.
        """
        signal_values = [0.5, 0.3, -0.7, 0.0, 0.8, -0.5, 1.0, -1.0, 0.0, 0.5]
        signal = pd.Series(signal_values, index=sample_prices.index)

        engine = BacktestEngine()
        result = engine.run(sample_prices, signal)

        asset_return = sample_prices["close"].pct_change(fill_method=None)

        # Expected position sau shift (bar 0 = 0)
        expected_position = [0.0] + signal_values[:-1]

        for i in range(10):
            assert abs(result["position"].iloc[i] - expected_position[i]) < 1e-10, (
                f"Bar {i}: position expected {expected_position[i]}, "
                f"got {result['position'].iloc[i]}"
            )

        # Expected strategy_return (bar 0 = NaN vì asset_return NaN)
        for i in range(1, 10):
            expected = expected_position[i] * asset_return.iloc[i]
            actual = result["strategy_return"].iloc[i]
            assert abs(actual - expected) < 1e-10, (
                f"Bar {i}: strategy_return expected {expected}, got {actual}"
            )


# ════════════════════════════════════════════════════════════════════
# EDGE CASES
# ════════════════════════════════════════════════════════════════════

class TestEdgeCases:
    """
    Edge cases: index alignment, NaN handling, domain violation,
    cost mechanics, empty inputs.
    """

    def test_index_mismatch_raises(self, sample_prices):
        """Signal index không khớp price → ValueError (Risk 1 convention)."""
        wrong_index = pd.date_range("2025-01-01", periods=10, freq="D")
        signal = pd.Series(1.0, index=wrong_index)

        engine = BacktestEngine()
        with pytest.raises(ValueError, match="Index của signal không khớp"):
            engine.run(sample_prices, signal)

    def test_signal_length_mismatch_raises(self, sample_prices):
        """Signal ngắn hơn price → ValueError."""
        short_signal = pd.Series(
            1.0, index=sample_prices.index[:5]
        )

        engine = BacktestEngine()
        with pytest.raises(ValueError):
            engine.run(sample_prices, short_signal)

    def test_missing_price_column_raises(self, sample_prices):
        """price_col không tồn tại → KeyError."""
        signal = pd.Series(1.0, index=sample_prices.index)
        engine = BacktestEngine()
        with pytest.raises(KeyError, match="không tồn tại"):
            engine.run(sample_prices, signal, price_col="open")

    def test_nan_signal_treated_as_flat(self, sample_prices):
        """
        Signal NaN → position (sau shift+fillna) = 0 → strategy_return = 0.
        Convention Điểm 1 Risk 1: NaN = FLAT.
        """
        signal_values = [np.nan, np.nan, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]
        signal = pd.Series(signal_values, index=sample_prices.index)

        # Suppress NaN warning (dưới threshold 30% ở đây thực tế = 20% nên OK)
        engine = BacktestEngine()
        result = engine.run(sample_prices, signal)

        # Bar 0: shift NaN → 0
        # Bar 1: signal[0] = NaN → shift → NaN → fillna(0) → 0
        # Bar 2: signal[1] = NaN → shift → NaN → fillna(0) → 0
        # Bar 3+: signal[2..] = 1 → shift → position = 1
        assert result["position"].iloc[0] == 0.0
        assert result["position"].iloc[1] == 0.0
        assert result["position"].iloc[2] == 0.0
        assert result["position"].iloc[3] == 1.0

    def test_nan_warning_emitted_above_threshold(self, sample_prices):
        """
        Nếu > 30% signal là NaN → UserWarning.
        6/10 = 60% NaN sẽ trigger warning.
        """
        signal_values = [np.nan] * 6 + [1.0] * 4
        signal = pd.Series(signal_values, index=sample_prices.index)

        engine = BacktestEngine(nan_warning_threshold=0.30)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            engine.run(sample_prices, signal)
            nan_warnings = [w for w in caught if "NaN" in str(w.message)]
            assert len(nan_warnings) > 0, "Expected NaN ratio warning."

    def test_out_of_domain_signal_clipped(self, sample_prices):
        """
        Signal = 2.0 (ngoài [-1, +1]) → engine clip về 1.0 + WARN.
        Defense in depth chống bug ở strategy layer.
        """
        signal = pd.Series(2.0, index=sample_prices.index)

        engine = BacktestEngine()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = engine.run(sample_prices, signal)
            domain_warnings = [
                w for w in caught if "ngoài [-1, +1]" in str(w.message)
            ]
            assert len(domain_warnings) > 0, "Expected out-of-domain warning."

        # Position phải bị clip về 1.0
        assert (result["position"].iloc[1:] == 1.0).all()

    def test_transaction_cost_reduces_returns(self, sample_prices):
        """
        GOLDEN TEST 1 (Sprint 3.3): commission + slippage per-execution.

        Với cost > 0, strategy có chuyển đổi position sẽ bị trừ cost.

        Note timing:
            - Signal đổi ở bar 5 (từ +1 sang -1)
            - Position đổi ở bar 6 (do shift(1)) — trade_size ở bar 6 = 2.0
            - Cost apply ở bar 6, không phải bar 5
        """
        signal_values = [1.0] * 5 + [-1.0] * 5
        signal = pd.Series(signal_values, index=sample_prices.index)

        # Không cost
        engine_free = BacktestEngine(commission=0.0, slippage=0.0)
        result_free = engine_free.run(sample_prices, signal)

        # commission 0.1% + slippage 0.05% = 0.15% total per execution
        engine_cost = BacktestEngine(commission=0.001, slippage=0.0005)
        result_cost = engine_cost.run(sample_prices, signal)

        # Bar 6: position +1 → -1 → trade_size = 2.0
        # transaction_cost bar 6 = (0.001 + 0.0005) × 2 = 0.003
        expected_diff_bar_6 = -0.003
        actual_diff_bar_6 = (
            result_cost["strategy_return"].iloc[6]
            - result_free["strategy_return"].iloc[6]
        )
        assert abs(actual_diff_bar_6 - expected_diff_bar_6) < 1e-10, (
            f"Bar 6 cost diff expected {expected_diff_bar_6}, got {actual_diff_bar_6}"
        )

        # Verify transaction_cost column đúng
        assert abs(result_cost["transaction_cost"].iloc[6] - 0.003) < 1e-10

        # Bar 5 KHÔNG có cost (position chưa đổi do shift)
        assert abs(result_cost["transaction_cost"].iloc[5]) < 1e-10

    def test_borrow_cost_only_when_short(self, sample_prices):
        """
        GOLDEN TEST 2 (Sprint 3.3): borrow cost per-time, chỉ khi SHORT.

        - Long-only signal → borrow_cost = 0 mọi bar
        - Short signal → borrow_cost = (borrow_rate/252) × |short position| mỗi bar
        """
        # Long-only
        long_signal = pd.Series(1.0, index=sample_prices.index)
        engine = BacktestEngine(borrow_rate=0.03)  # 3%/năm
        result_long = engine.run(sample_prices, long_signal)
        assert (result_long["borrow_cost"] == 0.0).all(), (
            "Long-only phải có borrow_cost = 0 mọi bar"
        )

        # Short-only
        short_signal = pd.Series(-1.0, index=sample_prices.index)
        result_short = engine.run(sample_prices, short_signal)

        # Bar 0: position = 0 (shift NaN) → borrow = 0
        # Bar 1+: position = -1 → borrow = (0.03/252) × 1
        expected_daily_borrow = 0.03 / 252
        assert abs(result_short["borrow_cost"].iloc[0]) < 1e-12  # bar 0 flat
        assert abs(result_short["borrow_cost"].iloc[1] - expected_daily_borrow) < 1e-12

    def test_borrow_cost_proportional_to_short_size(self, sample_prices):
        """
        GOLDEN TEST 3 (Sprint 3.3): borrow proportional với short size.
        position -0.5 → nửa borrow cost so với position -1.0.
        """
        half_short = pd.Series(-0.5, index=sample_prices.index)
        engine = BacktestEngine(borrow_rate=0.03)
        result = engine.run(sample_prices, half_short)

        # Bar 1+: position = -0.5 → borrow = (0.03/252) × 0.5
        expected = (0.03 / 252) * 0.5
        assert abs(result["borrow_cost"].iloc[1] - expected) < 1e-12

    def test_borrow_cost_accumulates_over_holding(self, sample_prices):
        """
        GOLDEN TEST 4 (Sprint 3.3): borrow cost cộng dồn per-bar
        = per-holding-period (không cần track holding explicit).

        SHORT 9 bars (bar 1-9) → tổng borrow = 9 × daily_rate.
        """
        short_signal = pd.Series(-1.0, index=sample_prices.index)
        engine = BacktestEngine(borrow_rate=0.03)
        result = engine.run(sample_prices, short_signal)

        # Bar 0 flat (shift), bar 1-9 short → 9 bars có borrow
        daily = 0.03 / 252
        total_borrow = result["borrow_cost"].sum()
        expected_total = 9 * daily  # 9 bars short
        assert abs(total_borrow - expected_total) < 1e-12, (
            f"Total borrow expected {expected_total}, got {total_borrow}"
        )

    def test_output_columns_correct(self, sample_prices, buy_and_hold_signal):
        """Output phải có đúng 8 cột (Sprint 3.3: thêm transaction_cost, borrow_cost)."""
        engine = BacktestEngine()
        result = engine.run(sample_prices, buy_and_hold_signal)
        expected_columns = {
            "signal", "position", "asset_return",
            "transaction_cost", "borrow_cost",
            "strategy_return", "equity_curve", "drawdown"
        }
        assert set(result.columns) == expected_columns

    def test_output_index_matches_input(self, sample_prices, buy_and_hold_signal):
        """Output index phải khớp input."""
        engine = BacktestEngine()
        result = engine.run(sample_prices, buy_and_hold_signal)
        assert result.index.equals(sample_prices.index)

    def test_flat_signal_zero_equity_change(self, sample_prices, flat_signal):
        """Signal = 0 → strategy_return = 0 → equity không đổi."""
        engine = BacktestEngine(initial_capital=10_000)
        result = engine.run(sample_prices, flat_signal)

        assert (result["equity_curve"] == 10_000).all(), (
            "Signal FLAT phải giữ equity = initial_capital"
        )
        assert (result["drawdown"] == 0.0).all()


# ════════════════════════════════════════════════════════════════════
# CONSTRUCTOR VALIDATION
# ════════════════════════════════════════════════════════════════════

class TestConstructorValidation:
    """Validate BacktestEngine constructor parameters."""

    def test_negative_capital_raises(self):
        with pytest.raises(ValueError, match="initial_capital phải > 0"):
            BacktestEngine(initial_capital=-100)

    def test_zero_capital_raises(self):
        with pytest.raises(ValueError, match="initial_capital phải > 0"):
            BacktestEngine(initial_capital=0)

    def test_negative_commission_raises(self):
        with pytest.raises(ValueError, match="commission phải ≥ 0"):
            BacktestEngine(commission=-0.001)

    def test_negative_slippage_raises(self):
        with pytest.raises(ValueError, match="slippage phải ≥ 0"):
            BacktestEngine(slippage=-0.001)

    def test_negative_borrow_rate_raises(self):
        with pytest.raises(ValueError, match="borrow_rate phải ≥ 0"):
            BacktestEngine(borrow_rate=-0.01)

    def test_invalid_nan_threshold_raises(self):
        with pytest.raises(ValueError):
            BacktestEngine(nan_warning_threshold=1.5)
        with pytest.raises(ValueError):
            BacktestEngine(nan_warning_threshold=-0.1)


# ════════════════════════════════════════════════════════════════════
# FUNCTIONAL API
# ════════════════════════════════════════════════════════════════════

class TestFunctionalAPI:
    """Verify run_backtest wrapper cho notebooks."""

    def test_run_backtest_matches_class_api(
        self, sample_prices, buy_and_hold_signal
    ):
        """functional và class API phải cho kết quả identical."""
        result_functional = run_backtest(
            sample_prices, buy_and_hold_signal, initial_capital=10_000
        )
        engine = BacktestEngine(initial_capital=10_000)
        result_class = engine.run(sample_prices, buy_and_hold_signal)

        pd.testing.assert_frame_equal(result_functional, result_class)