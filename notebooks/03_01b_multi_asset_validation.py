"""
notebooks/03_01b_multi_asset_validation.py
===========================================
Sprint 3.1b — Multi-Asset Backtest Validation

MỤC TIÊU
--------
Chạy MultiAssetBacktestWrapper trên 4 tickers [ORCL, MSFT, XOM, JPM]
với 2 strategies (SMA Crossover, RSI Long-Short). Report kết quả theo
Option B: compare mỗi strategy với Buy & Hold của CHÍNH ticker đó.

WHY OPTION B
------------
Sprint 3.1a có "reference gold standard" là bảng Module 2 → so sánh
để validate engine đúng.
Sprint 3.1b KHÔNG có reference (chưa test MSFT/XOM/JPM ở Module 2)
→ dùng Buy & Hold làm baseline nội tại. Đây là chuẩn ngành để đánh
giá active strategy: "strategy có beat Buy & Hold không?"

WHAT THIS SPRINT DOES NOT CONCLUDE
----------------------------------
- KHÔNG kết luận "SMA hoạt động tốt/xấu ở ticker X" — cần statistical
  power (Sprint 3.6 walk-forward)
- KHÔNG kết luận generalization — 4 tickers là quá ít để statistical
  significance
- Chỉ VALIDATE engine + wrapper hoạt động đúng với multi-asset

CÁCH CHẠY
─────────
$ cd <project-root>
$ python -m notebooks.03_01b_multi_asset_validation
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from src.backtest import MultiAssetBacktestWrapper
from src.features.returns import compute_returns
from src.features.momentum import sma_crossover_signal
from src.features.rsi import rsi_signal


# ══════════════════════════════════════════════════════════════════════
# CONFIG
# ══════════════════════════════════════════════════════════════════════

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data" / "processed"
RESULTS_DIR = PROJECT_ROOT / "results" / "backtest"

TICKERS = ["ORCL", "MSFT", "XOM", "JPM"]
INITIAL_CAPITAL_PER_TICKER = 10_000.0
COST_PER_TRADE = 0.0  # Frictionless để so với cột Gross


# ══════════════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════════════

def print_header(title: str, char: str = "═", width: int = 78) -> None:
    print(f"\n{char * width}")
    print(f"  {title}")
    print(f"{char * width}")


def compute_trades(position: pd.Series) -> int:
    return int((position.diff().abs() > 0).sum())


def load_ticker_data(ticker: str) -> pd.DataFrame:
    """Load processed parquet cho 1 ticker."""
    path = DATA_DIR / f"{ticker}_processed.parquet"
    if not path.exists():
        print(f"🔴 ERROR: {path} không tồn tại.")
        sys.exit(1)
    df = pd.read_parquet(path)
    df = compute_returns(df)
    return df


def build_buy_hold_signal(price_data: pd.DataFrame) -> pd.Series:
    """Signal = 1.0 mọi ngày (LONG mọi ngày)."""
    return pd.Series(1.0, index=price_data.index, name="signal")


def summarize_result(
    ticker: str, result: pd.DataFrame, initial_capital: float
) -> dict:
    """Compute summary metrics cho 1 backtest result."""
    final_equity = result["equity_curve"].iloc[-1]
    gross_return_pct = (final_equity / initial_capital - 1) * 100
    n_trades = compute_trades(result["position"])
    max_dd_pct = result["drawdown"].min() * 100
    return {
        "ticker": ticker,
        "gross_return_pct": gross_return_pct,
        "trades": n_trades,
        "max_drawdown_pct": max_dd_pct,
    }


def report_strategy_vs_buyhold(
    strategy_name: str,
    strategy_results: dict[str, pd.DataFrame],
    buyhold_results: dict[str, pd.DataFrame],
    initial_capital: float,
) -> pd.DataFrame:
    """
    Build comparison table cho 1 strategy vs Buy & Hold theo Option B.

    Cột output:
        ticker, strategy_return_pct, buyhold_return_pct, alpha_pp,
        strategy_mdd, buyhold_mdd, trades, verdict
    """
    rows = []
    for ticker in strategy_results:
        strat_summary = summarize_result(
            ticker, strategy_results[ticker], initial_capital
        )
        bh_summary = summarize_result(
            ticker, buyhold_results[ticker], initial_capital
        )

        # Alpha = strategy return - buy & hold return (đơn vị: percentage point)
        alpha_pp = strat_summary["gross_return_pct"] - bh_summary["gross_return_pct"]

        # Verdict
        if alpha_pp > 0:
            verdict = "✅ BEAT B&H"
        elif alpha_pp > -5:
            verdict = "≈ NEAR B&H"
        else:
            verdict = "❌ LOSE B&H"

        rows.append({
            "ticker": ticker,
            f"{strategy_name}_return_pct": strat_summary["gross_return_pct"],
            "buyhold_return_pct": bh_summary["gross_return_pct"],
            "alpha_pp": alpha_pp,
            f"{strategy_name}_mdd": strat_summary["max_drawdown_pct"],
            "buyhold_mdd": bh_summary["max_drawdown_pct"],
            "trades": strat_summary["trades"],
            "verdict": verdict,
        })

    return pd.DataFrame(rows)


# ══════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════

def main() -> None:
    print_header("Sprint 3.1b — Multi-Asset Backtest Validation", "█")
    print(f"  Project root : {PROJECT_ROOT}")
    print(f"  Tickers      : {TICKERS}")
    print(f"  Capital/ticker: ${INITIAL_CAPITAL_PER_TICKER:,.0f}")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    # ──────────────────────────────────────────────────────────────
    # STEP 1: Load data cho 4 tickers
    # ──────────────────────────────────────────────────────────────
    print_header("Loading Data", "─")
    ticker_data: dict[str, pd.DataFrame] = {}
    for ticker in TICKERS:
        df = load_ticker_data(ticker)
        ticker_data[ticker] = df
        print(f"  {ticker:5s}: {len(df):>5} bars, "
              f"{df.index[0].date()} → {df.index[-1].date()}")

    # ──────────────────────────────────────────────────────────────
    # STEP 2: Setup wrapper
    # ──────────────────────────────────────────────────────────────
    wrapper = MultiAssetBacktestWrapper(
        initial_capital_per_ticker=INITIAL_CAPITAL_PER_TICKER,
        cost_per_trade=COST_PER_TRADE,
    )

    # ──────────────────────────────────────────────────────────────
    # STEP 3: BUY & HOLD baseline (mọi ticker)
    # ──────────────────────────────────────────────────────────────
    print_header("Running Buy & Hold Baseline", "═")
    bh_strategies = {}
    for ticker, df in ticker_data.items():
        signal_bh = build_buy_hold_signal(df)
        bh_strategies[ticker] = (df, signal_bh)

    bh_results = wrapper.run(
        bh_strategies,
        save_to_dir=RESULTS_DIR / "03_01b_buyhold",
    )
    print(f"  Done: {len(bh_results)} tickers")

    # ──────────────────────────────────────────────────────────────
    # STEP 4: SMA Crossover trên 4 tickers
    # ──────────────────────────────────────────────────────────────
    print_header("Running SMA Crossover (20, 50)", "═")
    sma_strategies = {}
    for ticker, df in ticker_data.items():
        df_sma = sma_crossover_signal(df.copy(), short_window=20, long_window=50)
        sma_strategies[ticker] = (df_sma, df_sma["signal"])

    sma_results = wrapper.run(
        sma_strategies,
        save_to_dir=RESULTS_DIR / "03_01b_sma",
    )
    print(f"  Done: {len(sma_results)} tickers")

    # ──────────────────────────────────────────────────────────────
    # STEP 5: RSI Long-Short trên 4 tickers
    # ──────────────────────────────────────────────────────────────
    print_header("Running RSI Long-Short (14, 30/40/60/70)", "═")
    rsi_strategies = {}
    for ticker, df in ticker_data.items():
        df_rsi = rsi_signal(
            df.copy(), window=14,
            long_entry=30, long_exit=40,
            short_entry=70, short_exit=60,
        )
        rsi_strategies[ticker] = (df_rsi, df_rsi["signal"])

    rsi_results = wrapper.run(
        rsi_strategies,
        save_to_dir=RESULTS_DIR / "03_01b_rsi",
    )
    print(f"  Done: {len(rsi_results)} tickers")

    # ──────────────────────────────────────────────────────────────
    # STEP 6: Report SMA vs Buy & Hold
    # ──────────────────────────────────────────────────────────────
    print_header("SMA Crossover vs Buy & Hold", "█")
    sma_report = report_strategy_vs_buyhold(
        "sma", sma_results, bh_results, INITIAL_CAPITAL_PER_TICKER
    )
    print(f"\n{sma_report.to_string(index=False, float_format=lambda x: f'{x:+.2f}')}")

    # ──────────────────────────────────────────────────────────────
    # STEP 7: Report RSI vs Buy & Hold
    # ──────────────────────────────────────────────────────────────
    print_header("RSI Long-Short vs Buy & Hold", "█")
    rsi_report = report_strategy_vs_buyhold(
        "rsi", rsi_results, bh_results, INITIAL_CAPITAL_PER_TICKER
    )
    print(f"\n{rsi_report.to_string(index=False, float_format=lambda x: f'{x:+.2f}')}")

    # ──────────────────────────────────────────────────────────────
    # STEP 8: FINAL SUMMARY
    # ──────────────────────────────────────────────────────────────
    print_header("SPRINT 3.1b SUMMARY", "═")

    sma_beat = (sma_report["alpha_pp"] > 0).sum()
    rsi_beat = (rsi_report["alpha_pp"] > 0).sum()

    print(f"\n  SMA Crossover beat Buy & Hold : {sma_beat}/4 tickers")
    print(f"  RSI Long-Short beat Buy & Hold: {rsi_beat}/4 tickers")

    print(f"\n  ORCL sanity check (Sprint 3.1a):")
    sma_orcl_bh = sma_report[sma_report["ticker"] == "ORCL"].iloc[0]
    rsi_orcl_bh = rsi_report[rsi_report["ticker"] == "ORCL"].iloc[0]
    print(f"    SMA on ORCL: {sma_orcl_bh['sma_return_pct']:+.2f}% "
          f"(Sprint 3.1a: +54.57%)")
    print(f"    RSI on ORCL: {rsi_orcl_bh['rsi_return_pct']:+.2f}% "
          f"(Sprint 3.1a: +38.84%)")

    print("\n  ⚠️  IMPORTANT CAVEATS:")
    print("     - 4 tickers là quá ít cho statistical significance")
    print("     - Chỉ 1 window (2020-2024) — cần walk-forward (Sprint 3.6)")
    print("     - Không cost — cần thêm Sprint 3.3")
    print("     - Kết quả không kết luận 'strategy tốt/xấu' — chỉ validate engine")

    # ── Save combined report
    combined_report = pd.concat([
        sma_report.assign(strategy="SMA"),
        rsi_report.assign(strategy="RSI"),
    ], ignore_index=True)
    combined_path = RESULTS_DIR / "03_01b_multi_asset_summary.parquet"
    combined_report.to_parquet(combined_path)
    print(f"\n  Summary saved: {combined_path}")


if __name__ == "__main__":
    main()
