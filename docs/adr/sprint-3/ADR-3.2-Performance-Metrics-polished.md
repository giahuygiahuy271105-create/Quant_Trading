# ADR-3.2: Performance Metrics — 6 Core Metrics & 5 Discoveries

**Date:** [29-07-2026]
**Status:** Accepted
**Sprint:** 3.2 (Module 3 — Backtest & Risk Management)
**Author:** [Architect: Huy Bùi]

**Type:** Short update — extends ADR-3.1

---

## 1. Mục tiêu Sprint

Sprint 3.2 là sprint **đầu tiên tiêu thụ output của engine Sprint 3.1**. Mục tiêu:

- Xây `src/backtest/metrics.py` — compute 6 core performance metrics từ backtest results
- Test 3 hypothesis từ ADR-3.1 (Framework "3 loại hổ", Discovery 5, Discovery 6) bằng số cụ thể
- Reveal insights mới mà single-metric view (return only) không thấy được

**Câu hỏi cốt lõi Sprint 3.2 trả lời:**

> *"Trong 28 combinations (7 strategies × 4 tickers), strategy nào tốt nhất về RISK-ADJUSTED return? Framework 'lens matters' của Sprint 3.1 có bằng chứng số không?"*

---

## 2. Thiết kế đã chọn

### 2.1 6 Specs decisions

| # | Spec | Chọn |
|---|---|---|
| Q1 | Metrics scope | 6 core + Buy & Hold benchmark |
| Q2 | Risk-free rate | **0%** (educational; điều chỉnh khi trade thật) |
| Q3 | Annualization | 252 (daily) |
| Q4 | Downside threshold | 0 (returns âm); Sortino = NaN khi no downside |
| Q5 | Output format | pandas Series (single), DataFrame (batch); naming đầy đủ |
| Q6 | Batch input | Generic `dict[str → DataFrame]` |

### 2.2 CAGR calendar-based years

CAGR dùng **calendar days**, không phụ thuộc burn-in:
```
years = (date_last - date_first).days / 365.25
cagr  = (E_last / E_first)^(1/years) - 1
```

Consistent với industry report.

### 2.3 NaN over zero convention

Khi metric không tính được → **NaN**, không phải infinity, không phải 0:
- `Vol = 0` → Sharpe = NaN
- `no downside returns` → Sortino = NaN
- `MDD = 0` → Calmar = NaN
- `< 30 valid data points` → warning + NaN cho metrics không đủ data

Consistent với triết lý Module 1: "NaN over zero" — im lặng safer than false positive.

### 2.4 Test suite (11 tests, 100% pass)

- **Golden tests (3):** Zero return, constant return, known Sharpe manual
- **Integration (1):** Metrics trên output thật của engine
- **Edge cases (4):** Missing column, non-datetime index, insufficient data, no-downside Sortino
- **Batch (3):** DataFrame shape, generic label, batch = single

---

## 3. Lý do lựa chọn (chỉ quyết định gây tranh cãi)

### 3.1 Vì sao đổi r_f từ 4% → 0%?

Ban đầu tôi chọn r_f = 4% vì "gần thực tế thị trường" hiện tại 2024. Nhưng sau khi Senior Dev challenge với 3 điểm dữ liệu cụ thể, tôi thay đổi quyết định:

**Điểm 1 — Period 2020-2024 có r_f trung bình ≈ 2.5%, không phải 4%:**
- 2020-2021: gần 0% (COVID, near-zero rate)
- 2022: 0.25% → 4.5% (rate hike cycle)
- 2023-2024: 4.5% → 5.5%
- **Trung bình period ≈ 2.5-3%**. 4% gần với "hiện tại 2024-2025" hơn là "trung bình 2020-2024".

**Điểm 2 — Impact Sharpe swing ~78% chỉ vì chọn r_f khác:**
Ví dụ SMA on ORCL với CAGR ≈ 9.12%, σ ≈ 24.30%:
- Với r_f = 4%: Sharpe = **0.21**
- Với r_f = 2.5%: Sharpe = **0.27**
- Với r_f = 0%: Sharpe = **0.375**

Đây là swing gần gấp 2 chỉ vì chọn benchmark khác nhau — ảnh hưởng LỚN đến ranking và kết luận.

**Điểm 3 — Mismatch với academic convention:**
Papers và textbook (Chan, Lopez de Prado, McNeil) thường dùng r_f = 0 cho educational simplicity. Nếu tôi dùng 4% flat, số Sharpe của tôi không so được với industry references.

**Quyết định cuối:** Đổi sang **r_f = 0%** cho scope Sprint 3.2. Lý do:
1. Educational context — mục tiêu là hiểu bản chất metrics, không phải trade thật ngay
2. Khi trade thật, tôi sẽ điều chỉnh r_f theo thị trường thực tại thời điểm đó
3. **Bonus insight tôi phát hiện:** với r_f = 0, Sharpe và Sortino cùng dùng mốc 0 → **hai metrics đồng bộ về baseline**, không còn asymmetric convention (Sharpe dùng r_f, Sortino dùng 0 threshold)

**Meta-lesson:** Design choice có consequence, không chỉ personal preference. Con số r_f nhỏ nhưng effect trên ranking là dramatic. Đây là bài học "chi tiết nhỏ, hệ quả lớn" — apply cho mọi decision Sprint sau (annualization factor, downside threshold, cost model).

---

### 3.2 Vì sao Downside threshold = 0 (không phải MAR)?

- Phổ biến nhất trong industry (default assumption khi so Sortino)
- Trực quan: "downside = ngày lỗ tiền tuyệt đối"
- Đơn giản: không cần convert risk-free về daily
- Consistent với r_f = 0 chosen ở Q2 (cả 2 dùng cùng mốc 0)

### 3.3 Vì sao Batch dùng generic label (không phải structured [strategy, ticker])?

Batch function không cần biết label là gì — chỉ dùng làm row index. Linh hoạt cho:
- Sprint 3.2: label = `{strategy}_{ticker}` (28 combinations)
- Sprint 3.6 walk-forward: label = `{strategy}_{ticker}_window{N}` (thousands of windows)
- Future use: label = bất kỳ string identifier nào

Không lock structure sớm — YAGNI.

---

## 4. Trade-off & những gì bị loại bỏ

### Đã loại bỏ (deferred cho Sprint sau):

**Information Ratio (relative to benchmark):**
- Cần multiple strategies để so, deferred Sprint 3.6

**Value-at-Risk / Conditional VaR (tail metrics):**
- Tail-aware analytics, deferred Module 4

**Beta / Alpha (market-relative):**
- Cần market benchmark index, deferred Module 4

**Trade-based metrics (Win Rate, Profit Factor):**
- Có thể add sau nếu cần, không phải core

**Skewness, Kurtosis, Ulcer Index:**
- Orthogonal metrics cho Discovery 9 red flag (xem §6.3)
- Deferred Sprint 3.4/3.5 khi có usecase cụ thể

### Chấp nhận limitations:

**r_f flat qua toàn period:**
- Không dùng time-varying r_f (thực tế 2020-2024: 0% → 5.5%)
- Simplification cho educational scope

**Annualization √252 giả định i.i.d.:**
- Với fat-tailed data (ORCL kurtosis 15.20), Sharpe có thể over-estimate
- Documented limitation, chưa correct với alternative estimator

**Chỉ 4 tickers, 5 năm data:**
- Chưa statistical significance để claim generalization
- Discovery 9 refined explicitly nói correlation Sharpe-Calmar depend on regime homogeneity

---

## 5. Verification Results

### 5.1 MAIN TABLE — 28 Combinations Ranked by Sharpe

Top 5 và Bottom 5 (full table trong `results/backtest/03_02_all_metrics.parquet`):

| Rank | Combo | Return | CAGR | Vol | MDD | Sharpe | Sortino | Calmar |
|---|---|---|---|---|---|---|---|---|
| 1 | NaiveAvg_MSFT | +66.36% | +10.73% | +10.20% | -12.94% | **+1.052** | +0.687 | **+0.829** |
| 2 | BuyHold_ORCL | +234.20% | +27.33% | +32.83% | -40.36% | +0.833 | +1.166 | +0.677 |
| 3 | SMA_JPM | +115.26% | +16.59% | +20.45% | -23.82% | +0.811 | +0.962 | +0.697 |
| 4 | RegimeV1_MSFT | +11.09% | +2.13% | +2.86% | -3.27% | +0.744 | +0.064 | +0.652 |
| 5 | BuyHold_MSFT | +176.53% | +22.59% | +30.51% | -37.15% | +0.741 | +1.027 | +0.608 |
| ... | ... | ... | ... | ... | ... | ... | ... | ... |
| 25 | MR_JPM | -21.32% | -4.69% | +26.03% | -41.25% | -0.180 | -0.170 | -0.114 |
| 26 | RSI_JPM | -23.16% | -5.14% | +19.38% | -37.59% | -0.265 | -0.153 | -0.137 |
| 27 | MR_XOM | -45.68% | -11.50% | +27.61% | -55.41% | -0.417 | -0.428 | -0.208 |
| 28 | RSI_XOM | -42.29% | -10.42% | +19.33% | -52.22% | **-0.539** | -0.310 | -0.200 |

### 5.2 Test Suite Results

- Sprint 3.1 engine + wrapper tests: 28/28 PASS
- Sprint 3.2 metrics tests: 11/11 PASS
- **Total: 39/39 PASS**

### 5.3 Hypothesis Testing Summary

| # | Hypothesis | Result |
|---|---|---|
| H1 | Framework "3 loại hổ" validate SMA on 4 tickers | ✅ CONFIRMED PERFECT |
| H2 | RSI harmful cross-ticker (Discovery 5 extend) | ✅ CONFIRMED (stronger than expected) |
| H3 | Sharpe rank ≠ Calmar rank (dual role) | 🔴 REJECTED (ρ = 0.915) |

Chi tiết từng hypothesis trong §6 (Discoveries).

---

## 6. Discoveries — Bài học riêng của Sprint 3.2

Sprint 3.2 phát hiện **5 discoveries mới** (kế thừa 6 discoveries từ ADR-3.1, tiếp tục đánh số).

### 6.1 Discovery 7: Framework "3 loại hổ" VALIDATED BẰNG SỐ

**Hypothesis 1 kết quả PERFECT:**

| Ticker | Prediction (ADR-3.1) | Sharpe | Calmar | Actual verdict |
|---|---|---|---|---|
| SMA_JPM | Hổ mọc cánh | +0.811 | +0.697 | 🐅 **Hổ mọc cánh** ✅ |
| SMA_XOM | Hổ da heo | +0.425 | +0.362 | 🐅 **Hổ da heo** ✅ |
| SMA_MSFT | Lửa gặp nước | +0.239 | +0.108 | 🔥 **Lửa gặp nước** ✅ |
| SMA_ORCL | (chưa predict) | +0.395 | +0.271 | ⚪ **Mixed** (middle case) |

**3/3 predictions từ ADR-3.1 §10.4 CHÍNH XÁC.**

**Update cho Framework "3 loại hổ" — Empirical Threshold Calibration:**

```
🐅 Hổ mọc cánh   : Sharpe > 0.5 AND Calmar > 0.5
🐅 Hổ da heo     : Sharpe ∈ [0.3, 0.5] AND Calmar > 0.3
🔥 Lửa gặp nước  : Sharpe < 0.3 AND Calmar < 0.3
⚪ Mixed          : Còn lại (không đủ mạnh về bất kỳ chiều nào)
```

Framework từ **intuition** trong ADR-3.1 nay được **empirically calibrated** thành taxonomy có threshold số. **ADR-3.1 §10.4 cần update reference đến ADR-3.2 §6.1 này.**

### 6.2 Discovery 8: RSI Harmful Behavior CONFIRMED DRAMATIC

**Hypothesis 2 kết quả STRONG:**

| Ticker | RSI Sharpe | B&H Sharpe | Alpha | Verdict |
|---|---|---|---|---|
| ORCL | +0.402 | +0.833 | -0.431 | ⚠️ Underperform |
| MSFT | +0.399 | +0.741 | -0.342 | ⚠️ Underperform |
| XOM | **-0.539** | +0.399 | **-0.938** | ❌ **HARMFUL** |
| JPM | **-0.265** | +0.443 | **-0.708** | ❌ **HARMFUL** |

**RSI thua Buy & Hold 4/4 tickers.** 2/4 có Sharpe âm tuyệt đối.

**Điểm dramatic:** RSI_XOM có Sharpe swing **0.94 points** so với Buy&Hold XOM. Không phải "hơi thua" — mà là **biến winning ticker thành losing ticker**.

**Wilder's warning (1978)** *"Movement above 70 is not a signal to sell, but a warning that a top may be near"* — giờ có empirical evidence cực mạnh trên 4 tickers 2020-2024.

**Update cho Discovery 5 (ADR-3.1 §6.5):**

Discovery 5 nói "single-ticker có thể hide harmful behavior". Discovery 8 refine:
> **RSI Long-Short trong sustained uptrend regime KHÔNG chỉ underperform — nó ACTIVELY DESTROY risk-adjusted return. Sharpe swing 0.94 points là mức "harmful" cực đoan, không phải marginal.**

### 6.3 Discovery 9: Sharpe-Calmar Highly Correlated (ρ=0.915) — Hypothesis 3 REJECTED

**Đây là surprise lớn nhất Sprint 3.2.** Prediction: rankings sẽ divergent → confirm "metrics là lens khác nhau". Actual: **ρ = 0.915** (highly correlated).

**Phân tích 3 tầng:**

**Tầng 1 — Toán học: Correlation không bao giờ = 0 by default**

Trước khi hỏi "tại sao correlation cao trong data này", phải hiểu **correlation có floor level toán học** — nó không bao giờ có thể ≈ 0 giữa Sharpe và Calmar.

**Lý do 1 — Cùng numerator (CAGR):**
```
Sharpe = (CAGR - r_f) / Annual_Vol
Calmar = CAGR / |Max_Drawdown|
```
Cả 2 metrics chia sẻ **CÙNG numerator (CAGR)**. Bản chất toán học là cùng một tử số, chỉ khác mẫu số. Nếu CAGR variation dominate cả Vol variation và MDD variation, ranking sẽ correlate mạnh **tự động**.

**Lý do 2 — Vol và MDD tự bản thân correlate:**
Trong random walk regime, expected max drawdown scale với `σ × √T` (Magdon-Ismail et al. 2004). Vol và MDD tự bản thân correlate ~0.7-0.9 mà không cần regime effect.

Đây là insight tôi phát hiện được khi phân tích: **Vol và MDD đều nói về biến động** — bản chất là 2 metrics measure cùng underlying process (dispersion of returns), chỉ khác việc MDD chỉ đo biến động ÂM (path-dependent worst case). Trong cùng 1 chu kỳ Bull như 2020-2024, hai loại biến động này không tạo ra nhiều sự khác biệt để rank các strategies khác nhau.

**Feynman analogy — 2 tỷ số cùng tử số:**
Tưởng tượng 4 học sinh, xếp hạng theo:
- Metric A: **Điểm / Giờ học**
- Metric B: **Điểm / (Giờ học + Số lần khóc)**

| HS | Điểm | Giờ | Metric A | Metric B |
|---|---|---|---|---|
| A | 90 | 100 | 0.90 | 0.82 |
| D | 60 | 30 | 2.00 | 1.71 |

Cả 2 metrics rank D > A giống nhau — vì cùng tử số (Điểm) dominate. Chỉ khi Điểm variation bị đánh bại bởi mẫu số variation, ranking mới divergent.

**Kết luận Tầng 1:** Correlation Sharpe-Calmar cao **không phải bug** — nó là consequence tự nhiên của cấu trúc toán học (shared numerator + correlated denominators). **Không có tủ số Vol và MDD nào phá được logic này trong random walk.**

---

**Tầng 2 — Empirical: 3 factors đẩy correlation lên 0.915 trong data này**

Tầng 1 nói correlation có floor ~0.7-0.9 by math. Nhưng 0.915 là **cao trên mức floor** — cần giải thích tại sao data cụ thể này reveal correlation cao hơn kỳ vọng. Ba factors đồng thời tác động:

**Factor 1 — Regime homogeneous (2020-2024 dominated bởi single bull regime):**
Period backtest chủ yếu là post-COVID bull market cho tech + financials. Đúng có 2022 correction do rate hike, nhưng nhìn tổng thể là uptrend đơn hướng. Trong single regime:
- Vol pattern giống nhau across strategies
- MDD phần lớn đến từ **cùng 1 event** (2022 rate hike)
- Vol và MDD tại cùng khoảng thời gian → correlate mạnh hơn cross-regime

**Factor 2 — Test set 28 strategies không đủ diverse:**
Chúng ta có 7 strategies (4 trend-following + 3 mean-reverting variants) × 4 tickers (2 tech, 1 energy, 1 bank) = 28 combinations. Nhưng thiếu **tail risk asymmetric strategies** (options, sell puts, market-neutral pairs). Những strategy này sẽ có:
- Cao Sharpe (đều đặn thu premium/spread)
- Thấp Vol daily
- **Rất cao MDD** khi tail event xảy ra
- → Cao Sharpe THẤP Calmar → tạo divergence

**Action tương lai:** Về sau tôi sẽ tăng thêm strategies để có tính khách quan cao hơn — cụ thể add options-based hoặc market-neutral strategies để test correlation Sharpe-Calmar break down.

**Factor 3 — 5 năm là "too short" để capture multiple tail events:**
Sharpe-Calmar divergence hiện rõ khi có **nhiều worst drawdown events từ regime khác nhau**. 5 năm 2020-2024 chỉ có 1 major drawdown event (2022). Nếu backtest 20 năm (2004-2024), có 3 tail events lớn:
- 2008 GFC (một số strategy chết ở đây)
- 2020 COVID (một số strategy chết ở đây)
- 2022 rate hike (một số strategy chết ở đây)

Mỗi strategy vulnerable với 1 event khác nhau → MDD **less correlated** với Vol → divergence lớn hơn.

**Action tương lai:** Sẽ phân loại phase (bull/bear/sideways) và tăng số năm khi test trước khi live trade. Sprint 3.6 walk-forward là moment ta thực sự stress test framework "3 loại hổ" trên nhiều regime — nếu framework robust, nó phải hold ở cross-regime; nếu brittle, nó chỉ hold trong 2020-2024 specific.

**Kết luận Tầng 2:** Nếu **1 trong 3 factors này** thay đổi (thêm regime, thêm strategy diversity, hoặc thêm time span), correlation Sharpe-Calmar sẽ drop. Đây là hypothesis testable trong Sprint 3.6.

---

**Tầng 3 — Meta: 5 red flags cho Quant thực thụ khi gặp correlation cao**

Correlation 0.915 nếu để nguyên không phân tích thì chỉ là con số. Nhưng nhìn qua lens **hệ thống evaluation của mình có gì đáng ngờ**, nó reveal 5 red flags nghiêm túc:

**Red Flag 1 — Multicollinearity in metrics evaluation:**
Nếu design system chọn strategy dựa trên **cả Sharpe > 1 AND Calmar > 1**, tôi tưởng có 2 layer filter — thực chất chỉ có 1 layer. Vì các biến tính toán gần như giống nhau về tính chất: shared numerator (CAGR) + correlated denominators (Vol/MDD). Trong ML terms đây là **feature redundancy**: 2 features nhưng effective dimensionality = 1.

Hệ quả thực tế: strategy nào pass Sharpe > 1 gần như chắc chắn pass Calmar > 1 (correlation 0.915). Đây là **fake diligence** — nghĩ có 2 layer robust nhưng thực chất là 1.

**Red Flag 2 — Regime overfitting undetected:**
Correlation 0.915 chỉ đúng trong **single regime** (2020-2024 bull). Nếu tôi:
1. Optimize strategies dựa trên metrics correlate cao trong bull regime
2. Deploy live sang bear regime
3. Correlation break down → 2 metrics say different things → strategies not robust

Đây là **classic overfitting to regime** — tôi tưởng đang "risk-adjust" nhưng thực ra chỉ tối ưu cho 1 regime. Framework "3 loại hổ" của tôi ở Sprint 3.1 chỉ được test trong regime bull — chưa biết behavior trong bear regime.

**Red Flag 3 — Missing tail risk strategies (universe bias):**
Correlation cao là **evidence rằng test set không đủ đa dạng**. Trong universe strategies thực tế (market-neutral, options, tail risk hedge), Sharpe-Calmar correlate ~0.5-0.7. Nếu hệ thống của tôi chỉ test vanilla momentum/mean-reverting, tôi **có bias** trong strategy selection — favor strategies mà 2 metrics agree, ignore strategies mà chúng disagree (thường là options/tail).

Đây là **insidious bias** — tôi không biết mình đang bỏ sót loại strategy nào vì tôi không có strategy từ danh sách bỏ sót để so sánh.

**Red Flag 4 — Fake robustness claims:**
Nếu trong tương lai tôi pitch investor "strategy có Sharpe 1.5 AND Calmar 1.0 — robust về nhiều dimension", nghe rất professional. Nhưng nếu 2 metrics correlate 0.9+ trong test data → **claim này misleading**. Investor senior sẽ hỏi: "Show me a case where Sharpe cao AND Calmar thấp — how does your strategy handle it?" Đó là câu test hiểu biết về correlation — nếu tôi trả lời không được, tôi lộ ra chưa nắm bản chất metrics của mình.

**Red Flag 5 — Metrics chosen for correlation, not orthogonality:**
Nguyên tắc Quant research: *"Choose metrics that measure DIFFERENT things, not the same thing under different names."* Nếu Sharpe/Sortino/Calmar correlate 0.9+ trong data của tôi, tôi **đang không đo 3 thứ khác nhau**, mà đang **đo 1 thứ 3 lần**.

Metrics tốt hơn để bổ sung (orthogonal với Sharpe/Calmar):
- **Skewness** của returns (asymmetry — Sharpe không capture)
- **Kurtosis** (tail thickness — critical for tail strategies)
- **Ulcer Index** (drawdown depth × duration — orthogonal với MDD peak)
- **VaR/CVaR** (tail metrics)
- **Beta to market** (systematic risk exposure)

**Áp dụng cho hệ thống của mình:**
Sprint 3.2 hiện tại có 5 red flags trên. Không phải bug, nhưng là **limitation architecturally**. Các sprint tới sẽ thêm các chỉ báo sâu hơn — cụ thể Sprint 3.4/3.5 add Skewness, Kurtosis, Ulcer Index; Sprint 3.6 build meta-metric correlation warning system (auto-flag khi 2 metrics ρ > 0.8 trong test set).

**Meta-lesson quan trọng nhất Sprint 3.2:** *"Correlation cao giữa 2 metrics tưởng orthogonal là warning về hệ thống, không phải về strategy."* Nếu tôi không catch được warning này ở Sprint 3.2, sẽ carry forward bias sang mọi sprint sau.

---

**Framework "3 loại hổ" VẪN VALID sau Discovery 9:**

Discovery 9 KHÔNG invalidate framework — case SMA_MSFT (Sharpe 0.239 AND Calmar 0.108) rõ ràng "lửa gặp nước" thấy được dual role. Correlation cao ≠ metrics identical.

**Refined statement cho ADR-3.1 §6.6:**
> "Sharpe và Calmar đo 2 chiều khác nhau **về lý thuyết**, nhưng trong practice **highly correlate** trong single regime. Divergence significant chỉ hiện ra ở tail cases (VD ranking khác 5-8 positions) hoặc trong regime cross-over. Đừng false sense of security từ việc pass cả 2."

**Meta-lesson mới:**
> **"Metric independence là empirical property, không phải theoretical guarantee."** Sách nói Sharpe/Calmar/Sortino là "3 lens khác nhau", nhưng data của bạn có thể cho thấy chúng đo cùng chiều. Phải **verify orthogonality empirically** trước khi claim "multi-lens robust".

**Action deferred:** Sprint 3.4/3.5 add orthogonal metrics (Skewness, Kurtosis, Ulcer Index). Sprint 3.6 build Meta-metric correlation warning system.

### 6.4 Discovery 10: NaiveAvg_MSFT "Unicorn" — Spurious Pattern Warning

**Surprise không predict được:** NaiveAvg (được teach ở Module 2 là "educational fail") có kết quả BEST trên MSFT:

- Sharpe: **+1.052 (BEST toàn bảng)**
- Calmar: **+0.829 (BEST toàn bảng)**
- MDD: -12.94% (thấp nhất trong strategies actively trading)

**⚠️ NGHIÊM TRỌNG — CẢNH BÁO OVERFITTING:**

**Đây là spurious pattern, KHÔNG phải discovery về "NaiveAvg works on MSFT".**

**Diễn dịch:** NaiveAvg có 4 cơ chế fail (Signal Cancellation, Correlation Illusion, Regime Dependency, Overfitting Amplification — theo ADR-2.5). Trên MSFT specifically, các mechanism fail này **vô tình cancel out** thành 1 signal conservative:
- SMA say LONG (uptrend MSFT)
- MR/RSI say SHORT (giá quá cao)
- Average → hầu như FLAT
- Kết quả: ít trade, MDD thấp → Sharpe/Calmar cao **vì lý do sai**

**Đây là "broken clock right twice a day"** — không phải strategy hoạt động, mà là mechanism deadlock vô tình tạo ra effect defensive.

**⚠️ WARNING mạnh cho ADR:**

> **KHÔNG được cherry-pick NaiveAvg_MSFT làm evidence rằng "naive combination works in some regime". Đây là spurious pattern từ single-window backtest. Meta-lesson Module 2 (ADR-2.5) "Naive combination fails" VẪN VALID — vì NaiveAvg tệ trên 3/4 tickers khác.**

**Deferred verification (Sprint 3.6):** Walk-forward analysis phải test NaiveAvg_MSFT trên multiple windows để confirm đây là **luck** hay **regime-specific edge**. Nếu chỉ 1 window duy nhất show effect này → confirm spurious.

### 6.5 Discovery 11: RegimeV1_MSFT "Monk Strategy" — Sharpe cao ≠ Actionable

**Case đặc biệt tinh tế:**
- Return: +11.09% (thấp)
- Sharpe: **+0.744 (top 5)**
- Vol: +2.86% (cực thấp)
- MDD: -3.27% (cực thấp)

**Diễn dịch:** RegimeV1_MSFT hầu như **không trade** — chỉ enter khi cực đoan chắc chắn.

**Ẩn dụ "Nho sĩ an nhàn" cho RegimeV1_MSFT:**

Với tính chất của RegimeV1_MSFT — return 11.09% cực thấp, vol 2.86% cực thấp, MDD chỉ -3.27%, hầu như không trade — tôi thấy đây là 1 phong cách **"nho sĩ an nhàn"**. Như những nho sĩ Đông Á cổ điển: hàng ngày mặc kệ đời, không giành giật, không bon chen, yêu thích sự chắc chắn. Chỉ ra tay khi cực đoan rõ ràng.

**Đánh giá qua 2 lens:**

Về mặt Sharpe (lens efficiency): cực tốt — mỗi 1 đơn vị risk mua được 0.744 đơn vị return. Đây là "return-per-risk" cao top 5 toàn bảng, ngang với các strategies aggressive như SMA_JPM.

Nhưng về mặt absolute return (lens magnitude): chỉ $1,109 lãi trên $10,000 vốn sau 5 năm. Con số này **không đủ trả commission và opportunity cost** — nếu deploy live, tôi có thể lỗ vì cost + inflation.

**Meta-lesson từ case này:** Sharpe cao KHÔNG đủ. Phải xem cả absolute return. Efficiency cực cao trên magnitude cực thấp = **KHÔNG actionable** — chiến lược đúng về mặt học thuật (mọi đồng risk đều xứng đáng), nhưng thất bại về mặt thực dụng (không tạo ra đủ tiền).

**Nho sĩ vs Trader:** Nho sĩ chọn không tham gia trò chơi khi không chắc chắn — đó là điều đẹp về mặt triết học. Nhưng người trade cần **magnitude**: cần đủ trade, đủ return để bù cost và tạo wealth. Nho sĩ đúng về mặt tinh thần, thất bại về mặt sinh kế.

**Áp dụng cho system evaluation:** Cần **hybrid criteria** — không chỉ efficiency threshold (Sharpe > 1), mà thêm magnitude threshold (CAGR > 5%). Missing threshold thứ 2 = trap dạng "nho sĩ" — chọn strategy đẹp về hiệu suất nhưng không actionable.

---

**Insight sâu hơn cho Module 3+:** Metrics như Sharpe/Sortino/Calmar đo **efficiency**, không đo **magnitude**. Cần đi kèm **absolute return threshold** (VD "chỉ deploy strategies có CAGR > 5%") để tránh trap "cực efficient nhưng không actionable".

---

## 7. Meta-Bài học Sprint 3.2

### 7.1 Meta-lesson 7: Metric Independence là Empirical Property

Cả Sharpe, Sortino, Calmar được teach như "3 lens khác nhau" trong sách. **Data của Sprint 3.2 cho thấy trong single regime, chúng đo cùng chiều** (Sharpe-Calmar ρ=0.915).

Không thể **assume theoretical orthogonality**. Phải **verify empirically** trong data của mình. Đây là extension của Sprint 3.1 principle "backtest = thí nghiệm khoa học":

> Metrics evaluation cũng là thí nghiệm khoa học. Không thể trust "3 metrics = 3 lens" mà không kiểm tra correlation.

### 7.2 Meta-lesson 8: Efficiency ≠ Actionable

RegimeV1_MSFT có Sharpe 0.744 nhưng return $1,109/5 năm. **Metric cao không đảm bảo strategy deploy được.**

Cần **hybrid criteria**:
- Efficiency threshold: Sharpe > 1
- **AND** Magnitude threshold: CAGR > 5% (hoặc benchmark rate)

Missing threshold thứ 2 = trap dạng "monk strategy".

### 7.3 Meta-lesson 9: Spurious Patterns Sinh Ra Từ Single-Window Testing

NaiveAvg_MSFT unicorn là **classic overfitting trap**. Với 28 combinations, xác suất có ít nhất 1 combination "lucky" là cao. Không có walk-forward validation → không phân biệt được **skill** vs **luck**.

**Rule of thumb từ Lopez de Prado:**
> Nếu bạn test N strategies trên 1 window và pick best, expected out-of-sample Sharpe drop ≈ √(ln(N)/T) — với N=28, T=1257, drop ≈ 0.05. **Best-in-sample Sharpe 1.052 → out-of-sample expected ~0.95.** Vẫn tốt nhưng optimistic.

Sprint 3.6 walk-forward sẽ address vấn đề này.

---

## 8. Signature Concepts Sprint 3.2

Ẩn dụ / concept mới Architect đóng góp trong Sprint 3.2:

### 8.1 Concept 1 — "Empirical Threshold Calibration" cho Framework "3 loại hổ"

Framework "3 loại hổ" ở ADR-3.1 §10.4 chỉ là intuition ẩn dụ. Sprint 3.2 elevate nó thành **taxonomy có threshold số cụ thể** — từ metaphor sang framework có thể apply:

```
🐅 Hổ mọc cánh   : Sharpe > 0.5 AND Calmar > 0.5
🐅 Hổ da heo     : Sharpe ∈ [0.3, 0.5] AND Calmar > 0.3
🔥 Lửa gặp nước  : Sharpe < 0.3 AND Calmar < 0.3
⚪ Mixed          : Còn lại
```

**Ý nghĩa cho hệ thống:** Framework không còn là "cảm giác" — nó là công cụ classification có thể apply automatic cho mọi (strategy × ticker × window) combination trong Sprint 3.6 walk-forward. Đây là chuyển từ **intuition qualitative** sang **rule quantitative**.

### 8.2 Concept 2 — "Lòng bàn tay": Metrics là gương phản chiếu, không phải kính hiển vi

Trong cuộc sống, nếu 1 việc ta chỉ nhìn với 1 góc độ (dù nhìn kĩ đến đâu) thì cũng chưa chắc thấy đủ bản chất sự vật hiện tượng. Ví như nhìn thẳng vào **lòng bàn tay** — bạn có chắc mặt còn lại của bàn tay cũng mềm mại như lòng bàn tay không?

Metrics cũng vậy. Ngoài xem return (1 góc — "lòng bàn tay"), ta thêm vài góc độ khác như Sharpe, Sortino, Calmar (các mặt khác của bàn tay) nhằm thấy tất cả góc nhìn để hiểu hơn về strategy.

**Nhưng có refined version quan trọng từ Discovery 9:** Nếu các "mặt khác của bàn tay" đo ra cùng textureta (VD mọi mặt đều mềm mại như nhau), thì việc thêm mặt không giúp ta hiểu thêm — chỉ tạo ảo giác về sự đa chiều. Đây là bài học của Sprint 3.2: **không chỉ cần nhiều lens, mà phải verify các lens thực sự đo thứ khác nhau.**

Ẩn dụ mở rộng: Nếu bạn dùng gương phản chiếu (mirror) để xem mặt sau tay — bạn thực sự thấy góc khác. Nhưng nếu bạn dùng gương SOI (same mirror looking at itself) — bạn chỉ thấy cùng một hình bị phản chiếu 2 lần, không phải góc mới. Sharpe-Calmar trong single regime có thể là "gương soi" — cùng underlying process, không phải angle độc lập.

### 8.3 Concept 3 — "Nho sĩ an nhàn" cho RegimeV1_MSFT

Chiến lược RegimeV1 trên MSFT có phong cách như **nho sĩ Đông Á cổ điển**: hàng ngày mặc kệ đời, không giành giật, không bon chen, yêu thích sự chắc chắn. Chỉ trade khi cực đoan rõ ràng.

Về mặt học thuật (Sharpe 0.744), nho sĩ đúng — mỗi đồng risk đều xứng đáng. Nhưng về mặt sinh kế (chỉ $1,109 lãi/5 năm), nho sĩ thất bại — không đủ tiền để trả cost và tạo wealth.

**Framework hybrid:** Chọn strategy cần cả **efficiency** (Sharpe > 1) VÀ **magnitude** (CAGR > 5%). Nếu chỉ Sharpe cao mà magnitude thấp, ta đang chọn "nho sĩ" — đẹp về triết học, không actionable.

### 8.4 Concept 4 — "Broken clock right twice a day" cho NaiveAvg_MSFT

Việc NaiveAvg_MSFT có 1 result quá đẹp như vậy (Sharpe +1.052 BEST toàn bảng) chưa thể chắc chắn ta đã tìm được "chén thánh". Nó có thể là sự trùng khớp một cách tuyệt diệu — fit với data và structure của MSFT specifically, không phải discovery về "naive combination works".

**Warning cho system evaluation:** Đồng hồ hỏng vẫn đúng 2 lần mỗi ngày — không phải vì nó hoạt động, mà vì random pattern trùng khớp. Trong 28 combinations, xác suất có ít nhất 1 combination "lucky" là cao. Không có walk-forward validation → không phân biệt được **skill** vs **luck**.

Sprint 3.6 walk-forward sẽ là moment truth: nếu NaiveAvg_MSFT chỉ hoạt động trong 1 window, confirm nó là "broken clock" (spurious pattern). Nếu hoạt động trên nhiều windows, có thể có edge thật (nhưng vẫn cần diễn dịch cẩn thận).


---

## 9. Deferred cho Sprint sau

**Từ Discovery 9 (Red flag response):**
- Sprint 3.4/3.5: Add orthogonal metrics (Skewness, Kurtosis, Ulcer Index)
- Sprint 3.6: Meta-metric correlation warning system (auto-flag khi 2 metrics ρ > 0.8)

**Từ Discovery 10 (Spurious pattern verification):**
- Sprint 3.6: Walk-forward NaiveAvg_MSFT trên multiple windows → confirm luck vs edge
- Sprint 3.6: Bonferroni-adjusted Sharpe threshold cho best-in-sample cherry pick

**Từ Discovery 11 (Actionability):**
- Sprint 3.4: Position sizing với minimum absolute return constraint
- Sprint 3.5: Risk-adjusted return threshold cho strategy selection

**Universal deferrals:**
- Time-varying risk-free rate (khi trade thật)
- Information Ratio (Sprint 3.6, cần multiple strategies benchmark)
- Beta/Alpha to market (Module 4)
- VaR/CVaR (Module 4)

---

## 10. Kết luận

Sprint 3.2 là sprint **đầu tiên tiêu thụ engine** — từ "xây infrastructure" sang "extract insights". Kết quả vượt kỳ vọng:

**Về validate framework Sprint 3.1:**
- Framework "3 loại hổ" ✅ CONFIRMED PERFECT — với threshold số cụ thể
- Discovery 5 (RSI harmful) ✅ CONFIRMED DRAMATIC — Sharpe swing 0.94 points

**Về surprise:**
- Discovery 9 (Sharpe-Calmar ρ=0.915) reveal **red flag** về hệ thống evaluation
- Discovery 10 (NaiveAvg_MSFT) là spurious pattern warning classic
- Discovery 11 (RegimeV1_MSFT) reveal Sharpe cao ≠ actionable

**Về infrastructure:**
- 39/39 tests pass (engine + wrapper + metrics)
- Pattern "single + batch generic label" ready cho Sprint 3.6 walk-forward

**Về triết học:**
- **Meta-lesson 7:** Metric independence là empirical, không theoretical
- **Meta-lesson 8:** Efficiency ≠ Actionable
- **Meta-lesson 9:** Spurious patterns từ single-window testing

Sprint 3.3 tiếp theo: Transaction Costs. Kỳ vọng cost sẽ **crush** high-turnover strategies (RSI 58 trades, MR 123 trades) → reveal thêm insights về "friction-adjusted alpha".
