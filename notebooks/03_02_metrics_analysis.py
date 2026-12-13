"""
notebooks/03_02_metrics_analysis.py
====================================
Sprint 3.2 Bước 5 — Metrics Analysis: Multi-Strategy × Multi-Ticker

MỤC TIÊU
--------
1. Tính 6 core metrics cho 28 combinations (7 strategies × 4 tickers)
   + 4 Buy & Hold benchmarks
2. Ranking theo từng metric để reveal insights
3. Test 3 hypothesis từ ADR-3.1:
   - Hypothesis 1 (Framework 3 loại hổ): JPM SMA = "hổ mọc cánh"?
   - Hypothesis 2 (Discovery 5): RSI trên 4 tickers → risk-adjusted có
     confirm "harmful" không?
   - Hypothesis 3 (Discovery 6): SMA dual role (return vs risk) — Calmar
     ranking có khác Sharpe ranking không?

WHY THIS NOTEBOOK MATTERS
-------------------------
Sprint 3.1b chỉ có 2 lens: return + MDD. Sprint 3.2 thêm 4 lens mới:
CAGR, Vol, Sharpe, Sortino, Calmar. Cùng 1 backtest có thể "trông rất
khác" qua các lens khác nhau — đây là moment ta CHỨNG MINH bằng số các
insights ADR-3.1 mà trước đây chỉ intuition.

CÁCH CHẠY
─────────
$ cd <project-root>
$ python -m notebooks.03_02_metrics_analysis
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest import (
    BacktestEngine,
    MultiAssetBacktestWrapper,
    compute_batch_metrics,
)
from src.features.returns import compute_returns
from src.features.momentum import sma_crossover_signal
from src.features.mean_reversion import zscore_signal
from src.features.rsi import rsi_signal
from src.features.naive_combination import average_voting_signal
from src.features.regime_aware_combination import (
    regime_aware_v1_signal,
    regime_aware_v2_signal,
)


# ══════════════════════════════════════════════════════════════════════
# CONFIG
# ══════════════════════════════════════════════════════════════════════

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data" / "processed"
RESULTS_DIR = PROJECT_ROOT / "results" / "backtest"

TICKERS = ["ORCL", "MSFT", "XOM", "JPM"]
INITIAL_CAPITAL = 10_000.0
COST_PER_TRADE = 0.0

# Sprint 3.2 Specs
RISK_FREE_RATE = 0.0
ANNUALIZATION = 252


# ══════════════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════════════

def print_header(title: str, char: str = "═", width: int = 82) -> None:
    print(f"\n{char * width}")
    print(f"  {title}")
    print(f"{char * width}")


def load_ticker_data(ticker: str) -> pd.DataFrame:
    path = DATA_DIR / f"{ticker}_processed.parquet"
    if not path.exists():
        print(f"🔴 ERROR: {path} không tồn tại.")
        sys.exit(1)
    df = pd.read_parquet(path)
    return compute_returns(df)


def build_all_signals(df: pd.DataFrame) -> dict[str, pd.Series]:
    """
    Sinh signal cho 7 strategies từ df (đã có returns).
    Returns dict[strategy_name → signal Series].
    """
    signals = {}

    # 1. Buy & Hold
    signals["BuyHold"] = pd.Series(1.0, index=df.index)

    # 2. SMA Crossover (20, 50)
    df_sma = sma_crossover_signal(df.copy(), short_window=20, long_window=50)
    signals["SMA"] = df_sma["signal"]

    # 3. Mean Reversion Z-score (1.5, 0.5)
    df_mr = zscore_signal(df.copy(), window=20, entry_threshold=1.5, exit_threshold=0.5)
    signals["MR"] = df_mr["signal"]

    # 4. RSI Long-Short (14, 30/40/60/70)
    df_rsi = rsi_signal(
        df.copy(), window=14,
        long_entry=30, long_exit=40, short_entry=70, short_exit=60,
    )
    signals["RSI"] = df_rsi["signal"]

    # 5. Naive Avg Voting (cần SMA + MR + RSI sub-signals)
    df_combo = df.copy()
    df_combo["sma_signal"] = df_sma["signal"]
    df_combo["mr_signal"] = df_mr["signal"]
    df_combo["rsi_signal"] = df_rsi["signal"]
    signals["NaiveAvg"] = average_voting_signal(df_combo)

    # 6. Regime-Aware V1 Strict
    df_v1 = regime_aware_v1_signal(df.copy())
    signals["RegimeV1"] = df_v1["signal"]

    # 7. Regime-Aware V2 Loose
    df_v2 = regime_aware_v2_signal(df.copy())
    signals["RegimeV2"] = df_v2["signal"]

    return signals


def format_pct(x: float) -> str:
    """Format số float thành percentage string, handle NaN."""
    if pd.isna(x):
        return "  N/A"
    return f"{x * 100:+6.2f}%"


def format_ratio(x: float) -> str:
    if pd.isna(x):
        return "  N/A"
    return f"{x:+6.3f}"


# ══════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════

def main() -> None:
    print_header("Sprint 3.2 — Metrics Analysis (7 strategies × 4 tickers)", "█")
    print(f"  Risk-free rate       : {RISK_FREE_RATE:.1%}")
    print(f"  Annualization factor : {ANNUALIZATION}")
    print(f"  Initial capital      : ${INITIAL_CAPITAL:,.0f}")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    # ──────────────────────────────────────────────────────────────
    # STEP 1: Load data + generate signals cho 4 tickers × 7 strategies
    # ──────────────────────────────────────────────────────────────
    print_header("Loading Data & Generating Signals", "─")

    ticker_data: dict[str, pd.DataFrame] = {}
    ticker_signals: dict[str, dict[str, pd.Series]] = {}

    for ticker in TICKERS:
        df = load_ticker_data(ticker)
        ticker_data[ticker] = df
        ticker_signals[ticker] = build_all_signals(df)
        print(f"  {ticker:5s}: {len(df)} bars, 7 signals generated")

    # ──────────────────────────────────────────────────────────────
    # STEP 2: Chạy backtest cho 28 combinations
    # ──────────────────────────────────────────────────────────────
    print_header("Running 28 Backtests (7 strategies × 4 tickers)", "═")

    engine = BacktestEngine(
        initial_capital=INITIAL_CAPITAL,
        cost_per_trade=COST_PER_TRADE,
    )

    # Structure: dict[label → backtest_result]
    #   label = "SMA_ORCL", "RSI_JPM" etc. (generic label — Specs Q6)
    all_results: dict[str, pd.DataFrame] = {}

    for ticker in TICKERS:
        for strategy_name, signal in ticker_signals[ticker].items():
            label = f"{strategy_name}_{ticker}"
            all_results[label] = engine.run(
                price_data=ticker_data[ticker],
                signal=signal,
            )

    print(f"  Done: {len(all_results)} backtests")

    # ──────────────────────────────────────────────────────────────
    # STEP 3: Compute batch metrics
    # ──────────────────────────────────────────────────────────────
    print_header("Computing Metrics", "═")

    import warnings as _w
    with _w.catch_warnings():
        _w.simplefilter("ignore")  # ignore MDD warnings cho BuyHold no downside
        metrics_df = compute_batch_metrics(
            all_results,
            risk_free_rate=RISK_FREE_RATE,
            annualization_factor=ANNUALIZATION,
        )

    # Tách label thành 2 cột: strategy + ticker (để dễ pivot analysis)
    metrics_df["strategy"] = [label.split("_")[0] for label in metrics_df.index]
    metrics_df["ticker"] = [label.split("_")[1] for label in metrics_df.index]

    print(f"  Done: {metrics_df.shape[0]} rows × {metrics_df.shape[1]} cols")

    # Save
    metrics_path = RESULTS_DIR / "03_02_all_metrics.parquet"
    metrics_df.to_parquet(metrics_path)
    print(f"  Saved: {metrics_path}")

    # ──────────────────────────────────────────────────────────────
    # STEP 4: MAIN TABLE — Compact view cho human review
    # ──────────────────────────────────────────────────────────────
    print_header("MAIN TABLE — 28 Combinations, 7 Metrics", "█")

    display_cols = [
        "total_return", "cagr", "annual_volatility",
        "max_drawdown", "sharpe_ratio", "sortino_ratio", "calmar_ratio",
    ]

    # Sort theo Sharpe giảm dần để reveal best risk-adjusted first
    sorted_metrics = metrics_df[display_cols].sort_values(
        "sharpe_ratio", ascending=False, na_position="last"
    )

    # Format cho display
    display_df = pd.DataFrame(index=sorted_metrics.index)
    display_df["Return"] = sorted_metrics["total_return"].apply(format_pct)
    display_df["CAGR"] = sorted_metrics["cagr"].apply(format_pct)
    display_df["Vol"] = sorted_metrics["annual_volatility"].apply(format_pct)
    display_df["MDD"] = sorted_metrics["max_drawdown"].apply(format_pct)
    display_df["Sharpe"] = sorted_metrics["sharpe_ratio"].apply(format_ratio)
    display_df["Sortino"] = sorted_metrics["sortino_ratio"].apply(format_ratio)
    display_df["Calmar"] = sorted_metrics["calmar_ratio"].apply(format_ratio)

    print(f"\n  Sorted by Sharpe Ratio (descending):\n")
    print(display_df.to_string())

    # ──────────────────────────────────────────────────────────────
    # STEP 5: RANKING — Top 5 theo từng metric (lens comparison)
    # ──────────────────────────────────────────────────────────────
    print_header("RANKING TOP-5 THEO TỪNG METRIC (Lens Comparison)", "█")

    ranking_metrics = ["cagr", "sharpe_ratio", "sortino_ratio", "calmar_ratio"]
    labels_metrics = ["CAGR (Return)", "Sharpe (Total Risk)", "Sortino (Downside Risk)", "Calmar (Worst Pain)"]

    for metric, label in zip(ranking_metrics, labels_metrics):
        print(f"\n  🏆 Top 5 by {label}:")
        top5 = metrics_df.nlargest(5, metric)[[metric, "total_return", "max_drawdown"]]
        for i, (combo, row) in enumerate(top5.iterrows(), 1):
            print(f"    {i}. {combo:20s} {label.split()[0]}={format_ratio(row[metric])} "
                  f"Return={format_pct(row['total_return'])} MDD={format_pct(row['max_drawdown'])}")

    # ──────────────────────────────────────────────────────────────
    # STEP 6: HYPOTHESIS TESTING FROM ADR-3.1
    # ──────────────────────────────────────────────────────────────
    print_header("HYPOTHESIS TESTING (ADR-3.1 Discoveries)", "█")

    # ── Hypothesis 1: Framework "3 loại hổ" (Discovery 6) ──
    print("\n  📌 Hypothesis 1 — Framework '3 loại hổ' (ADR-3.1 §10.4):")
    print("     Prediction:")
    print("       - SMA_JPM = 'Hổ mọc cánh': high Sharpe AND high Calmar")
    print("       - SMA_XOM = 'Hổ da heo':  low Sharpe, decent Calmar")
    print("       - SMA_MSFT = 'Lửa gặp nước': low Sharpe AND low Calmar")

    print("\n     Test bằng số:")
    sma_rows = metrics_df[metrics_df["strategy"] == "SMA"]
    for _, row in sma_rows.iterrows():
        ticker = row["ticker"]
        sharpe = row["sharpe_ratio"]
        calmar = row["calmar_ratio"]

        # Diagnosis
        if sharpe > 0.5 and calmar > 0.5:
            diag = "🐅 Hổ mọc cánh (return + protection)"
        elif calmar > 0.3 and sharpe < 0.5:
            diag = "🐅 Hổ da heo (protection only)"
        elif sharpe < 0.3 and calmar < 0.3:
            diag = "🔥 Lửa gặp nước (regime mismatch)"
        else:
            diag = "⚪ Mixed"

        print(f"       SMA_{ticker}: Sharpe={format_ratio(sharpe)}, Calmar={format_ratio(calmar)} → {diag}")

    # ── Hypothesis 2: Discovery 5 — RSI harmful cross-ticker? ──
    print("\n  📌 Hypothesis 2 — Discovery 5: RSI 'harmful behavior' cross-ticker (ADR-3.1 §6.5):")
    print("     Prediction: RSI có Sharpe âm hoặc gần 0 trên nhiều tickers")
    print("     Test: đếm số ticker RSI có Sharpe âm")

    rsi_rows = metrics_df[metrics_df["strategy"] == "RSI"]
    bh_rows = metrics_df[metrics_df["strategy"] == "BuyHold"]

    rsi_negative_sharpe = (rsi_rows["sharpe_ratio"] < 0).sum()
    rsi_below_buyhold = 0
    for _, rsi_row in rsi_rows.iterrows():
        bh_sharpe = bh_rows[bh_rows["ticker"] == rsi_row["ticker"]]["sharpe_ratio"].iloc[0]
        if rsi_row["sharpe_ratio"] < bh_sharpe:
            rsi_below_buyhold += 1

    print(f"\n     RSI Sharpe âm: {rsi_negative_sharpe}/4 tickers")
    print(f"     RSI Sharpe < Buy&Hold: {rsi_below_buyhold}/4 tickers")

    for _, rsi_row in rsi_rows.iterrows():
        ticker = rsi_row["ticker"]
        rsi_sharpe = rsi_row["sharpe_ratio"]
        bh_sharpe = bh_rows[bh_rows["ticker"] == ticker]["sharpe_ratio"].iloc[0]
        verdict = "❌ HARMFUL" if rsi_sharpe < 0 else ("⚠️  underperform" if rsi_sharpe < bh_sharpe else "✅ OK")
        print(f"       RSI_{ticker}: Sharpe={format_ratio(rsi_sharpe)} "
              f"(B&H={format_ratio(bh_sharpe)}) → {verdict}")

    # ── Hypothesis 3: Sharpe rank vs Calmar rank (Discovery 6 extend) ──
    print("\n  📌 Hypothesis 3 — Sharpe vs Calmar Ranking Divergence (Discovery 6):")
    print("     Prediction: Strategy tốt về 'return-per-average-risk' KHÔNG chắc tốt về")
    print("     'return-per-worst-pain'. Nếu ranking khác nhau → confirm dual role.")

    # Rank cho mỗi metric
    sharpe_rank = metrics_df["sharpe_ratio"].rank(ascending=False, na_option="bottom")
    calmar_rank = metrics_df["calmar_ratio"].rank(ascending=False, na_option="bottom")

    rank_compare = pd.DataFrame({
        "Sharpe rank": sharpe_rank.astype(int),
        "Calmar rank": calmar_rank.astype(int),
        "Rank diff": (sharpe_rank - calmar_rank).astype(int),
    })

    # Top 10 divergence (Sharpe cao mà Calmar thấp, hoặc ngược lại)
    biggest_divergence = rank_compare.reindex(
        rank_compare["Rank diff"].abs().sort_values(ascending=False).index
    ).head(5)

    print(f"\n     Top 5 combinations có ranking divergence LỚN NHẤT:")
    print(biggest_divergence.to_string())

    # Correlation Sharpe/Calmar ranking
    valid = ~(sharpe_rank.isna() | calmar_rank.isna())
    rank_corr = sharpe_rank[valid].corr(calmar_rank[valid], method="spearman")
    print(f"\n     Spearman rank correlation (Sharpe vs Calmar): {rank_corr:.3f}")
    if rank_corr > 0.9:
        print(f"     → Rankings HIGHLY correlated (dual role NOT confirmed strongly)")
    elif rank_corr > 0.7:
        print(f"     → Rankings moderately correlated (dual role weakly confirmed)")
    else:
        print(f"     → Rankings DIVERGE (dual role STRONGLY confirmed — different lenses matter!)")

    # ──────────────────────────────────────────────────────────────
    # STEP 7: STRATEGY vs BUY&HOLD — Alpha in risk-adjusted terms
    # ──────────────────────────────────────────────────────────────
    print_header("STRATEGY vs BUY&HOLD (Risk-Adjusted Alpha)", "█")

    print("\n  Alpha (Sharpe strategy - Sharpe Buy&Hold) per ticker:")
    print(f"\n  {'Strategy':10s} " + " ".join(f"{t:>10s}" for t in TICKERS))
    print("  " + "-" * (11 + 11 * len(TICKERS)))

    strategies_to_show = ["SMA", "MR", "RSI", "NaiveAvg", "RegimeV1", "RegimeV2"]
    for strat in strategies_to_show:
        row_str = f"  {strat:10s}"
        for ticker in TICKERS:
            strat_sharpe = metrics_df[
                (metrics_df["strategy"] == strat) & (metrics_df["ticker"] == ticker)
            ]["sharpe_ratio"].iloc[0]
            bh_sharpe = metrics_df[
                (metrics_df["strategy"] == "BuyHold") & (metrics_df["ticker"] == ticker)
            ]["sharpe_ratio"].iloc[0]
            alpha = strat_sharpe - bh_sharpe
            row_str += f" {alpha:+10.3f}"
        print(row_str)

    print("\n  → Số dương = strategy beat B&H về risk-adjusted return")
    print("  → Số âm    = strategy underperform B&H sau khi adjust for risk")

    # ──────────────────────────────────────────────────────────────
    # STEP 8: FINAL SUMMARY
    # ──────────────────────────────────────────────────────────────
    print_header("SPRINT 3.2 FINAL SUMMARY", "═")

    # Best strategy per metric
    best_sharpe = metrics_df.loc[metrics_df["sharpe_ratio"].idxmax()]
    best_sortino = metrics_df.loc[metrics_df["sortino_ratio"].idxmax()]
    best_calmar = metrics_df.loc[metrics_df["calmar_ratio"].idxmax()]

    print(f"\n  🥇 Best by Sharpe   : {best_sharpe.name} (Sharpe={format_ratio(best_sharpe['sharpe_ratio'])})")
    print(f"  🥇 Best by Sortino  : {best_sortino.name} (Sortino={format_ratio(best_sortino['sortino_ratio'])})")
    print(f"  🥇 Best by Calmar   : {best_calmar.name} (Calmar={format_ratio(best_calmar['calmar_ratio'])})")

    print("\n  ⚠️  IMPORTANT CAVEATS:")
    print("     - r_f = 0 (educational). Sharpe/Sortino real-world sẽ khác.")
    print("     - Chỉ 1 window (2020-2024), 4 tickers — chưa statistical significance")
    print("     - Không cost — Sprint 3.3 sẽ realistic hơn")
    print("     - Metrics là LENS, không phải 'chân lý' — dùng nhiều lens cho full picture")

    print(f"\n  Full metrics saved: {metrics_path}")


if __name__ == "__main__":
    main()
