"""
scripts/diagnose_regime_lag.py
==============================
Sprint 3.5b — CHẨN ĐOÁN: nhãn trend regime có bị TRỄ PHA không?

VÌ SAO CẦN CHẨN ĐOÁN NÀY
-------------------------
Kết quả experiment_sprint_3_5b trên SPY cho một nghịch lý:

    bear_calm   +14.84%      bear_storm  +8.11%      <- "gấu" mà LÃI
    bull_storm   -5.20%                              <- "bò" mà LỖ

Giả thuyết: SMA 50/200 TRỄ đến mức nhãn bị ĐẢO PHA.
    - Lúc thị trường ĐANG SẬP, SMA_50 vẫn trên SMA_200 -> gán nhãn "bull_storm"
    - Death cross xảy ra SAU khi đã chạm đáy -> cú HỒI PHỤC bị gán nhãn "bear_*"
    => "bear" thực chất đánh dấu "hậu khủng hoảng", không phải "đang khủng hoảng".

Nếu ĐÚNG, hệ thống regime-switching xây trên detector này sẽ phòng thủ SAU khi
đã sập và tấn công TRONG LÚC đang sập — timing tệ nhất có thể.

BA CÂU HỎI ĐỘC LẬP (một cái sai không kéo theo cái kia)
--------------------------------------------------------
    Q_A  ĐẢO PHA:  trong các cú sập lịch sử, nhãn nào chiếm ưu thế?
                   (nếu cú sập mang nhãn bull_* -> xác nhận giả thuyết)
    Q_B  ĐỘ TRỄ:   bao nhiêu ngày từ đỉnh đến khi nhãn chuyển sang bear?
                   bao nhiêu ngày từ đáy đến khi nhãn quay lại bull?
    Q_C  DỰ BÁO:   biết regime hôm nay, return 20 ngày TỚI là bao nhiêu?
                   (đây mới là thứ quyết định regime có DÙNG ĐƯỢC hay không —
                    Q_A/Q_B mô tả quá khứ, Q_C mới nhìn tới trước)

⚠️ Q_C là câu quan trọng nhất. Một detector trễ pha vẫn có thể hữu ích nếu nó
   dự báo được tương lai; một detector "đúng nhãn" mà không dự báo gì thì vô dụng.

Chạy:  python -m scripts.diagnose_regime_lag
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features.regime import REGIME_NAMES, TREND_DOWN, TREND_UP, detect_regime_2d

TICKER = "SPY"
DATA = ROOT / "data" / "processed" / f"{TICKER}_processed.parquet"
OUT = ROOT / "results" / "backtest"

N_EPISODES = 5           # số cú sập sâu nhất đem soi
MIN_DD_DEPTH = 0.10      # chỉ tính đợt sụt >= 10%
FORWARD_HORIZONS = [5, 20, 60]   # ngày nhìn tới trước cho Q_C


# ════════════════════════════════════════════════════════════════════
# Tìm các đợt drawdown lớn
# ════════════════════════════════════════════════════════════════════

def find_drawdown_episodes(close: pd.Series, n: int, min_depth: float) -> pd.DataFrame:
    """
    Tách chuỗi thành các ĐỢT drawdown: đỉnh -> đáy -> hồi về đỉnh cũ.

    Cách làm: mỗi lần equity chạm đỉnh mới, một đợt kết thúc và đợt mới bắt đầu.
    Đợt = khoảng giữa hai lần chạm đỉnh liên tiếp.
    """
    eq = close / close.iloc[0]
    peak = eq.cummax()
    dd = (eq - peak) / peak

    at_peak = dd >= -1e-9
    episode_id = at_peak.cumsum()

    rows = []
    for eid, grp in dd.groupby(episode_id):
        if len(grp) < 2:
            continue
        depth = grp.min()
        if depth > -min_depth:
            continue
        trough_date = grp.idxmin()
        rows.append({
            "peak_date": grp.index[0],
            "trough_date": trough_date,
            "end_date": grp.index[-1],
            "depth": float(depth),
            "n_bars_decline": int((grp.index <= trough_date).sum()),
            "n_bars_recovery": int((grp.index > trough_date).sum()),
        })

    out = pd.DataFrame(rows).sort_values("depth").head(n)
    return out.sort_values("peak_date").reset_index(drop=True)


# ════════════════════════════════════════════════════════════════════
# Q_A — Đảo pha
# ════════════════════════════════════════════════════════════════════

def analyse_phase_labels(regime: pd.DataFrame, ep: pd.Series) -> dict:
    """Phân bố nhãn trong pha SỤT (đỉnh->đáy) và pha HỒI (đáy->hết đợt)."""
    names = regime["regime_name"]
    decline = names.loc[ep["peak_date"]:ep["trough_date"]].dropna()
    recovery = names.loc[ep["trough_date"]:ep["end_date"]].dropna()

    def share(s: pd.Series, prefix: str) -> float:
        if len(s) == 0:
            return np.nan
        return float(s.str.startswith(prefix).mean())

    return {
        "decline_bull_share": share(decline, "bull"),
        "decline_bear_share": share(decline, "bear"),
        "recovery_bull_share": share(recovery, "bull"),
        "recovery_bear_share": share(recovery, "bear"),
        "decline_top_label": decline.value_counts().idxmax() if len(decline) else None,
        "recovery_top_label": recovery.value_counts().idxmax() if len(recovery) else None,
    }


# ════════════════════════════════════════════════════════════════════
# Q_B — Độ trễ
# ════════════════════════════════════════════════════════════════════

def measure_lag(regime: pd.DataFrame, ep: pd.Series) -> dict:
    """
    lag_to_bear : số bar từ ĐỈNH đến bar đầu tiên mang nhãn trend=DOWN.
                  Càng lớn = càng phòng thủ muộn.
    lag_to_bull : số bar từ ĐÁY đến bar đầu tiên nhãn quay lại trend=UP.
                  Càng lớn = càng bỏ lỡ cú hồi.

    So sánh lag_to_bear với độ dài pha sụt: nếu lag > n_bars_decline thì detector
    chỉ báo "bear" SAU khi đáy đã qua — bằng chứng trực tiếp của đảo pha.
    """
    trend = regime["trend_regime"]

    after_peak = trend.loc[ep["peak_date"]:]
    hit_bear = after_peak[after_peak == TREND_DOWN]
    lag_bear = (
        int(after_peak.index.get_loc(hit_bear.index[0])) if len(hit_bear) else np.nan
    )

    after_trough = trend.loc[ep["trough_date"]:]
    hit_bull = after_trough[after_trough == TREND_UP]
    lag_bull = (
        int(after_trough.index.get_loc(hit_bull.index[0])) if len(hit_bull) else np.nan
    )

    return {
        "lag_peak_to_bear": lag_bear,
        "lag_trough_to_bull": lag_bull,
        "bear_signal_after_trough": (
            bool(lag_bear > ep["n_bars_decline"]) if np.isfinite(lag_bear) else None
        ),
    }


# ════════════════════════════════════════════════════════════════════
# Q_C — Giá trị dự báo (QUAN TRỌNG NHẤT)
# ════════════════════════════════════════════════════════════════════

def forward_return_by_regime(
    close: pd.Series, regime: pd.DataFrame, horizons: list[int]
) -> pd.DataFrame:
    """
    Return TRUNG BÌNH của `h` ngày TỚI, phân theo regime hôm nay.

    MAPPING:
        fwd_h(t) = close_{t+h} / close_t - 1   -> close.shift(-h)/close - 1

    ⚠️ shift(-h) là NHÌN TỚI TRƯỚC — hợp lệ ở ĐÂY vì ta đang đo giá trị dự báo,
       KHÔNG phải sinh tín hiệu giao dịch. Không bao giờ dùng shift âm trong
       signal/engine.

    Đây là bài kiểm tra thật sự: nếu forward return của mọi regime GIỐNG NHAU,
    thì biết regime KHÔNG giúp ích gì, dù nhãn có "đúng tên" hay không.
    """
    rows = []
    for label in REGIME_NAMES.values():
        mask = regime["regime_name"] == label
        row = {"regime": label, "n_bars": int(mask.sum())}
        for h in horizons:
            fwd = close.shift(-h) / close - 1.0
            sel = fwd[mask].dropna()
            if len(sel) < 20:
                row[f"fwd_{h}d_mean"] = np.nan
                row[f"fwd_{h}d_hit"] = np.nan
                continue
            row[f"fwd_{h}d_mean"] = float(sel.mean())
            row[f"fwd_{h}d_hit"] = float((sel > 0).mean())
        rows.append(row)
    return pd.DataFrame(rows).set_index("regime")


def forward_return_by_axis(
    close: pd.Series, regime: pd.DataFrame, horizons: list[int]
) -> pd.DataFrame:
    """
    Tách riêng đóng góp của TỪNG TRỤC — trục nào thực sự mang thông tin?

    Nếu trục vol phân tách forward return tốt mà trục trend thì không, kết luận
    là: bỏ trục trend, giữ trục vol (phương án B). Đây là bằng chứng để quyết,
    không phải cảm tính.
    """
    rows = []
    for axis, col, mapping in [
        ("trend", "trend_regime", {1.0: "up", 0.0: "side", -1.0: "down"}),
        ("vol", "vol_regime", {0.0: "calm", 1.0: "storm"}),
    ]:
        for value, name in mapping.items():
            mask = regime[col] == value
            row = {"axis": axis, "value": name, "n_bars": int(mask.sum())}
            for h in horizons:
                fwd = close.shift(-h) / close - 1.0
                sel = fwd[mask].dropna()
                row[f"fwd_{h}d_mean"] = float(sel.mean()) if len(sel) >= 20 else np.nan
            rows.append(row)
    return pd.DataFrame(rows).set_index(["axis", "value"])


# ════════════════════════════════════════════════════════════════════

def main() -> None:
    if not DATA.exists():
        raise FileNotFoundError(f"Thiếu {DATA}. Chạy scripts.fetch_spy_extended trước.")
    df = pd.read_parquet(DATA)
    df.columns = [c.lower() for c in df.columns]
    close = df["close"]

    regime = detect_regime_2d(df)
    episodes = find_drawdown_episodes(close, N_EPISODES, MIN_DD_DEPTH)

    print(f"{TICKER}: {len(df)} bar  {df.index[0].date()} → {df.index[-1].date()}")
    print(f"{len(episodes)} đợt sụt sâu nhất (≥{MIN_DD_DEPTH:.0%}):\n")

    # ── Q_A ──
    print("═" * 78)
    print("Q_A — ĐẢO PHA: cú sập mang nhãn gì?")
    print("═" * 78)
    print(f"{'đỉnh':<12}{'đáy':<12}{'sâu':>8}   "
          f"{'PHA SỤT':<22}{'PHA HỒI':<22}")
    print("-" * 78)
    qa_rows = []
    for _, ep in episodes.iterrows():
        a = analyse_phase_labels(regime, ep)
        qa_rows.append({**ep.to_dict(), **a})
        d_lbl = a["decline_top_label"] or "—"
        r_lbl = a["recovery_top_label"] or "—"
        d_bull = a["decline_bull_share"]
        r_bear = a["recovery_bear_share"]
        print(f"{ep['peak_date'].date()!s:<12}{ep['trough_date'].date()!s:<12}"
              f"{ep['depth']:>8.1%}   "
              f"{d_lbl:<14}{d_bull:>6.0%}  {r_lbl:<14}{r_bear:>6.0%}")
    print("\n  Cột %: PHA SỤT = tỷ lệ nhãn 'bull*' | PHA HỒI = tỷ lệ nhãn 'bear*'")
    print("  Cả hai cao → ĐẢO PHA được xác nhận (sập thì gọi bò, hồi thì gọi gấu).")

    qa = pd.DataFrame(qa_rows)
    avg_decline_bull = qa["decline_bull_share"].mean()
    avg_recovery_bear = qa["recovery_bear_share"].mean()
    print(f"\n  Trung bình: pha sụt mang nhãn bull {avg_decline_bull:.0%} | "
          f"pha hồi mang nhãn bear {avg_recovery_bear:.0%}")
    verdict_a = (
        "XÁC NHẬN đảo pha" if (avg_decline_bull > 0.5 and avg_recovery_bear > 0.5)
        else "đảo pha MỘT PHẦN" if (avg_decline_bull > 0.5 or avg_recovery_bear > 0.5)
        else "KHÔNG đảo pha"
    )
    print(f"  → {verdict_a}")

    # ── Q_B ──
    print("\n" + "═" * 78)
    print("Q_B — ĐỘ TRỄ: bao nhiêu ngày để detector nhận ra?")
    print("═" * 78)
    print(f"{'đỉnh':<12}{'pha sụt':>10}{'đỉnh→bear':>12}{'đáy→bull':>11}   ghi chú")
    print("-" * 78)
    qb_rows = []
    for _, ep in episodes.iterrows():
        b = measure_lag(regime, ep)
        qb_rows.append(b)
        note = "báo bear SAU khi đã tạo đáy" if b["bear_signal_after_trough"] else ""
        lb = b["lag_peak_to_bear"]
        lu = b["lag_trough_to_bull"]
        print(f"{ep['peak_date'].date()!s:<12}{ep['n_bars_decline']:>10}"
              f"{lb if np.isfinite(lb) else '—':>12}"
              f"{lu if np.isfinite(lu) else '—':>11}   {note}")
    qb = pd.DataFrame(qb_rows)
    n_late = int(qb["bear_signal_after_trough"].sum())
    print(f"\n  → {n_late}/{len(qb)} đợt: tín hiệu bear đến SAU khi đáy đã hình thành")
    print(f"  → Trễ trung bình đỉnh→bear: {qb['lag_peak_to_bear'].mean():.0f} bar | "
          f"đáy→bull: {qb['lag_trough_to_bull'].mean():.0f} bar")

    # ── Q_C ──
    print("\n" + "═" * 78)
    print("Q_C — GIÁ TRỊ DỰ BÁO (câu quan trọng nhất)")
    print("═" * 78)
    fwd = forward_return_by_regime(close, regime, FORWARD_HORIZONS)
    show = fwd[["n_bars"] + [f"fwd_{h}d_mean" for h in FORWARD_HORIZONS]]
    print("\nReturn TRUNG BÌNH của N ngày TỚI, theo regime hôm nay:\n")
    print(show.to_string(
        float_format=lambda x: f"{x:7.2%}",
        formatters={"n_bars": "{:.0f}".format},
    ))

    axis_fwd = forward_return_by_axis(close, regime, FORWARD_HORIZONS)
    print("\nTách theo TỪNG TRỤC — trục nào mang thông tin?\n")
    print(axis_fwd.to_string(
        float_format=lambda x: f"{x:7.2%}",
        formatters={"n_bars": "{:.0f}".format},
    ))

    h = 20
    col = f"fwd_{h}d_mean"
    trend_spread = (axis_fwd.loc["trend", col].max() - axis_fwd.loc["trend", col].min())
    vol_spread = (axis_fwd.loc["vol", col].max() - axis_fwd.loc["vol", col].min())
    print(f"\n  Biên độ forward-{h}d giữa các giá trị của trục:")
    print(f"    trục TREND: {trend_spread:.2%}")
    print(f"    trục VOL  : {vol_spread:.2%}")
    print(f"  → Trục {'TREND' if trend_spread > vol_spread else 'VOL'} "
          f"phân tách tương lai tốt hơn.")

    print("\n  ⚠️ Biên độ lớn KHÔNG tự động nghĩa là dùng được: cần kiểm ý nghĩa")
    print("     thống kê (Sprint 3.6b/3.6c) và trừ chi phí giao dịch trước khi tin.")

    # ── Lưu artifact ──
    OUT.mkdir(parents=True, exist_ok=True)
    pd.concat([episodes, pd.DataFrame(qa_rows).drop(columns=episodes.columns,
                                                    errors="ignore"),
               pd.DataFrame(qb_rows)], axis=1).to_csv(
        OUT / "sprint_3_5b_lag_episodes.csv", index=False)
    fwd.to_csv(OUT / "sprint_3_5b_forward_returns.csv")
    axis_fwd.to_csv(OUT / "sprint_3_5b_forward_by_axis.csv")
    print(f"\n✓ sprint_3_5b_lag_episodes.csv, _forward_returns.csv, _forward_by_axis.csv")


if __name__ == "__main__":
    main()
