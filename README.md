# Quant Trading System — Research & Backtesting Framework

[![tests](https://github.com/giahuygiahuy271105-create/Quant_Trading/actions/workflows/tests.yml/badge.svg)](https://github.com/giahuygiahuy271105-create/Quant_Trading/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

Personal project (May 2026 – present) by Bùi Gia Huy. Bản tiếng Việt: [README.vi.md](README.vi.md).

**A self-designed curriculum in quantitative trading.** Each sprint goes theory → spec → challenge → implementation → review → ADR, anchored to reference texts (López de Prado, *Advances in Financial Machine Learning*; Chan, *Quantitative Trading* and *Algorithmic Trading*; McNeil, Frey & Embrechts, *Quantitative Risk Management*; Grinold & Kahn, *Active Portfolio Management*). SPY is used on purpose: a long, liquid history that spans several distinct market regimes (2008, COVID, 2022) and matches the textbook examples, so each method can be checked against known behaviour. Vietnamese market data is the subject of my thesis repo, [vnindex-regime-ml](https://github.com/giahuygiahuy271105-create/vnindex-regime-ml).

A Python framework for researching and stress-testing systematic trading strategies on **SPY daily data, 2007–2024** (4,529 bars). It is built module by module, and every sprint closes with an Architecture Decision Record (ADR) that states the goal, the design chosen, why, and what was traded away.

The emphasis is on **not fooling yourself**: no look-ahead, realistic costs, out-of-sample validation, pre-registered hypotheses, and negative results written up instead of tuned away.

## Status

Active personal research project (May 2026 – present).

| Module | Scope | Status |
|---|---|---|
| 1. Data pipeline | yfinance → raw / cache / processed, config-driven | ✅ Done |
| 2. Alpha & signals | SMA crossover, z-score mean reversion, RSI, naive and regime-aware combinations | ✅ Done |
| 3. Backtest & risk | Engine, metrics, costs, sizing, stops, regime detection, walk-forward | 🔄 **9 / 12 sprints** |
| P. Portfolio | Covariance estimation, Markowitz, risk parity | ⬜ Planned |

**Next in Module 3:** Deflated Sharpe Ratio & PBO (3.6b), bootstrap and permutation tests (3.6c), leverage, funding and risk of ruin (3.7). Full plan: [`docs/ROADMAP-v3.1.md`](docs/ROADMAP-v3.1.md).

**Commit history:** development was done locally from May 2026 and published in December 2026, so the Git history here is short. Sprint-by-sprint progress and decisions are recorded in the [ADRs](docs/adr/) and the [roadmap](docs/ROADMAP-v3.1.md). Milestones by ADR date: data pipeline (Jun 2026) → signals (Jun–Jul) → backtest engine, metrics and costs (late Jul) → orthogonal metrics (Aug) → walk-forward (Sep).

**Tests:** 237 pytest tests; CI runs all of them except one that needs downloaded market data.

## Key findings

### 1. Parameter optimisation made out-of-sample results *worse*, not just weaker (Sprint 3.6)

Rolling walk-forward on SPY: 14 folds (≈4-year train, 1-year test), a 119-point RSI threshold grid, parameters selected by arithmetic Sharpe.

- Median **Degradation (Sharpe OOS / Sharpe IS) = −0.254** over the 8 measurable folds; **Walk-Forward Efficiency = −0.465**. The best in-sample parameters tended to become losers the following year (fold 7: IS +0.50 → OOS −2.69 at 50% market exposure, so not a thin-sample artefact).
- The first round exposed a **metric loophole**: `argmax` over Sharpe kept picking nearly inactive parameter sets with inflated in-sample Sharpe, and 5/14 folds never traded out of sample. Fixed with a 10% exposure floor applied to *training-slice selection only*. Both rounds are kept in the record.
- Lesson recorded in the ADR: a Degradation near 0 means the edge is gone; a *negative* one means optimisation is actively harmful.

→ [`ADR-3.6`](docs/adr/sprint-3/ADR-3.6-Walk-Forward-polished.md) · [`src/validation/`](src/validation/)

### 2. A hidden look-ahead in `hmmlearn.predict_proba()` — and it flipped the sign (Sprint 3.5c)

`predict_proba()` returns **smoothed** (forward–backward) state probabilities, which use future observations. This was checked empirically: posteriors for the first 200 bars change when more data is appended (the first test, with well-separated states, missed it; overlapping states revealed a 0.064 gap).

- The module implements the **forward algorithm** itself to get **filtered** probabilities `P(S_t | r_1..r_t)`.
- A pair of tests guards it: one asserts filtered values do *not* change when future data is added; the other asserts smoothed values *do*, so a silent swap back to `predict_proba` fails immediately.
- Removing look-ahead (full-sample fit → expanding-window refit) moved the 20-day forward-return spread from **+0.34% to −1.22%**. Look-ahead does not only inflate results; it can distort them in either direction.

→ [`ADR-3.5c`](docs/adr/sprint-3/ADR-3.5c-Markov-Regime-Switching-polished.md) · [`src/features/regime_hmm.py`](src/features/regime_hmm.py)

### 3. Regime detection on SPY daily: a pre-registered negative result (Sprints 3.5b–3.5c)

Hypotheses and thresholds were fixed before looking at results.

- Rule-based detector (trend × volatility matrix): **0 / 6 variants** passed. It lags turning points by roughly 50–80 bars, so it labels the long 2008 crash correctly but misses the 24-bar COVID crash, exactly when it would matter.
- Lag was ruled out as the cause (Spearman(lag, |t|) = −0.03). A Gaussian HMM did no better (t = −0.78), and a sticky transition prior (κ = 500) still could not hold regimes for the 20-bar horizon.
- The direction was closed and documented rather than tuned until something looked good.

→ [`ADR-3.5b`](docs/adr/sprint-3/ADR-3.5b-Regime-Detection-polished.md) · [`ADR-3.5c`](docs/adr/sprint-3/ADR-3.5c-Markov-Regime-Switching-polished.md)

## Architecture

```mermaid
flowchart LR
    Y[(Yahoo Finance)] --> D["src/data<br/>DataHandler<br/>raw → cache → processed"]
    C[configs/settings.yaml] -.-> D
    D --> F["src/features<br/>signals in [-1, +1]"]
    F --> S["src/sizing<br/>fixed-fractional · Kelly · vol target"]
    S --> E["src/backtest/engine<br/>vectorised, costs, shift(1)"]
    R["src/risk<br/>ATR · fixed / trailing stops"] --> E
    E --> M["src/backtest/metrics<br/>ratios · drawdown · tail · orthogonality"]
    E --> V["src/validation<br/>fold splitter · walk-forward"]
    V --> M
```

| Package | Responsibility |
|---|---|
| `src/data` | Download and clean OHLCV data; three-tier storage; config injection so experiments never edit the shared config |
| `src/features` | Returns and stationarity checks; SMA crossover, z-score mean reversion, RSI (Wilder smoothing); combinations; rule-based and HMM regime detection |
| `src/sizing` | Fixed-fractional, Kelly (EWMA volatility, shrunk mean estimate) and volatility-targeting position sizing |
| `src/risk` | ATR and position-level stops (fixed, trailing, re-entry lock) |
| `src/backtest` | Single-asset vectorised engine with commission, slippage and short-borrow costs; multi-asset wrapper |
| `src/backtest/metrics` | Sharpe, Sortino, Calmar, drawdown and Ulcer, CVaR and tail metrics, higher moments, metric-correlation analysis |
| `src/validation` | Rolling / anchored fold generation with leakage assertions; walk-forward selection, WFE and Degradation |

**Design rules enforced in code and tests**

- **The engine owns the lag.** A signal at bar *t* becomes a position at *t+1* (`signal.shift(1)` inside the engine), so strategy code cannot accidentally trade on the close it just observed.
- **Costs are always on.** Commission and slippage are charged on turnover, and borrow cost on short exposure.
- **Backward compatibility is tested.** With stops disabled, the current engine must reproduce the Sprint 3.3 engine bit-for-bit (frozen copy in `tests/legacy/`).
- **Metrics are checked for redundancy.** Sprint 3.2b found that 11 metrics collapse to about 4 independent dimensions (e.g. Sharpe–Calmar ρ = 0.915), so reports use orthogonal metrics instead of repeating one signal.

## Leakage controls

| Rule | Tests |
|---|---|
| A signal at *t* is traded from *t + 1* | `test_engine::TestGoldenPerfectForesight`, `test_engine::TestGoldenBuyAndHold` |
| Position sizing only uses returns up to *t − 1* | `test_kelly::TestKellyAntiLookAhead`, `test_volatility_target::TestVolTargetAntiLookAhead`, `test_sizing::test_rolling_on_lagged_excludes_current_bar` |
| Appending future data must not change past decisions | `test_stops::test_future_data_does_not_change_past_decisions`, `test_regime::test_future_data_does_not_change_past_labels` |
| HMM uses filtered probabilities only; features are rolling-standardised, not full-sample | `test_regime_hmm::test_filtered_does_not_use_future`, `test_regime_hmm::test_smoothed_DOES_use_future`, `test_regime_hmm::test_features_rolling_not_global` |
| Train and test slices never overlap and keep a purge gap | `test_walk_forward::test_no_leakage_catches_missing_purge`, `test_walk_forward::test_purge_gap_is_exact`, `test_walk_forward::test_slices_do_not_overlap_in_data` |
| Parameter selection cannot be gamed by near-inactive strategies | `test_walk_forward::test_sparse_strategy_gets_absurdly_high_sharpe_without_floor`, `test_walk_forward::test_exposure_floor_rejects_sparse_strategy` |

## Repository layout

```
src/            library code (data, features, sizing, risk, backtest, validation)
tests/          pytest suite; tests/legacy/ holds the frozen Sprint 3.3 engine
scripts/        reproducible experiment scripts, one per sprint
notebooks/      analysis notebooks (.py and .ipynb)
results/        experiment outputs (CSV/JSON summaries, figures); large parquet files are not committed
configs/        settings.yaml
docs/adr/       Architecture Decision Records, one per sprint
docs/ai-workflow/  process documents used to run the AI-assisted sprints
```

## Getting started

```bash
git clone https://github.com/giahuygiahuy271105-create/Quant_Trading.git
cd Quant_Trading
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt

pytest -q                                   # run the test suite

python scripts/fetch_spy_extended.py        # download SPY 2007–2024 into data/processed/
python scripts/experiment_sprint_3_6.py     # reproduce the walk-forward study
```

Market data is **not** included in the repository (Yahoo Finance terms do not allow redistribution); `fetch_spy_extended.py` downloads it locally.

## Documentation

ADRs are written in Vietnamese, my working language; the tables and numbers in each one can be read directly.

| Sprint | Decision record |
|---|---|
| 1 | [Data engineering](docs/adr/sprint-1/ADR-001-data-engineering.md) |
| 2.1–2.5 | [Returns](docs/adr/sprint-2/ADR-2.1-returns-foundations-refined.md) · [SMA crossover](docs/adr/sprint-2/ADR-2.2-SMA-Crossover-refined.md) · [Mean reversion](docs/adr/sprint-2/ADR-2.3-Mean-Reversion-refined.md) · [RSI](docs/adr/sprint-2/ADR-2.4-RSI-refined.md) · [Combinations](docs/adr/sprint-2/ADR-2.5_Combination_Strategies.md) |
| 3.1–3.3 | [Backtest engine](docs/adr/sprint-3/ADR-3.1-Backtest-Engine-polished.md) · [Performance metrics](docs/adr/sprint-3/ADR-3.2-Performance-Metrics-polished.md) · [Orthogonal metrics](docs/adr/sprint-3/ADR-3.2b-Orthogonal-Metrics-polished.md) · [Transaction costs](docs/adr/sprint-3/ADR-3.3-Transaction-Costs-polished.md) |
| 3.4–3.6 | [Position sizing](docs/adr/sprint-3/ADR-3.4-Position-Sizing-polished.md) · [Risk controls](docs/adr/sprint-3/ADR-3.5a-Risk-Controls-polished.md) · [Regime detection](docs/adr/sprint-3/ADR-3.5b-Regime-Detection-polished.md) · [Markov regime-switching](docs/adr/sprint-3/ADR-3.5c-Markov-Regime-Switching-polished.md) · [Walk-forward](docs/adr/sprint-3/ADR-3.6-Walk-Forward-polished.md) |

## How this was built (AI disclosure)

I worked as the system architect. I defined the financial logic, specifications, risk constraints and experiment designs (including pre-registered hypotheses), challenged each specification before implementation, reviewed every implementation against a checklist that maps each formula to the lines of code computing it, and decided how results should be interpreted.

The code was written with an AI coding assistant (Claude) inside a fixed sprint process: **Theory → Specs → Challenge → Implement → Review → ADR**. ADRs are drafted in my own words and then edited for structure with AI assistance. The process documents (project instructions, sprint handovers, knowledge map) are in [`docs/ai-workflow/`](docs/ai-workflow/).

## Limitations

- One asset (SPY), daily bars, Yahoo Finance adjusted prices.
- Cost model uses fixed rates; no market impact or intraday execution.
- The walk-forward study has 14 folds, and the Degradation median rests on 8; the *direction* of the result is robust, the exact magnitude is not (see ADR-3.6, §Limitations).
- Research framework only: no live or paper trading.

## License

[MIT](LICENSE)
