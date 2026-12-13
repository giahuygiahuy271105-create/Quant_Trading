"""
notebooks/03_04_sizing_analysis.py
===================================
Sprint 3.4 Bước 5 — Position Sizing Experiment + Hypothesis Testing

MỤC TIÊU
--------
1. Chạy 3 sizing methods trên SMA + BuyHold × 4 tickers (Specs scope)
2. Test 8 hypothesis (H1-H8) bằng số cụ thể
3. Tạo 3 biểu đồ bắt buộc (Visualization Rule):
   - Position size over time
   - Kelly fraction distribution (aggressiveness + cap)
   - Growth vs fraction curve (đỉnh Kelly)

SIZING VARIANTS (Specs)
-----------------------
Fixed Fractional: f ∈ {0.25, 0.5, 1.0}
Kelly:            {full, half, quarter} × {shrink δ=0.3, no-shrink}
Vol Target:       15% + EWMA span=60

COST (từ Sprint 3.3): commission 0.1% + slippage 0.05% + borrow 3%

CÁCH CHẠY
─────────
$ python -m notebooks.03_04_sizing_analysis
"""

from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")  # non-interactive backend
import matplotlib.pyplot as plt

from src.backtest import BacktestEngine, compute_metrics
from src.features.returns import compute_returns
from src.features.momentum import sma_crossover_signal
from src.sizing import (
    fixed_fractional_sizing,
    kelly_sizing,
    volatility_target_sizing,
)


# ══════════════════════════════════════════════════════════════════════
# CONFIG
# ══════════════════════════════════════════════════════════════════════

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data" / "processed"
FIG_DIR = PROJECT_ROOT / "results" / "figures"
RESULTS_DIR = PROJECT_ROOT / "results" / "backtest"

TICKERS = ["ORCL", "MSFT", "XOM", "JPM"]
INITIAL_CAPITAL = 10_000.0

# Cost (Sprint 3.3)
COMMISSION = 0.001
SLIPPAGE = 0.0005
BORROW_RATE = 0.03

RISK_FREE = 0.0
ANNUALIZATION = 252


# ══════════════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════════════

def hdr(title: str, ch: str = "═", w: int = 82) -> None:
    print(f"\n{ch * w}\n  {title}\n{ch * w}")


def load_data(ticker: str) -> pd.DataFrame:
    path = DATA_DIR / f"{ticker}_processed.parquet"
    if not path.exists():
        print(f"🔴 {path} không tồn tại")
        sys.exit(1)
    return compute_returns(pd.read_parquet(path))


def build_signals(df: pd.DataFrame) -> dict[str, pd.Series]:
    """SMA + BuyHold (Specs scope)."""
    sma = sma_crossover_signal(df.copy(), short_window=20, long_window=50)["signal"]
    buyhold = pd.Series(1.0, index=df.index)
    return {"SMA": sma, "BuyHold": buyhold}


def make_sizing_variants(signal, price_data):
    """Tạo tất cả sizing variants cho 1 (signal, price)."""
    variants = {}
    # Fixed Fractional
    for f in [0.25, 0.5, 1.0]:
        variants[f"FF_{f}"] = fixed_fractional_sizing(signal, fraction=f)
    # Kelly: 3 multipliers × 2 shrinkage
    for mult, mlabel in [(1.0, "full"), (0.5, "half"), (0.25, "quarter")]:
        for shrink, slabel in [(0.3, "shrink"), (0.0, "noshrink")]:
            variants[f"Kelly_{mlabel}_{slabel}"] = kelly_sizing(
                signal, price_data,
                kelly_multiplier=mult, shrinkage=shrink,
                vol_span=60, mu_window=120,
            )
    # Vol Target
    variants["VolTgt_15"] = volatility_target_sizing(
        signal, price_data, target_vol=0.15, vol_span=60,
    )
    return variants


def run_sized_backtest(sized_signal, price_data):
    """Backtest 1 sized signal với cost."""
    engine = BacktestEngine(
        initial_capital=INITIAL_CAPITAL,
        commission=COMMISSION, slippage=SLIPPAGE, borrow_rate=BORROW_RATE,
    )
    return engine.run(price_data, sized_signal)


# ══════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════

def main() -> None:
    hdr("Sprint 3.4 — Position Sizing Experiment", "█")
    print(f"  Scope: SMA + BuyHold × {len(TICKERS)} tickers")
    print(f"  Cost: comm {COMMISSION:.1%} + slip {SLIPPAGE:.2%} + borrow {BORROW_RATE:.0%}")

    FIG_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    # Load data + signals
    hdr("Loading", "─")
    data, signals = {}, {}
    for t in TICKERS:
        data[t] = load_data(t)
        signals[t] = build_signals(data[t])
        print(f"  {t}: {len(data[t])} bars")

    # ──────────────────────────────────────────────────────────────
    # RUN ALL VARIANTS → collect metrics + sizing diagnostics
    # ──────────────────────────────────────────────────────────────
    hdr("Running all sizing variants", "─")

    rows = []           # metrics rows
    sizing_diag = []    # sizing diagnostics (n_capped, max_raw...)
    equity_store = {}   # để vẽ
    sizing_store = {}   # để vẽ

    for t in TICKERS:
        for strat_name, signal in signals[t].items():
            variants = make_sizing_variants(signal, data[t])
            for vname, sresult in variants.items():
                label = f"{strat_name}_{t}_{vname}"
                # Backtest
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    bt = run_sized_backtest(sresult.sized_signal, data[t])
                    m = compute_metrics(bt, RISK_FREE, ANNUALIZATION)

                # Turnover
                n_trades = int((bt["position"].diff().abs() > 1e-9).sum())

                rows.append({
                    "strategy": strat_name, "ticker": t, "sizing": vname,
                    "total_return": m["total_return"],
                    "cagr": m["cagr"],
                    "sharpe": m["sharpe_ratio"],
                    "calmar": m["calmar_ratio"],
                    "max_dd": m["max_drawdown"],
                    "n_trades": n_trades,
                })
                sizing_diag.append({
                    "label": label, "strategy": strat_name, "ticker": t,
                    "sizing": vname,
                    "n_capped": sresult.n_capped,
                    "pct_capped": sresult.pct_capped,
                    "max_raw": sresult.max_raw_fraction,
                })
                # Store cho plot (chỉ SMA để plot gọn)
                if strat_name == "SMA":
                    equity_store[f"{t}_{vname}"] = bt["equity_curve"]
                    sizing_store[f"{t}_{vname}"] = sresult

    metrics_df = pd.DataFrame(rows)
    diag_df = pd.DataFrame(sizing_diag)

    # ══════════════════════════════════════════════════════════════
    # HYPOTHESIS TESTING
    # ══════════════════════════════════════════════════════════════
    hdr("HYPOTHESIS TESTING (H1-H8)", "█")

    # ── H1: Full Kelly cap > 50% bars ──
    hdr("H1 — Full Kelly bị cap nhiều (>50% bars)?", "─")
    full_kelly = diag_df[diag_df["sizing"].str.contains("Kelly_full")]
    print(f"  {'Combo':32s} {'max_raw':>9s} {'%capped':>9s}")
    for _, r in full_kelly.iterrows():
        print(f"  {r['label']:32s} {r['max_raw']:>9.2f} {r['pct_capped']:>8.1%}")
    avg_cap_full = full_kelly["pct_capped"].mean()
    print(f"\n  → Full Kelly avg %capped = {avg_cap_full:.1%}")
    print(f"  → H1 {'✅ ĐÚNG' if avg_cap_full > 0.5 else '❌ SAI'} (predict >50%)")

    # ── H2: Shrinkage giảm cap ──
    hdr("H2 — Shrinkage δ=0.3 giảm max_raw ~30%?", "─")
    for mlabel in ["full", "half", "quarter"]:
        shrink = diag_df[diag_df["sizing"] == f"Kelly_{mlabel}_shrink"]["max_raw"].mean()
        noshrink = diag_df[diag_df["sizing"] == f"Kelly_{mlabel}_noshrink"]["max_raw"].mean()
        reduction = (1 - shrink / noshrink) * 100 if noshrink > 0 else 0
        print(f"  Kelly {mlabel:8s}: noshrink max_raw={noshrink:6.2f}, "
              f"shrink={shrink:6.2f}, giảm {reduction:5.1f}%")
    # Overall
    sh = diag_df[diag_df["sizing"].str.contains("shrink") & ~diag_df["sizing"].str.contains("noshrink")]["max_raw"].mean()
    nosh = diag_df[diag_df["sizing"].str.contains("noshrink")]["max_raw"].mean()
    overall_red = (1 - sh/nosh)*100
    print(f"\n  → Overall giảm {overall_red:.1f}% (predict ~30%)")
    print(f"  → H2 {'✅ ĐÚNG' if 20 < overall_red < 40 else '⚠️ LỆCH'}")

    # ── H3: Quarter ≥ half > full (Sharpe, họ Kelly) ──
    hdr("H3 — Quarter Kelly Sharpe tốt nhất họ Kelly?", "─")
    print(f"  {'Ticker':8s} {'full':>8s} {'half':>8s} {'quarter':>8s} {'Order'}")
    h3_correct = 0
    for t in TICKERS:
        sub = metrics_df[(metrics_df["ticker"] == t) & (metrics_df["strategy"] == "SMA")]
        full_s = sub[sub["sizing"] == "Kelly_full_shrink"]["sharpe"].values[0]
        half_s = sub[sub["sizing"] == "Kelly_half_shrink"]["sharpe"].values[0]
        quar_s = sub[sub["sizing"] == "Kelly_quarter_shrink"]["sharpe"].values[0]
        order_ok = quar_s >= half_s >= full_s
        if order_ok:
            h3_correct += 1
        print(f"  {t:8s} {full_s:>8.3f} {half_s:>8.3f} {quar_s:>8.3f} "
              f"{'quarter≥half≥full ✅' if order_ok else 'khác'}")
    print(f"\n  → H3 đúng {h3_correct}/4 tickers")

    # ── H4: Vol Target cap bất đối xứng ──
    hdr("H4 — Vol Target bị cap bất đối xứng (20-50%)?", "─")
    vt = diag_df[diag_df["sizing"] == "VolTgt_15"]
    print(f"  {'Combo':28s} {'max_raw':>9s} {'%capped':>9s}")
    for _, r in vt.iterrows():
        print(f"  {r['label']:28s} {r['max_raw']:>9.2f} {r['pct_capped']:>8.1%}")
    avg_cap_vt = vt["pct_capped"].mean()
    print(f"\n  → Vol Target avg %capped = {avg_cap_vt:.1%}")
    print(f"  → H4 {'✅ trong khoảng' if 0.2 <= avg_cap_vt <= 0.5 else '⚠️ ngoài dự đoán'}")

    # ── H5: Vol Target turnover cao ──
    hdr("H5 — Vol Target turnover cao hơn Fixed Fractional?", "─")
    print(f"  {'Ticker':8s} {'FF_0.5 trades':>14s} {'VolTgt trades':>14s}")
    h5_correct = 0
    for t in TICKERS:
        sub = metrics_df[(metrics_df["ticker"] == t) & (metrics_df["strategy"] == "SMA")]
        ff_tr = sub[sub["sizing"] == "FF_0.5"]["n_trades"].values[0]
        vt_tr = sub[sub["sizing"] == "VolTgt_15"]["n_trades"].values[0]
        if vt_tr > ff_tr:
            h5_correct += 1
        print(f"  {t:8s} {ff_tr:>14d} {vt_tr:>14d}")
    print(f"\n  → H5 đúng {h5_correct}/4 (Vol Target turnover cao hơn)")

    # ── H6: Sizing shine trên SMA hơn BuyHold ──
    hdr("H6 — Sizing tác động lên SMA > BuyHold?", "─")
    # Đo spread Sharpe giữa các sizing variants
    for strat in ["SMA", "BuyHold"]:
        sub = metrics_df[metrics_df["strategy"] == strat]
        sharpe_spread = sub.groupby("ticker")["sharpe"].agg(lambda x: x.max() - x.min()).mean()
        print(f"  {strat:8s}: avg Sharpe spread (max-min across sizing) = {sharpe_spread:.3f}")

    # ── H7 + H8: rankings ──
    hdr("H7 — No universal winner? / H8 — Half Kelly sweet spot?", "─")
    print("  Best sizing (Sharpe) per ticker (SMA):")
    winners = []
    for t in TICKERS:
        sub = metrics_df[(metrics_df["ticker"] == t) & (metrics_df["strategy"] == "SMA")]
        best = sub.loc[sub["sharpe"].idxmax()]
        winners.append(best["sizing"])
        print(f"  {t:8s}: {best['sizing']:24s} (Sharpe {best['sharpe']:.3f})")
    print(f"\n  → H7 {'✅ ĐÚNG (khác nhau)' if len(set(winners)) > 1 else '❌ SAI (1 winner)'}")

    # H8: half Kelly Sharpe/MDD trung bình
    print("\n  Sharpe trung bình mỗi sizing (SMA, 4 tickers):")
    avg_by_sizing = metrics_df[metrics_df["strategy"] == "SMA"].groupby("sizing")["sharpe"].mean().sort_values(ascending=False)
    for sizing, sharpe in avg_by_sizing.items():
        star = " ←" if "half" in sizing else ""
        print(f"    {sizing:24s} {sharpe:+.3f}{star}")

    # ══════════════════════════════════════════════════════════════
    # CHARTS (Visualization Rule — 3 bắt buộc)
    # ══════════════════════════════════════════════════════════════
    hdr("Generating charts", "█")

    _plot_position_over_time(sizing_store, FIG_DIR)
    _plot_kelly_distribution(sizing_store, diag_df, FIG_DIR)
    _plot_growth_vs_fraction(metrics_df, FIG_DIR)

    # ══════════════════════════════════════════════════════════════
    # SAVE
    # ══════════════════════════════════════════════════════════════
    metrics_df.to_parquet(RESULTS_DIR / "03_04_sizing_metrics.parquet")
    diag_df.to_parquet(RESULTS_DIR / "03_04_sizing_diagnostics.parquet")

    hdr("SUMMARY", "═")
    print(f"  Variants chạy: {len(metrics_df)} ({len(TICKERS)} tickers × 2 strat × 9 sizing)")
    print(f"  Charts: {FIG_DIR}/03_04_*.png (3 files)")
    print(f"  Metrics: results/backtest/03_04_sizing_metrics.parquet")
    print("\n  ⚠️ CAVEATS: r_f=0, chỉ SMA+BuyHold, 1 window, 4 tickers")


# ══════════════════════════════════════════════════════════════════════
# CHART FUNCTIONS
# ══════════════════════════════════════════════════════════════════════

def _plot_position_over_time(sizing_store, fig_dir, ticker="JPM"):
    """
    CHART 1: Position size over time — 3 method biến CÙNG tín hiệu SMA
    thành 3 HÌNH DẠNG position khác nhau (3 "tính cách" sizing).

    Layout: 3 hàng tách riêng (không chồng), area fill để dễ đọc.
    Chỉ 1 ticker (default JPM — nơi full Kelly thắng, Kelly dính trần rõ).

    KHÔNG làm mượt đường Kelly: răng cưa là DỮ LIỆU THẬT (μ noisy),
    làm mượt sẽ giấu insight "Kelly bất ổn khi μ khó ước lượng".
    """
    fig, axes = plt.subplots(3, 1, figsize=(13, 7), sharex=True)

    # (key_suffix, tên, màu, mô tả tính cách)
    configs = [
        ("FF_0.5", "Fixed Fractional 0.5", "#2563eb",
         "Bậc thang phẳng — bet cố định, mặc kệ thị trường"),
        ("Kelly_half_shrink", "Kelly half", "#dc2626",
         "Dính trần 1.0 — tham lam, bị cap ghìm (μ noisy → răng cưa)"),
        ("VolTgt_15", "Vol Target 15%", "#16a34a",
         "Bò lên mượt — thận trọng, dò theo risk (nhấp nhô = turnover cao)"),
    ]

    for ax, (suffix, name, color, desc) in zip(axes, configs):
        key = f"{ticker}_{suffix}"
        if key in sizing_store:
            sized = sizing_store[key].sized_signal
            ax.fill_between(sized.index, 0, sized.values, color=color, alpha=0.25)
            ax.plot(sized.index, sized.values, color=color, lw=1.0)
        ax.axhline(1.0, color="gray", lw=0.6, ls=":")
        ax.axhline(0, color="gray", lw=0.5)
        ax.axhline(-1.0, color="gray", lw=0.4, ls=":")
        ax.set_ylim(-1.1, 1.15)
        ax.set_ylabel("position")
        ax.set_title(f"{name}  —  {desc}", fontsize=10, loc="left")
        ax.grid(alpha=0.15)

    axes[-1].set_xlabel("thời gian")
    fig.suptitle(
        f"CHART 1 — {ticker} SMA: 3 method biến CÙNG tín hiệu thành 3 hình dạng position",
        fontsize=12, y=1.01,
    )
    fig.tight_layout()
    path = fig_dir / "03_04_position_over_time.png"
    fig.savefig(path, dpi=115, bbox_inches="tight")
    plt.close(fig)
    print(f"  ✅ Chart 1: {path.name} (ticker {ticker}, 3 hàng tách)")


def _plot_kelly_distribution(sizing_store, diag_df, fig_dir):
    """CHART 2: Kelly fraction distribution — aggressiveness + cap."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))

    # Left: histogram raw Kelly fraction (full, no shrink) cho 4 tickers
    ax = axes[0]
    for ticker in TICKERS:
        key = f"{ticker}_Kelly_full_noshrink"
        if key in sizing_store:
            raw = sizing_store[key].raw_fraction.dropna()
            ax.hist(raw.clip(-6, 6), bins=50, alpha=0.4, label=ticker, density=True)
    ax.axvline(1, color="red", ls="--", lw=1.5, label="cap +1")
    ax.axvline(-1, color="red", ls="--", lw=1.5)
    ax.set_xlabel("Kelly raw fraction (f* = μ/σ²)")
    ax.set_ylabel("density")
    ax.set_title("Full Kelly fraction distribution\n(vùng ngoài [-1,+1] = bị cap)", fontsize=10)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.2)

    # Right: bar chart %capped by variant
    ax = axes[1]
    kelly_diag = diag_df[diag_df["sizing"].str.contains("Kelly")].copy()
    pivot = kelly_diag.groupby("sizing")["pct_capped"].mean().sort_values()
    colors_bar = ["#16a34a" if "quarter" in s else "#eab308" if "half" in s else "#dc2626"
                  for s in pivot.index]
    ax.barh(range(len(pivot)), pivot.values * 100, color=colors_bar)
    ax.set_yticks(range(len(pivot)))
    ax.set_yticklabels(pivot.index, fontsize=8)
    ax.set_xlabel("% bars bị cap")
    ax.set_title("Mức độ bị cap theo Kelly variant\n(đỏ=full, vàng=half, xanh=quarter)", fontsize=10)
    ax.grid(alpha=0.2, axis="x")

    fig.suptitle("CHART 2 — Kelly Aggressiveness (Kelly đòi bet bao nhiêu, bị cap bao nhiêu)",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    path = fig_dir / "03_04_kelly_distribution.png"
    fig.savefig(path, dpi=110, bbox_inches="tight")
    plt.close(fig)
    print(f"  ✅ Chart 2: {path.name}")


def _plot_growth_vs_fraction(metrics_df, fig_dir):
    """CHART 3: Growth vs fraction — đỉnh Kelly ở đâu."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))

    # Left: Fixed Fractional f vs CAGR (thấy đường cong growth)
    ax = axes[0]
    for ticker in TICKERS:
        sub = metrics_df[(metrics_df["ticker"] == ticker) &
                         (metrics_df["strategy"] == "SMA") &
                         (metrics_df["sizing"].str.startswith("FF_"))].copy()
        sub["f"] = sub["sizing"].str.replace("FF_", "").astype(float)
        sub = sub.sort_values("f")
        ax.plot(sub["f"], sub["cagr"] * 100, marker="o", label=ticker, lw=1.5)
    ax.set_xlabel("Fixed Fraction f")
    ax.set_ylabel("CAGR (%)")
    ax.set_title("Growth vs Fraction (Fixed Fractional)\nđường cong tăng trưởng", fontsize=10)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.2)

    # Right: Kelly multiplier vs Sharpe (full/half/quarter)
    ax = axes[1]
    mult_map = {"quarter": 0.25, "half": 0.5, "full": 1.0}
    for ticker in TICKERS:
        xs, ys = [], []
        for mlabel, mval in mult_map.items():
            sub = metrics_df[(metrics_df["ticker"] == ticker) &
                             (metrics_df["strategy"] == "SMA") &
                             (metrics_df["sizing"] == f"Kelly_{mlabel}_shrink")]
            if len(sub) > 0:
                xs.append(mval)
                ys.append(sub["sharpe"].values[0])
        ax.plot(xs, ys, marker="s", label=ticker, lw=1.5)
    ax.set_xlabel("Kelly multiplier (0.25=quarter, 1.0=full)")
    ax.set_ylabel("Sharpe (sau cost)")
    ax.set_title("Sharpe vs Kelly multiplier\n(đỉnh ở đâu?)", fontsize=10)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.2)

    fig.suptitle("CHART 3 — Growth vs Fraction (đỉnh Kelly, đường cong phẳng cỡ nào)",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    path = fig_dir / "03_04_growth_vs_fraction.png"
    fig.savefig(path, dpi=110, bbox_inches="tight")
    plt.close(fig)
    print(f"  ✅ Chart 3: {path.name}")


if __name__ == "__main__":
    main()
