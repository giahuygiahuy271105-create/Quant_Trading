"""
src/features/regime_hmm.py
==========================
Sprint 3.5c — Markov Regime-Switching (HMM đa biến)

VÌ SAO ĐẾN ĐÂY (không phải vì "HMM hiện đại hơn")
--------------------------------------------------
Sprint 3.5b kết luận: regime detection rule-based KHÔNG có giá trị dự báo trên
SPY daily (0/6 biến thể đạt |t|>=3.5), và độ trễ KHÔNG phải nguyên nhân
(Spearman(trễ, |t|) = -0.03).

Nhưng cả 6 biến thể đó chia sẻ MỘT giả định ngầm:
    "Regime = ngưỡng cứng trên một chỉ báo tính từ GIÁ."

HMM bỏ giả định đó:
    Regime = TRẠNG THÁI ẨN, suy ngược từ PHÂN PHỐI của return + volume.

Nếu HMM cũng thất bại -> kết luận mạnh hơn nhiều: vấn đề không ở phương pháp,
mà ở việc regime daily có thể không tồn tại theo cách ta hình dung.

═══════════════════════════════════════════════════════════════════════
🔴 FILTERED vs SMOOTHED — cái bẫy lớn nhất của HMM regime detection
═══════════════════════════════════════════════════════════════════════
    filtered  P(S_t | r_1..r_t)     chỉ dùng quá khứ   -> HỢP LỆ để dự báo
    smoothed  P(S_t | r_1..r_T)     dùng CẢ TƯƠNG LAI  -> LOOK-AHEAD

⚠️ `hmmlearn.predict_proba()` trả về SMOOTHED (forward-backward).
   ĐÃ KIỂM CHỨNG bằng thực nghiệm: fit trên chuỗi 450 bar, so predict_proba
   trên toàn chuỗi vs chỉ 200 bar đầu:
        bar 199 (bar cuối):  có tương lai P=0.1339  |  không tương lai P=0.1981
        bar 195 (lùi 4 bar): lệch chỉ 0.0003
   Độ lệch giảm dần khi lùi về quá khứ = chữ ký của forward-backward.

=> Module này TỰ CÀI forward algorithm để lấy filtered. KHÔNG dùng predict_proba
   cho bất kỳ phân tích dự báo nào.

Đây là lỗi phổ biến nhất trong blog/paper về HMM regime: biểu đồ đẹp mê hồn vì
state trùng khớp hoàn hảo với bull/bear lịch sử — vì dùng smoothed. Look-ahead
bias trá hình dưới dạng thống kê tinh vi.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

# ── Tham số KHOÁ TRƯỚC khi nhìn kết quả (tiền đăng ký, kế thừa kỷ luật 3.5b) ──
FEATURE_WINDOW = 252      # cửa sổ chuẩn hoá đặc trưng (rolling, chống look-ahead)
MIN_TRAIN_BARS = 756      # ~3 năm tối thiểu để fit HMM ổn định
REFIT_EVERY = 63          # refit mỗi quý (~63 bar giao dịch)
N_ITER = 200              # số vòng lặp EM
DEFAULT_SEEDS = (0, 1, 2, 3, 4)   # nhiều seed vì EM chỉ cho cực trị ĐỊA PHƯƠNG

# ── Sticky HMM (Sprint 3.5c, sau D33) ──
KAPPA_LADDER = (0, 10, 50, 100, 500)   # KHOÁ TRƯỚC — thang cố định, không quét
MIN_DURATION_BARS = 20                 # mọi state phải sống >= 20 bar


# ════════════════════════════════════════════════════════════════════
# ĐẶC TRƯNG
# ════════════════════════════════════════════════════════════════════

def build_features(
    df: pd.DataFrame,
    window: int = FEATURE_WINDOW,
) -> pd.DataFrame:
    """
    Hai đặc trưng cho HMM đa biến (Architect chọn phương án c, Q2).

    MAPPING:
        ret_t     = close_t / close_{t-1} - 1        -> close.pct_change()
        z_ret_t   = (ret_t - μ_roll) / σ_roll        -> rolling(window) z-score
        lvol_t    = log(volume_t)                    -> log để bớt lệch phải
        z_vol_t   = (lvol_t - μ_roll) / σ_roll       -> rolling(window) z-score

    VÌ SAO CHUẨN HOÁ ROLLING chứ không toàn mẫu:
        Chuẩn hoá bằng μ/σ của TOÀN BỘ 18 năm = dùng dữ liệu tương lai. Ngày
        1/1/2008 không thể biết σ trung bình của cả 2008-2024. Rolling 252 bar
        chỉ nhìn 1 năm QUÁ KHỨ -> hợp lệ.

    VÌ SAO LOG(VOLUME):
        Volume lệch phải cực mạnh (vài ngày khối lượng gấp 10 lần bình thường).
        Gaussian HMM giả định phát xạ chuẩn -> log kéo đuôi về gần chuẩn hơn.

    Trả DataFrame 2 cột, đã dropna warm-up.
    """
    close = df["close"]
    ret = close.pct_change(fill_method=None)

    z_ret = (ret - ret.rolling(window, min_periods=window).mean()) / \
            ret.rolling(window, min_periods=window).std(ddof=1)

    if "volume" in df.columns:
        lvol = np.log(df["volume"].replace(0, np.nan))
        z_vol = (lvol - lvol.rolling(window, min_periods=window).mean()) / \
                lvol.rolling(window, min_periods=window).std(ddof=1)
    else:
        raise KeyError("Cần cột 'volume' cho HMM đa biến (Q2 phương án c).")

    return pd.DataFrame({"z_ret": z_ret, "z_vol": z_vol}).replace(
        [np.inf, -np.inf], np.nan
    )


# ════════════════════════════════════════════════════════════════════
# FIT + CHUẨN HOÁ NHÃN
# ════════════════════════════════════════════════════════════════════

def sticky_prior(n_states: int, kappa: float) -> np.ndarray:
    """
    Dirichlet prior cho ma trận chuyển tiếp, có "độ dính" trên đường chéo.

        prior[k, k] = 1 + kappa      (thiên về Ở LẠI state k)
        prior[k, j] = 1              (j != k, không thiên vị)

    hmmlearn dùng prior này ở bước M:  transmat = max(prior - 1 + n_chuyển, 0)
    Nên kappa hoạt động như PSEUDO-COUNT: "trước khi nhìn dữ liệu, ta đã thấy
    kappa lần state k ở lại chính nó".

    VÌ SAO CẦN (D33): AIC/BIC đồng thuận N=4 nhưng cả 4 state chỉ sống 4-5 bar
    — nhiễu được dán nhãn. Tiêu chí thống kê không biết "regime 4 ngày là vô
    nghĩa với người giao dịch". Sticky đưa hiểu biết kinh tế đó VÀO mô hình.

    ⚠️ kappa là THAM SỐ MỚI -> thêm bậc tự do. Chỉ được dùng theo thang KHOÁ
       TRƯỚC (KAPPA_LADDER) và dừng ở giá trị đầu tiên đạt MIN_DURATION_BARS.
       KHÔNG chọn kappa theo hiệu suất — đó là data-snooping.
    """
    return np.ones((n_states, n_states)) + kappa * np.eye(n_states)


def fit_hmm(X: np.ndarray, n_states: int, seed: int = 0, n_iter: int = N_ITER,
            kappa: float = 0.0):
    """
    Fit GaussianHMM (full covariance) trên ma trận đặc trưng X.

    covariance_type='full' để bắt được TƯƠNG QUAN giữa return và volume trong
    mỗi state — đó chính là lý do dùng đa biến thay vì univariate.

    kappa > 0 -> Sticky HMM (xem sticky_prior).

    ⚠️ EM chỉ đảm bảo CỰC TRỊ ĐỊA PHƯƠNG. Khởi tạo khác -> kết quả khác.
       Luôn chạy nhiều seed (xem fit_hmm_best_of).
    ⚠️ kappa lớn có thể cản EM hội tụ (đã quan sát ở kappa=500). Hàm này
       không nuốt lỗi — fit_hmm_best_of sẽ đếm và báo số seed hội tụ.
    """
    from hmmlearn import hmm

    kw = {}
    if kappa > 0:
        kw["transmat_prior"] = sticky_prior(n_states, kappa)

    model = hmm.GaussianHMM(
        n_components=n_states,
        covariance_type="full",
        n_iter=n_iter,
        random_state=seed,
        tol=1e-4,
        **kw,
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model.fit(X)
    return model


def min_state_duration(model) -> float:
    """Thời gian sống NGẮN NHẤT trong các state = 1/(1-p_kk) nhỏ nhất."""
    d = np.diag(model.transmat_)
    d = np.clip(d, 0.0, 1.0 - 1e-12)
    return float((1.0 / (1.0 - d)).min())


def fit_sticky_ladder(
    X: np.ndarray,
    n_states: int,
    ladder=KAPPA_LADDER,
    min_duration: float = MIN_DURATION_BARS,
    seeds=DEFAULT_SEEDS,
    n_iter: int = N_ITER,
):
    """
    Leo thang kappa cho tới khi MỌI state sống >= min_duration, rồi DỪNG.

    QUY TẮC KHOÁ TRƯỚC (Architect chốt):
        - thang cố định KAPPA_LADDER, không quét thêm
        - dừng ở giá trị ĐẦU TIÊN đạt ngưỡng độ bền
        - KHÔNG chọn theo hiệu suất giao dịch

    ⚠️ Regime BỀN không tự động nghĩa là regime HỮU ÍCH. Sticky ép ra state dài,
       đẹp mắt — nhưng t vẫn có thể ~0. Đừng nhầm hai thứ.

    Trả (model, kappa_dùng, bảng_leo_thang).
    """
    rows = []
    chosen, chosen_kappa = None, None
    for kappa in ladder:
        try:
            m, ll, n_ok = fit_hmm_best_of(X, n_states, seeds=seeds,
                                          n_iter=n_iter, kappa=kappa)
        except RuntimeError:
            rows.append({"kappa": kappa, "min_duration_bars": np.nan,
                         "loglik": np.nan, "n_seeds_ok": 0, "meets": False})
            continue
        dur = min_state_duration(m)
        meets = dur >= min_duration
        rows.append({"kappa": kappa, "min_duration_bars": dur,
                     "loglik": ll, "n_seeds_ok": n_ok, "meets": bool(meets)})
        if meets and chosen is None:
            chosen, chosen_kappa = m, kappa
            break          # DỪNG ngay — không leo tiếp tìm cái "đẹp hơn"
    return chosen, chosen_kappa, pd.DataFrame(rows)


def fit_hmm_best_of(X: np.ndarray, n_states: int, seeds=DEFAULT_SEEDS,
                    n_iter: int = N_ITER, kappa: float = 0.0):
    """
    Chạy nhiều seed, giữ mô hình có log-likelihood cao nhất.

    Đây KHÔNG phải data-snooping: ta chọn theo LIKELIHOOD (tiêu chí khớp dữ
    liệu của chính mô hình), không theo hiệu suất giao dịch. Chọn theo hiệu
    suất mới là data-snooping.

    Trả (model, best_loglik, n_seeds_converged).
    """
    best, best_ll, n_ok = None, -np.inf, 0
    for s in seeds:
        try:
            m = fit_hmm(X, n_states, seed=s, n_iter=n_iter, kappa=kappa)
            ll = float(m.score(X))
            n_ok += 1
            if ll > best_ll:
                best, best_ll = m, ll
        except Exception:
            continue
    if best is None:
        raise RuntimeError(f"Không seed nào hội tụ với n_states={n_states}")
    return best, best_ll, n_ok


def canonical_order(model) -> np.ndarray:
    """
    LABEL SWITCHING: EM không đảm bảo "state 0" luôn là state biến động thấp.
    Chạy lại seed khác -> nhãn hoán đổi. Giữa các lần refit expanding-window,
    nhãn cũng nhảy -> chuỗi regime sẽ loạn vì lý do thuần KỸ THUẬT.

    Chuẩn hoá: sắp state theo ĐỘ LỆCH CHUẨN của z_ret (cột 0) TĂNG DẦN.
        state 0 = êm nhất, state cuối = bão nhất.

    Trả mảng chỉ số để ánh xạ: new_label = order.argsort()[old_label]
    """
    var_ret = np.array([model.covars_[k][0, 0] for k in range(model.n_components)])
    return np.argsort(var_ret)


# ════════════════════════════════════════════════════════════════════
# 🔴 FILTERED PROBABILITY — tự cài, KHÔNG dùng predict_proba
# ════════════════════════════════════════════════════════════════════

def filtered_probabilities(model, X: np.ndarray) -> np.ndarray:
    """
    Forward algorithm — CHỈ dùng dữ liệu tới thời điểm t.

    MAPPING công thức <-> code:
        α_1(k)  = π_k · b_k(x_1)                     -> alpha = startprob * B[0]
        α_t(k)  = b_k(x_t) · Σ_j α_{t-1}(j)·P_jk     -> alpha = B[t] * (alpha @ P)
        filtered_t(k) = α_t(k) / Σ_k α_t(k)          -> chuẩn hoá mỗi bước

    b_k(x_t) = mật độ phát xạ của state k tại quan sát t
             -> exp(model._compute_log_likelihood(X))

    Chuẩn hoá alpha ở MỖI bước (thay vì cuối) để tránh underflow — với 4500 bar,
    tích các xác suất nhỏ sẽ tràn số nếu không chuẩn hoá.

    KHÁC predict_proba: hàm đó chạy forward-BACKWARD, tức mỗi bar được "sửa"
    bằng thông tin từ tương lai. Đã kiểm chứng chênh lệch tới 0.064 ở bar cuối.
    """
    log_B = model._compute_log_likelihood(X)          # (T, K) log b_k(x_t)
    B = np.exp(log_B - log_B.max(axis=1, keepdims=True))   # ổn định số học

    P = model.transmat_
    pi = model.startprob_
    T, K = B.shape
    out = np.empty((T, K))

    alpha = pi * B[0]
    s = alpha.sum()
    alpha = alpha / s if s > 0 else np.full(K, 1.0 / K)
    out[0] = alpha

    for t in range(1, T):
        alpha = B[t] * (alpha @ P)
        s = alpha.sum()
        alpha = alpha / s if s > 0 else np.full(K, 1.0 / K)
        out[t] = alpha
    return out


def smoothed_probabilities(model, X: np.ndarray) -> np.ndarray:
    """
    Forward-BACKWARD (= hmmlearn.predict_proba).

    ⚠️ DÙNG DỮ LIỆU TƯƠNG LAI. Cung cấp ở đây CHỈ để minh hoạ cái bẫy — đặt
    cạnh filtered cho thấy look-ahead làm biểu đồ đẹp lên bao nhiêu.
    TUYỆT ĐỐI KHÔNG dùng cho bất kỳ phép đo dự báo nào.
    """
    return model.predict_proba(X)


# ════════════════════════════════════════════════════════════════════
# TIÊU CHÍ CHỌN SỐ STATE
# ════════════════════════════════════════════════════════════════════

def count_parameters(n_states: int, n_features: int) -> int:
    """
    Số tham số tự do của GaussianHMM full-covariance.

        chuyển tiếp : K(K-1)          (mỗi hàng cộng = 1)
        khởi tạo    : K-1
        trung bình  : K·D
        hiệp phương sai: K·D(D+1)/2   (ma trận đối xứng)

    Với K=2, D=2 -> 2 + 1 + 4 + 6 = 13 tham số.
    Với K=3, D=2 -> 6 + 2 + 6 + 9 = 23.
    So sánh: rule-based 3.5b chỉ có 3 tham số và đã thất bại. HMM cho ta gấp
    4-8 lần bậc tự do để khớp nhiễu -> cảnh báo overfit BẮT BUỘC.
    """
    return (n_states * (n_states - 1) + (n_states - 1)
            + n_states * n_features
            + n_states * n_features * (n_features + 1) // 2)


def information_criteria(loglik: float, n_states: int, n_features: int,
                         n_obs: int) -> dict:
    """
    AIC = -2·lnL + 2k          BIC = -2·lnL + k·ln(n)

    Với n=4529, ln(n)≈8.4 -> BIC phạt mỗi tham số NẶNG GẤP ~4.2 LẦN AIC.
    Nên AIC gần như LUÔN chọn mô hình phức tạp hơn BIC. Đây là tính chất công
    thức, không phải bất đồng ngẫu nhiên.

    QUY TẮC KHOÁ TRƯỚC (Architect chốt): BẤT ĐỒNG -> THEO BIC.
    Lý do: (1) BIC nhất quán thống kê (n->∞ chọn đúng mô hình), (2) môi trường
    overfit cao nên thiên về đơn giản, (3) ít state = ít cửa data-snooping.
    """
    k = count_parameters(n_states, n_features)
    return {
        "n_params": k,
        "loglik": loglik,
        "aic": -2 * loglik + 2 * k,
        "bic": -2 * loglik + k * np.log(n_obs),
    }


# ════════════════════════════════════════════════════════════════════
# EXPANDING-WINDOW REFIT (Architect chọn Q4 = b)
# ════════════════════════════════════════════════════════════════════

def expanding_window_states(
    features: pd.DataFrame,
    n_states: int,
    min_train: int = MIN_TRAIN_BARS,
    refit_every: int = REFIT_EVERY,
    seeds=DEFAULT_SEEDS,
    n_iter: int = N_ITER,
    kappa: float = 0.0,
) -> pd.DataFrame:
    """
    Fit lại định kỳ, mỗi lần CHỈ dùng dữ liệu quá khứ, rồi tính filtered
    probability cho đoạn kế tiếp.

    Đây là tầng chống look-ahead THỨ HAI. Fit toàn mẫu rồi tính filtered vẫn
    còn look-ahead: tham số (μ, σ, P) được học từ CẢ 18 năm, nên ngày 1/1/2008
    mô hình đã "biết" tồn tại một state có σ khổng lồ — vì nó đã nhìn thấy 2008.

    Quy trình:
        tại mỗi mốc refit i (cách nhau refit_every bar):
            train = features[:i]                    <- CHỈ quá khứ
            model = fit(train)
            chuẩn hoá nhãn theo σ tăng dần          <- chống label switching
            filtered cho features[:i+refit_every]
            LẤY đoạn [i : i+refit_every]            <- chỉ giữ phần ngoài mẫu

    CHI PHÍ (Architect đã được báo trước):
        - ~60 lần fit -> vài phút
        - mất min_train bar đầu làm warm-up (mất luôn GFC 2008)
        - nhãn phải chuẩn hoá sau MỖI lần fit

    Trả DataFrame: state (argmax filtered), p_state_k, refit_id.
    """
    feat = features.dropna()
    X_all = feat.to_numpy()
    T = len(feat)
    if T <= min_train:
        raise ValueError(f"Cần > {min_train} bar, chỉ có {T}")

    cols = [f"p_state_{k}" for k in range(n_states)]
    out = pd.DataFrame(np.nan, index=feat.index, columns=cols + ["state", "refit_id"])

    refit_points = list(range(min_train, T, refit_every))
    for rid, i in enumerate(refit_points):
        X_train = X_all[:i]
        try:
            model, _, _ = fit_hmm_best_of(X_train, n_states, seeds=seeds,
                                          n_iter=n_iter, kappa=kappa)
        except RuntimeError:
            continue

        order = canonical_order(model)
        rank = np.argsort(order)          # old_label -> new_label

        end = min(i + refit_every, T)
        # filtered trên [0:end] rồi CHỈ giữ [i:end] — phần chưa từng thấy khi fit
        probs = filtered_probabilities(model, X_all[:end])[i:end]
        probs_ordered = probs[:, order]   # sắp lại cột theo thứ tự chuẩn

        out.iloc[i:end, out.columns.get_indexer(cols)] = probs_ordered
        out.iloc[i:end, out.columns.get_loc("state")] = probs_ordered.argmax(axis=1)
        out.iloc[i:end, out.columns.get_loc("refit_id")] = rid

    return out


def summarize_hmm(model, features: pd.DataFrame) -> pd.DataFrame:
    """
    Đặc tính mỗi state: μ, σ của từng đặc trưng + thời gian sống trung bình.

    THỜI GIAN SỐNG = 1 / (1 - p_kk)
        p_kk = 0.98 -> regime kéo dài trung bình 50 bar (hợp lý)
        p_kk = 0.60 -> chỉ 2.5 bar -> regime "nhấp nháy", VÔ NGHĨA

    Đây là KIỂM TRA SỨC KHOẺ ĐẦU TIÊN: p_kk thấp nghĩa là mô hình đang khớp
    nhiễu chứ không tìm ra regime thật.
    """
    order = canonical_order(model)
    rows = []
    for new_k, old_k in enumerate(order):
        p_kk = float(model.transmat_[old_k, old_k])
        row = {
            "state": new_k,
            "p_stay": p_kk,
            "expected_duration_bars": 1.0 / (1.0 - p_kk) if p_kk < 1 else np.inf,
        }
        for j, name in enumerate(features.columns):
            row[f"mean_{name}"] = float(model.means_[old_k][j])
            row[f"std_{name}"] = float(np.sqrt(model.covars_[old_k][j, j]))
        rows.append(row)
    return pd.DataFrame(rows).set_index("state")
