# ADR-2.1: Returns Foundations — The Language of Quant

**Date:** 2026-06-15 (refined 2026-07-20)
**Status:** Accepted
**Sprint:** 2.1 (Module 2 — Alpha Generation)
**Author:** Huy Bùi (System Architect)

---

## 1. Mục tiêu Module

Sprint 2.1 thiết lập **"ngôn ngữ chung"** cho toàn bộ hệ thống Quant — chuyển price (non-stationary, không so sánh được giữa tài sản) thành returns (gần stationary, so sánh được).

Đây là điều kiện toán học BẮT BUỘC để mọi công thức thống kê ở Module 2-3 (mean, std, z-score, Sharpe ratio) có ý nghĩa. Module này cũng định nghĩa **convention dùng simple vs log return** cho toàn pipeline, tránh inconsistency về sau.

**Bối cảnh:** Không phải "tính returns cho có". Đây là quyết định về **nguồn dữ liệu chính** (single source of truth) mà tất cả các module sau sẽ đọc.

---

## 2. Thiết kế đã chọn

### 2.1 Convention lưu trữ

**Dual storage** trong processed parquet:
- `simple_return = (P_t / P_{t-1}) - 1`
- `log_return = ln(P_t / P_{t-1})`

**Placement:** Option B — Lazy Computation
- Module 1 (DataHandler) chỉ xuất OHLCV thuần (5 cột)
- Module 2 (features/returns.py) tính returns khi cần

**Convention per context:**
- Module alpha (Sprint 2.2+) → đọc `log_return`
- Module portfolio (Module 3+) → đọc `simple_return`
- Báo cáo P/L → dùng `simple_return` (nhà đầu tư đọc được)

### 2.2 Anti Look-ahead Bias — CRITICAL DECISION

**`pct_change(fill_method=None)`** được sử dụng để Pandas KHÔNG tự forward-fill NaN.

**Vì sao critical:** Trước Pandas 2.1, `pct_change()` mặc định `fill_method='pad'` — sẽ **tự động điền giá cho ngày missing bằng giá hôm trước**. Điều này tạo look-ahead bias tinh vi:

```
Ví dụ:
2024-01-02  close = 185.0
2024-01-03  close = NaN     ← không có giá (halt/lễ)
2024-01-04  close = 190.0

Với fill_method='pad' (mặc định cũ):
    Return 2024-01-03 = 0% (bịa ra giá 185)
    Return 2024-01-04 = (190-185)/185 = 2.7%

Với fill_method=None (chọn):
    Return 2024-01-03 = NaN (đúng - không có giá thật)
    Return 2024-01-04 = NaN (đúng - không thể tính từ NaN)
```

**Trong Quant, "giả vờ có giá khi không có giá" = nói dối với backtest.** Đây là một dạng look-ahead bias rất tinh vi mà 90% junior quant không nhận ra.

### 2.3 Edge cases policy

- **Giá ≤ 0 (bad tick, suspended):** `prices.where(prices > 0, np.nan)` → tránh `log(0) = -inf`
- **Row đầu tiên:** NaN tự nhiên (không có `P_{t-1}`)
- **Missing data (ngày lễ):** Propagate NaN, không impute
- **Cột không tồn tại:** Raise `KeyError` ngay (fail fast)
- **Index chưa sort:** Raise `ValueError` ngay

### 2.4 Verification method

**ADF test** (Augmented Dickey-Fuller) để verify lý thuyết stationarity.

**Kết quả trên toy data 500 ngày:**
| Series | p-value | Kết luận |
|---|---|---|
| Raw price (close) | 0.8346 | ❌ NON-stationary |
| Simple return | < 0.0001 | ✅ STATIONARY |
| Log return | < 0.0001 | ✅ STATIONARY |

**Đây là bằng chứng thực nghiệm** cho quyết định "dùng returns, không dùng prices" cho tất cả các phân tích thống kê về sau.

---

## 3. Lý do lựa chọn

### 3.1 Vì sao dual storage (cả simple và log)?

**Câu hỏi thực dụng:** Convert giữa 2 loại chỉ tốn 1 dòng code. Vậy sao phải lưu cả 2?

**Trả lời:**
1. **Learning stage:** Nhìn thấy cả 2 cột nằm cạnh nhau giúp Architect verify trực quan — không phải tính nhẩm
2. **Storage cost gần như bằng 0:** Thêm 1 cột float64 trong parquet không đáng kể
3. **Convention rõ ràng hơn:** Alpha code đọc log, portfolio code đọc simple — không ai phải nhớ gọi convert
4. **Reduce cognitive load:** Ít mental overhead khi debug

**Trade-off chấp nhận:** Slight storage overhead. Khi hệ thống mature, có thể chuyển sang compute on-the-fly (deferred).

### 3.2 Vì sao Option B (Lazy Computation)?

**3 options được cân nhắc:**

- **Option A — Tính returns trong Module 1:** Module 1 tự động thêm returns vào processed
- **Option B — Tính khi Module 2 cần (CHỌN):** Module 1 sạch, Module 2 tự gọi
- **Option C — Feature layer riêng:** `data/features/` với returns + SMA + RSI

**Lý do chọn Option B:**

**Vs Option A (loại bỏ):**
- Vi phạm Single Responsibility — Module 1 nhận thêm trách nhiệm tài chính (returns) ngoài scope data engineering
- Sẽ phình to khi có nhiều loại returns (excess return, adjusted return...)
- Ranh giới "data engineering" vs "feature engineering" mờ đi

**Vs Option C (loại bỏ):**
- **YAGNI principle:** Đúng về kiến trúc dài hạn nhưng over-engineered cho quy mô hiện tại (1 ticker, 0 indicators)
- **Evolutionary architecture:** Build Option B bây giờ, migrate lên Option C khi quy mô đòi hỏi
- **Migration trigger cụ thể:** ≥10 tickers hoặc ≥5 features được dùng lặp đi lặp lại, hoặc thời gian tính features > 10 giây

Chi phí duy nhất của Option B: phải nhớ gọi `compute_returns()` trong mỗi script — chấp nhận được ở quy mô hiện tại.

### 3.3 Vì sao chấp nhận NaN thay vì fill?

**Financial principle:** Không bịa dữ liệu. Nếu không có giá thật, thà NaN còn hơn giả.

Fill sẽ:
1. Tạo look-ahead bias tinh vi (như đã giải thích ở 2.2)
2. Làm sai các phép tính thống kê (mean/std bị lệch)
3. Chạy backtest sai mà "trông như đúng" — nguy hiểm hơn crash

---

## 4. Trade-off & những gì bị loại bỏ

### Đã loại bỏ:

**Option A (returns trong Module 1):**
- Lý do: Vi phạm Single Responsibility, Module 1 phình to khi có nhiều loại returns
- Rebuttal cho câu hỏi "đơn giản hơn": Đơn giản ngắn hạn nhưng nợ kỹ thuật dài hạn

**Option C (feature layer riêng):**
- Lý do: Over-engineered cho quy mô hiện tại (YAGNI)
- **Migration trigger cụ thể:** ≥10 tickers HOẶC ≥5 features HOẶC time > 10s

**Fill NaN với forward-fill hoặc interpolate:**
- Lý do: Financial integrity — không bịa dữ liệu
- Rebuttal cho "backtest chạy được": Backtest sai còn nguy hiểm hơn crash

### Chấp nhận trade-off:

- Slight code duplication khi nhiều notebook cùng gọi `compute_returns()`
- Storage overhead lưu cả 2 loại returns (~1 float64 column extra)
- Manual convention "log for alpha, simple for portfolio" — cần discipline

---

## 5. Verification & Insights

### 5.1 ADF Test Results

**Toy data (500 ngày Geometric Brownian Motion):**

| Series | ADF Statistic | p-value | Kết luận |
|---|---|---|---|
| Raw price | -0.7455 | 0.8346 | Non-stationary |
| Simple return | -22.31 | < 0.0001 | Stationary |
| Log return | -22.28 | < 0.0001 | Stationary |

**Đọc kết quả:** ADF càng âm hơn critical value (-2.87 tại 5%), càng có bằng chứng bác bỏ H0 (non-stationary). Raw price ADF = -0.7455 còn xa critical value → không stationary. Returns ADF < -22 → stationary với evidence cực mạnh.

### 5.2 Sai số Simple vs Log

Sample statistics từ 500 ngày:
- Mean simple return: 0.000696
- Mean log return: 0.000588
- Difference: ~15% (Jensen's Inequality)

**Bằng chứng cho Jensen's Inequality:** `E[ln(X)] ≤ ln(E[X])`. Càng nhiều volatility, gap càng lớn.

### 5.3 pct_change(fill_method=None) verification

Test edge case với data có gap:
```
Input: prices = [100, 101, NaN, 105]
Với fill_method='pad':  returns = [NaN, 0.01, 0.00, 0.0396] ← SAI (bịa 0%)
Với fill_method=None:   returns = [NaN, 0.01, NaN, NaN]     ← ĐÚNG
```

Đây là quyết định kỹ thuật **cực kỳ quan trọng** để tránh look-ahead bias trong toàn hệ thống.

---

## 6. Bài học rút ra

### 6.1 Bài học Financial

**Bài học 1: Price ≠ Return — Ngôn ngữ khác nhau**

- Price là "vị trí" (level) — non-stationary, không so sánh được
- Return là "sự thay đổi" (rate of change) — stationary, so sánh được
- Mọi phân tích thống kê PHẢI dùng returns, không dùng prices

**Bài học 2: Simple vs Log — Context matters**

- Simple return: **cộng qua tài sản** (portfolio aggregation) ✅, **nhân qua thời gian** ❌
- Log return: **cộng qua thời gian** (time series analysis) ✅, **không cộng qua tài sản** ❌
- Không có "tốt hơn" — chỉ có "phù hợp với context nào"

**Bài học 3: Jensen's Inequality có ý nghĩa thực tế**

- Mean log return < Mean simple return (khi có volatility)
- Khi báo cáo "average return", phải nói rõ loại nào
- Nhầm lẫn = sai số annualization tích lũy

### 6.2 Bài học Technical

**Bài học 4: `fill_method=None` — Bảo vệ khỏi look-ahead bias**

Pandas mặc định cũ có hành vi "helpful" nhưng nguy hiểm trong Quant. Luôn EXPLICIT set `fill_method=None` để không bị Pandas "tự động sửa" data theo cách sai.

**Bài học 5: Explicit is better than implicit**

Chấp nhận verbosity (như `min_periods=window` khi rolling) để tránh silent bugs. Zen of Python: "In the face of ambiguity, refuse the temptation to guess."

**Bài học 6: Guard clauses at entry point**

Validate input tại điểm vào của function (KeyError, ValueError sớm) → fail fast → dễ debug hơn là NaN propagate xuống downstream.

### 6.3 Bài học Architecture

**Bài học 7: Single Responsibility Principle**

Module 1 = data engineering. Module 2 = feature engineering. Không mix. Refactor này (Option B) đã thực thi ngay ở Sprint 2.1 — set foundation cho toàn dự án.

**Bài học 8: YAGNI + Evolutionary Architecture**

Không xây hạd tầng cho vấn đề chưa tồn tại (Option C). Build đơn giản nhất hoạt động được, refactor khi có concrete trigger. Ghi rõ trigger vào ADR để tương lai biết khi nào migrate.

**Bài học 9: ADR là công cụ ra quyết định cho tương lai**

Không chỉ ghi "chọn cái gì" mà phải ghi:
- Vì sao chọn
- Vì sao loại các option khác
- Trigger để migrate/reconsider
- Evidence (ADF test, sample data)

---

## 7. Side Architectural Decisions

### 7.1 DataHandler refactor to OHLCV-only

**Vấn đề phát hiện:** Ban đầu DataHandler tính `returns`, `sma_20`, `volatility` — vượt quá scope "data engineering".

**Quyết định:** Refactor DataHandler chỉ xuất 5 cột OHLCV thuần. Mọi feature (returns, SMA, indicators) thuộc trách nhiệm Module 2.

**Lý do:** Enforce Single Responsibility. Nếu Module 1 tính features → sẽ có conflict version, hard-coded parameters, khó refactor.

**Migration cost:** 1 refactor commit, xóa ~10 dòng code trong DataHandler.

### 7.2 Column naming convention

**Chuẩn hóa:** `snake_case` chữ thường cho tất cả cột (`close` không phải `Close`, `simple_return` không phải `simpleReturn`).

**Lý do:** Consistency với Pandas/numpy/scikit-learn convention. Tránh KeyError bugs từ inconsistent capitalization.

---

## 8. Deferred Decisions cho Module 3+

**Từ Sprint 2.1:**
- **Compute on-the-fly (single loại returns):** Hiện lưu cả simple + log. Khi mature, có thể lưu 1 loại và compute loại kia. Deferred đến khi có specific pain point.
- **Feature layer riêng (Option C):** Migration trigger: ≥10 tickers hoặc ≥5 features hoặc time > 10s. Chưa đạt, giữ Option B.
- **Excess returns (vs risk-free rate):** Cần khi tính Sharpe. Deferred Sprint 3.2.
- **Adjusted returns (dividend, split):** Yahoo Finance đã tự động adjust. Nếu switch sang API khác, cần revisit.

---

## 9. Signature Insight của Sprint 2.1

> *"Raw price là bản đồ vẽ tọa độ. Returns là bản đồ vẽ hướng đi. Nếu muốn biết 'đang đi đâu', dùng bản đồ tọa độ vô nghĩa — phải dùng bản đồ hướng."*

**Lý do đây là insight cốt lõi:**

Trước Sprint 2.1, Architect nghĩ "giá là data chính". Sau Sprint 2.1, Architect nhận ra "returns mới là data chính". Đây là **paradigm shift** về cách nhìn financial data — foundation cho mọi phân tích thống kê về sau (mean, std, z-score, correlation, Sharpe).

**Ứng dụng:** Khi đọc bất kỳ paper Quant nào, hãy check ngay: *"Author dùng price hay returns?"*. Nếu dùng price cho phân tích thống kê → skeptical ngay.

---

**Kết luận:** Sprint 2.1 nhỏ về code (chỉ ~150 dòng Python) nhưng lớn về architecture. Nó set foundation cho toàn Module 2-4: convention data flow, anti look-ahead bias, và philosophy "prices → returns" transformation.
