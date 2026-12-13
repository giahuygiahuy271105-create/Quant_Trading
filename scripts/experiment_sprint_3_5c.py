"""
scripts/experiment_sprint_3_5c.py
=================================
Sprint 3.5c — Markov Regime-Switching trên SPY 2007-2024

CÂU HỎI: bỏ giả định "regime = ngưỡng cứng trên giá" (đã bác bỏ ở 3.5b) và thay
bằng "trạng thái ẩn suy từ phân phối (return, volume)" — kết quả có khác không?

═══════════════════════════════════════════════════════════════════════
TIỀN ĐĂNG KÝ — khoá TRƯỚC khi nhìn bất kỳ kết quả nào (kỷ luật từ 3.5b)
═══════════════════════════════════════════════════════════════════════
  Số state thử     : 2, 3, 4
  Tiêu chí chọn N  : AIC và BIC. BẤT ĐỒNG -> THEO BIC.
                     (BIC nhất quán thống kê; môi trường overfit cao nên thiên
                      về đơn giản; ít state = ít cửa data-snooping)
  Metric quyết định: chênh lệch forward-20d giữa state êm nhất và bão nhất
  Ngưỡng chấp nhận : |t| >= 3.69, ĐÃ hiệu chỉnh chồng lấn (n_eff = n/horizon)
                     Nguồn gốc: chuẩn ngành t=3.0 <-> alpha=0.0027 cho 1 phép
                     thử; Bonferroni cho m=12 (6 biến thể 3.5b + 6 nhánh 3.5c,
                     CÙNG một giả thuyết gốc) -> t = 3.69.
                     Architect chọn Cách B: đếm phép thử XUYÊN SPRINT, vì cả
                     hai sprint đang kiểm cùng câu hỏi "regime có dự báo được
                     gì trên SPY daily không?"
  Xác suất dùng    : FILTERED, tuyệt đối không smoothed
  Chống look-ahead : expanding-window refit (tầng 2)

  NẾU không đạt -> HMM cũng thất bại -> kết luận MẠNH HƠN 3.5b: vấn đề không ở
  phương pháp, mà ở việc regime daily có thể không tồn tại như ta hình dung.

BÁO CÁO CẢ HAI (Architect chốt Q4)
    A. Fit toàn mẫu     — CÓ look-ahead, chỉ để MÔ TẢ + đo look-ahead làm đẹp
                          kết quả bao nhiêu
    B. Expanding-window — KHÔNG look-ahead, dùng cho MỌI kết luận dự báo
    Đặt cạnh nhau -> thấy trực tiếp giá của sự trung thực.

⚠️ CẢNH BÁO OVERFIT: HMM 2-state/2-biến = 13 tham số; 3-state = 23; 4-state = 37.
   Rule-based 3.5b chỉ có 3 tham số và đã thất bại. Ta đang cầm cỗ máy khớp
   nhiễu mạnh gấp 4-12 lần.

Chạy:  python -m scripts.experiment_sprint_3_5c        (~3-8 phút)
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features.regime import detect_regime_2d
from src.features.regime_hmm import (
    KAPPA_LADDER,
    MIN_DURATION_BARS,
    MIN_TRAIN_BARS,
    REFIT_EVERY,
    build_features,
    canonical_order,
    expanding_window_states,
    filtered_probabilities,
    fit_hmm_best_of,
    fit_sticky_ladder,
    information_criteria,
    min_state_duration,
    smoothed_probabilities,
    summarize_hmm,
)

TICKER = "SPY"
DATA = ROOT / "data" / "processed" / f"{TICKER}_processed.parquet"
OUT = ROOT / "results" / "backtest"

N_STATES_GRID = [2, 3, 4]        # KHOÁ TRƯỚC
HORIZON = 20                     # metric quyết định
ALL_HORIZONS = [5, 20, 60]
T_THRESHOLD = 3.69               # KHOÁ TRƯỚC — Bonferroni m=12 (xem docstring)
OVERLAP_FLAG = 0.80              # trùng nhãn > 80% -> HMM không mang thông tin mới


# ════════════════════════════════════════════════════════════════════

def _align(state: pd.Series, close: pd.Series) -> pd.Series:
    """
    Căn state về ĐÚNG index của close.

    state chỉ có ~4277 bar (sau warm-up 252 của đặc trưng) trong khi close có
    4529. Bool mask lệch index -> pandas raise IndexingError. reindex điền NaN
    vào phần warm-up, và NaN tự bị loại ở mọi phép lọc phía sau.
    """
    return state.reindex(close.index)


def t_stat_between_states(
    close: pd.Series, state: pd.Series, horizon: int
) -> tuple[float, float, float, int, int]:
    """
    t-stat cho chênh lệch forward-return giữa state THẤP NHẤT và CAO NHẤT.

    Nhờ canonical_order, state 0 = êm nhất, state cuối = bão nhất.

    MAPPING:
        fwd(t) = close_{t+h}/close_t - 1        -> close.shift(-h)/close - 1
        n_eff  = n / h    <- HIỆU CHỈNH CHỒNG LẤN (Meta-25 từ 3.5b)
        t      = diff / sqrt(var_a/n_eff_a + var_b/n_eff_b)

    ⚠️ shift(-h) nhìn tới trước — hợp lệ vì ĐO giá trị dự báo, không sinh tín hiệu.
    """
    st = _align(state, close)
    s = st.dropna()
    if s.empty:
        return (np.nan,) * 3 + (0, 0)
    lo, hi = s.min(), s.max()

    fwd = close.shift(-horizon) / close - 1.0
    a = fwd[st == lo].dropna()
    b = fwd[st == hi].dropna()
    if len(a) < 2 * horizon or len(b) < 2 * horizon:
        return (np.nan,) * 3 + (len(a), len(b))

    diff = float(a.mean() - b.mean())
    va, vb = float(a.var(ddof=1)), float(b.var(ddof=1))
    se_naive = np.sqrt(va / len(a) + vb / len(b))
    se_corr = np.sqrt(va / (len(a) / horizon) + vb / (len(b) / horizon))
    return (diff,
            diff / se_naive if se_naive > 0 else np.nan,
            diff / se_corr if se_corr > 0 else np.nan,
            len(a), len(b))


def forward_by_state(close: pd.Series, state: pd.Series) -> pd.DataFrame:
    st = _align(state, close)
    rows = []
    for k in sorted(st.dropna().unique()):
        mask = st == k
        row = {"state": int(k), "n_bars": int(mask.sum())}
        for h in ALL_HORIZONS:
            fwd = (close.shift(-h) / close - 1.0)[mask].dropna()
            row[f"fwd_{h}d"] = float(fwd.mean()) if len(fwd) >= 20 else np.nan
        rows.append(row)
    return pd.DataFrame(rows).set_index("state")


def crosscheck_with_3_5b(df: pd.DataFrame, state: pd.Series) -> dict:
    """
    HMM có mang thông tin MỚI, hay chỉ làm lại trục vol của 3.5b bằng công cụ
    phức tạp hơn? (Q6 Architect — bắt buộc)

    Trục vol 3.5b có t = 0.15 (vô dụng dự báo). Nếu nhãn HMM trùng nó > 80%,
    ta đang lặp lại thất bại cũ với 13 tham số thay vì 3.
    """
    r2d = detect_regime_2d(df)
    vol = r2d["vol_regime"]                      # 0 = calm, 1 = storm

    s = state.dropna()
    common = s.index.intersection(vol.dropna().index)
    if len(common) < 100:
        return {"overlap": np.nan, "n_common": len(common), "flag": None}

    # HMM: state 0 = êm nhất -> ánh xạ sang calm(0); state cao nhất -> storm(1)
    hmm_binary = (s.loc[common] > s.loc[common].min()).astype(float)
    agree = float((hmm_binary == vol.loc[common]).mean())
    return {
        "overlap": agree,
        "n_common": len(common),
        "flag": bool(agree > OVERLAP_FLAG),
    }


def measure_lookahead_gap(model, X: np.ndarray) -> dict:
    """
    Đo TRỰC TIẾP cái bẫy filtered/smoothed: hai loại xác suất lệch nhau bao nhiêu?

    Đây là bằng chứng số cho biết dùng nhầm smoothed sẽ làm sai lệch cỡ nào.
    """
    f = filtered_probabilities(model, X)
    sm = smoothed_probabilities(model, X)
    d = np.abs(f - sm).max(axis=1)
    agree = float((f.argmax(axis=1) == sm.argmax(axis=1)).mean())
    return {
        "mean_abs_diff": float(d.mean()),
        "max_abs_diff": float(d.max()),
        "label_agreement": agree,
    }


def main() -> None:
    t0 = time.time()
    if not DATA.exists():
        raise FileNotFoundError(f"Thiếu {DATA}. Chạy scripts.fetch_spy_extended trước.")
    df = pd.read_parquet(DATA)
    df.columns = [c.lower() for c in df.columns]
    close = df["close"]

    feats = build_features(df)
    X_all = feats.dropna().to_numpy()
    idx_all = feats.dropna().index

    print(f"{TICKER}: {len(df)} bar  {df.index[0].date()} → {df.index[-1].date()}")
    print(f"Đặc trưng: z_ret + z_vol, {len(X_all)} bar sau warm-up 252\n")
    print("TIỀN ĐĂNG KÝ: N ∈ {2,3,4} | bất đồng AIC/BIC -> theo BIC")
    print(f"              |t| >= {T_THRESHOLD} (hiệu chỉnh chồng lấn) | FILTERED only\n")

    # ── 1. CHỌN SỐ STATE ──
    print("═" * 78)
    print("1. CHỌN SỐ STATE — AIC vs BIC")
    print("═" * 78)
    ic_rows = []
    models = {}
    for n in N_STATES_GRID:
        m, ll, n_ok = fit_hmm_best_of(X_all, n)
        models[n] = m
        ic = information_criteria(ll, n, X_all.shape[1], len(X_all))
        dur = min_state_duration(m)
        ic_rows.append({"n_states": n, "n_seeds_ok": n_ok,
                        "min_duration_bars": dur,
                        "meets_duration": bool(dur >= MIN_DURATION_BARS), **ic})
        flag = "" if dur >= MIN_DURATION_BARS else "  ⚠️ state ngắn"
        print(f"  N={n}: {ic['n_params']:>3} tham số | logL={ll:>10.1f} | "
              f"AIC={ic['aic']:>10.1f} | BIC={ic['bic']:>10.1f} | "
              f"sống tối thiểu {dur:>5.1f} bar{flag}")

    ic_df = pd.DataFrame(ic_rows).set_index("n_states")
    best_aic = int(ic_df["aic"].idxmin())
    best_bic = int(ic_df["bic"].idxmin())
    n_chosen = best_bic          # quy tắc khoá trước
    print(f"\n  AIC chọn N={best_aic} | BIC chọn N={best_bic}")
    if best_aic == best_bic:
        print(f"  → ĐỒNG THUẬN: N={n_chosen}. Kết luận vững hơn.")
    else:
        print(f"  → BẤT ĐỒNG (AIC luôn thiên phức tạp: ln(n)={np.log(len(X_all)):.1f}")
        print(f"     nên BIC phạt mỗi tham số nặng gấp {np.log(len(X_all))/2:.1f} lần)")
        print(f"  → Theo quy tắc KHOÁ TRƯỚC: chọn BIC → N={n_chosen}")

    # ── 2. ĐẶC TÍNH STATE (fit toàn mẫu — mô tả) ──
    model = models[n_chosen]
    print("\n" + "═" * 78)
    print(f"2. ĐẶC TÍNH {n_chosen} STATE (fit toàn mẫu — MÔ TẢ, có look-ahead)")
    print("═" * 78)
    summ = summarize_hmm(model, feats)
    print(summ.to_string(float_format=lambda x: f"{x:9.3f}"))
    short = summ[summ["expected_duration_bars"] < 5]
    if len(short):
        print(f"\n  ⚠️ {len(short)} state có thời gian sống < 5 bar → NHẤP NHÁY,")
        print("     mô hình đang khớp nhiễu chứ không tìm ra regime thật.")
    else:
        print(f"\n  ✓ Mọi state sống >= 5 bar → regime có tính bền.")

    # ── 2b. STICKY HMM (sau D33) ──
    print("\n" + "═" * 78)
    print("2b. STICKY HMM — ép regime bền (D33: thống kê vs kinh tế ngược hướng)")
    print("═" * 78)
    print(f"  Thang kappa KHOÁ TRƯỚC: {KAPPA_LADDER}")
    print(f"  Dừng ở giá trị ĐẦU TIÊN cho mọi state sống >= {MIN_DURATION_BARS} bar")
    print("  (KHÔNG chọn kappa theo hiệu suất — đó là data-snooping)\n")

    model_st, kappa_used, ladder_tbl = fit_sticky_ladder(X_all, n_chosen)
    print(ladder_tbl.to_string(index=False,
                               float_format=lambda x: f"{x:10.2f}"))
    if kappa_used is None:
        print(f"\n  ✗ KHÔNG kappa nào trong thang đạt {MIN_DURATION_BARS} bar.")
        print("    -> ngay cả prior mạnh nhất cũng không ép được regime bền.")
        model_st, kappa_used = model, 0
    else:
        print(f"\n  → chọn kappa={kappa_used}, "
              f"state ngắn nhất sống {min_state_duration(model_st):.1f} bar")
        print("  Lưu ý đánh đổi: logL GIẢM khi kappa tăng — sticky mua độ bền")
        print("  bằng cách hy sinh độ khớp. Đó là bản chất của prior.")
        print("\n  ⚠️ Regime BỀN không tự động = regime HỮU ÍCH. Xem mục 4C.")

    # ── 3. CÁI BẪY filtered vs smoothed ──
    print("\n" + "═" * 78)
    print("3. FILTERED vs SMOOTHED — đo cái bẫy bằng số")
    print("═" * 78)
    gap = measure_lookahead_gap(model, X_all)
    print(f"  chênh lệch xác suất trung bình : {gap['mean_abs_diff']:.4f}")
    print(f"  chênh lệch lớn nhất            : {gap['max_abs_diff']:.4f}")
    print(f"  tỷ lệ NHÃN trùng nhau          : {gap['label_agreement']:.1%}")
    print("\n  smoothed dùng dữ liệu TƯƠNG LAI. Dùng nó = look-ahead bias trá hình.")
    print("  Mọi phân tích dự báo dưới đây CHỈ dùng filtered.")

    # ── 4A. Fit toàn mẫu (có look-ahead) ──
    print("\n" + "═" * 78)
    print("4A. DỰ BÁO — fit TOÀN MẪU (CÓ look-ahead, chỉ để so sánh)")
    print("═" * 78)
    order = canonical_order(model)
    f_full = filtered_probabilities(model, X_all)[:, order]
    state_full = pd.Series(f_full.argmax(axis=1), index=idx_all, dtype=float)

    fwd_full = forward_by_state(close, state_full)
    print(fwd_full.to_string(float_format=lambda x: f"{x:8.2%}",
                             formatters={"n_bars": "{:.0f}".format}))
    d_f, tn_f, tc_f, na_f, nb_f = t_stat_between_states(close, state_full, HORIZON)
    print(f"\n  state êm vs bão: chênh {d_f:.2%} | t ngây thơ {tn_f:.2f} | "
          f"t ĐÚNG {tc_f:.2f}")

    # ── 4B. Expanding window (trung thực) ──
    print("\n" + "═" * 78)
    print("4B. DỰ BÁO — EXPANDING-WINDOW REFIT (không look-ahead) ← KẾT LUẬN Ở ĐÂY")
    print("═" * 78)
    print(f"  min_train={MIN_TRAIN_BARS} bar (~{MIN_TRAIN_BARS/252:.1f} năm), "
          f"refit mỗi {REFIT_EVERY} bar...")
    ew = expanding_window_states(feats, n_chosen)
    state_ew = ew["state"]
    n_eval = int(state_ew.notna().sum())
    print(f"  → {n_eval} bar được đánh giá ngoài mẫu "
          f"({state_ew.dropna().index[0].date()} → {state_ew.dropna().index[-1].date()})")
    print(f"  → mất {len(feats.dropna()) - n_eval} bar warm-up "
          f"(bao gồm GFC 2008 — chi phí đã chấp nhận)\n")

    fwd_ew = forward_by_state(close, state_ew)
    print(fwd_ew.to_string(float_format=lambda x: f"{x:8.2%}",
                           formatters={"n_bars": "{:.0f}".format}))
    d_e, tn_e, tc_e, na_e, nb_e = t_stat_between_states(close, state_ew, HORIZON)
    print(f"\n  state êm vs bão: chênh {d_e:.2%} | t ngây thơ {tn_e:.2f} | "
          f"t ĐÚNG {tc_e:.2f}")

    # ── 4C. Sticky + expanding-window ──
    tc_s = np.nan
    if kappa_used:
        print("\n" + "═" * 78)
        print(f"4C. DỰ BÁO — STICKY (kappa={kappa_used}) + EXPANDING-WINDOW")
        print("═" * 78)
        ew_s = expanding_window_states(feats, n_chosen, kappa=kappa_used)
        state_s = ew_s["state"]
        fwd_s = forward_by_state(close, state_s)
        print(fwd_s.to_string(float_format=lambda x: f"{x:8.2%}",
                              formatters={"n_bars": "{:.0f}".format}))
        d_s, tn_s, tc_s, _, _ = t_stat_between_states(close, state_s, HORIZON)
        print(f"\n  state êm vs bão: chênh {d_s:.2%} | t ngây thơ {tn_s:.2f} | "
              f"t ĐÚNG {tc_s:.2f}")
        fwd_s.to_csv(OUT / "sprint_3_5c_forward_sticky.csv")

    # ── 5. Giá của sự trung thực ──
    print("\n" + "═" * 78)
    print("5. LOOK-AHEAD LÀM ĐẸP KẾT QUẢ BAO NHIÊU?")
    print("═" * 78)
    print(f"  {'':<26}{'chênh 20d':>12}{'t ĐÚNG':>10}")
    print(f"  {'A. fit toàn mẫu':<26}{d_f:>12.2%}{tc_f:>10.2f}")
    print(f"  {'B. expanding-window':<26}{d_e:>12.2%}{tc_e:>10.2f}")
    if np.isfinite(tc_f) and np.isfinite(tc_e) and abs(tc_e) > 1e-9:
        ratio = abs(tc_f) / abs(tc_e)
        same_sign = (tc_f * tc_e) > 0
        print(f"\n  |t| toàn mẫu / |t| expanding = {ratio:.2f}")
        if not same_sign:
            print("  → look-ahead làm ĐỔI DẤU kết luận. Đây là bằng chứng mạnh nhất")
            print("    rằng look-ahead không 'làm đẹp' mà làm SAI — sai theo hướng")
            print("    KHÔNG đoán trước được.")
        elif ratio > 1:
            print("  → look-ahead THỔI PHỒNG tín hiệu (kết quả toàn mẫu lạc quan hơn).")
        else:
            print("  → look-ahead làm tín hiệu YẾU ĐI, không thổi phồng.")
            print("    Cơ chế: fit toàn mẫu bao gồm cả 2008 -> định nghĩa state khác")
            print("    hẳn -> cách phân nhóm khác -> kết quả khác. Bài học: look-ahead")
            print("    làm kết quả SAI, không phải làm kết quả ĐẸP.")

    # ── 6. Kiểm tra chéo 3.5b ──
    print("\n" + "═" * 78)
    print("6. KIỂM TRA CHÉO — HMM có mang thông tin MỚI so với 3.5b?")
    print("═" * 78)
    cc = crosscheck_with_3_5b(df, state_ew)
    if np.isfinite(cc["overlap"]):
        print(f"  Trùng nhãn với vol_regime (3.5b): {cc['overlap']:.1%} "
              f"trên {cc['n_common']} bar")
        if cc["flag"]:
            print(f"  ⚠️ TRÙNG > {OVERLAP_FLAG:.0%} — HMM về cơ bản đang làm lại")
            print("     trục vol của 3.5b (t=0.15, vô dụng dự báo) bằng 13 tham số")
            print("     thay vì 3. Phức tạp hơn nhưng KHÔNG mang thông tin mới.")
        else:
            print(f"  ✓ Trùng < {OVERLAP_FLAG:.0%} — HMM tìm ra cấu trúc KHÁC 3.5b.")

    # ── 7. KẾT LUẬN ──
    cands = [t for t in (tc_e, tc_s) if np.isfinite(t)]
    best_t = max(cands, key=abs) if cands else np.nan
    passes = bool(np.isfinite(best_t) and abs(best_t) >= T_THRESHOLD)
    print("\n" + "═" * 78)
    print(f"  |t| tốt nhất: expanding={tc_e:.2f} | sticky={tc_s:.2f}"
          if np.isfinite(tc_s) else f"  |t| expanding = {tc_e:.2f}")
    if passes:
        print(f"KẾT LUẬN: HMM ĐẠT ngưỡng (|t|={abs(best_t):.2f} >= {T_THRESHOLD})")
        print("  → Có cơ sở tiếp tục. Nhưng vẫn cần DSR (3.6b) + baseline + chi phí.")
    else:
        print(f"KẾT LUẬN: HMM KHÔNG ĐẠT (|t|={abs(best_t):.2f} < {T_THRESHOLD})")
        print("  → HMM thất bại như rule-based, KỂ CẢ khi ép regime bền bằng")
        print("     sticky prior. Đây là kết luận âm MẠNH NHẤT có thể cho toàn")
        print("     bộ hướng regime detection trên SPY daily (quy tắc khoá trước).")
        print("  → Vấn đề KHÔNG ở phương pháp (rule-based hay HMM), cũng KHÔNG ở")
        print("     độ trễ (D31) hay độ bền regime (sticky). Regime daily có thể")
        print("     đơn giản không mang thông tin dự báo về return trên SPY.")
    print("═" * 78)

    # ── Lưu ──
    OUT.mkdir(parents=True, exist_ok=True)
    ic_df.to_csv(OUT / "sprint_3_5c_model_selection.csv")
    ladder_tbl.to_csv(OUT / "sprint_3_5c_sticky_ladder.csv", index=False)
    summ.to_csv(OUT / "sprint_3_5c_state_summary.csv")
    fwd_full.to_csv(OUT / "sprint_3_5c_forward_fullsample.csv")
    fwd_ew.to_csv(OUT / "sprint_3_5c_forward_expanding.csv")
    ew.to_parquet(OUT / "sprint_3_5c_states.parquet")
    (OUT / "sprint_3_5c_meta.json").write_text(json.dumps({
        "sprint": "3.5c",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "runtime_sec": round(time.time() - t0, 1),
        "pre_registered": {
            "n_states_grid": N_STATES_GRID, "tie_break": "BIC",
            "horizon": HORIZON, "t_threshold": T_THRESHOLD,
            "probability": "filtered_only",
            "overlap_correction": "n_eff = n / horizon",
        },
        "n_states_chosen": n_chosen,
        "aic_choice": best_aic, "bic_choice": best_bic,
        "t_fullsample": tc_f, "t_expanding": tc_e, "t_sticky": tc_s,
        "kappa_used": kappa_used,
        "crosscheck_3_5b": cc,
        "lookahead_gap": gap,
        "verdict": "PASS" if passes else "FAIL",
    }, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    print(f"\n✓ 5 artifact + meta.json  ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    main()
