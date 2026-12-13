# ADR-2.4: RSI (Wilder) — Mean Reversion on Momentum

**Date:** [Sprint 2.4 completion] (refined 2026-07-20)
**Status:** Accepted (Professional Grade — first in project)
**Sprint:** 2.4 (Module 2 — Alpha Generation)
**Author:** Huy Bùi (System Architect)

---

## 1. Mục tiêu Module

Sprint 2.4 giới thiệu **paradigm shift** trong Module 2:

Không phải "chiến lược mới" — mà là **cùng triết lý Mean Reversion, áp dụng lên INPUT khác** (momentum thay vì price).

Đồng thời:
- **Sprint đầu tiên đạt "Professional grade"** — áp dụng 5 Professional methods
- **Reference validation:** RSI implementation match TA-Lib 0.0000 diff (perfect match)
- **Cross-verification:** So với TradingView RSI (diff 0.13, well within tolerance)

**Insight cốt lõi (từ Theory Sprint 2.4):**

RSI KHÔNG phải "hybrid của Momentum và Mean Reversion" như intuition ban đầu. RSI là **Mean Reversion applied on Momentum**:

```
Sprint 2.3 (Z-score MR):   Mean Reversion trên GIÁ
Sprint 2.4 (RSI):          Mean Reversion trên MOMENTUM (gain/loss)
```

Cùng triết lý, KHÁC input transformation.

---

## 2. Thiết kế đã chọn

### 2.1 Specs cuối cùng

| Aspect | Value | Rationale |
|---|---|---|
| Lookback N | 14 | Wilder original (1978), industry standard |
| Smoothing | **SMMA (Wilder's)** | Match reference, NOT SMA |
| Entry threshold | LONG at 30, SHORT at 70 | Wilder original |
| Exit threshold | LONG exit at 40, SHORT exit at 60 | **Asymmetric — Architect's choice** |
| Strategy direction | Long-Short | Consistent với Sprint 2.3 |
| Signal logic | Strict Stateful (Cách A) | Consistent với Sprint 2.3 |
| Anti look-ahead | `signal.shift(1) × return` | Nhất quán với Sprint 2.2, 2.3 |
| Reference validation | TA-Lib (tolerance 0.5) | Method 1 (Professional) |

### 2.2 Công thức đầy đủ (Wilder 1978)

```
Step 1: ΔP(t) = P_t - P_{t-1}

Step 2: Gain(t) = max(ΔP, 0)   ← ngày tăng, magnitude
        Loss(t) = max(-ΔP, 0)  ← ngày giảm, magnitude (dương)

Step 3: AvgGain = SMMA(Gain, N=14)   ← Wilder's smoothing
        AvgLoss = SMMA(Loss, N=14)

Step 4: RS = AvgGain / AvgLoss

Step 5: RSI = 100 - 100/(1 + RS)
```

**SMMA (Wilder's Smoothed Moving Average):**
```
SMMA(t) = (1/N) × X_t + ((N-1)/N) × SMMA(t-1)
```
Equivalent to EMA với α = 1/N (KHÔNG phải 2/(N+1) như standard EMA).

Initial value convention: SMA của N điểm đầu tiên làm seed, rồi apply recursive SMMA formula.

### 2.3 State Machine với Asymmetric Exit

**Điểm khác biệt so với Sprint 2.3:**

Sprint 2.3: Entry ±1.5, Exit ±0.5 (đối xứng around 0)
Sprint 2.4: Entry 30/70, Exit **40/60** (asymmetric — không phải 50)

**Ẩn dụ:**
- Exit tại 50 (Wilder default) = middle-of-scale, có thể gây whipsaw quanh trung điểm
- Exit tại 40 cho LONG, 60 cho SHORT = **thoát TRƯỚC KHI chạm middle** → tránh whipsaw

**State Machine:**
```
FLAT + RSI < 30 → LONG
FLAT + RSI > 70 → SHORT
LONG + RSI ≥ 40 → FLAT (exit long)
SHORT + RSI ≤ 60 → FLAT (exit short)

Middle zone (40-60) → hysteresis (giữ vị thế cũ)
```

---

## 3. Lý do lựa chọn

### 3.1 Vì sao SMMA (Wilder's), không SMA?

**Đây là quyết định Professional-grade quan trọng nhất Sprint 2.4.**

**Architect quyết định:** *"Tôi định vị dự án là professional Quant system"*

Ngụ ý: Mỗi indicator implement theo **đúng convention gốc**. RSI của Wilder = SMMA, KHÔNG PHẢI SMA.

**Sự khác biệt (đã đo được):**
- SMA implementation: có thể lệch TA-Lib 2-5 điểm
- SMMA implementation: match TA-Lib 0.0000 diff (perfect)

**Cost of Professional:**
- Code phức tạp hơn (recursive formula, initial value handling)
- Thêm ~2 giờ implementation time
- Cần understand deeper (weight decay, initial seed convention)

**Value of Professional:**
- Có thể compare với industry references (TradingView, TA-Lib, paper Wilder)
- Portfolio credibility: recruiter thấy "SMMA correctly implemented" biết Architect nghiêm túc
- Foundation cho các Wilder indicators khác (ATR, ADX)

### 3.2 Vì sao Entry 30/70 (Wilder original)?

**Wilder tested trên commodities futures những năm 1970s** (cotton, sugar, soybean, gold).

Ông thử N = 5, 7, 9, 14, 21, 28 → N = 14 cho kết quả tốt nhất trên data của Wilder.

**Ghi rõ vào ADR:** N=14 là legacy convention từ Wilder 1978 trên commodities futures. KHÔNG có bằng chứng đây là optimal cho US equities daily 2020s.

**Modern research** suggests N=9 hoặc N=21 có thể tốt hơn cho US equities. Nhưng Sprint 2.4 giữ N=14 vì:
1. Industry standard (compare với TradingView, TA-Lib)
2. Reference validation clear
3. Deferred parameter optimization đến Sprint 3.6 walk-forward

### 3.3 Vì sao Asymmetric Exit (40/60), không phải symmetric 50?

Đây là **quyết định của Architect** ở BƯỚC 2 (SPECS).

**Wilder recommendation:** Exit tại 50 (middle-of-scale, "balanced").

**Architect challenge:** RSI dao động quanh 50 rất thường xuyên → mỗi lần cross tạo whipsaw → phí giao dịch cao.

**Giải pháp Architect chọn — Asymmetric Exit:**
- Long entry 30 → Long exit 40 (thoát khi rebound nhẹ)
- Short entry 70 → Short exit 60 (thoát khi decline nhẹ)

**Lý do:**
- Tránh vùng nhiễu quanh 50
- Thoát sớm hơn = ít gain nhưng ít whipsaw hơn
- Consistent với triết lý "chắt chiu opportunities"

**Verified bằng backtest:** 58 trades vs ~100+ trades nếu exit tại 50 (giảm ~40% whipsaw).

### 3.4 Vì sao Long-Short + Stateful (consistent với Sprint 2.3)?

Nhất quán quan trọng:
- Cả Z-score MR và RSI đều là Mean Reversion nature
- Nếu Sprint 2.3 Long-Short thì Sprint 2.4 cũng Long-Short (comparable results)
- Consistent state machine pattern giảm cognitive load

---

## 4. Trade-off & những gì bị loại bỏ

### Đã loại bỏ:

**SMA smoothing:**
- Lý do: Không match reference (TA-Lib, TradingView)
- Cost: ~2 giờ extra implementation, nhưng đúng chuẩn

**N = 9 hoặc 21 (alternative lookbacks):**
- Lý do: N=14 là industry standard, cần để compare với external references
- **Migration trigger:** Sprint 3.6 walk-forward analysis với parameter grid

**Exit tại 50 (Wilder default):**
- Lý do: Whipsaw quanh middle-of-scale
- **Chọn asymmetric 40/60** — Architect's insight

**Long-only (như Sprint 2.2):**
- Lý do: RSI naturally symmetric (overbought = SHORT, oversold = LONG)
- Chỉ Long-only = mất 50% cơ hội của RSI

### Chấp nhận trade-offs:

**Complexity của SMMA implementation:**
- For-loop recursive thay vì vectorized
- Chấp nhận vì Professional grade
- Có thể optimize bằng numpy nếu cần (deferred)

**N=14 crowded parameter:**
- Nhiều người dùng → market đã price-in
- Edge decay từ mass adoption
- Ghi rõ trong ADR: "known limitation"

**Wilder tested commodities, không phải equities:**
- Parameter có thể suboptimal cho US equities daily 2020s
- Deferred verification đến Sprint 3.6

---

## 5. Verification & Insights

### 5.1 5 Professional Methods Applied

**Sprint đầu tiên trong project áp dụng đủ 5 methods:**

| Method | Trạng thái | Kết quả |
|---|---|---|
| 1. TA-Lib Reference Validation | ✅ | **0.0000 diff** trên random walk 500 ngày + 1243 ngày ORCL |
| 2. Read Original Paper (Wilder Ch. 6) | ✅ | Tóm tắt insights (failure swing, divergence) |
| 3. Cross-verify TradingView | ✅ | Diff 0.13 (RSI = 87.95 vs TradingView 87.82) |
| 4. Edge case tests | ✅ | 6/6 pass (all gains, all losses, constant, burn-in, balanced, bounded) |
| 5. Future-self documentation | ✅ | Full docstring với REFERENCE, ASSUMPTIONS, EDGE CASES, LIMITATIONS |

**Kết quả TA-Lib validation "PERFECT MATCH 0.0000 diff on 1243 days" là achievement quan trọng nhất Sprint 2.4** — chứng minh implementation đúng chuẩn Wilder original.

### 5.2 Live test ORCL 2020-2024

**Backtest results:**
- Return: +38.84% gross → +33.04% net (58 trades × 0.1%)
- Days LONG: 45 (3.6%)
- Days SHORT: 250 (19.9%) ← **SHORT/LONG = 5.56× (uptrend bias EXTREME)**
- Days FLAT: 948 (75.4%) ← **75% thời gian đứng ngoài**
- Days NaN (burn-in): 14 (1.1%)

**Key comparison:**
- Sprint 2.3 (Z-score MR): -27.59% net
- Sprint 2.4 (RSI): **+33.04% net**
- **Improvement: +60.63% (from same "Mean Reversion" philosophy!)**

Đây là **bằng chứng thực nghiệm** cho concept **"Input Transformation = Signal Innovation"**.

### 5.3 Cross-verification với TradingView

**Screenshot verification:**
- Date: 2023-06-15 (peak RSI period)
- Backtest output: RSI = 87.95, signal = -1 (SHORT)
- TradingView output: RSI = 87.82
- **Diff: 0.13 << tolerance 0.5** ✅

Confirm implementation đúng chuẩn industry.

### 5.4 Top Extreme RSI Values

**Top 3 highest RSI (overbought triggers):**
```
2023-06-15: close=122.16, rsi=87.95, signal=-1
2024-03-12: close=124.48, rsi=85.75
2024-09-10: close=153.07, rsi=84.37
```

**Insight:** Cả 3 events top rơi vào **2023-2024** — thời kỳ ORCL AI hype. RSI catch được các đợt rally cực đoan mà Z-score MR MISS.

---

## 6. Bài học rút ra

### 6.1 Bài học Financial

**Bài học 1: Input Transformation = Signal Innovation (BỔ SUNG QUAN TRỌNG)**

Đây là **insight lớn nhất Sprint 2.4** mà tôi muốn Architect internalize:

**Sai lầm phổ biến:** *"Muốn strategy tốt hơn = combine nhiều signals + tune parameters"*

**Sự thật:** *"Strategy tốt hơn thường đến từ TRANSFORMING INPUT thông minh hơn, không phải combining signals nhiều hơn."*

**Bằng chứng:**
- Sprint 2.3 (Z-score trên **PRICE**): -27.59%
- Sprint 2.4 (RSI trên **MOMENTUM** = Δprice): +33.04%
- Cùng triết lý MR, chỉ khác **INPUT TRANSFORMATION** → return khác 60%!

**Ứng dụng vượt Module 2:**
- Renaissance Technologies không có "100 signals". Họ có **input transformations thông minh** (mean-reverting residuals, factor-adjusted returns, cross-asset spreads).
- Khi Architect stuck với chiến lược → hỏi *"Input transformation nào có thể thử?"* trước khi hỏi *"Combine với signal nào?"*

**Bài học 2: SMMA Memory ≠ "Làm mượt" đơn thuần**

SMMA memory = **weight decay theo cấp số nhân**:
- Weight event hôm nay: 1/N ≈ 7% (với N=14)
- Weight event 30 ngày trước: ~1%
- Weight event 100 ngày trước: ~0.05% (nhỏ nhưng KHÔNG = 0)

**Insight từ Architect ẩn dụ nhảy cao:**
> *"Bạn phải thực hiện được nhiều lần thì tôi mới tin là bạn đã thay đổi"*

Đây là **spirit của SMMA** — cần MANY OBSERVATIONS liên tiếp cùng hướng mới thay đổi belief. Chống lại over-reaction với 1 event bất thường.

**Hệ quả kỹ thuật:**
- RSI với SMMA: RSI cao trong uptrend nghĩa là "sustained rally", không chỉ "1 ngày tăng"
- SMMA capture "sức mạnh tương đối kéo dài", không phải "momentum tức thời"

**Bài học 3: FLAT-heavy strategy có thể là feature, không phải bug**

RSI FLAT 75.4% thời gian trên ORCL. Ban đầu nghĩ đây là "strategy không active".

**Sự thật:** RSI **CHỌN LỌC KỸ** — chỉ trade khi có extreme moves. Trong strong uptrend ORCL, hiếm có extreme oversold → hiếm có LONG signals.

**Insight:** *"Không trade cũng là một loại quyết định."* RSI trade ít nhưng chọn đúng → return +33% với ít trades.

**Bài học 4: RSI có 3 blind spots (từ Wilder original)**

Đọc Wilder Chapter 6 gốc, ông đã cảnh báo:
1. **RSI > 70 ≠ guaranteed reversal** — false signal trong strong trends
2. **N=14 là empirical**, không phải theoretical optimal
3. **Failure Swing và Divergence** là patterns mạnh hơn simple threshold — nhưng 90% tutorial bỏ qua

Wilder tự nói: *"RSI is not a holy grail. It is a tool that must be used in conjunction with experience, common sense, and other indicators."*

### 6.2 Bài học Technical

**Bài học 5: Reference Validation là bước SỐNG CÒN cho Professional grade**

Trước Sprint 2.4, cả 3 sprints (2.1, 2.2, 2.3) đều "code chạy được là OK". Sprint 2.4 là lần đầu tiên áp dụng RIGOROUS validation:

- **Random walk 500 days: 0.0000 diff** — implementation logic đúng
- **ORCL 1243 days: 0.0000 diff** — không có edge case bug
- **6 edge case tests pass** — robust cho corner cases
- **TradingView cross-check: diff 0.13** — visual match

**Đây là "gate" quan trọng:** Trước Sprint 2.4, chỉ có "self-test" (chạy demo → OK). Sau Sprint 2.4, có **external reference** (TA-Lib, TradingView) để verify.

**Rule cho tương lai:** Mọi indicator từ Sprint 2.4 trở đi PHẢI có reference validation trước khi commit.

**Bài học 6: SMMA implementation gotchas**

SMMA khác EMA thông thường ở 3 điểm:
1. **α = 1/N** (không phải 2/(N+1))
2. **Initial value:** SMA của N điểm đầu, KHÔNG PHẢI EMA từ điểm đầu
3. **Recursive formula** — cần for-loop hoặc pandas ewm với đúng parameters

**Nếu Architect chỉ dùng `pandas.ewm(span=14).mean()`** → sai (đó là standard EMA, không phải SMMA).

**Đúng cách:** `pandas.ewm(alpha=1/14, adjust=False).mean()` với initial value handling.

**Bài học 7: Edge case matters cho bounded oscillators**

RSI có 3 mốc đặc biệt: 0, 50, 100.

- **RSI = 0:** AvgGain = 0 → chia 0 → cần handle
- **RSI = 100:** AvgLoss = 0 → RS = ∞ → cần handle
- **RSI = 50:** AvgGain = AvgLoss = 0 → 0/0 = NaN → cần convention (chọn 50)

Nếu không xử lý → code crash hoặc trả NaN silently. Test edge cases là BẮT BUỘC cho bounded indicators.

### 6.3 Bài học Meta

**Bài học 8: Đọc paper gốc quan trọng hơn đọc summary**

Wilder Chapter 6 (25 trang) chứa **insights mà 90% tutorial bỏ qua**:
- Failure Swing (Wilder gọi là "strongest signal RSI can give")
- Divergence với warning "chỉ là hint, không đảm bảo"
- Suggestion "test parameters cho market của bạn"

Đọc gốc = hiểu **spirit** của indicator, không chỉ formula. Applies cho tất cả indicators sau này (ATR, ADX, MACD).

**Bài học 9: Professional-grade ≠ Perfect strategy**

Professional-grade nghĩa là:
- Implementation đúng chuẩn reference
- Documentation đầy đủ
- Tests robust
- Cross-verified

KHÔNG có nghĩa "chiến lược thắng thị trường".

**Bằng chứng:** RSI Sprint 2.4 professional-grade nhưng vẫn thua Buy & Hold (+33% vs +234%).

Professional-grade là **necessary but not sufficient** cho winning strategy. Còn cần: right regime, right position sizing, right risk management.

---

## 7. Side Architectural Decisions

### 7.1 Test suite structure

Sprint 2.4 tạo folder `tests/`:
```
tests/
    __init__.py
    test_rsi.py     ← 6 edge cases + 2 TA-Lib validation tests
```

**Migration:** Tất cả indicators Module 2+ sẽ có test file tương ứng. Đây là template cho professional codebase.

### 7.2 Lazy import cho optional dependencies

`test_rsi.py` import TA-Lib lazy:
```python
try:
    import talib
except ImportError:
    pytest.skip("TA-Lib not installed")
```

**Lý do:** Test file có thể chạy được kể cả khi TA-Lib chưa cài (skip test thay vì fail import). Đây là pattern robust cho library code.

### 7.3 Docstring template Professional

Sprint 2.4 establish docstring template với 5 sections:
```
REFERENCE       — Wilder 1978, TA-Lib compliance
ASSUMPTIONS     — Input types, smoothing method
VERIFIED EDGE CASES — Empirical validation
KNOWN LIMITATIONS — Honest disclosure
FUTURE EXPLORATION — Roadmap
```

**Migration:** Template này áp dụng cho tất cả modules Module 2+.

---

## 8. Deferred Decisions cho Module 3+

**Parameter optimization:**
- N=14 crowded → có edge decay
- **Migration trigger:** Sprint 3.6 walk-forward với N ∈ {7, 9, 14, 21, 28}
- Có thể phát hiện N khác optimal cho US equities daily

**Advanced RSI features (từ Wilder original):**
- **Failure Swing detection** → Module 4 (nếu cần)
- **Divergence detection** → Module 4 (khó implement chính xác)
- **Multi-timeframe RSI** → Module 4

**Regime-aware RSI:**
- Sprint 2.5b sẽ handle regime filter cho RSI
- Có thể có "dynamic thresholds" (85/15 in strong trends)

**RSI variants:**
- Cutler's RSI (dùng SMA thay SMMA) — less common
- Stochastic RSI (RSI của RSI) — deferred nếu cần

---

## 9. Câu hỏi nền tảng (BỔ SUNG QUAN TRỌNG)

### 9.1 RSI thuộc loại strategy nào?

**Sai lầm phổ biến của Architect (ban đầu):** *"RSI là kết hợp Momentum và Mean Reversion"*

**Sự thật:** RSI là **Mean Reversion 100%**, chỉ khác Sprint 2.3 ở INPUT.

**Explicit statement:**
```
Momentum strategies:      Follow the trend (SMA Crossover)
Mean Reversion on Price:  Fade extremes in price (Z-score)
Mean Reversion on Momentum: Fade extremes in momentum (RSI) ← Sprint 2.4
```

Cùng "Mean Reversion family", input transformation khác nhau.

### 9.2 Vì sao SMMA cho reference-grade RSI?

**Nếu chỉ mục tiêu là "return cao"**, dùng SMA cũng OK. Về mặt số, khác biệt < 1 unit.

**Nhưng nếu mục tiêu là "Professional System"** (Architect's choice):
- SMMA = Wilder original = TA-Lib compliance
- Có thể so với external references (TradingView, industry papers)
- Portfolio credibility

**Trade-off:** ~2 giờ extra implementation cho SMMA. Đáng giá cho Professional positioning.

---

## 10. Signature Insight của Sprint 2.4

> *"RSI dạy tôi rằng: strategy tốt hơn không đến từ 'thêm signal', mà đến từ 'transform input thông minh hơn'. Cùng triết lý Mean Reversion, chỉ thay input từ price sang momentum → return khác 60%. Đây là paradigm shift lớn nhất Module 2 — và là kim chỉ nam cho mọi strategy nâng cao sau này."*

**3 Concepts nền tảng Sprint 2.4 tạo ra:**
1. **Input Transformation Principle** — key insight cho advanced strategies
2. **SMMA Memory (weight decay)** — pattern cho Wilder indicators (ATR, ADX)
3. **Professional Validation Framework** — 5 methods template cho toàn dự án

---

**Kết luận:** Sprint 2.4 là **Sprint đầu tiên Professional grade** của dự án. Achievement lớn nhất KHÔNG PHẢI return +33% — mà là **0.0000 diff match TA-Lib trên 1243 days ORCL**. Đây là bằng chứng Architect có thể implement indicators đúng chuẩn industry — kỹ năng transferable cho toàn sự nghiệp Quant.
