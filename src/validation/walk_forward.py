"""
src/validation/walk_forward.py
==============================
Sprint 3.6 — Walk-Forward Analysis.

NÓ ĐO CÁI GÌ
------------
KHÔNG đo chiến lược. Đo QUY TRÌNH CHỌN THAM SỐ — tức là chấm điểm chính hàm
argmax mà ta dùng để tìm ra bộ tham số. Kết quả cuối sprint KHÔNG phải một
"bộ tham số thắng cuộc"; rút ra một bộ như vậy là hiểu sai công cụ.

MATH SPEC
---------
    theta*_i    = argmax_{theta in Theta} M(theta | train_i)      [chọn]
    M_i^IS      = M(theta*_i | train_i)                            [điểm đề cương]
    M_i^OOS     = M(theta*_i | test_i)                             [điểm phòng thi]
    Degrad_i    = M_i^OOS / M_i^IS
    WFE         = sum_i M_i^OOS / sum_i M_i^IS

SPECS ĐÃ KHOÁ (Architect, Sprint 3.6)
--------------------------------------
    Q4   chiến lược   = RSI canonical (long/short)
    Q5   M            = Sharpe SỐ HỌC (compute_sharpe_arithmetic, xem C3)
    Q6   tiêu chí     = trung vị + phân tán của {Degrad_i}; < 0.5 => overfit nặng
    Q7   baseline     = RSI canonical cố định + buy-and-hold, đo TRÊN CÙNG lát test
    Q11  biên fold    = THỪA KẾ vị thế (không reset về FLAT)
    Q13  stop/sizing  = TẮT (stop_config=None, vị thế thô {+1, 0, -1})
    Q14  argmax       = bỏ NaN; hoà -> gần canonical nhất; toàn NaN -> canonical

VÌ SAO CHẠY ENGINE MỘT LẦN / THAM SỐ RỒI CẮT LÁT (KHÔNG PHẢI look-ahead)
------------------------------------------------------------------------
`build_param_panel` chạy engine MỘT LẦN trên toàn chuỗi cho mỗi theta, rồi
`Fold.train_slice / test_slice` cắt ra. Điều này HỢP LỆ vì:

  1. rsi_signal và engine đều NHÂN QUẢ: giá trị tại bar t chỉ phụ thuộc bar <= t.
     Không có phép chuẩn hoá toàn mẫu nào (đây chính là chỗ regime.py với
     `vol percentile 70 / window 252` SẼ vi phạm — nên regime KHÔNG có mặt
     trong sprint này, xem Q13).
  2. theta không phụ thuộc fold: tín hiệu của theta tại bar t giống hệt nhau dù
     ta đang xét fold nào.
  3. Nó cho đúng ngữ nghĩa THỪA KẾ mà Q11 đã chốt: lát test bắt đầu với vị thế
     và state machine mang sang từ trước, thay vì reset FLAT giả tạo.

Chi phí: 119 lần chạy engine thay vì 119 x 14 x 2 = 3332.

⚠️ NẾU MAI SAU thêm bất kỳ đặc trưng nào dùng thống kê toàn mẫu, giả định (1)
   vỡ và toàn bộ module này thành look-ahead. Ghi rõ ở đây để không ai quên.
"""
from __future__ import annotations

from typing import Callable, Hashable, Mapping, Sequence

import numpy as np
import pandas as pd

from ..backtest.metrics import MIN_TIM_FLOOR, compute_time_in_market  # TÁI DÙNG 3.2b
from .splitters import Fold

ParamKey = Hashable
MetricFn = Callable[[pd.DataFrame], float]


# ════════════════════════════════════════════════════════════════════
# VÒNG 2 — CHỐT CHẶN PHƠI NHIỄM
# ════════════════════════════════════════════════════════════════════

def make_exposure_floored_metric(
    base_metric: MetricFn,
    floor: float = MIN_TIM_FLOOR,
    position_col: str = "position",
) -> MetricFn:
    """
    Bọc một metric bằng chốt chặn phơi nhiễm: TIM < floor -> NaN.

    VÌ SAO CẦN (phát hiện vòng 1, Sprint 3.6)
    ------------------------------------------
    Sharpe = mean(r)/std(r) đếm **BAR**, không đếm **LỆNH**. Một bộ tham số đứng
    ngoài thị trường 95% thời gian có 987 quan sát nhưng ~940 trong đó là số 0
    tuyệt đối. Mean nhỏ, std cũng nhỏ, tỷ số giữa hai số nhỏ có thể rất lớn —
    dựng lên từ vài chục quan sát thật.

    Với 119 lựa chọn, argmax tìm ra đúng thứ nó được thưởng: bộ tham số **giao
    dịch ít nhất và may nhất**. Vòng 1 cho thấy nó dồn về d_entry = 30 (ngưỡng
    RSI 20/80) kèm window 28 — RSI cửa sổ dài nén về 50 nên gần như không bao
    giờ chạm biên. Hệ quả: 5/14 fold, θ* KHÔNG vào một lệnh nào trong cả năm test.

    Đây KHÔNG phải chế độ hỏng mới. Sprint 3.2b đã gặp đúng nó ở
    `cagr_per_exposure` (Meta-19: metric mới phải kiểm ở VÙNG BIÊN) và dựng
    `MIN_TIM_FLOOR = 0.10`. Vòng 1 của 3.6 hỏng vì chốt chặn đó không được mang
    theo sang Sharpe. Hàm này bắc lại cây cầu — TÁI DÙNG đúng hằng số và đúng
    hàm `compute_time_in_market`, không định nghĩa lại khái niệm nào.

    ⚠️ ÁP DỤNG BẤT ĐỐI XỨNG — CÓ CHỦ ĐÍCH
    --------------------------------------
    Chốt chặn là bộ lọc CHỌN, dùng trên lát TRAIN. Lát TEST vẫn đo bằng metric
    gốc, không lọc.

    Lý do: nhiệm vụ của chốt chặn là ngăn argmax bị lừa khi CHỌN. Nó không phải
    một tuyên bố rằng "phơi nhiễm mỏng ngoài mẫu là không hợp lệ". Nếu θ* đã qua
    được chốt chặn trên train mà vẫn không giao dịch trên test, đó là một KẾT QUẢ
    THẬT phải báo cáo, không phải một giá trị cần che đi.

    Nếu Architect muốn đối xứng (lọc cả test), đổi ở lời gọi trong script —
    KHÔNG sửa hàm này, và phải ghi vào ADR là quyết định vòng 2 thứ hai.
    """
    def metric(backtest_slice: pd.DataFrame) -> float:
        if position_col not in backtest_slice.columns:
            raise KeyError(
                f"Thiếu cột '{position_col}' — không tính được TIM cho chốt chặn."
            )
        tim = compute_time_in_market(backtest_slice[position_col])
        if not np.isfinite(tim) or tim < floor:
            return np.nan                     # loại khỏi argmax, KHÔNG phải điểm 0
        return base_metric(backtest_slice)

    metric.__name__ = f"{getattr(base_metric, '__name__', 'metric')}_tim_floor_{floor}"
    return metric


# ════════════════════════════════════════════════════════════════════
# BƯỚC 1 — DỰNG PANEL: chạy engine 1 lần / tham số trên toàn chuỗi
# ════════════════════════════════════════════════════════════════════

def build_param_panel(
    price_data: pd.DataFrame,
    param_grid: Mapping[ParamKey, Mapping[str, float]],
    signal_fn: Callable[..., pd.DataFrame],
    engine,
    signal_col: str = "signal",
) -> dict[ParamKey, pd.DataFrame]:
    """
    Chạy engine một lần cho mỗi bộ tham số trên TOÀN chuỗi.

    Parameters
    ----------
    param_grid : {key -> kwargs}
        key là nhãn bất biến (tuple), kwargs truyền thẳng vào signal_fn.
    signal_fn : callable
        Hàm sinh tín hiệu từ src/features/ (TÁI SỬ DỤNG, không định nghĩa lại).
    engine : BacktestEngine
        Đã cấu hình sẵn cost theo ADR-3.3 (commission 0.001, slippage 0.0005,
        borrow_rate 0.03), stop_config=None.

    Returns
    -------
    {key -> DataFrame}  output đầy đủ của BacktestEngine.run()
    """
    panel: dict[ParamKey, pd.DataFrame] = {}
    for key, kwargs in param_grid.items():
        signal = signal_fn(price_data, **kwargs)[signal_col]
        panel[key] = engine.run(price_data=price_data, signal=signal)
    return panel


# ════════════════════════════════════════════════════════════════════
# BƯỚC 2 — ARGMAX trong một fold (Q14)
# ════════════════════════════════════════════════════════════════════

def select_best(
    scores: Mapping[ParamKey, float],
    tie_break_distance: Mapping[ParamKey, float],
    canonical_key: ParamKey,
) -> tuple[ParamKey, int, bool]:
    """
    Hiện thực hoá argmax với quy tắc Q14 đã khoá.

    Ba tầng, theo đúng thứ tự:
        1. LOẠI NaN. Sharpe = NaN nghĩa là fold đó tham số không vào lệnh nào
           (annual_vol = 0) — không phải "điểm 0", mà là "không có dữ liệu".
        2. LẤY MAX trên phần còn lại.
        3. PHÁ HOÀ bằng khoảng cách tới canonical (nhỏ nhất thắng).
           Hoà là chuyện THƯỜNG XẢY RA, không hiếm: nhiều bộ tham số RSI sinh
           ra tín hiệu giống hệt nhau khi ngưỡng không bao giờ bị chạm.
           Không khai báo quy tắc phá hoà = để thứ tự viết code thành tham số ẩn.
           Thiên vị canonical là thiên vị NGUYÊN TRẠNG: nếu việc tối ưu thật sự
           tạo giá trị, nó phải thắng được một quy tắc đang chống lại nó.
        3b. Nếu vẫn hoà cả khoảng cách -> sorted(...)[0], tất định, ghi ở đây.

    Returns
    -------
    (key_được_chọn, số_bộ_hoà, cờ_fallback)
        fallback=True nghĩa là CẢ LƯỚI đều NaN -> dùng canonical, và fold này
        phải được báo cáo riêng, không trộn vào trung vị.
    """
    valid = {k: v for k, v in scores.items() if v is not None and not np.isnan(v)}

    # TẦNG 1 — cả lưới đều NaN
    if not valid:
        return canonical_key, 0, True

    # TẦNG 2 — max
    best_score = max(valid.values())
    tied = [k for k, v in valid.items() if v == best_score]

    if len(tied) == 1:
        return tied[0], 1, False

    # TẦNG 3 — phá hoà bằng khoảng cách tới canonical
    min_dist = min(tie_break_distance[k] for k in tied)
    closest = sorted(
        (k for k in tied if tie_break_distance[k] == min_dist), key=repr
    )
    return closest[0], len(tied), False


# ════════════════════════════════════════════════════════════════════
# BƯỚC 3 — CHẠY WALK-FORWARD
# ════════════════════════════════════════════════════════════════════

def _degradation(oos: float, is_: float) -> float:
    """
    Degrad = M_OOS / M_IS.

    EDGE CASE quan trọng (phát hiện lúc implement, chưa có trong Specs):
    khi M_IS <= 0 tỉ số này VÔ NGHĨA và đổi dấu tuỳ tiện — Sharpe IS = -0.1 với
    OOS = -0.5 cho ra Degradation = +5.0, trông như "giữ lại 500%".
    Trả NaN và đếm riêng, thay vì để một con số dương giả lọt vào trung vị.
    """
    if is_ is None or np.isnan(is_) or is_ <= 0:
        return np.nan
    if oos is None or np.isnan(oos):
        return np.nan
    return oos / is_


def run_walk_forward(
    panel: Mapping[ParamKey, pd.DataFrame],
    folds: Sequence[Fold],
    metric_fn: MetricFn,
    tie_break_distance: Mapping[ParamKey, float],
    canonical_key: ParamKey,
) -> pd.DataFrame:
    """
    Chạy toàn bộ vòng walk-forward.

    Returns
    -------
    pd.DataFrame — 1 dòng / fold:
        theta_star, sharpe_is, sharpe_oos, degradation,
        sharpe_oos_canonical, n_tied, fallback, is_partial, n_train, n_test
    """
    rows = []
    for f in folds:
        # BƯỚC 2.1 — chấm điểm CẢ lưới trên lát TRAIN
        scores = {k: metric_fn(f.train_slice(df)) for k, df in panel.items()}

        # BƯỚC 2.2 — argmax (Q14)
        theta_star, n_tied, fallback = select_best(
            scores, tie_break_distance, canonical_key
        )

        # BƯỚC 2.3 — ĐÓNG BĂNG theta_star, đo trên lát TEST
        sharpe_is = scores[theta_star]
        sharpe_oos = metric_fn(f.test_slice(panel[theta_star]))

        # Baseline Q7: canonical cố định, ĐO TRÊN ĐÚNG lát test này
        sharpe_oos_canonical = metric_fn(f.test_slice(panel[canonical_key]))

        # CHẨN ĐOÁN vòng 2 — không có ba cột này thì không phân biệt được
        # "θ* thua" với "θ* không giao dịch" (bài học vòng 1).
        n_eligible = sum(
            1 for v in scores.values() if v is not None and not np.isnan(v)
        )
        tim_train = compute_time_in_market(f.train_slice(panel[theta_star])["position"])
        tim_test = compute_time_in_market(f.test_slice(panel[theta_star])["position"])

        rows.append(
            {
                "fold_id": f.fold_id,
                "theta_star": theta_star,
                "sharpe_is": sharpe_is,
                "sharpe_oos": sharpe_oos,
                "degradation": _degradation(sharpe_oos, sharpe_is),
                "sharpe_oos_canonical": sharpe_oos_canonical,
                "n_tied": n_tied,
                "n_eligible": n_eligible,        # số bộ qua chốt chặn / 119
                "tim_train": tim_train,
                "tim_test": tim_test,
                "fallback": fallback,
                "is_partial": f.is_partial,
                "n_train": f.n_train,
                "n_test": f.n_test,
            }
        )
    return pd.DataFrame(rows).set_index("fold_id")


def walk_forward_efficiency(result: pd.DataFrame) -> float:
    """
    WFE = sum(M_OOS) / sum(M_IS), chỉ trên các fold KHÔNG fallback và có
    CẢ HAI vế hữu hạn.

    ⚠️ SỬA LỖI VÒNG 1: bản cũ dùng `.sum()` của pandas, vốn bỏ qua NaN ở tử số
    nhưng vẫn cộng `sharpe_is` của chính fold đó vào mẫu số. Fold không giao dịch
    (OOS = NaN) do đó đóng góp 0 cho tử và một số dương cho mẫu — WFE bị tính
    THẤP HƠN thực tế (vòng 1: 0.019 thay vì 0.029). Một fold không đo được phải
    bị loại khỏi CẢ HAI vế, không phải bị tính là thất bại.

    Khác với trung vị của Degradation: WFE gộp mọi fold thành một con số nên
    che giấu phân tán. Báo cáo CẢ HAI là bắt buộc (Q6) — {0.6 x 6 fold} và
    {1.8, 0.1, 1.4, 0.05, 0.9, 0.15} cùng cho WFE = 0.6 nhưng là hai hệ thống
    hoàn toàn khác nhau.
    """
    ok = result.loc[
        ~result["fallback"]
        & np.isfinite(result["sharpe_is"])
        & np.isfinite(result["sharpe_oos"])
    ]
    if ok.empty:
        return np.nan
    denom = ok["sharpe_is"].sum()
    if denom <= 0 or np.isnan(denom):
        return np.nan
    return ok["sharpe_oos"].sum() / denom


# ════════════════════════════════════════════════════════════════════
# BƯỚC 4 — GHÉP ĐƯỜNG EQUITY WALK-FORWARD LIỀN MẠCH (Q15)
# ════════════════════════════════════════════════════════════════════

def stitch_oos_returns(
    panel: Mapping[ParamKey, pd.DataFrame],
    folds: Sequence[Fold],
    chosen: Mapping[int, ParamKey],
    switch_cost_rate: float,
    return_col: str = "strategy_return",
    position_col: str = "position",
) -> pd.Series:
    """
    Ghép các lát test lại thành MỘT chuỗi return liên tục — "nếu tôi thực sự
    vận hành quy trình này từ 2011, tài khoản tôi đi thế nào".

    Điều kiện: các lát test phải liền mạch, không chồng lấn (step == test_size,
    đã được assert_no_leakage kiểm).

    CHI PHÍ CHUYỂN THAM SỐ tại biên fold — thứ mà 14 fold rời rạc không nhìn thấy
    ------------------------------------------------------------------------------
    Tại bar đầu của fold i (i >= 2), vị thế thật nhảy từ vị thế của theta*_{i-1}
    ở bar TRƯỚC sang vị thế của theta*_i ở bar này.

        trade_size ĐÚNG   = | pos_new(t) - pos_OLD(t-1) |
        panel đã tính     = | pos_new(t) - pos_new(t-1) |
        điều chỉnh        = switch_cost_rate x (đúng - đã tính)

    ⚠️ Đây là phép THAY THẾ, không phải CỘNG THÊM. Cộng thêm sẽ double-count —
       đúng cái lỗi mà Challenge Q4 của ADR-3.3 đã bắt được. Điều chỉnh có thể
       ÂM (khi đường ghép giao dịch ÍT hơn đường độc lập) và đó là kết quả đúng.

    switch_cost_rate = commission + slippage (ADR-3.3: 0.001 + 0.0005 = 0.0015).
    """
    pieces = []
    prev_key: ParamKey | None = None
    prev_fold: Fold | None = None

    for f in folds:
        key = chosen[f.fold_id]
        seg = f.test_slice(panel[key][return_col]).copy()

        if prev_key is not None and prev_key != key:
            t0 = f.test_start
            pos_new_t = panel[key][position_col].iloc[t0]
            pos_new_prev = panel[key][position_col].iloc[t0 - 1]
            pos_old_prev = panel[prev_key][position_col].iloc[t0 - 1]

            true_size = abs(pos_new_t - pos_old_prev)
            charged_size = abs(pos_new_t - pos_new_prev)
            adjustment = switch_cost_rate * (true_size - charged_size)

            seg.iloc[0] = seg.iloc[0] - adjustment   # THAY THẾ, không cộng dồn

        pieces.append(seg)
        prev_key, prev_fold = key, f

    stitched = pd.concat(pieces)
    stitched.name = "wf_strategy_return"
    return stitched


def returns_to_result_frame(
    returns: pd.Series, initial_capital: float = 10_000.0
) -> pd.DataFrame:
    """
    Dựng lại 3 cột tối thiểu mà metrics/_validate_input đòi, từ một chuỗi return.

    MAPPING:
        equity_t   = initial_capital * prod(1 + r_i)     -> cumprod
        drawdown_t = (E_t - cummax(E)_t) / cummax(E)_t
    Công thức GIỐNG HỆT engine.py (STAGE 5-6) — cùng một định nghĩa, không phải
    định nghĩa lại khái niệm mới.
    """
    r = returns.fillna(0.0)
    equity = initial_capital * (1.0 + r).cumprod()
    peak = equity.cummax()
    return pd.DataFrame(
        {
            "strategy_return": returns,
            "equity_curve": equity,
            "drawdown": (equity - peak) / peak,
        }
    )
