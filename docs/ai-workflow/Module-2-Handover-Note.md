# Handover Note: Module 2 → Module 3

**For:** New chat session khởi động Sprint 3.1
**Project:** Quant Trading System (<project-root>)
**Date:** [Architect điền]

---

## 1. Trạng thái Dự án

### 1.1 Modules đã hoàn thành

**Module 1 (Data Pipeline):** ✅ HOÀN THÀNH
- DataHandler pipeline: Yahoo Finance → raw CSV → cache pickle → processed parquet
- Output: `data/processed/ORCL_processed.parquet` (1257 ngày OHLCV, 2020-2024)
- ADR-001 đã viết

**Module 2 (Alpha Generation):** ✅ HOÀN THÀNH
- 5 Sprints (2.1 → 2.5), 6 modules Python
- 5 chiến lược alpha: SMA Crossover, Z-score MR, RSI Wilder, Naive Combination, Regime-Aware
- 6 ADRs: ADR-2.1, 2.2, 2.3, 2.4, 2.5, và ADR-002 (Module 2 summary)

### 1.2 Đang bắt đầu

**Module 3 (Backtest & Risk Management):** 🎯 KHỞI ĐỘNG
- Sprint 3.1: Vectorized Backtest Engine (đầu tiên)

---

## 2. Codebase Structure (hiện tại)

```
<project-root>\
├── data/                           ← INPUT layer
│   ├── raw/                        ← CSV từ Yahoo Finance
│   ├── cache/                      ← pickle intermediary
│   └── processed/                  ← OHLCV thuần parquet (5 cột)
│
├── results/                        ← OUTPUT layer (refactored Sprint 2.2)
│   ├── backtest/                   ← parquet files từ Module 2 strategies
│   ├── plots/                      ← charts (fat tail analysis)
│   └── reports/                    ← reserved cho Module 3
│
├── src/
│   ├── data/
|   |   |── _init_.py
│   │   └── data_handler.py         ← Module 1
│   └── features/
│       ├── returns.py              ← Sprint 2.1
│       ├── momentum.py             ← Sprint 2.2 (SMA Crossover)
│       ├── mean_reversion.py       ← Sprint 2.3 (Z-score)
│       ├── rsi.py                  ← Sprint 2.4 (Wilder SMMA)
│       ├── naive_combination.py    ← Sprint 2.5a (educational fail)
│       └── regime_aware_combination.py ← Sprint 2.5b (Golden Cross)
│
├── notebooks/
│   ├── 02_02_sma_crossover_live_test.py
│   ├── 02_03_mean_reversion_live_test.py
│   ├── 02_03b_visualize_fat_tail.py
│   ├── 02_04_all_strategies_comparison.py
│   ├── 02_05a_naive_combination_fail.py
│   └── 02_05b_regime_aware_live_test.py
│
├── tests/
│   └── test_rsi.py                 ← Professional-grade tests (6 edge + 2 TA-Lib)
│
├── docs/adr/
│   ├── Sprint 1/ADR-001-data-engineering.md
│   └── Sprint 2/
│       ├── ADR-2.1-returns-foundations.md
│       ├── ADR-2.2-SMA-Crossover.md
│       ├── ADR-2.3-Mean-Reversion.md
│       ├── ADR-2.4-RSI.md
│       ├── ADR-2.5-Combination.md
│       └── ADR-002-Module-2-Summary.md
│
├── configs/settings.yaml
├── requirements.txt
└── ROADMAP-30days-v2.md
```

---

## 3. Conventions đã thống nhất (BẮT BUỘC giữ)

### 3.1 Data Flow Conventions

- **Returns:** Dual storage (`simple_return` + `log_return`), lazy computation (Option B)
- **Convention per context:**
    - Alpha modules đọc `log_return`
    - Portfolio/reporting modules đọc `simple_return`
- **Anti look-ahead:** `signal.shift(1) × return` — pattern chuẩn cho MỌI strategies
- **Edge cases:**
    - Burn-in period → NaN (KHÔNG fill 0)
    - STD ≈ 0 → NaN (KHÔNG fill 0)
    - Volume = 0 → soft mask
- **Column naming:** snake_case chữ thường (`close`, `simple_return`)
- **pct_change:** LUÔN dùng `fill_method=None` (tránh look-ahead bias)

### 3.2 Signal Conventions

- **Signal type:** State-based (compatible với vectorized backtest)
- **Values:** +1 (LONG), -1 (SHORT), 0 (FLAT), NaN (burn-in)
- **Stateful logic:** Hysteresis (entry ≠ exit threshold)

### 3.3 Architecture Conventions

- **Single Responsibility:** Module 1 = data engineering, Module 2 = feature engineering, Module 3 = backtest
- **Layer separation:** `data/` = input, `results/` = output
- **Professional grade validation:** TA-Lib reference (tolerance 0.5), edge case tests, docstring template

---

## 4. 5 Meta-Lessons Module 2 (BẮT BUỘC nhớ)

### Lesson 1: Language of Quant
- Returns ≠ Prices — ngôn ngữ khác nhau
- Simple vs Log Return: context matters (portfolio vs time series)
- Stationarity là điều kiện cho stats

### Lesson 2: Every Strategy Has a Regime
- SMA thắng trong trends, thua trong sideways
- MR thắng trong sideways, thua trong trends
- Không có "holy grail" universal

### Lesson 3: Complexity Never Justifies Itself
- Naive combination (Sprint 2.5a) fail — 3× complexity, thấp hơn best individual
- Correlation Illusion: 3 signals có correlation cao → effective breadth ≈ 2
- Grinold's Law: IR = IC × √(Effective Breadth)

### Lesson 4: Regime-Aware Beats Regime-Blind (with trade-off)
- Golden Cross (SMA_50 vs SMA_200) làm regime filter
- V1 Strict (block counter-trend) vs V2 Loose (asymmetric threshold)
- **Ẩn dụ của Architect:** "Chân phanh vs chân ga"
- Regime-Aware là risk management tool, KHÔNG phải return maximization

### Lesson 5: Single Ticker Backtest is Just Beginning
- 5 strategies tested trên ORCL — không strategy nào thắng Buy & Hold
- Cần multi-ticker, multi-regime, multi-metric để kết luận

---

## 5. Backtest Results Module 2 (ORCL 2020-2024, 1257 days)

| Rank | Strategy | Gross | Net | Trades |
|---|---|---|---|---|
| 🥇 | Buy & Hold | +234.20% | +234.20% | 0 |
| 🥈 | SMA Crossover (20,50) | +54.57% | +51.77% | 28 |
| 🥉 | RSI Long-Short (14) | +38.84% | +33.04% | 58 |
| 4 | Regime-Aware V2 (Loose) | +14.10% | +12.70% | 14 |
| 5 | Naive Avg Voting | +13.92% | +8.52% | 54 |
| 6 | Regime-Aware V1 (Strict) | +8.12% | +6.92% | 12 |
| 7 | Mean Reversion Z (1.5/0.5) | -15.29% | -27.59% | 123 |

**Key observations:**
- Không có strategy nào thắng Buy & Hold trong strong uptrend regime
- Best individual: SMA Crossover ($51.77% net)
- Fat tail extreme trong ORCL (Excess Kurtosis = 15.20, Skewness = +0.51)

---

## 6. Technical Debt & Deferred Decisions

### Từ Module 2, cần Module 3 xử lý:

**Sprint 3.1 (Vectorized Backtest Engine):**
- Unified backtest engine thay vì hàm riêng trong mỗi module
- Standardized output format
- Batch backtest multiple strategies

**Sprint 3.2 (Performance Metrics):**
- Sharpe, Sortino, Calmar, Max Drawdown
- Compute cho tất cả 7 strategies từ Module 2
- Answer: strategy nào tốt nhất về risk-adjusted return?

**Sprint 3.3 (Transaction Costs):**
- Realistic commission (không chỉ 0.1% flat)
- Slippage simulation
- **Borrow cost cho SHORT** (~2-5%/năm) — critical cho MR, RSI, Regime-Aware
- Dividend liability khi short

**Sprint 3.4 (Position Sizing):**
- Kelly Criterion
- Fixed % of equity
- Volatility targeting
- Answer: nếu có $10,000, chiến lược SMA nói LONG → mua bao nhiêu cổ phiếu?

**Sprint 3.5 (Risk Controls):**
- Stop-loss (chưa có ở Module 2)
- Max drawdown limit
- Regime-based position reduction

**Sprint 3.6 (Walk-forward Analysis):**
- Anti-overfitting validation
- Parameter optimization CÓ KIỂM SOÁT
- Answer: SMA(20,50), RSI(14) có generalize từ 2020-2022 sang 2023-2024 không?

### Deferred cho Module 4:

- Multi-ticker backtest (currently only ORCL)
- Cross-sectional strategies
- Pairs trading (MR Loại 2)
- Machine Learning ensemble
- Structural break detection

---

## 7. Tools & Environment

- **Env:** conda environment `quant`
- **Python:** 3.12.13
- **Packages:** pandas, numpy, matplotlib, scipy, statsmodels, TA-Lib, pytest, yfinance, pyarrow, pyyaml
- **IDE:** VS Code với Codex/Copilot
- **Testing:** pytest với TA-Lib validation

---

## 8. Signature Concepts của Architect

Trong Module 2, Architect đã đóng góp/develop được các concepts sau (tôi lưu để new chat tiếp tục dùng):

1. **"Chân phanh vs chân ga"** — Regime-aware là risk management, không phải return max
2. **"Chắt chiu opportunities"** — V2 Loose asymmetric threshold philosophy
3. **"Cùng 1 công cụ, mục đích khác thì giá trị đảo ngược"** — SMA cho entry (chậm = tệ) vs SMA cho regime filter (chậm = tốt)
4. **"Con cua 2 càng"** — Combination phải bù trừ điểm hạn chế, không phải average
5. **"Trọng số cao/thấp trong SMMA"** — Nhảy cao analogy về memory decay

Các ẩn dụ này thể hiện Architect internalized concepts sâu — new chat nên tôn trọng và tiếp tục xây dựng từ đó.

---

## 9. Câu hỏi mở đầu Sprint 3.1

Sprint 3.1 cần trả lời câu hỏi Module 2 chưa trả lời được:

**"Nếu tôi có $10,000, hôm nay SMA Crossover nói LONG ORCL — tôi mua bao nhiêu cổ phiếu?"**

Câu hỏi này dẫn dắt Module 3:
- Backtest Engine (Sprint 3.1) — infrastructure để trả lời
- Performance Metrics (3.2) — đánh giá chất lượng câu trả lời
- Transaction Costs (3.3) — realistic constraints
- Position Sizing (3.4) — trả lời CHÍNH XÁC câu hỏi này
- Risk Controls (3.5) — protect câu trả lời
- Walk-forward (3.6) — verify câu trả lời generalize

---

## 10. Note quan trọng cho New Chat

**Về vai trò:**
- Architect (Huy) = System Architect / Project Manager
- New AI = Senior Quant Developer / Tech Lead
- 5-bước process cho Loại 2 (Financial Logic): Theory → Specs → Challenge → Implement → Review

**Về triết lý dự án:**
- **Professional grade** (Sprint 2.4 established) — validate với references, không "code chạy được là OK"
- **First-principles thinking** — hiểu WHY trước HOW
- **Documentation discipline** — ADR cho mỗi Sprint, ADR tổng hợp cho mỗi Module

**Về cách tương tác:**
- Architect CÓ khả năng đọc code Python, KHÔNG viết code
- Architect proactively challenge Specs, không chỉ accept
- Architect thích ẩn dụ Feynman để hiểu bản chất
- Architect prefer prose explanation trước code

**Điều new chat nên tránh:**
- Không giả định Architect chưa biết gì — Architect đã nắm cơ bản Module 2
- Không skip Theory step — Architect học từ bản chất
- Không code trước khi Architect confirm Specs

---

## 11. Reference Library (cho new chat tham khảo)

Sách của Architect đã có (upload trong Project):
- Trading and Exchanges (Larry Harris) — Phase 1
- Quantitative Trading (Ernest Chan) — Phase 1
- Algorithmic Trading (Ernest Chan) — Phase 2
- Quantitative Risk Management (McNeil, Frey, Embrechts) — Phase 2
- Python for Finance (Yves Hilpisch)
- 101 Formulaic Alphas (Zura Kakushadze) — Phase 3
- Advances in Financial ML (Lopez de Prado) — Phase 3

**Cho Module 3, most relevant:**
- Ernest Chan (Algorithmic Trading, Ch. 3-4): Backtest, Sharpe, Drawdown
- McNeil et al.: Risk management foundations
- Lopez de Prado (Ch. 10-14): Backtest overfitting, walk-forward

---

**Kết luận:** Package này đủ cho new chat khởi động Sprint 3.1 mà không cần đọc lại toàn bộ lịch sử chat cũ. Architect chỉ cần upload file này + Instruction_v2.md + ROADMAP-30days-v2.md vào new chat, sau đó gõ "Sprint 3.1 — bắt đầu".
