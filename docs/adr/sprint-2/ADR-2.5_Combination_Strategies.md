# ADR-2.5: Combination Strategies — Naive Failure & Regime-Aware Design

**Date:** [Architect điền]
**Status:** Accepted
**Sprint:** 2.5 (Sub-sprints 2.5a + 2.5b, Module 2 — Alpha Generation)
**Author:** [Architect: Huy Bùi]

---

## 1. Mục tiêu Module

Sprint 2.5 đóng lại Module 2 bằng cách trả lời câu hỏi cốt lõi mà 90% junior quant hỏi sai:

> *"Tôi có 3 signals (SMA, MR, RSI). Kết hợp cả 3 có tạo ra chiến lược tốt hơn không?"*

Sprint chia làm 2 phần:
- **Sprint 2.5a (Overfitting Trap):** Chứng minh **NAIVE combination FAIL** — bài học đắt giá qua thực nghiệm
- **Sprint 2.5b (Regime-Aware):** Implement cách kết hợp **ĐÚNG** — dùng regime filter

Đây là Sprint quan trọng nhất Module 2 về mặt **triết lý kiến trúc** — không dạy chiến lược mới, mà dạy **cách tư duy về combination**.

---

## 2. Thiết kế đã chọn

### 2.1 Sprint 2.5a — Naive Combination (Educational Fail)

**2 methods được implement CỐ Ý để chứng minh fail:**

**Method 1 — Average Voting:**
```
Signal = round((SMA + MR + RSI) / 3)
Threshold: ±0.5 (cần majority 2/3)
```

**Method 2 — Unanimity:**
```
LONG chỉ khi cả 3 signals đồng ý LONG
SHORT chỉ khi cả 3 signals đồng ý SHORT
FLAT otherwise
```

### 2.2 Sprint 2.5b — Regime-Aware Combination (Proper Approach)

**Regime Detection:** Golden Cross / Death Cross
```
Uptrend confirmed:  SMA_50 > SMA_200
Downtrend confirmed: SMA_50 < SMA_200
```

**2 versions filter:**

**V1 (Strict):**
```
Uptrend → BLOCK RSI SHORT signals hoàn toàn
Downtrend → BLOCK RSI LONG signals hoàn toàn
```

**V2 (Loose — Asymmetric Threshold):**
```
Uptrend:
    RSI LONG entry: 30 (normal)
    RSI SHORT entry: 85 (strict — chỉ trade extreme cases)
Downtrend:
    RSI SHORT entry: 70 (normal)
    RSI LONG entry: 15 (strict)
```

### 2.3 Anti Look-ahead (consistent với Sprint 2.3, 2.4)

```
strategy_return(t) = signal(t-1) × return(t)
```

---

## 3. Lý do lựa chọn

### 3.1 Vì sao implement naive combination (biết rằng sẽ fail)?

**Educational value > production value.**

Junior quant KHÔNG bao giờ tin *"naive combination fail"* nếu chỉ đọc lý thuyết. Phải **thấy tận mắt** bằng backtest thật. Sprint 2.5a là **vaccine** — trải qua fail có kiểm soát để tránh fail thật sau này.

### 3.2 Vì sao Golden Cross làm regime filter?

- **Industry standard:** SMA_50 vs SMA_200 là chuẩn ngành từ 1970s
- **Robust:** Chậm và ổn định → ít false regime signals
- **Interpretable:** Institutional investors dùng nhiều → có "self-fulfilling" effect
- **Consistent với triết lý "Professional System"** của dự án

### 3.3 Vì sao chọn asymmetric threshold V2 (Architect insight)

Architect quyết định:
> *"Không nên cực đoan hoá quá 1 cái gì, chỉ cần tăng mức độ khắt khe mà nó vẫn vượt qua thì tại sao không vào. Chắt chiu những gì có thể đem lại lợi nhuận."*

→ V2 embodiment cho triết lý này. V1 (block hoàn toàn) là embodiment cực đoan.

### 3.4 Vì sao thresholds 85/15 cho V2 strict entries?

- **RSI top values trong ORCL 2020-2024:** 87.95, 85.75, 84.37 → threshold 85 chỉ catch được các đợt rally cực đoan
- **Đối xứng:** 85 và 15 đối xứng qua midpoint 50 → philosophically clean
- **Backtest verified:** V2 SHORT được 64 ngày (43 từ downtrend + 21 từ extreme uptrend rallies)

---

## 4. Trade-off & những gì bị loại bỏ

### Đã loại bỏ trong Sprint 2.5a:

**Method 3 — Majority Voting (2/3 threshold):**
- Không implement vì gần giống Method 1 (Average Voting) về mặt educational
- Kết quả kỳ vọng: tương tự Average Voting, không tạo value thêm

### Đã loại bỏ trong Sprint 2.5b:

**Sub-option — Position Sizing based on regime:**
- Không implement vì Module 2 chưa có position sizing infrastructure
- Deferred đến Sprint 3.4 (Position Sizing)

**Sub-option — Combined LONG/SHORT với confidence scoring:**
- Không implement vì tăng complexity không justify ở giai đoạn học
- Deferred đến Module 4 (nếu cần)

### Chấp nhận limitations:

- **Regime filter dùng backward-looking SMA:** Có lag 1-2 tháng khi regime change (Feb 2022 → Feb 2024 test được điểm này)
- **Golden Cross không detect được sideways market:** Với ORCL 2020-2024 gần như luôn uptrend/downtrend, chưa test được sideways
- **Backtest chưa tính borrow cost + dividend liability:** Deferred Module 3

---

## 5. Verification & Insights

### 5.1 Số liệu Backtest (ORCL 2020-2024, 1257 days)

| Strategy | Trades | Gross | Net | Verdict |
|---|---|---|---|---|
| Buy & Hold | 0 | +234.20% | +234.20% | Benchmark |
| SMA Crossover (baseline) | 28 | +54.57% | +51.77% | Best individual |
| RSI Baseline (Sprint 2.4) | 58 | +38.84% | +33.04% | Đối chứng |
| **Regime-Aware V2 (Loose)** | **14** | **+14.10%** | **+12.70%** | Best regime-aware |
| Naive Avg Voting | 54 | +13.92% | +8.52% | Naive fail confirmed |
| **Regime-Aware V1 (Strict)** | **12** | **+8.12%** | **+6.92%** | Too conservative |
| Naive Unanimity | 4 | +6.16% | +5.76% | Extreme conservative |

### 5.2 Regime Distribution ORCL 2020-2024

- Uptrend (SMA_50 > SMA_200): 824 days (65.6%)
- Downtrend: 234 days (18.6%)
- Neutral: 0 days
- Burn-in: 199 days (15.8%)
- **5 regime changes** trong 5 năm (rất ít — data confirm "strong single-direction")

### 5.3 Hypothesis Testing Results

**H1: V1 (Strict) vs RSI baseline?**
- ❌ V1 THUA RSI baseline (-26.12%)
- Confirm dự đoán Architect: "miss opportunities" khi cấm hoàn toàn

**H2: V2 (Loose) vs V1 (Strict)?**
- ✅ V2 THẮNG V1 (+5.78%)
- Confirm triết lý "chắt chiu opportunities": V2 catch được 21 ngày extreme rally trong uptrend mà V1 miss

**H3: Có method nào thắng Buy & Hold?**
- ❌ KHÔNG — best strategy chỉ đạt 22% của Buy & Hold return
- Confirm: Buy & Hold trong strong uptrend hầu như không thể đánh bại

### 5.4 Correlation Matrix (Evidence for Overfitting Trap)

```
         SMA      MR      RSI
SMA    1.000  -0.145  -0.296
MR    -0.145   1.000  +0.453
RSI   -0.296  +0.453   1.000
```

**Interpretations:**
- SMA vs MR: correlation -0.145 → **Signal Cancellation** (Momentum vs MR)
- MR vs RSI: correlation +0.453 → **Correlation Illusion** (cả 2 đều là MR-based)
- Effective Breadth ≈ 2 (không phải 3 như nhìn thấy)
- Perceived IR overestimate ~18-21%

### 5.5 Frequency Analysis Signal Agreement (1208 valid days)

- All 3 agree LONG: 10 days (0.8%)
- All 3 agree SHORT: **0 days (0.0%)** ← Insight quan trọng
- All 3 agree FLAT: 177 days (14.7%)
- Conflict days (mixed): 376 days (31.1%)

**Insight cốt lõi:** Trong 5 năm ORCL, **KHÔNG có ngày nào cả 3 signals cùng đồng ý SHORT**. SMA gần như luôn LONG (Momentum in uptrend) trong khi MR/RSI thường SHORT. Đây là lý do Unanimity chỉ có 4 trades và Naive Average Voting bị Signal Cancellation.

### 5.6 V1 vs V2 Detailed (Verify Architect's Dimension 2 Insight)

Architect insight: *"V1 cấm short chứ không phải không tạo ra signal short"*

**Verified một phần đúng:**
- V1 SHORT: 43 days (chỉ trong 234 downtrend days)
- V2 SHORT: 64 days (43 downtrend + 21 extreme uptrend rallies)
- Chênh lệch 21 ngày = SHORT signals trong extreme uptrend rallies mà V1 block, V2 execute

**Insight bổ sung:** V2 nhiều SHORT hơn V1 KHÔNG PHẢI vì V2 tạo ra signal khác — mà vì V2 **execute** được các signals extreme mà V1 hoàn toàn block. Đây là distinction "signal generation" vs "signal execution".

---

## 6. Bài học rút ra

### 6.1 Bài học từ Sprint 2.5a (Naive Combination Fail)

**Bài học 1:** Complexity không tự tạo value.
- 3 signals → 3× complexity, nhưng return thấp hơn best individual
- Không add value = **loss of resources**

**Bài học 2:** Correlation Illusion là bẫy junior thường mắc.
- "3 signals" ≠ "3 sources of information"
- Effective breadth (số signal thực sự độc lập) mới quan trọng
- Grinold's Law: IR = IC × √(Effective Breadth), không phải √(Nominal Breadth)

**Bài học 3:** Signal Cancellation triệt tiêu trong regime-dependent strategies.
- SMA (Momentum) và MR/RSI (Mean Reversion) triết lý ngược nhau
- Naive combination = democratic voting → không có winner trong strong regime

**Bài học 4:** Backtest quá "phức tạp" thường là dấu hiệu overfitting.
- Càng nhiều params tune → càng nhiều dimensions để "may đo" data
- Naive average tưởng đơn giản nhưng thêm 1 layer complexity không justify

**Bài học 5:** Historical failures (LTCM 1998, Amaranth 2006) là bằng chứng ngoại lệ, không phải quy tắc.
- Multi-strategy quỹ đã chết vì combination illusion
- Nobel laureates cũng không tránh được → cần humility với complexity

### 6.2 Bài học từ Sprint 2.5b (Regime-Aware)

**Bài học 6: "Chân phanh vs chân ga" (Architect insight)**
- Regime-aware là **risk management tool**, KHÔNG phải return maximization
- Uptrend: cần chân ga (chấp nhận risk để catch trend)
- Downtrend: cần chân phanh (bảo vệ vốn)
- Không dùng đúng chân sẽ crash

**Bài học 7: "Cấm" (V1) vs "Khắt khe" (V2) — Trade-off**
- V1 đơn giản, an toàn, nhưng miss extreme opportunities
- V2 phức tạp hơn, nhưng flexible, catch được rally-then-fade patterns
- Industry preference: V2-style approach (asymmetric thresholds)

**Bài học 8: Regime-Aware KHÔNG luôn thắng — chỉ thắng trong context phù hợp**
- Trong ORCL strong uptrend, V2 (+12.70%) thua RSI baseline (+33.04%)
- Vì RSI baseline "may mắn" ăn được nhiều pullbacks mà regime filter block
- Nếu test trên bear market (2022 tech crash), regime-aware kỳ vọng thắng — deferred verification

**Bài học 9: "Trade with the primary trend" (Ed Seykota)**
- Nguyên tắc kinh điển: không SHORT trong uptrend, không LONG trong downtrend
- V1/V2 chính là implementation của nguyên tắc này
- Bằng chứng thực nghiệm: cả 2 versions tránh được thảm họa MR Z-score (-27.59%)

### 6.3 Meta-Bài học về Combination

**Combination = "Conditional Application", KHÔNG phải "Weighted Average"**

Sai:
```
Signal_combined = w1 × SMA + w2 × MR + w3 × RSI  ← democratic voting
```

Đúng:
```
IF regime == "uptrend":
    apply SMA + RSI(LONG only)     ← meritocratic routing
ELIF regime == "downtrend":
    apply RSI(SHORT only)          ← meritocratic routing
```

Combination effective cần:
1. **Signals INDEPENDENT** (không phải variants của cùng logic)
2. **Regime Detection** để chọn signal đúng context
3. **Verify effective breadth** (correlation matrix)

---

## 7. Side Architectural Decisions

### 7.1 Refactor structure `results/backtest/`

Sprint 2.5 tạo nhiều output parquet files. Sau Sprint 2.5b, `results/backtest/` chứa:
```
ORCL_sma_20_50.parquet
ORCL_meanrev_z_1.5_0.5.parquet
ORCL_rsi_14.parquet
ORCL_naive_combination.parquet
ORCL_regime_aware_v1.parquet
ORCL_regime_aware_v2.parquet
```

**Consideration cho tương lai:** Module 3 có thể cần naming convention robust hơn (ví dụ include timestamp) khi backtest nhiều tickers.

### 7.2 Module organization

Sprint 2.5 tạo 2 modules mới:
- `src/features/naive_combination.py` — chứa naive methods (mark là "educational")
- `src/features/regime_aware_combination.py` — proper approach

**Decision:** Giữ 2 modules riêng để dễ so sánh, thay vì merge vào 1 file. Naive kept for future reference (khi teach người khác).

---

## 8. Deferred Decisions cho Module 3+

**Từ Sprint 2.5a:**
- Multi-asset combination (correlation giữa các tickers) — deferred Module 4
- Fundamental data as independent signal (earnings surprises, valuation) — deferred Module 4
- ML-based ensemble (random forest, XGBoost) — deferred Module 4

**Từ Sprint 2.5b:**
- Position Sizing based on regime confidence — deferred Sprint 3.4
- Multiple regime detection methods (HMM, structural break) — deferred Module 4
- Dynamic threshold based on volatility regime — deferred Module 4
- Test trên bear market data để verify regime-aware value — deferred Module 3.6 (walk-forward)

---

## 9. Signature Insight của Sprint 2.5

Ẩn dụ Architect đóng góp:

> *"Regime-aware là chân phanh, không phải chân ga. Trong uptrend chân ga cho ta thấy sức mạnh nhưng nếu ở downtrend thì chân phanh sẽ phát huy tác dụng nhiều hơn. Không nên cực đoan hoá quá 1 cái gì — chắt chiu những gì có thể đem lại lợi nhuận."*

Đây là summary triết lý Sprint 2.5:
- **Nature of combination:** context-aware, không phải democratic
- **Nature of filter:** flexible (V2), không cực đoan (V1)
- **Nature of risk management:** protective, không chết cứng

---

## 10. Chuẩn bị cho ADR-002 (Module 2 Summary)

Sprint 2.5 đóng góp cho ADR-002:

**Về mặt performance:**
- 6 strategies được test đầy đủ trên ORCL
- Ranking hoàn chỉnh với net returns
- Confirmation: không strategy nào thắng Buy & Hold trong strong uptrend

**Về mặt kiến trúc:**
- Establish pattern "regime filter" cho Module 3+
- Show pathway từ naive → sophisticated combination
- Set stage cho Position Sizing (Module 3.4) — regime confidence → position size

**Về mặt học vấn:**
- 4 meta-lessons về combination (từ Sprint 2.5a)
- 4 bài học về regime-aware design (từ Sprint 2.5b)
- Triết lý "chân phanh vs chân ga" — có thể áp dụng cho toàn ngành

---

**Kết luận:** Sprint 2.5 là Sprint QUAN TRỌNG NHẤT Module 2 về mặt triết lý, dù performance backtest không phải tốt nhất. Bài học "combination = conditional application" là foundation cho mọi advanced strategies về sau.
