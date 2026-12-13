# ADR-2.3: Mean Reversion Z-Score — Strategy Foundations

**Date:** [Sprint 2.3 completion] (refined 2026-07-20)
**Status:** Accepted (with deferred decisions for Module 3)
**Sprint:** 2.3 (Module 2 — Alpha Generation)
**Author:** Huy Bùi (System Architect)

---

## 1. Mục tiêu Module

Sprint 2.3 tạo "cặp đối thủ triết học" của Momentum: **Mean Reversion**.

Đồng thời giới thiệu 3 pattern kỹ thuật MỚI chưa có ở Sprint 2.2:
1. **Long-Short signal** (đối xứng) — không chỉ LONG như SMA
2. **Stateful logic với hysteresis** (entry ≠ exit threshold) — điểm khác biệt cốt lõi
3. **Z-score normalization** — chuẩn hóa thống kê

Cả 3 patterns sẽ tái sử dụng ở Sprint 2.4 (RSI) và Module 3.

**Bối cảnh Behavioral Finance:**

Mean Reversion được nghiên cứu bởi De Bondt & Thaler (1985) — loser cực đoan trong 36 tháng có xu hướng phục hồi trong 36 tháng tiếp theo. Đây là bằng chứng cho **overreaction hypothesis**.

**4 cơ chế Mean Reversion:**
1. **Overreaction to News:** Panic → giá rơi sâu hơn fundamentals
2. **Forced Selling / Liquidation:** Margin call → bán bất kể giá
3. **Statistical Arbitrage:** Arbitrageurs "san phẳng" các lệch chuẩn tạm thời
4. **Bid-Ask Bounce:** Nhiễu vi mô (artifact đo lường)

**Insight lớn nhất từ Theory Sprint 2.3:** Momentum và Mean Reversion đều đúng, **nhưng trên thang thời gian khác nhau**:
- Ngắn hạn (1-7 ngày): Mean Reversion
- Trung hạn (1-12 tháng): Momentum
- Dài hạn (3-5 năm): Mean Reversion

---

## 2. Thiết kế đã chọn

### 2.1 Specs cuối cùng

| Aspect | Value | Rationale |
|---|---|---|
| Z-score base | `close` (Option A) | Đơn giản, convention nhập môn |
| Lookback | 20 | Bollinger Bands convention (~1 tháng) |
| Entry threshold | ±1.5 | Nhiều signal hơn ±2.0 để học |
| Exit threshold | ±0.5 | Thoát sớm hơn 0.0 để giảm chờ |
| Strategy direction | Long-Short | Đối xứng của Mean Reversion |
| Signal logic | Stateful (Cách A) | Giữ vị thế đến khi Z chạm exit |
| Edge case: STD ≈ 0 | Z = NaN → giữ vị thế cũ | Không fill 0 |
| Volume filter | Soft mask | Không sinh signal khi volume = 0 |
| Anti look-ahead | signal.shift(1) × return | Nhất quán với Sprint 2.2 |

### 2.2 State Machine (3 trạng thái với Hysteresis)

Điểm KHÁC BIỆT CỐT LÕI so với Sprint 2.2 (chỉ 2 trạng thái):

```
FLAT + Z < -entry → LONG
FLAT + Z > +entry → SHORT
LONG + |Z| < exit → FLAT
SHORT + |Z| < exit → FLAT

Middle zone (exit < |Z| < entry) → HOLD current position
```

**Hysteresis logic:** Vùng (0.5, 1.5) là "hold zone" — không có action mới. Đây là design pattern quan trọng để:
- Tránh whipsaw quanh threshold
- Cho reversion đủ thời gian hoàn thành
- Phân biệt với "flip flop" strategy (đổi vị thế liên tục)

### 2.3 Edge Case Handling (quan trọng)

**STD < epsilon → Z = NaN → giữ vị thế cũ**

Đã tranh luận kỹ ở BƯỚC 3 Challenge với Architect. Kết luận:
- **STD ≈ 0 KHÔNG có nghĩa "giá không bất thường"** (điều Architect ban đầu nghĩ)
- STD ≈ 0 nghĩa là **"thiếu thông tin về biến động"** (halt, illiquid stock, holiday gaps)
- Fill Z = 0 sẽ tạo false signal "everything normal" → nguy hiểm
- **NaN** = "unknown" = signal cho state machine "giữ nguyên vị thế cũ" ✅

---

## 3. Lý do lựa chọn

### 3.1 Vì sao Option A (Z-score trên close), không Option B (log returns)?

**Đây là quyết định khó nhất Sprint 2.3.**

**Option A — Z-score trên close (chọn):**
- Ưu: Đơn giản, kinh điển, dễ visualize
- Ưu: Consistent với 99% tutorial Mean Reversion
- Nhược: Giá non-stationary → giả định "local stationarity" trong rolling window
- Nhược: Có bias cố hữu về mặt thống kê

**Option B — Z-score trên log returns:**
- Ưu: Đúng về mặt thống kê (returns stationary)
- Ưu: Align với academic papers (Lopez de Prado dùng cách này)
- Nhược: Khó trực quan hóa hơn
- Nhược: Chiến lược thực sự thành "fade abnormal moves", không phải "buy low sell high"

**Lý do chọn Option A:**
1. Ta đang HỌC cơ bản — cần vocabulary chung với 99% tài liệu
2. Limitation của Option A chính là **bài học cần trải qua** (tại sao MR thua trong trending)
3. Option B sẽ xuất hiện tự nhiên ở Sprint 2.5 khi cần kết hợp signals
4. **Architect có triết lý học đúng:** *"nắm cơ bản trước, chuyên nghiệp sau"*

### 3.2 Vì sao Entry ±1.5, Exit ±0.5 (không phải ±2 và 0)?

**Kinh điển của Bollinger Bands:** Entry ±2, Exit 0.

**Chọn ±1.5, ±0.5:**
- Nhiều signals hơn → nhiều bài học hơn
- Exit 0.5 tránh chờ quá lâu (đến 0)
- Vẫn giữ hysteresis (gap giữa entry và exit)

**Trade-off chấp nhận:** Whipsaw nhiều hơn (số trade cao hơn = phí cao hơn). Đây là trade-off có ý thức.

### 3.3 Vì sao Long-Short (thay đổi từ Sprint 2.2 Long-only)?

**Mean Reversion vốn ĐỐI XỨNG:**
- Khi Z > entry → giá quá cao → SHORT (kỳ vọng giảm)
- Khi Z < -entry → giá quá thấp → LONG (kỳ vọng tăng)

**Nếu chỉ Long-only trong Mean Reversion = mất 50% cơ hội** (bỏ qua toàn bộ SHORT signals).

Chấp nhận rủi ro:
- Short squeeze trên 1 cổ phiếu (chưa có infrastructure hedge)
- Backtest chưa tính borrow cost + dividend liability

**Deferred:** Sprint 3.3 (Transaction Costs) sẽ add realistic short handling.

### 3.4 Vì sao Stateful (Cách A), không Stateless (Cách B)?

**Cách A — Stateful:** Một khi vào SHORT ở Z=1.8, giữ SHORT đến khi Z < 0.5.

**Cách B — Stateless:** Mỗi ngày recompute từ đầu. Ngày 2 Z=1.2 → không qua threshold → FLAT (thoát ngay).

**Chọn Cách A vì:**
1. **Đúng tinh thần Mean Reversion:** Chờ "reversion" hoàn tất, không thoát ngay khi Z giảm nhẹ
2. **Ít trades hơn:** Cách B sẽ tạo whipsaw cực khủng
3. **Consistent với industry:** Bollinger Bands strategy đều dùng stateful
4. **Setup cho vectorized backtest:** State-based compatible với `signal.shift(1) × return`

**Trade-off:** Implement phức tạp hơn (cần for-loop hoặc state tracking). Chấp nhận vì đây là **đúng logic của strategy**.

### 3.5 Vì sao STD < ε → NaN (giữ vị thế cũ), không fill 0?

**Đây là challenge quan trọng từ Sprint 2.3 Bước 3.**

Ban đầu Architect đề xuất: *"STD ≈ 0 → Z = 0 (bằng thủ thuật max(STD, ε))"*.

**Lý do bác bỏ và chọn NaN:**

Trong statistics và financial logic:
- **Z = 0 có nghĩa:** "Giá hôm nay rất bình thường, không có gì đặc biệt" ← thông tin xác nhận bình thường
- **Z = NaN có nghĩa:** "Tôi không có đủ thông tin để đánh giá" ← thiếu thông tin

**Hai câu này khác nhau HOÀN TOÀN.**

Khi STD ≈ 0 xảy ra (halt, illiquid stock, holidays):
- Không phải "giá bình thường" — có thể là "giá không phản ánh thị trường thực"
- Bịa Z=0 → sinh false signal → strategy vào lệnh sai
- Trả NaN → state machine giữ nguyên vị thế cũ → an toàn

**Trong statistics, "thiếu thông tin" được biểu diễn bằng NaN, không phải 0.**

Đây là insight lớn: **Bịa data để "avoid crash" nguy hiểm hơn crash.**

---

## 4. Trade-off & những gì bị loại bỏ

### Đã loại bỏ:

**Option B (Z-score trên log returns):**
- Lý do: Nhập môn cần cơ bản trước
- **Migration trigger:** Sprint 2.5 khi cần combine signals

**Stateless logic:**
- Lý do: Phá hủy tinh thần Mean Reversion
- **Migration trigger:** Không có

**Hard filter (volume = 0 → drop row):**
- Lý do: Mất tính liên tục của chuỗi thời gian
- **Chọn Soft mask thay thế:** Vẫn giữ chuỗi đầy đủ, chỉ không sinh signal ở ngày bất thường

**±2 entry (Bollinger convention):**
- Lý do: Ít signals hơn, ít bài học hơn (mặc dù nhìn kỹ hơn thì +2 tệ hơn trong ORCL — Live test 2 verified)

### Chấp nhận:

**Local stationarity assumption:**
- Giả định giá "tạm thời stationary" trong rolling window 20 ngày
- Không đúng thuần túy, nhưng "đủ tốt" cho educational purpose
- **Bằng chứng ngược:** Fat tail analysis (Section 5.4) chứng minh assumption yếu

**Backtest chưa tính borrow cost:**
- Long-Short backtest sẽ optimistic
- Deferred Sprint 3.3

---

## 5. Verification & Insights

### 5.1 Live test ORCL 2020-2024

**Entry 1.5 / Exit 0.5 (Specs chính):**
- Return: -15.29% gross → -27.59% net (123 trades × 0.1%)
- Days LONG: 297 (23.6%)
- Days SHORT: 439 (34.9%) ← **SHORT nhiều hơn LONG 1.48× (uptrend bias)**
- Days FLAT: 502 (39.9%)
- Days NaN: 19 (1.5%)

**Entry 2.0 / Exit 0.5 (Sensitivity test):**
- Return: -21.37% gross → -29.27% net (79 trades)
- **THUA nhiều hơn Entry 1.5** — counter-intuitive!

**Insight lớn:** Threshold cao hơn KHÔNG tự động "an toàn hơn" — trong trending market, threshold cao gặp toàn regime continuation → adverse selection.

### 5.2 So sánh Regime (từ toy data 500 ngày)

| Regime | Buy & Hold | MR Long-Short | Verdict |
|---|---|---|---|
| **Sideways (250 days)** | -0.53% | +1.41% | ✅ MR thắng trong regime phù hợp |
| **Uptrend (250 days)** | +36.39% | -12.56% | ❌ MR thua thảm ngoài regime |
| Total | +35.67% | -11.33% | Mismatch cost |

**Đây là bằng chứng thực nghiệm nhất về "regime dependency" — MR không sai, chỉ áp dụng sai context.**

### 5.3 Adverse Selection Analysis

**Comparison Entry 1.5 vs Entry 2.0:**
- Entry 1.5: 123 trades, gross -15.29%
- Entry 2.0: 79 trades, gross -21.37%

**Con số nói:** Entry 2.0 có ÍT trades hơn 36% nhưng LỖ nhiều hơn 40% gross.

**Cơ chế Adverse Selection:**
- Threshold càng cao → trigger càng ít → mỗi trigger là "extreme move"
- Trong trending market, "extreme move" thường là **regime continuation**, KHÔNG phải reversion
- Threshold cao → chọn ra đúng những trades TỆ NHẤT

**Bằng chứng cho concept "conservative thresholds" trap** đã thảo luận ở BƯỚC 3 Challenge.

### 5.4 Fat Tail Analysis (BỔ SUNG QUAN TRỌNG)

Chạy `02_03b_visualize_fat_tail.py` trên ORCL:

**Statistical Evidence:**
- Mean log return: +0.000961
- Std log return: 0.020507
- **Skewness: +0.5076** (right-skewed) — events tăng mạnh > events giảm mạnh
- **Excess Kurtosis: +15.20** — FAT TAIL EXTREME (normal = 0, > 1 = có fat tail, > 3 = đáng kể)

**Empirical vs Normal (bằng chứng số):**
| Threshold | Normal prediction | ORCL actual | Ratio |
|---|---|---|---|
| \|Z\| > 3 | 0.27% (3.4 events) | 1.51% (19 events) | 5.6× |
| \|Z\| > 4 | 0.006% (0.1 events) | 1.04% (13 events) | **163×** |
| \|Z\| > 5 | ~0% | 0.72% (9 events) | **12,500×** |

**Interpretation:** Returns của ORCL **có fat tail EXTREME** — events cực đoan xảy ra thường hơn normal distribution dự đoán hàng nghìn lần.

**Hệ quả cho Mean Reversion:**
- Giả định Z-score "distributed như normal" là SAI
- STD tính từ 20 ngày không capture được extreme events
- Backtest MR bị **surprise** bởi tail events không nằm trong assumption

**Bằng chứng cho "Rolling Z-score có blind spot":**

Top 5 ngày Z âm cực đoan (Left tail):
```
2023-12-12: Z=-3.92, log_return=-13.28% ← Earnings miss
2021-09-14: Z=-3.14, log_return=-2.85%
2022-02-17: Z=-2.99
2024-08-05: Z=-2.94
2020-10-28: Z=-2.71
```

**KHÔNG CÓ ngày nào trong tháng 3/2020 (COVID crash).**

**Vì sao?** COVID crash kéo dài 4 tuần → SMA_20 trôi theo → STD tăng vọt → (P - SMA)/STD không cực đoan.

**Insight lớn:** Rolling Z-score detect **cú nhảy đột ngột** (earnings miss, 1 ngày), KHÔNG detect **crash kéo dài** (COVID, regime change).

### 5.5 Mean ≠ Median Analysis (Artifact vs Fat Tail)

Trong initial analysis, tôi nghĩ Mean Z (active) = +0.331 < Median Z (active) = +0.939 chứng tỏ "left fat tail".

**Sau khi đào sâu, insight thực sự:**

Đây là **ARTIFACT của Stateful logic**, KHÔNG phải fat tail:
- Khi LONG (Z âm, n=297): Z rất phân tán (-1.5 đến -3)
- Khi SHORT (Z dương, n=439): Z được **hold** ở vùng thấp (0.5-1.5) nhiều ngày do stateful
- → Median rơi vào vùng SHORT-holding (Z ~0.9) → median dương
- → Mean bị kéo về 0 hơn bởi các ngày LONG cực đoan

**Bài học meta:** Khi đọc statistics, luôn nghĩ *"algorithm nào tạo ra data này?"* trước khi kết luận về nature of the data.

---

## 6. Bài học rút ra

### 6.1 Bài học Financial

**Bài học 1: Regime sensitivity là FEATURE, không phải BUG**

MR thua thảm trong strong uptrend KHÔNG có nghĩa "MR vô dụng". Đây là **tính chất cố hữu** — strategy được design cho sideways/mean-reverting regime.

**Bài học 2: MR Loại 1 (Statistical) vs Loại 2 (Relative Value)**

Sprint 2.3 implement **Loại 1** — statistical MR trên single asset. Loại này **đã chết trong thị trường hiện đại**.

Loại 2 (pairs trading, statistical arbitrage) vẫn hoạt động vì:
- Không giả định "fair value" cố định
- Dùng mối quan hệ giữa nhiều tài sản
- Renaissance Technologies, Two Sigma dùng Loại 2

Bài học: **Cần biết ta đang implement loại nào và limitation của loại đó.**

**Bài học 3: Fat Tail là sự thật thực nghiệm**

Excess Kurtosis = +15.20 trên ORCL — bằng chứng KHÔNG THỂ chối cãi. Mô hình giả định normal distribution sẽ đánh giá **quá thấp** rủi ro:
- Normal dự đoán \|Z\|>4 xảy ra ~1 ngày/45 năm
- ORCL thực tế: 13 ngày/5 năm
- **Off by 100+ times**

Hệ quả: Value-at-Risk (VaR) tính bằng normal assumption sẽ **sai catastrophically**.

**Bài học 4: Rolling Z-score có blind spot với sustained crashes**

Đây là insight mà **tôi cũng học được** từ verification. Rolling indicator detect **shock đột ngột** tốt, KHÔNG detect **regime change từ từ**.

Để detect regime change, cần:
- Fixed-baseline Z-score (so với mean cố định của period trước)
- Structural break tests
- Hidden Markov Models (advanced)

### 6.2 Bài học Technical

**Bài học 5: "Cấm" vs "Khắt khe" (Adverse Selection)**

Threshold cao KHÔNG tự động safer:
- Entry 1.5 → 123 trades, lỗ -15.29% gross
- Entry 2.0 → 79 trades, lỗ **-21.37% gross**

Trong trending market, threshold cao = adverse selection = chọn ra worst trades.

**Bài học 6: Stateful logic với for-loop chấp nhận được**

Không phải mọi logic đều vectorize được. Stateful với 3 trạng thái + hysteresis đòi hỏi for-loop.

Trade-off: Chậm hơn vectorized ~10-100 lần, nhưng ĐÚNG LOGIC. Với 1257 ngày, for-loop chạy < 0.1s → không phải bottleneck.

**Migration trigger cho optimization:** Nếu backtest 10,000 tickers × 5 năm → cần numba/cython.

**Bài học 7: Edge case NaN vs Fill 0**

Trong statistics, NaN và 0 mang ý nghĩa hoàn toàn khác:
- NaN = "unknown, insufficient information"
- 0 = "known to be zero"

Bịa 0 khi không có data → tạo false signal → nguy hiểm hơn crash.

### 6.3 Bài học Meta

**Bài học 8: Algorithm artifacts have to be considered before conclusions**

Mean ≠ Median trong Sprint 2.3 KHÔNG phải fat tail (dù ban đầu tôi nghĩ vậy). Đó là ARTIFACT của Stateful logic. 

**Rule:** Khi đọc statistics từ output của algorithm, luôn cân nhắc "cái gì trong algorithm có thể tạo ra pattern này?" trước khi rút ra kết luận về data.

---

## 7. Side Architectural Decisions

### 7.1 Stateful with for-loop (Not vectorized)

**Trade-off:** Sprint 2.2 (SMA) vectorized 1 dòng. Sprint 2.3 (MR) cần for-loop.

**Lý do:** Hysteresis + state tracking không vectorize được với pandas primitives thông thường. Có thể vectorize với numpy state machines nhưng phức tạp hơn nhiều.

**Documentation:** Ghi rõ trong docstring "for-loop chấp nhận được ở scale hiện tại, migration trigger là 10,000 tickers".

### 7.2 Reference to future exploration

Ghi vào docstring của `mean_reversion.py`:

```python
FUTURE EXPLORATION (from Architect discussion):
- Z-score on log_return (Option B) → Sprint 2.5 or later
- MR Loại 2 (Relative Value / Pairs Trading) → Module 4
- Dynamic threshold based on volatility regime → Module 4
- Regime detection integration → Sprint 2.5b
```

Điều này giúp future Architect (Huy sau 6 tháng) biết roadmap tiếp theo.

---

## 8. Deferred Decisions cho Module 3+

**Realistic backtest:**
- Borrow cost cho SHORT (~2-5%/năm) → Sprint 3.3
- Dividend liability khi short → Sprint 3.3
- Short squeeze risk modeling → Module 3.5

**Advanced MR:**
- Z-score on log returns (Option B) → Sprint 2.5+
- MR Loại 2 (pairs trading) → Module 4
- Cointegration-based MR → Module 4

**Fat tail handling:**
- Robust statistics (median-based Z-score) → Module 3.2
- Extreme Value Theory (EVT) for tail risk → Module 3.2
- Structural break detection → Module 4

---

## 9. Câu hỏi nền tảng (BỔ SUNG QUAN TRỌNG)

### 9.1 Câu hỏi: MR có còn ý nghĩa khi mean di chuyển và có fat tail?

**Câu trả lời tinh chỉnh sau nhiều lần thảo luận:**

> *"MR Loại 1 (statistical MR trên single asset, dùng rolling mean) KHÔNG còn hoạt động hiệu quả trong thị trường hiện đại vì:*
> *(a) Mean tự nó di chuyển trong trending market — không có 'fair value' cố định để quay về*
> *(b) Fat tail: extreme moves thường xuyên hơn dự đoán — strategy không có cơ chế protect*
> *(c) Adverse selection: threshold cao thực sự tệ hơn trong trending market*
>
> *Nhưng MR Loại 2 (relative value, pairs trading, statistical arbitrage) VẪN hoạt động vì:*
> *- Dựa trên mối quan hệ giữa các tài sản (không giả định fair value 1 asset)*
> *- Đây là cách Renaissance Technologies, Two Sigma vận hành."*

Sprint 2.3 implement Loại 1 — đây là **educational stepping stone** để hiểu Loại 2 ở Module 4.

### 9.2 Câu hỏi: Vì sao chấp nhận limitation "local stationarity"?

**Vì có 2 lý do educational:**

1. **Hầu hết Mean Reversion tutorials online dùng cách này** — cần vocabulary chung
2. **Limitation này chính là bài học** — Architect trải qua để hiểu **vì sao MR thua trong trending**

Sprint 2.5 combination sẽ dùng regime filter để mitigate limitation này.

---

## 10. Signature Insight của Sprint 2.3

> *"Mean Reversion là chiến lược ĐÚNG toán học nhưng SAI regime trên ORCL 2020-2024. Đây không phải bug — đây là feature. Học MR = học rằng 'mọi strategy đều có regime của nó, và Fat Tail luôn ẩn nấp trong data thật."*

**3 Concepts nền tảng Sprint 2.3 tạo ra:**
1. **Hysteresis** — pattern cho Long-Short strategies (Sprint 2.4 dùng lại)
2. **Fat Tail awareness** — data thật KHÔNG follow normal distribution
3. **Adverse Selection** — threshold cao ≠ safer

---

**Kết luận:** Sprint 2.3 là Sprint giàu insights nhất Module 2. MR thua trên ORCL, nhưng bài học ẩn (regime dependency, fat tail, adverse selection, algorithm artifacts) sẽ theo Architect suốt sự nghiệp Quant.
