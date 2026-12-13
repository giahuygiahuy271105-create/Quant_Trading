"""
scripts/experiment_trend_lag.py
===============================
Sprint 3.5b — Kiểm định H_lag: độ trễ chỉ báo có phải nguyên nhân không?

GIẢ THUYẾT ĐANG KIỂM
--------------------
    H_lag: Vấn đề nằm ở CHỈ BÁO (SMA 50/200 quá trễ), KHÔNG nằm ở Ý TƯỞNG
           regime detection. Giảm độ trễ -> giá trị dự báo tăng.

Bằng chứng dẫn tới H_lag (từ diagnose_regime_lag trên SPY):
    độ trễ đỉnh->bear ~50-80 bar, gần như KHÔNG ĐỔI giữa các đợt.
    Nhãn ĐÚNG khi cú sập dài hơn độ trễ (2007: 356 bar, 2022: 196 bar).
    Nhãn SAI khi cú sập ngắn hơn (2018Q4: 66 bar, COVID: 24 bar).
    => detector MÙ với cú sập nhanh — đúng loại nguy hiểm nhất.

═══════════════════════════════════════════════════════════════════════
TIỀN ĐĂNG KÝ (PRE-REGISTRATION) — khoá TRƯỚC khi nhìn bất kỳ kết quả nào
═══════════════════════════════════════════════════════════════════════
  Số biến thể      : 6 (danh sách cố định bên dưới, KHÔNG thêm bớt)
  Metric quyết định: chênh lệch forward-20d giữa trend=UP và trend=DOWN
  Ngưỡng chấp nhận : |t| >= 3.5
                     (research: t<3.0 = không có edge; nâng lên 3.5 vì
                      multiple testing với 6 biến thể — hiệu chỉnh Bonferroni)
  Xử lý chồng lấn  : n hiệu dụng = n / horizon (BẮT BUỘC, xem ghi chú dưới)

  NẾU không biến thể nào đạt -> BÁC BỎ H_lag -> vấn đề ở Ý TƯỞNG, không ở
  chỉ báo -> chuyển phương án (1): dừng regime-switching, kết luận âm.

  ⚠️ Kết quả "bác bỏ" là kết quả TỐT. Nó cho kết luận vững, và là lý do
     CHÍNH ĐÁNG để sang Markov ở 3.5c — thay vì sang Markov vì "hiện đại hơn".

VÌ SAO PHẢI CHIA n CHO HORIZON
-------------------------------
forward-20d của ngày t và ngày t+1 chồng lấn 19/20 ngày -> gần như CÙNG một
quan sát. Coi 3133 bar là 3133 quan sát độc lập thổi phồng t-stat ~4.5 lần:
    SPY, trend up vs down:  t ngây thơ = 2.61   |   t đúng = 0.58

Chạy:  python -m scripts.experiment_trend_lag
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features.regime import TREND_DOWN, TREND_SIDE, TREND_UP, detect_trend_regime
from src.risk.atr import compute_atr

TICKER = "SPY"
DATA = ROOT / "data" / "processed" / f"{TICKER}_processed.parquet"
OUT = ROOT / "results" / "backtest"

HORIZON = 20                 # metric quyết định
ALL_HORIZONS = [5, 20, 60]   # in thêm để xem nhất quán
T_THRESHOLD = 3.5            # KHOÁ TRƯỚC
N_VARIANTS = 6               # KHOÁ TRƯỚC
SIDEWAY_ATR_MULT = 1.0       # giữ nguyên như baseline
ATR_N = 14


# ════════════════════════════════════════════════════════════════════
# 6 BIẾN THỂ — KHOÁ CỨNG. Phủ đường cong đánh đổi TRỄ <-> NHIỄU.
# ════════════════════════════════════════════════════════════════════
# Không có ô "trễ thấp + nhiễu thấp" — đó là ràng buộc vật lý của mọi bộ lọc.
# Mục đích KHÔNG phải tìm "chỉ báo tốt nhất", mà là: trên cả đường cong này,
# có ĐIỂM NÀO đạt ý nghĩa thống kê không?

def trend_sma_cross(df: pd.DataFrame, fast: int, slow: int) -> pd.Series:
    """Cross hai SMA, sideway khi |gap|/ATR < mult. Dùng lại logic đã test."""
    return detect_trend_regime(df, sma_short=fast, sma_long=slow,
                               sideway_atr_mult=SIDEWAY_ATR_MULT, atr_n=ATR_N)


def _label_from_z(z: pd.Series, sideway_share: float) -> pd.Series:
    """
    Chuyển điểm số liên tục z -> nhãn {UP, SIDE, DOWN}, với ngưỡng sideway được
    HIỆU CHUẨN để tỷ lệ sideway KHỚP baseline.

    VÌ SAO PHẢI HIỆU CHUẨN (quan trọng, đọc kỹ):
        Mỗi chỉ báo có THANG ĐO khác nhau. Ngưỡng 1.0 hiệu chuẩn cho gap/ATR
        khiến slope_50 gán 4470/4529 bar = sideway -> không còn UP/DOWN để so.
        Nếu ta tự chọn ngưỡng riêng cho từng biến thể -> QUÉT THAM SỐ TRÁ HÌNH.

        Cách sạch: ép mọi biến thể có CÙNG tỷ lệ sideway với baseline. Khi đó
        khác biệt về t-stat đến từ CHẤT LƯỢNG TÍN HIỆU, không đến từ việc biến
        thể nào "được" gán nhiều UP/DOWN hơn. So sánh táo với táo.

    ⚠️ Ngưỡng được lấy từ phân vị của TOÀN BỘ mẫu -> có yếu tố nhìn tới trước
       NHẸ. Chấp nhận được ở đây vì: (1) ta đang ĐO giá trị dự báo, không sinh
       tín hiệu giao dịch; (2) hiệu chuẩn KHÔNG tối ưu hoá t-stat, chỉ cố định
       một tham số gây nhiễu; (3) áp đồng nhất cho cả 6 biến thể.
    """
    out = pd.Series(np.nan, index=z.index)
    valid = z.notna()
    if valid.sum() == 0:
        return out
    thr = float(z[valid].abs().quantile(sideway_share))
    side = valid & (z.abs() < thr)
    out[side] = TREND_SIDE
    out[valid & ~side & (z > 0)] = TREND_UP
    out[valid & ~side & (z < 0)] = TREND_DOWN
    return out


def trend_sma_slope(df: pd.DataFrame, window: int = 50, lookback: int = 10) -> pd.Series:
    """
    ĐỘ DỐC của SMA — không dùng cross.

    MAPPING:
        slope_t = SMA_t - SMA_{t-lookback}          -> sma.diff(lookback)
        chuẩn hoá bằng ATR để không thứ nguyên      -> slope / (ATR * lookback)
        |slope_norm| < 1  -> sideway
        slope_norm > 0    -> up,  < 0 -> down

    Vì sao có thể nhanh hơn cross: chỉ cần MỘT đường SMA đổi hướng, không phải
    chờ hai đường cắt nhau. Bỏ được quán tính của SMA_200.
    """
    close, high, low = df["close"], df["high"], df["low"]
    sma = close.rolling(window, min_periods=window).mean()
    atr = compute_atr(high, low, close, n=ATR_N)

    slope = sma.diff(lookback)
    denom = atr.replace(0.0, np.nan)
    return slope / denom          # điểm số thô; gán nhãn ở _label_from_z


def trend_cum_return(df: pd.DataFrame, window: int) -> pd.Series:
    """
    RETURN TÍCH LUỸ N ngày — bỏ hẳn SMA.

    MAPPING:
        cum_t     = close_t / close_{t-N} - 1       -> close.pct_change(N)
        chuẩn hoá = cum / (ATR% * sqrt(N))          -> quy về "số lần biến động"
        |z| < 1 -> sideway; z > 0 -> up; z < 0 -> down

    Vì sao chia cho ATR%*sqrt(N): một cú tăng 5% trong 20 ngày là BÌNH THƯỜNG với
    tài sản vol cao, nhưng là XU HƯỚNG MẠNH với tài sản vol thấp. sqrt(N) vì
    biến động tích luỹ theo căn bậc hai của thời gian.

    Đây là chỉ báo NHANH NHẤT trong 6 biến thể -> kỳ vọng trễ thấp, nhiễu cao.
    """
    close, high, low = df["close"], df["high"], df["low"]
    atr_pct = compute_atr(high, low, close, n=ATR_N) / close.replace(0.0, np.nan)

    cum = close.pct_change(window, fill_method=None)
    denom = (atr_pct * np.sqrt(window)).replace(0.0, np.nan)
    return cum / denom            # điểm số thô; gán nhãn ở _label_from_z


# Nhóm 1 — cross SMA: đã có ngưỡng ATR tự nhiên, dùng trực tiếp.
CROSS_VARIANTS = {
    "sma_50_200": (50, 200),      # baseline hiện tại
    "sma_20_50":  (20, 50),
    "sma_10_30":  (10, 30),
}
# Nhóm 2 — điểm số liên tục: cần hiệu chuẩn ngưỡng theo tỷ lệ sideway baseline.
SCORE_VARIANTS = {
    "slope_50":  lambda d: trend_sma_slope(d, 50, 10),
    "cumret_60": lambda d: trend_cum_return(d, 60),
    "cumret_20": lambda d: trend_cum_return(d, 20),
}
assert len(CROSS_VARIANTS) + len(SCORE_VARIANTS) == N_VARIANTS, \
    "Số biến thể phải khớp tiền đăng ký!"


def build_all_variants(df: pd.DataFrame) -> dict[str, pd.Series]:
    """Dựng 6 nhãn. Nhóm 2 hiệu chuẩn theo tỷ lệ sideway của baseline."""
    out = {n: trend_sma_cross(df, f, s_) for n, (f, s_) in CROSS_VARIANTS.items()}

    base = out["sma_50_200"]
    labeled = base.notna().sum()
    sideway_share = float((base == TREND_SIDE).sum() / labeled) if labeled else 0.10
    print(f"  Tỷ lệ sideway baseline = {sideway_share:.1%} "
          f"-> dùng hiệu chuẩn cho 3 biến thể điểm số")

    for name, fn in SCORE_VARIANTS.items():
        out[name] = _label_from_z(fn(df), sideway_share)
    return out


# ════════════════════════════════════════════════════════════════════
# ĐO LƯỜNG
# ════════════════════════════════════════════════════════════════════

def t_stat_up_vs_down(
    close: pd.Series, trend: pd.Series, horizon: int
) -> tuple[float, float, float, int, int]:
    """
    t-stat cho chênh lệch forward-return giữa trend=UP và trend=DOWN.

    MAPPING:
        fwd(t)   = close_{t+h}/close_t - 1                  -> close.shift(-h)/close-1
        diff     = mean(fwd | UP) - mean(fwd | DOWN)
        n_eff    = n / h            <- HIỆU CHỈNH CHỒNG LẤN (bắt buộc)
        SE       = sqrt(var_up/n_eff_up + var_down/n_eff_down)
        t        = diff / SE

    ⚠️ shift(-h) NHÌN TỚI TRƯỚC — hợp lệ vì đang ĐO giá trị dự báo, KHÔNG sinh
       tín hiệu giao dịch. Không bao giờ dùng shift âm trong signal/engine.

    Trả: (diff, t_naive, t_corrected, n_up, n_down)
    """
    fwd = close.shift(-horizon) / close - 1.0
    up = fwd[trend == TREND_UP].dropna()
    dn = fwd[trend == TREND_DOWN].dropna()

    if len(up) < 2 * horizon or len(dn) < 2 * horizon:
        return (np.nan,) * 3 + (len(up), len(dn))

    diff = float(up.mean() - dn.mean())
    v_up, v_dn = float(up.var(ddof=1)), float(dn.var(ddof=1))

    se_naive = np.sqrt(v_up / len(up) + v_dn / len(dn))
    n_up_eff, n_dn_eff = len(up) / horizon, len(dn) / horizon
    se_corr = np.sqrt(v_up / n_up_eff + v_dn / n_dn_eff)

    return (diff,
            diff / se_naive if se_naive > 0 else np.nan,
            diff / se_corr if se_corr > 0 else np.nan,
            len(up), len(dn))


def measure_detector_lag(close: pd.Series, trend: pd.Series) -> tuple[float, int]:
    """
    ĐỘ TRỄ THỰC ĐO: trung bình số bar từ đỉnh của mỗi đợt sụt lớn đến khi
    nhãn chuyển sang DOWN. Cộng số ĐOẠN liên tục (đo mức nhiễu).

    Đây là biến giải thích của H_lag — ta cần thấy QUAN HỆ giữa trễ và t-stat,
    không chỉ đọc t-stat rời rạc.
    """
    eq = close / close.iloc[0]
    dd = (eq - eq.cummax()) / eq.cummax()
    episode_id = (dd >= -1e-9).cumsum()

    lags = []
    for _, grp in dd.groupby(episode_id):
        if len(grp) < 2 or grp.min() > -0.10:
            continue
        peak = grp.index[0]
        after = trend.loc[peak:]
        hit = after[after == TREND_DOWN]
        if len(hit):
            lags.append(int(after.index.get_loc(hit.index[0])))

    changed = trend != trend.shift(1)
    n_episodes = int(changed.sum())
    return (float(np.mean(lags)) if lags else np.nan, n_episodes)


def main() -> None:
    if not DATA.exists():
        raise FileNotFoundError(f"Thiếu {DATA}. Chạy scripts.fetch_spy_extended trước.")
    df = pd.read_parquet(DATA)
    df.columns = [c.lower() for c in df.columns]
    close = df["close"]

    print(f"{TICKER}: {len(df)} bar  {df.index[0].date()} → {df.index[-1].date()}")
    print("\nTIỀN ĐĂNG KÝ (khoá trước khi chạy):")
    print(f"  {N_VARIANTS} biến thể | metric = forward-{HORIZON}d (UP vs DOWN)")
    print(f"  ngưỡng chấp nhận |t| >= {T_THRESHOLD} (đã hiệu chỉnh chồng lấn + multiple testing)")

    variants = build_all_variants(df)

    rows = []
    for name, trend in variants.items():
        lag, n_ep = measure_detector_lag(close, trend)
        diff, t_naive, t_corr, n_up, n_dn = t_stat_up_vs_down(close, trend, HORIZON)

        row = {
            "variant": name, "avg_lag_bars": lag, "n_label_changes": n_ep,
            "n_up": n_up, "n_down": n_dn,
            f"diff_{HORIZON}d": diff, "t_naive": t_naive, "t_corrected": t_corr,
            "passes": bool(np.isfinite(t_corr) and abs(t_corr) >= T_THRESHOLD),
        }
        for h in ALL_HORIZONS:
            if h != HORIZON:
                d, _, tc, _, _ = t_stat_up_vs_down(close, trend, h)
                row[f"diff_{h}d"] = d
                row[f"t_corr_{h}d"] = tc
        rows.append(row)

    res = pd.DataFrame(rows).set_index("variant")

    # ── Bảng chính ──
    print("\n" + "═" * 84)
    print("KẾT QUẢ — TOÀN BỘ 6 BIẾN THỂ (báo cáo cả tốt lẫn xấu)")
    print("═" * 84)
    print(f"{'biến thể':<14}{'trễ(bar)':>10}{'#đổi nhãn':>11}"
          f"{'chênh 20d':>11}{'t ngây thơ':>12}{'t ĐÚNG':>9}   kết quả")
    print("-" * 84)
    for name, r in res.iterrows():
        verdict = "✓ ĐẠT" if r["passes"] else ""
        lag_s = f"{r['avg_lag_bars']:.0f}" if np.isfinite(r["avg_lag_bars"]) else "—"
        print(f"{name:<14}{lag_s:>10}{int(r['n_label_changes']):>11}"
              f"{r[f'diff_{HORIZON}d']:>11.2%}{r['t_naive']:>12.2f}"
              f"{r['t_corrected']:>9.2f}   {verdict}")

    # ── Kết luận H_lag ──
    n_pass = int(res["passes"].sum())
    best = res["t_corrected"].abs().idxmax()
    print("\n" + "═" * 84)
    if n_pass > 0:
        print(f"H_lag: CHẤP NHẬN — {n_pass}/{N_VARIANTS} biến thể đạt |t| >= {T_THRESHOLD}")
        print("  → Độ trễ LÀ nguyên nhân. Có cơ sở tiếp tục regime-switching")
        print("    với chỉ báo nhanh hơn (nhưng vẫn cần baseline + DSR).")
    else:
        print(f"H_lag: BÁC BỎ — 0/{N_VARIANTS} biến thể đạt |t| >= {T_THRESHOLD}")
        print(f"  (mạnh nhất: {best}, |t| = {abs(res.loc[best,'t_corrected']):.2f})")
        print("  → Độ trễ KHÔNG phải nguyên nhân. Vấn đề ở Ý TƯỞNG regime detection")
        print("    rule-based trên SPY daily, không ở chỉ báo.")
        print("  → Chuyển phương án (1): dừng regime-switching, ghi kết luận ÂM.")
        print("  → Đây là lý do CHÍNH ĐÁNG để thử Markov ở 3.5c.")

    # ── Quan hệ trễ <-> t-stat (điểm Q3 Architect yêu cầu) ──
    print("\n" + "═" * 84)
    print("QUAN HỆ: giảm trễ có làm t-stat tăng không?")
    print("═" * 84)
    sub = res[["avg_lag_bars", "t_corrected", "n_label_changes"]].dropna()
    sub = sub.sort_values("avg_lag_bars")
    print(f"{'biến thể':<14}{'trễ':>8}{'t ĐÚNG':>10}{'#đổi nhãn':>11}")
    for name, r in sub.iterrows():
        print(f"{name:<14}{r['avg_lag_bars']:>8.0f}{r['t_corrected']:>10.2f}"
              f"{int(r['n_label_changes']):>11}")
    if len(sub) >= 3:
        rho = sub["avg_lag_bars"].corr(sub["t_corrected"].abs(), method="spearman")
        print(f"\n  Spearman(trễ, |t|) = {rho:.2f}")
        if rho < -0.5:
            print("  → t tăng khi trễ GIẢM: H_lag có cơ sở dù chưa đạt ngưỡng.")
        elif abs(rho) <= 0.5:
            print("  → t PHẲNG bất kể trễ: bằng chứng MẠNH rằng trễ không phải nguyên nhân.")
        else:
            print("  → t tăng khi trễ TĂNG: ngược H_lag hoàn toàn.")

    # ── Đánh đổi trễ <-> nhiễu ──
    print("\n" + "═" * 84)
    print("ĐÁNH ĐỔI TRỄ ↔ NHIỄU (ràng buộc vật lý, không phải khuyết điểm)")
    print("═" * 84)
    if len(sub) >= 3:
        rho2 = sub["avg_lag_bars"].corr(sub["n_label_changes"], method="spearman")
        print(f"  Spearman(trễ, số lần đổi nhãn) = {rho2:.2f}")
        print("  (âm mạnh = đúng như lý thuyết: nhanh hơn thì nhiễu hơn)")

    # ── Nhất quán qua horizon ──
    print("\n  t ĐÚNG qua các horizon (nhất quán hay ngẫu nhiên?):")
    cols = [f"t_corr_{h}d" if h != HORIZON else "t_corrected" for h in ALL_HORIZONS]
    hdr = "".join(f"{h}d".rjust(10) for h in ALL_HORIZONS)
    print(f"    {'biến thể':<14}{hdr}")
    for name, r in res.iterrows():
        vals = "".join(
            (f"{r[c]:>10.2f}" if np.isfinite(r[c]) else f"{'—':>10}") for c in cols
        )
        print(f"    {name:<14}{vals}")
    print("\n  (một biến thể chỉ đáng tin nếu t cùng dấu & cùng cỡ qua CẢ 3 horizon;")
    print("   đẹp ở đúng 1 horizon = dấu hiệu ngẫu nhiên)")

    OUT.mkdir(parents=True, exist_ok=True)
    res.to_csv(OUT / "sprint_3_5b_trend_lag.csv")
    (OUT / "sprint_3_5b_trend_lag_meta.json").write_text(json.dumps({
        "sprint": "3.5b", "test": "H_lag",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "pre_registered": {
            "n_variants": N_VARIANTS,
            "variants": list(CROSS_VARIANTS) + list(SCORE_VARIANTS),
            "horizon": HORIZON, "t_threshold": T_THRESHOLD,
            "overlap_correction": "n_eff = n / horizon",
        },
        "n_passed": n_pass,
        "verdict": "ACCEPT H_lag" if n_pass else "REJECT H_lag",
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n✓ sprint_3_5b_trend_lag.csv, _meta.json")


if __name__ == "__main__":
    main()
