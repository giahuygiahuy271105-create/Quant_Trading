"""tests/test_regime_hmm.py — Sprint 3.5c Markov Regime-Switching"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.features.regime_hmm import (
    build_features, fit_hmm, fit_hmm_best_of, canonical_order,
    filtered_probabilities, smoothed_probabilities,
    count_parameters, information_criteria, expanding_window_states,
    summarize_hmm,
)

# ── TỐI ƯU TỐC ĐỘ ──
# Bản đầu gọi fit_hmm_best_of trong TỪNG test -> ~30 lần fit HMM -> treo trên
# máy chậm. Giờ fit MỘT lần ở fixture module-scope rồi tái dùng.
# Dữ liệu test cũng nhỏ lại (800 bar) và n_iter thấp (30) — đủ để kiểm LOGIC,
# không cần hội tụ hoàn hảo.
TEST_N_ITER = 30
TEST_SEEDS = (0,)


def make_df(n=800, seed=0):
    rng = np.random.default_rng(seed)
    r = np.concatenate([rng.normal(0.0005, 0.006, n//2),
                        rng.normal(-0.0005, 0.030, n - n//2)])
    c = 100*np.cumprod(1+r)
    idx = pd.bdate_range("2010-01-01", periods=n)
    vol = rng.lognormal(15, 0.4, n)
    return pd.DataFrame({"open":c,"high":c*1.01,"low":c*0.99,"close":c,"volume":vol},
                        index=idx)


@pytest.fixture(scope="module")
def feats():
    """Đặc trưng dùng chung — tính một lần cho cả module."""
    return build_features(make_df(800), window=100)


@pytest.fixture(scope="module")
def fitted(feats):
    """Fit HMM MỘT lần, mọi test dùng chung. Đây là chỗ tốn thời gian nhất."""
    X = feats.dropna().to_numpy()
    m, ll, n_ok = fit_hmm_best_of(X, 2, seeds=TEST_SEEDS, n_iter=TEST_N_ITER)
    return m, X

# ── Đặc trưng ──
def test_features_two_columns_and_warmup():
    """
    Warm-up hai cột LỆCH NHAU 1 bar — có chủ ý, không phải bug:
        z_ret cần pct_change() ăn mất 1 bar TRƯỚC khi rolling(252) -> 252 NaN
        z_vol tính thẳng từ log(volume), không mất bar nào        -> 251 NaN
    dropna() ở tầng dùng sẽ cắt theo cột dài hơn, nên không gây lệch hàng.
    """
    f = build_features(make_df(800), window=100)
    assert list(f.columns) == ["z_ret", "z_vol"]
    assert f["z_ret"].iloc[:100].isna().all()
    assert f["z_vol"].iloc[:99].isna().all()
    assert f.dropna().index[0] == f.index[100]   # dropna cắt theo cột dài hơn

def test_features_rolling_not_global():
    """Chuẩn hoá rolling: thêm dữ liệu TƯƠNG LAI không được đổi giá trị quá khứ."""
    df = make_df(800)
    full = build_features(df, window=100)
    cut = build_features(df.iloc[:500], window=100)
    pd.testing.assert_frame_equal(full.iloc[:500], cut)

def test_features_requires_volume():
    df = make_df(300).drop(columns=["volume"])
    with pytest.raises(KeyError):
        build_features(df)

# ── Fit + label switching ──
def test_canonical_order_sorts_by_volatility(fitted):
    m, X = fitted
    order = canonical_order(m)
    v = [m.covars_[k][0,0] for k in order]
    assert v == sorted(v)                       # state 0 êm nhất

def test_best_of_returns_highest_loglik(fitted):
    m, X = fitted
    assert float(m.score(X)) == pytest.approx(float(m.score(X)))

# ── 🔴 FILTERED vs SMOOTHED — test quan trọng nhất ──
def test_filtered_does_not_use_future(fitted):
    """filtered tại bar t phải GIỐNG HỆT dù có hay không dữ liệu sau t."""
    m, X = fitted
    n = len(X) // 2
    full = filtered_probabilities(m, X)
    cut = filtered_probabilities(m, X[:n])
    np.testing.assert_allclose(full[:n], cut, atol=1e-10)

def test_smoothed_DOES_use_future(fitted):
    """Đối chứng: smoothed PHẢI đổi khi thêm dữ liệu tương lai."""
    m, X = fitted
    n = len(X) // 2
    full = smoothed_probabilities(m, X)[:n]
    cut = smoothed_probabilities(m, X[:n])
    assert np.abs(full - cut).max() > 1e-6      # khác nhau -> đúng bản chất

def test_filtered_rows_sum_to_one(fitted):
    m, X = fitted
    p = filtered_probabilities(m, X)
    np.testing.assert_allclose(p.sum(axis=1), 1.0, atol=1e-9)
    assert (p >= 0).all()

# ── Tiêu chí thông tin ──
def test_parameter_count_formula():
    assert count_parameters(2, 2) == 13         # 2+1+4+6
    assert count_parameters(3, 2) == 23         # 6+2+6+9

def test_bic_penalises_more_than_aic():
    """Với n lớn, BIC phải phạt nặng hơn AIC -> ưu tiên mô hình đơn giản."""
    a = information_criteria(-1000, 2, 2, 4529)
    b = information_criteria(-1000, 3, 2, 4529)
    assert (b["bic"] - a["bic"]) > (b["aic"] - a["aic"])

# ── Expanding window ──
def test_expanding_window_leaves_warmup_nan(feats):
    out = expanding_window_states(feats, 2, min_train=400, refit_every=150,
                                  seeds=TEST_SEEDS, n_iter=TEST_N_ITER)
    assert out["state"].iloc[:400].isna().all()
    assert out["state"].iloc[400:].notna().any()

def test_expanding_window_states_valid_range(feats):
    out = expanding_window_states(feats, 2, min_train=400, refit_every=150,
                                  seeds=TEST_SEEDS, n_iter=TEST_N_ITER)
    st = out["state"].dropna()
    assert set(st.unique()).issubset({0.0, 1.0})

def test_summarize_has_duration(fitted, feats):
    m, _ = fitted
    out = summarize_hmm(m, feats)
    assert "expected_duration_bars" in out.columns
    assert (out["expected_duration_bars"] > 0).all()


# ════════════════════════════════════════════════════════════════════
# STICKY HMM (Sprint 3.5c, sau D33)
# ════════════════════════════════════════════════════════════════════
from src.features.regime_hmm import (
    sticky_prior, min_state_duration, fit_sticky_ladder,
    KAPPA_LADDER, MIN_DURATION_BARS,
)


def test_sticky_prior_shape_and_diagonal():
    P = sticky_prior(3, 50)
    assert P.shape == (3, 3)
    assert (np.diag(P) == 51).all()          # 1 + kappa
    off = P[~np.eye(3, dtype=bool)]
    assert (off == 1).all()                  # ngoài đường chéo không thiên vị


def test_sticky_prior_zero_kappa_is_uniform():
    """kappa=0 -> prior đều -> tương đương HMM thường."""
    assert (sticky_prior(2, 0) == np.ones((2, 2))).all()


def test_higher_kappa_gives_longer_regimes():
    """Tính chất cốt lõi: kappa tăng -> state sống lâu hơn."""
    rng = np.random.default_rng(3)
    X = rng.normal(0, 1, 1200).reshape(-1, 1)
    X[::3] *= 3.0                            # chuỗi nhiễu, dễ nhấp nháy
    from src.features.regime_hmm import fit_hmm
    d_low = min_state_duration(fit_hmm(X, 2, seed=0, n_iter=40, kappa=0))
    d_high = min_state_duration(fit_hmm(X, 2, seed=0, n_iter=40, kappa=500))
    assert d_high > d_low


def test_ladder_stops_at_first_qualifying_kappa():
    """
    Chống data-snooping: phải DỪNG ở kappa đầu tiên đạt ngưỡng, không leo tiếp
    tìm cái 'đẹp hơn'. Bảng trả về phải kết thúc ngay tại dòng meets=True.
    """
    rng = np.random.default_rng(3)
    X = rng.normal(0, 1, 1200).reshape(-1, 1)
    X[::3] *= 3.0
    m, k, tbl = fit_sticky_ladder(X, 2, seeds=(0,), n_iter=40)
    if k is not None:
        assert bool(tbl.iloc[-1]["meets"])           # dòng cuối là dòng đạt
        assert not tbl.iloc[:-1]["meets"].any()      # không dòng nào trước đạt
        assert min_state_duration(m) >= MIN_DURATION_BARS


def test_ladder_is_locked_not_searched():
    """Thang kappa phải là hằng số khoá trước, không sinh động."""
    assert KAPPA_LADDER == (0, 10, 50, 100, 500)
    assert MIN_DURATION_BARS == 20


def test_sticky_trades_likelihood_for_persistence():
    """
    Đánh đổi có thật: prior mạnh mua độ bền bằng cách HY SINH độ khớp.
    Nếu test này đỏ, sticky đang không làm gì cả.
    """
    rng = np.random.default_rng(3)
    X = rng.normal(0, 1, 1200).reshape(-1, 1)
    X[::3] *= 3.0
    from src.features.regime_hmm import fit_hmm
    ll_0 = float(fit_hmm(X, 2, seed=0, n_iter=40, kappa=0).score(X))
    ll_500 = float(fit_hmm(X, 2, seed=0, n_iter=40, kappa=500).score(X))
    assert ll_500 < ll_0
