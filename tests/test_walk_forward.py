"""
tests/test_walk_forward.py — Sprint 3.6.

Nguyên tắc Meta-29: test phải ĐỦ KHÓ để phân biệt được thứ nó định phân biệt.
Cụ thể ở đây: test rò rỉ phải FAIL nếu ai đó xoá dòng purge, và test phá hoà
phải FAIL nếu ai đó đổi sang "lấy phần tử đầu tiên".
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.validation.splitters import (
    Fold,
    assert_no_leakage,
    folds_to_frame,
    generate_folds,
)
from src.validation.walk_forward import (
    _degradation,
    returns_to_result_frame,
    run_walk_forward,
    select_best,
    stitch_oos_returns,
    walk_forward_efficiency,
)

SPY_N_BARS = 4529
TRAIN, TEST, STEP, PURGE = 1008, 252, 252, 21


# ════════════════════════════════════════════════════════════════════
# SPLITTERS — cấu trúc fold
# ════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="module")
def rolling_folds():
    return generate_folds(
        SPY_N_BARS, TRAIN, TEST, STEP, purge=PURGE, mode="rolling", min_test_size=126
    )


def test_fold_count_matches_specs(rolling_folds):
    """Specs C6 chốt 14 fold trên SPY 2007-2024."""
    assert len(rolling_folds) == 14


def test_last_fold_is_partial_245_bars(rolling_folds):
    """Fold 14 = năm 2024, 245 bar. Chỉ dùng được vì Sharpe số học bất biến
    theo độ dài cửa sổ (C3, đường ii)."""
    last = rolling_folds[-1]
    assert last.n_test == 245
    assert last.is_partial is True
    assert all(f.is_partial is False for f in rolling_folds[:-1])


def test_rolling_train_window_is_constant(rolling_folds):
    """Rolling: mọi fold train đúng train_size - purge = 987 bar."""
    assert {f.n_train for f in rolling_folds} == {TRAIN - PURGE}


def test_anchored_train_grows_monotonically():
    folds = generate_folds(
        SPY_N_BARS, TRAIN, TEST, STEP, purge=PURGE, mode="anchored", min_test_size=126
    )
    n_trains = [f.n_train for f in folds]
    assert all(f.train_start == 0 for f in folds)
    assert n_trains == sorted(n_trains)
    assert len(set(n_trains)) == len(n_trains)


def test_purge_gap_is_exact(rolling_folds):
    """Khe purge phải đúng 21 bar — không 20, không 22."""
    for f in rolling_folds:
        assert f.test_start - f.train_end == PURGE


def test_test_slices_are_contiguous(rolling_folds):
    """Điều kiện bắt buộc để ghép đường equity liền mạch (Q15)."""
    for a, b in zip(rolling_folds, rolling_folds[1:]):
        assert a.test_end == b.test_start


def test_no_leakage_passes(rolling_folds):
    assert_no_leakage(rolling_folds, PURGE)


def test_no_leakage_catches_missing_purge():
    """Test phải ĐỦ KHÓ: nếu ai đó bỏ purge, assert_no_leakage phải bắt được."""
    leaky = [Fold(1, 0, 1008, 1008, 1260, False)]      # train_end chạm test_start
    with pytest.raises(AssertionError, match="L1 RÒ RỈ"):
        assert_no_leakage(leaky, PURGE)


def test_embargo_raises_loudly():
    """Embargo là no-op trong walk-forward tuần tự -> phải GÃY TO, không im lặng."""
    with pytest.raises(ValueError, match="embargo"):
        generate_folds(SPY_N_BARS, TRAIN, TEST, STEP, purge=PURGE, embargo=45)


def test_slices_do_not_overlap_in_data(rolling_folds):
    """Kiểm bằng DỮ LIỆU THẬT, không chỉ bằng chỉ số: không giá trị nào của lát
    train xuất hiện trong lát test cùng fold."""
    s = pd.Series(np.arange(SPY_N_BARS, dtype=float))
    for f in rolling_folds:
        assert set(f.train_slice(s)).isdisjoint(set(f.test_slice(s)))


def test_folds_to_frame_shape(rolling_folds):
    df = folds_to_frame(rolling_folds)
    assert len(df) == 14
    assert df.index.name == "fold_id"


# ════════════════════════════════════════════════════════════════════
# ARGMAX — Q14
# ════════════════════════════════════════════════════════════════════

CANON = ("canon",)
DIST = {("a",): 5.0, ("b",): 1.0, CANON: 0.0, ("c",): 1.0}


def test_select_best_picks_max():
    key, n_tied, fb = select_best({("a",): 0.2, ("b",): 0.9, CANON: 0.5}, DIST, CANON)
    assert (key, n_tied, fb) == (("b",), 1, False)


def test_select_best_skips_nan():
    """NaN = 'không có dữ liệu', KHÔNG phải 'điểm 0'."""
    key, _, fb = select_best({("a",): np.nan, ("b",): -0.3}, DIST, CANON)
    assert key == ("b",) and fb is False


def test_select_best_tie_goes_to_nearest_canonical():
    """Test đủ khó: ('a',) đứng TRƯỚC trong dict nên quy tắc 'lấy cái đầu tiên'
    sẽ chọn nó. Quy tắc đúng phải chọn ('b',) vì gần canonical hơn."""
    key, n_tied, _ = select_best({("a",): 0.7, ("b",): 0.7}, DIST, CANON)
    assert key == ("b",)
    assert n_tied == 2


def test_select_best_tie_at_equal_distance_is_deterministic():
    """('b',) và ('c',) cùng distance 1.0 -> phải tất định, chạy 2 lần như nhau."""
    first = select_best({("c",): 0.7, ("b",): 0.7}, DIST, CANON)[0]
    second = select_best({("b",): 0.7, ("c",): 0.7}, DIST, CANON)[0]
    assert first == second


def test_select_best_all_nan_falls_back_to_canonical():
    key, n_tied, fb = select_best({("a",): np.nan, ("b",): np.nan}, DIST, CANON)
    assert (key, n_tied, fb) == (CANON, 0, True)


# ════════════════════════════════════════════════════════════════════
# DEGRADATION — edge case phát hiện lúc implement
# ════════════════════════════════════════════════════════════════════

def test_degradation_normal():
    assert _degradation(0.4, 0.8) == pytest.approx(0.5)


@pytest.mark.parametrize("is_", [0.0, -0.1, np.nan])
def test_degradation_nan_when_is_not_positive(is_):
    """Sharpe_IS = -0.1, OOS = -0.5 cho tỉ số +5.0 — dương giả. Phải là NaN."""
    assert np.isnan(_degradation(-0.5, is_))


# ════════════════════════════════════════════════════════════════════
# GHÉP ĐƯỜNG EQUITY — Q15
# ════════════════════════════════════════════════════════════════════

def _toy_panel(n=200):
    """Hai tham số giả: A luôn LONG, B luôn SHORT. Đủ để kiểm chi phí chuyển."""
    idx = pd.date_range("2020-01-01", periods=n, freq="B")
    r = pd.Series(np.linspace(0.001, 0.002, n), index=idx)
    return {
        ("A",): pd.DataFrame({"strategy_return": r, "position": 1.0}, index=idx),
        ("B",): pd.DataFrame({"strategy_return": -r, "position": -1.0}, index=idx),
    }


def _toy_folds():
    return [Fold(1, 0, 45, 50, 100, False), Fold(2, 50, 95, 100, 150, False)]


def test_stitch_no_switch_no_adjustment():
    panel, folds = _toy_panel(), _toy_folds()
    out = stitch_oos_returns(panel, folds, {1: ("A",), 2: ("A",)}, 0.0015)
    expected = panel[("A",)]["strategy_return"].iloc[50:150]
    pd.testing.assert_series_equal(out, expected, check_names=False)


def test_stitch_switch_charges_replacement_not_addition():
    """A(+1) -> B(-1): trade_size ĐÚNG = |-1 - (+1)| = 2; panel đã tính
    |-1 - (-1)| = 0. Điều chỉnh = 0.0015 x (2 - 0) = 0.0030, trừ đúng 1 lần."""
    panel, folds = _toy_panel(), _toy_folds()
    out = stitch_oos_returns(panel, folds, {1: ("A",), 2: ("B",)}, 0.0015)
    raw_first_bar_of_fold2 = panel[("B",)]["strategy_return"].iloc[100]
    assert out.iloc[50] == pytest.approx(raw_first_bar_of_fold2 - 0.0030)
    # các bar khác KHÔNG bị đụng vào
    assert out.iloc[51] == pytest.approx(panel[("B",)]["strategy_return"].iloc[101])
    assert len(out) == 100


def test_returns_to_result_frame_matches_engine_formula():
    r = pd.Series([0.1, -0.5, 0.2], index=pd.date_range("2020-01-01", periods=3))
    out = returns_to_result_frame(r, initial_capital=100.0)
    assert out["equity_curve"].tolist() == pytest.approx([110.0, 55.0, 66.0])
    assert out["drawdown"].tolist() == pytest.approx([0.0, -0.5, -0.4])


# ════════════════════════════════════════════════════════════════════
# VÒNG ĐẦY ĐỦ — smoke test với metric giả
# ════════════════════════════════════════════════════════════════════

def test_run_walk_forward_end_to_end():
    panel, folds = _toy_panel(), _toy_folds()
    metric = lambda df: df["strategy_return"].mean() * 1000.0
    dist = {("A",): 0.0, ("B",): 1.0}
    res = run_walk_forward(panel, folds, metric, dist, canonical_key=("A",))

    assert list(res.index) == [1, 2]
    assert (res["theta_star"] == ("A",)).all()      # A dương, B âm
    assert not res["fallback"].any()
    assert np.isfinite(walk_forward_efficiency(res))


# ════════════════════════════════════════════════════════════════════
# VÒNG 2 — CHỐT CHẶN PHƠI NHIỄM + SỬA WFE
# ════════════════════════════════════════════════════════════════════

from src.backtest.metrics import compute_time_in_market
from src.validation.walk_forward import make_exposure_floored_metric


def _sparse_frame(n=300, n_active=6):
    """Chiến lược 'gần như không chơi': chỉ vào lệnh n_active bar, toàn thắng.
    Đây CHÍNH LÀ thứ đã lừa argmax ở vòng 1."""
    idx = pd.date_range("2020-01-01", periods=n, freq="B")
    pos = pd.Series(0.0, index=idx)
    r = pd.Series(0.0, index=idx)
    pos.iloc[10 : 10 + n_active] = 1.0
    r.iloc[10 : 10 + n_active] = 0.02
    eq = 10_000 * (1 + r).cumprod()
    return pd.DataFrame(
        {"strategy_return": r, "position": pos, "equity_curve": eq,
         "drawdown": (eq - eq.cummax()) / eq.cummax()}, index=idx
    )


def _sharpe(df):
    r = df["strategy_return"].dropna()
    s = r.std(ddof=1)
    return np.nan if s == 0 else r.mean() / s * np.sqrt(252)


def test_sparse_strategy_gets_absurdly_high_sharpe_without_floor():
    """Test phải ĐỦ KHÓ: chứng minh lỗ hổng CÓ THẬT trước khi chứng minh đã vá.
    6 lệnh trên 300 bar (TIM = 2%) vẫn cho Sharpe > 2 — mức mà một chiến lược
    thật phải rất giỏi mới đạt được. Đây là thứ đã lừa argmax ở vòng 1."""
    df = _sparse_frame()
    assert compute_time_in_market(df["position"]) < 0.03
    assert _sharpe(df) > 2.0


def test_exposure_floor_rejects_sparse_strategy():
    floored = make_exposure_floored_metric(_sharpe, floor=0.10)
    assert np.isnan(floored(_sparse_frame()))          # TIM 2% < 10% -> loại


def test_exposure_floor_passes_normal_strategy():
    floored = make_exposure_floored_metric(_sharpe, floor=0.10)
    df = _sparse_frame(n=300, n_active=100)            # TIM 33% -> qua
    assert np.isfinite(floored(df))


def test_exposure_floor_boundary_is_inclusive():
    """TIM đúng bằng floor phải ĐƯỢC nhận (>= floor), khớp quy ước 3.2b."""
    floored = make_exposure_floored_metric(_sharpe, floor=0.10)
    assert np.isfinite(floored(_sparse_frame(n=300, n_active=30)))   # TIM = 0.10


def test_exposure_floor_raises_without_position_column():
    floored = make_exposure_floored_metric(_sharpe, floor=0.10)
    df = _sparse_frame().drop(columns=["position"])
    with pytest.raises(KeyError, match="position"):
        floored(df)


def test_wfe_drops_nan_folds_from_both_sides():
    """Lỗi vòng 1: fold OOS=NaN đóng góp 0 cho tử nhưng vẫn tính vào mẫu."""
    res = pd.DataFrame(
        {"sharpe_is": [0.8, 0.8], "sharpe_oos": [0.4, np.nan],
         "fallback": [False, False]}
    )
    # đúng: 0.4/0.8 = 0.5   (sai kiểu cũ: 0.4/1.6 = 0.25)
    assert walk_forward_efficiency(res) == pytest.approx(0.5)


def test_wfe_nan_when_no_usable_fold():
    res = pd.DataFrame(
        {"sharpe_is": [0.8], "sharpe_oos": [np.nan], "fallback": [False]}
    )
    assert np.isnan(walk_forward_efficiency(res))
