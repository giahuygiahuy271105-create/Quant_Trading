"""
scripts/experiment_sprint_3_5b.py
=================================
Sprint 3.5b — PHÒNG THÍ NGHIỆM: phân bố regime trên SPY 2007-2024

MỤC ĐÍCH BƯỚC NÀY (chưa phải regime-switching)
-----------------------------------------------
Trước khi xây hệ thống tự đổi chiến lược theo regime (Q5=b), phải trả lời
ba câu hỏi nền — nếu câu trả lời xấu thì regime-switching vô nghĩa:

    1. PHÂN BỐ: 6 ô có đủ dữ liệu không? Ô nào bị đói?
    2. ỔN ĐỊNH: detector có nhấp nháy (whipsaw) không?
       300 bar trong 1 đoạn liền khác hẳn 300 bar rải thành 60 đoạn 5-bar.
    3. CÓ Ý NGHĨA: các regime có THỰC SỰ khác nhau về hành vi giá không,
       hay chỉ là nhãn dán tuỳ tiện?

⚠️ THAM SỐ ĐÃ KHOÁ trong src/features/regime.py TRƯỚC khi nhìn kết quả.
   Script này KHÔNG quét tham số. Phần kiểm độ nhạy (0.5/1.0/1.5 ATR) chỉ để
   xem nhãn đổi nhiều không — KHÔNG để chọn giá trị đẹp nhất.

ARTIFACT
    results/backtest/sprint_3_5b_regime_labels.parquet  — nhãn regime từng bar
    results/backtest/sprint_3_5b_regime_summary.csv     — phân bố + cờ
    results/backtest/sprint_3_5b_regime_returns.csv     — hành vi giá theo regime
    results/backtest/sprint_3_5b_sensitivity.csv        — độ nhạy ngưỡng sideway
    results/backtest/sprint_3_5b_meta.json

Chạy:  python -m scripts.experiment_sprint_3_5b
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features.regime import (
    MIN_REGIME_BARS,
    REGIME_NAMES,
    SIDEWAY_ATR_MULT,
    VOL_PERCENTILE,
    VOL_WINDOW,
    count_regime_episodes,
    detect_regime_2d,
    summarize_regimes,
)

TICKER = "SPY"
DATA = ROOT / "data" / "processed" / f"{TICKER}_processed.parquet"
OUT = ROOT / "results" / "backtest"

LABELS_PARQUET = OUT / "sprint_3_5b_regime_labels.parquet"
SUMMARY_CSV = OUT / "sprint_3_5b_regime_summary.csv"
RETURNS_CSV = OUT / "sprint_3_5b_regime_returns.csv"
SENS_CSV = OUT / "sprint_3_5b_sensitivity.csv"
META_JSON = OUT / "sprint_3_5b_meta.json"

SENSITIVITY_MULTS = [0.5, 1.0, 1.5]     # KIỂM ĐỘ NHẠY, không phải grid search

SOURCE_FILES = [
    Path(__file__).resolve(),
    ROOT / "src" / "features" / "regime.py",
    ROOT / "src" / "risk" / "atr.py",
]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16] if p.exists() else "MISSING"


def regime_return_profile(df: pd.DataFrame, labels: pd.Series) -> pd.DataFrame:
    """
    Hành vi giá TRONG từng regime — câu hỏi 3.

    Nếu 6 ô cho cùng một profile (cùng mean return, cùng vol) thì nhãn regime
    là VÔ NGHĨA, chỉ là màu sắc trang trí. Regime chỉ đáng tin khi các ô khác
    nhau rõ rệt — nhất là trục vol phải cho vol khác nhau (kiểm tra vòng lại
    chính detector: nếu 'storm' không vol cao hơn 'calm' thì detector hỏng).
    """
    ret = df["close"].pct_change(fill_method=None)
    rows = []
    for label in REGIME_NAMES.values():
        mask = labels == label
        r = ret[mask].dropna()
        if len(r) == 0:
            rows.append({"regime": label, "n_bars": 0})
            continue
        rows.append({
            "regime": label,
            "n_bars": int(len(r)),
            "mean_daily_return": float(r.mean()),
            "annualized_return": float(r.mean() * 252),
            "daily_vol": float(r.std(ddof=1)),
            "annualized_vol": float(r.std(ddof=1) * np.sqrt(252)),
            "skewness": float(r.skew()) if len(r) >= 4 else np.nan,
            "excess_kurtosis": float(r.kurt()) if len(r) >= 4 else np.nan,
            "pct_up_days": float((r > 0).mean()),
            "worst_day": float(r.min()),
            "best_day": float(r.max()),
        })
    return pd.DataFrame(rows).set_index("regime")


def sensitivity_check(df: pd.DataFrame) -> pd.DataFrame:
    """
    Đổi ngưỡng sideway 0.5/1.0/1.5 ATR -> tỷ lệ mỗi trend regime đổi bao nhiêu?

    KHÔNG phải để chọn ngưỡng tốt nhất (đó là data-snooping). Mục đích: biết
    kết luận của ta MONG MANH cỡ nào trước một quyết định tuỳ ý. Nếu 0.5 và 1.5
    cho bức tranh gần giống nhau -> ngưỡng không quan trọng, kết luận vững.
    Nếu khác hẳn -> mọi kết luận per-regime phải đọc kèm ngưỡng đã dùng.
    """
    rows = []
    for mult in SENSITIVITY_MULTS:
        r = detect_regime_2d(df, sideway_atr_mult=mult)
        counts = r["regime_name"].value_counts()
        total = int(r["regime_name"].notna().sum())
        row = {"sideway_atr_mult": mult, "n_labeled": total}
        for label in REGIME_NAMES.values():
            row[label] = counts.get(label, 0) / total if total else np.nan
        rows.append(row)
    return pd.DataFrame(rows).set_index("sideway_atr_mult")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if not DATA.exists():
        raise FileNotFoundError(
            f"Thiếu {DATA}. Chạy trước: python -m scripts.fetch_spy_extended"
        )

    df = pd.read_parquet(DATA)
    df.columns = [c.lower() for c in df.columns]
    print(f"{TICKER}: {len(df)} bar  {df.index[0].date()} → {df.index[-1].date()}")
    print(f"Tham số KHOÁ: sideway<{SIDEWAY_ATR_MULT} ATR | "
          f"vol≥{VOL_PERCENTILE:.0%} percentile | window={VOL_WINDOW}\n")

    regime = detect_regime_2d(df)
    regime.to_parquet(LABELS_PARQUET)

    # ── Câu hỏi 1: PHÂN BỐ ──
    summary = summarize_regimes(regime)
    summary.to_csv(SUMMARY_CSV)
    print("── 1. PHÂN BỐ 6 Ô ──")
    print(f"  warm-up (NaN): {regime['regime_name'].isna().sum()} bar\n")
    print(f"  {'regime':<16}{'bar':>7}{'%':>8}{'năm':>7}   cờ")
    for label, row in summary.iterrows():
        flag = "⚠️ ĐÓI DỮ LIỆU" if row["low_regime_sample"] else ""
        print(f"  {label:<16}{int(row['n_bars']):>7}{row['pct']:>8.1%}"
              f"{row['n_years']:>7.1f}   {flag}")
    n_flagged = int(summary["low_regime_sample"].sum())
    print(f"\n  → {n_flagged}/6 ô dưới {MIN_REGIME_BARS} bar")

    # ── Câu hỏi 2: ỔN ĐỊNH ──
    episodes = count_regime_episodes(regime)
    print("\n── 2. ĐỘ ỔN ĐỊNH (nhấp nháy hay liền mạch?) ──")
    print(f"  {'regime':<16}{'đoạn':>7}{'bar/đoạn':>11}   đánh giá")
    for label in REGIME_NAMES.values():
        n_ep = int(episodes.get(label, 0))
        n_bar = int(summary.loc[label, "n_bars"])
        if n_ep == 0:
            print(f"  {label:<16}{0:>7}{'—':>11}   (rỗng)")
            continue
        per = n_bar / n_ep
        verdict = "NHẤP NHÁY" if per < 10 else "ổn định" if per >= 20 else "trung bình"
        print(f"  {label:<16}{n_ep:>7}{per:>11.1f}   {verdict}")
    print("\n  (bar/đoạn < 10 = detector đổi nhãn quá nhanh → kết luận đáng ngờ)")

    # ── Câu hỏi 3: CÓ Ý NGHĨA ──
    profile = regime_return_profile(df, regime["regime_name"])
    profile.to_csv(RETURNS_CSV)
    print("\n── 3. HÀNH VI GIÁ THEO REGIME ──")
    cols = ["annualized_return", "annualized_vol", "pct_up_days", "worst_day"]
    show = profile[[c for c in cols if c in profile.columns]]
    print(show.to_string(float_format=lambda x: f"{x:8.2%}"))

    # Kiểm tra vòng lại: 'storm' phải vol cao hơn 'calm' cùng hướng
    print("\n  Kiểm tra vòng lại detector (storm phải vol > calm):")
    for trend in ("bull", "sideway", "bear"):
        calm, storm = f"{trend}_calm", f"{trend}_storm"
        if calm in profile.index and storm in profile.index:
            vc = profile.loc[calm, "annualized_vol"]
            vs = profile.loc[storm, "annualized_vol"]
            if pd.notna(vc) and pd.notna(vs):
                ok = "✓" if vs > vc else "✗ SAI"
                print(f"    {trend:<9} calm={vc:6.1%}  storm={vs:6.1%}   {ok}")

    # ── Độ nhạy ngưỡng ──
    sens = sensitivity_check(df)
    sens.to_csv(SENS_CSV)
    print("\n── 4. ĐỘ NHẠY NGƯỠNG SIDEWAY (không phải grid search) ──")
    print(sens.to_string(float_format=lambda x: f"{x:7.1%}"))

    meta = {
        "sprint": "3.5b",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "ticker": TICKER,
        "n_bars": int(len(df)),
        "date_range": [str(df.index[0].date()), str(df.index[-1].date())],
        "params_locked": {
            "sideway_atr_mult": SIDEWAY_ATR_MULT,
            "vol_percentile": VOL_PERCENTILE,
            "vol_window": VOL_WINDOW,
            "min_regime_bars": MIN_REGIME_BARS,
        },
        "n_warmup": int(regime["regime_name"].isna().sum()),
        "n_flagged_regimes": n_flagged,
        "source_sha256": {p.relative_to(ROOT).as_posix(): sha(p) for p in SOURCE_FILES},
    }
    META_JSON.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\n✓ {SUMMARY_CSV.name}, {RETURNS_CSV.name}, {SENS_CSV.name}, "
          f"{LABELS_PARQUET.name}, {META_JSON.name}")
    print("\nTiếp theo: đọc kết quả, rồi mới quyết có xây regime-switching hay không.")


if __name__ == "__main__":
    main()
