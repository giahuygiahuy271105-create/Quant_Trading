"""
notebooks/02_03b_visualize_fat_tail.py
======================================
Sprint 2.3 — Verify Fat Tail trong ORCL Returns Distribution

Mục đích:
    Visualize hóa khẳng định "tài chính có fat tail" bằng cách so sánh
    distribution thực tế của ORCL returns với normal distribution lý thuyết.

3 chart sẽ được tạo:
    1. Histogram returns vs Normal curve  →  so sánh trực tiếp đỉnh + đuôi
    2. Q-Q plot                            →  kiểm định visual về normality
    3. Z-score distribution với events cực đoan annotated

Cách chạy (từ project root <project-root>):
    python -m notebooks.02_03b_visualize_fat_tail
"""

from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy import stats

from src.features.returns import compute_returns
from src.features.mean_reversion import compute_zscore


# ════════════════════════════════════════════════════════════════════
# CONFIG
# ════════════════════════════════════════════════════════════════════

TICKER = "ORCL"
ZSCORE_WINDOW = 20


def main():
    print("\n" + "█" * 65)
    print(f"  FAT TAIL VERIFICATION — {TICKER}")
    print("█" * 65)

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 1: Load data
    # ──────────────────────────────────────────────────────────────
    root = Path(__file__).resolve().parent.parent
    df = pd.read_parquet(root / "data" / "processed" / f"{TICKER}_processed.parquet")
    df = compute_returns(df)

    z_data = compute_zscore(df["close"], window=ZSCORE_WINDOW)
    df["zscore"] = z_data["zscore"]

    # Bỏ NaN cho phân tích thống kê
    log_returns = df["log_return"].dropna()
    zscores = df["zscore"].dropna()

    print(f"\n[1] Loaded {len(df)} ngày")
    print(f"    Log returns sau dropna: {len(log_returns)}")
    print(f"    Z-scores sau dropna   : {len(zscores)}")

    # ══════════════════════════════════════════════════════════════
    # PHÂN TÍCH THỐNG KÊ — BẰNG CHỨNG SỐ
    # ══════════════════════════════════════════════════════════════
    print("\n" + "═" * 65)
    print("  📊 STATISTICAL EVIDENCE — Log Returns")
    print("═" * 65)

    mean_r = log_returns.mean()
    std_r = log_returns.std()
    skew_r = log_returns.skew()
    kurt_r = log_returns.kurtosis()  # excess kurtosis (normal = 0)

    print(f"  Mean       : {mean_r:+.6f}")
    print(f"  Std        : {std_r:.6f}")
    print(f"  Skewness   : {skew_r:+.4f}   (Normal = 0)")
    print(f"  Excess Kurt: {kurt_r:+.4f}   (Normal = 0)  ← FAT TAIL INDICATOR")

    if kurt_r > 1:
        print(f"  → Excess kurtosis > 1 → FAT TAIL CONFIRMED")
        print(f"    Events cực đoan xảy ra THƯỜNG HƠN normal distribution dự đoán")

    # ──────────────────────────────────────────────────────────────
    # SO SÁNH EMPIRICAL vs NORMAL — đếm events cực đoan
    # ──────────────────────────────────────────────────────────────
    print("\n" + "─" * 65)
    print("  🔢 EMPIRICAL vs NORMAL — Đếm events |Z| > threshold")
    print("─" * 65)

    # Standardize log returns
    std_log_r = (log_returns - mean_r) / std_r

    print(f"  {'Threshold':<12} {'Normal lý thuyết':<22} {'ORCL thực tế':<18} {'Tỷ lệ':<10}")
    print(f"  {'─'*12} {'─'*22} {'─'*18} {'─'*10}")

    for threshold in [1, 2, 3, 4, 5]:
        # Tỷ lệ theo normal: 2 * (1 - CDF(threshold))
        normal_prob = 2 * (1 - stats.norm.cdf(threshold))
        normal_count = normal_prob * len(std_log_r)

        # Thực tế
        actual_count = int((std_log_r.abs() > threshold).sum())
        actual_prob = actual_count / len(std_log_r)

        ratio = actual_count / normal_count if normal_count > 0 else float('inf')

        print(f"  |Z| > {threshold}     "
              f" {normal_prob*100:>6.3f}% ({normal_count:>5.1f})  "
              f"{actual_prob*100:>6.3f}% ({actual_count:>3})    "
              f"  {ratio:>5.1f}x")

    print(f"\n  → Cột 'Tỷ lệ' = ORCL/Normal. Nếu > 1 = ORCL có NHIỀU events cực đoan hơn.")

    # ──────────────────────────────────────────────────────────────
    # TÌM CÁC NGÀY Z ÂM CỰC ĐOAN — để verify left fat tail
    # ──────────────────────────────────────────────────────────────
    print("\n" + "─" * 65)
    print("  🔍 TOP 5 ngày Z-score ÂM cực đoan (left tail của distribution)")
    print("─" * 65)
    extreme_negative = df.nsmallest(5, "zscore")
    print(extreme_negative[["close", "log_return", "zscore"]].to_string())

    print("\n" + "─" * 65)
    print("  🔍 TOP 5 ngày Z-score DƯƠNG cực đoan (right tail)")
    print("─" * 65)
    extreme_positive = df.nlargest(5, "zscore")
    print(extreme_positive[["close", "log_return", "zscore"]].to_string())

    # ══════════════════════════════════════════════════════════════
    # VISUALIZATION — 3 CHART
    # ══════════════════════════════════════════════════════════════
    print("\n[2] Đang tạo visualizations...")

    fig, axes = plt.subplots(2, 2, figsize=(15, 11))
    fig.suptitle(
        f"Fat Tail Verification — {TICKER} (2020-2024)",
        fontsize=14, fontweight="bold"
    )

    # ──────────────────────────────────────────────────────────────
    # CHART 1: Histogram returns vs Normal curve
    # ──────────────────────────────────────────────────────────────
    ax1 = axes[0, 0]

    # Histogram dữ liệu thực
    n_bins = 60
    counts, bins, _ = ax1.hist(
        log_returns, bins=n_bins, density=True,
        alpha=0.6, color="steelblue", edgecolor="black", linewidth=0.5,
        label="ORCL Log Returns (empirical)"
    )

    # Normal curve với cùng mean & std
    x = np.linspace(log_returns.min(), log_returns.max(), 500)
    normal_pdf = stats.norm.pdf(x, mean_r, std_r)
    ax1.plot(x, normal_pdf, "r-", linewidth=2, label="Normal distribution (theoretical)")

    ax1.set_title("Chart 1: Histogram vs Normal Curve")
    ax1.set_xlabel("Log Return")
    ax1.set_ylabel("Density")
    ax1.legend()
    ax1.grid(alpha=0.3)

    # Thêm annotation chỉ vào đuôi
    ax1.annotate(
        "Đuôi thực tế\nDÀY hơn normal",
        xy=(log_returns.quantile(0.99), 0.5),
        xytext=(log_returns.quantile(0.99) * 1.5, 8),
        fontsize=9, ha="center", color="darkred",
        arrowprops=dict(arrowstyle="->", color="darkred")
    )

    # ──────────────────────────────────────────────────────────────
    # CHART 2: Q-Q Plot (Quantile-Quantile)
    # ──────────────────────────────────────────────────────────────
    ax2 = axes[0, 1]

    # Q-Q plot: nếu data normal, các điểm sẽ nằm trên đường thẳng
    stats.probplot(log_returns, dist="norm", plot=ax2)
    ax2.set_title("Chart 2: Q-Q Plot — Test Normality")
    ax2.grid(alpha=0.3)

    # Thêm note giải thích
    ax2.text(
        0.02, 0.98,
        "Nếu data normal:\nĐiểm xanh nằm trên đường đỏ\n\nFat tail:\nĐiểm xanh LỆCH KHỎI đường đỏ ở 2 đầu",
        transform=ax2.transAxes, fontsize=8,
        verticalalignment="top",
        bbox=dict(boxstyle="round", facecolor="wheat", alpha=0.8)
    )

    # ──────────────────────────────────────────────────────────────
    # CHART 3: Z-score timeline với events cực đoan
    # ──────────────────────────────────────────────────────────────
    ax3 = axes[1, 0]

    ax3.plot(df.index, df["zscore"], linewidth=0.6, color="steelblue", alpha=0.7)
    ax3.axhline(y=0, color="black", linewidth=0.5)
    ax3.axhline(y=2, color="red", linestyle="--", alpha=0.5, label="|Z| = 2")
    ax3.axhline(y=-2, color="red", linestyle="--", alpha=0.5)
    ax3.axhline(y=3, color="darkred", linestyle="--", alpha=0.7, label="|Z| = 3")
    ax3.axhline(y=-3, color="darkred", linestyle="--", alpha=0.7)

    # Highlight các events cực đoan
    extreme_mask = df["zscore"].abs() > 3
    ax3.scatter(
        df.index[extreme_mask], df["zscore"][extreme_mask],
        color="red", s=30, zorder=5, label=f"|Z| > 3 ({extreme_mask.sum()} events)"
    )

    ax3.set_title("Chart 3: Z-score timeline với events cực đoan")
    ax3.set_xlabel("Date")
    ax3.set_ylabel("Z-score")
    ax3.legend(loc="lower right", fontsize=8)
    ax3.grid(alpha=0.3)

    # ──────────────────────────────────────────────────────────────
    # CHART 4: Zoomed-in LEFT TAIL — để thấy fat tail rõ
    # ──────────────────────────────────────────────────────────────
    ax4 = axes[1, 1]

    # Chỉ vẽ phần đuôi trái (returns < -2 std)
    cutoff = mean_r - 2 * std_r
    left_tail_actual = log_returns[log_returns < cutoff]

    # Histogram phần đuôi
    ax4.hist(
        left_tail_actual, bins=20, density=False,
        alpha=0.6, color="darkred", edgecolor="black", linewidth=0.5,
        label=f"ORCL: {len(left_tail_actual)} events"
    )

    # Theoretical count from normal
    normal_left_tail_prob = stats.norm.cdf(cutoff, mean_r, std_r)
    expected_count = normal_left_tail_prob * len(log_returns)

    ax4.axvline(
        x=cutoff, color="red", linestyle="--",
        label=f"Cutoff = mean - 2σ"
    )

    ax4.set_title(
        f"Chart 4: LEFT TAIL ZOOM (return < mean - 2σ)\n"
        f"Normal dự đoán: ~{expected_count:.1f} events | "
        f"ORCL thực tế: {len(left_tail_actual)} events"
    )
    ax4.set_xlabel("Log Return")
    ax4.set_ylabel("Số ngày")
    ax4.legend()
    ax4.grid(alpha=0.3)

    plt.tight_layout()

    # ──────────────────────────────────────────────────────────────
    # SAVE OUTPUT
    # ──────────────────────────────────────────────────────────────
    out_dir = root / "results" / "plots"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{TICKER}_fat_tail_verification.png"
    fig.savefig(out_path, dpi=120, bbox_inches="tight")
    print(f"\n💾 Saved chart: {out_path.relative_to(root)}")

    plt.show()

    # ──────────────────────────────────────────────────────────────
    # TỔNG KẾT
    # ──────────────────────────────────────────────────────────────
    print("\n" + "═" * 65)
    print("  📋 TỔNG KẾT")
    print("═" * 65)
    print(f"  • Excess Kurtosis = {kurt_r:.2f}")
    print(f"    {'   → FAT TAIL CONFIRMED' if kurt_r > 1 else '   → Không có fat tail rõ rệt'}")
    print(f"  • Skewness = {skew_r:+.4f}")
    if skew_r < -0.5:
        print(f"    → Left-skewed: events tiêu cực CỰC ĐOAN nhiều hơn tích cực")
    elif skew_r > 0.5:
        print(f"    → Right-skewed: events tích cực cực đoan nhiều hơn")
    else:
        print(f"    → Khá đối xứng")
    print()
    print(f"  ⚠️  Hệ quả tài chính:")
    print(f"     - Mô hình giả định normal sẽ ĐÁNH GIÁ QUÁ THẤP rủi ro")
    print(f"     - Tail events (crash, panic) xảy ra THƯỜNG HƠN ta nghĩ")
    print(f"     - Risk management dựa trên 'σ' đơn thuần là KHÔNG ĐỦ")
    print()


if __name__ == "__main__":
    main()