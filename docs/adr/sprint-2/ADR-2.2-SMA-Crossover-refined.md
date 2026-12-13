# ADR-2.2: SMA Crossover Momentum — Strategy Foundations

**Date:** [Sprint 2.2 completion] (refined 2026-07-20)
**Status:** Accepted (with deferred decisions for Module 3)
**Sprint:** 2.2 (Module 2 — Alpha Generation)
**Author:** Huy Bùi (System Architect)

---

## 1. Mục tiêu Module

Sprint 2.2 tạo signal **ĐẦU TIÊN** trong toàn bộ hệ thống Quant — một function thuần (price → signal) làm **template cho mọi chiến lược alpha về sau** (Mean Reversion, RSI, Combination).

Đồng thời thiết lập:
- **Pattern anti look-ahead bias** (`signal.shift(1) × return`) — sẽ tái sử dụng cho tất cả các strategies về sau
- **State machine pattern** cho signal generation
- **Backtest baseline** cho comparison với các strategies Module 2 sau

**Bối cảnh Behavioral Finance:** Momentum được nghiên cứu bởi Jegadeesh & Titman (1993) — cho thấy stocks với return tốt trong 3-12 tháng qua có xu hướng tiếp tục outperform. Đây là bằng chứng chống lại Efficient Market Hypothesis thuần túy.

**4 cơ chế tạo Momentum** (từ Theory Sprint 2.2):
1. **Underreaction to News:** Tin lan từ từ → giá tăng dần
2. **Disposition Effect:** Chốt lời sớm → tạo nhịp trong xu hướng
3. **Institutional Herding:** Quỹ lớn bắt buộc mua theo benchmark
4. **FOMO / Social Contagion:** Retail vào cuối chu kỳ

---

## 2. Thiết kế đã chọn

### 2.1 Specs cuối cùng

| Aspect | Value | Rationale |
|---|---|---|
| Lookback windows | SMA_short=20, SMA_long=50 | Convention ngành (~1 tháng vs 2.5 tháng) |
| Signal type | State-based | Compatible với vectorized backtest |
| Strategy direction | Long-only | Giai đoạn học, defer Short đến Module 3 |
| Price source | `close` (giá đóng cửa) | Chuẩn ngành |
| Anti look-ahead | `signal.shift(1) × return` | Pattern chuẩn cho toàn Module 2+ |
| Edge case (SMA equal) | Dùng `>` không `>=` | Đối xứng và nhất quán |
| Burn-in period | NaN (không fill 0) | Nhất quán với Sprint 2.1 |

### 2.2 State Machine

```
Signal(t) = 1  nếu SMA_short(t) > SMA_long(t)
          = 0  nếu SMA_short(t) ≤ SMA_long(t) 
          = NaN nếu SMA chưa đủ data (burn-in)
```

### 2.3 Anti Look-ahead Bias — Pattern chuẩn

```python
# CORRECT
strategy_return = signal.shift(1) * daily_return

# INCORRECT (look-ahead bias)
strategy_return = signal * daily_return
```

**Vì sao pattern này quan trọng:** Signal ngày `t` chỉ biết được sau khi có giá close ngày `t`. Nên chỉ được apply cho giao dịch ngày `t+1`. Đây là **pattern SỐNG CÒN** cho backtest chính xác.

---

## 3. Lý do lựa chọn

### 3.1 Vì sao SMA(20, 50)?

- **20 ngày ≈ 4 tuần giao dịch (~1 tháng):** Timeframe ngắn hạn
- **50 ngày ≈ 10 tuần (~2.5 tháng):** Timeframe trung hạn
- **Ratio 1:2.5:** Đủ khác biệt để tạo crossover meaningful, không quá tệ về whipsaw
- **Convention ngành:** SMA(20, 50) là phổ biến nhất cho daily data
- **Cross-check reference:** TradingView default, hầu hết tutorial dùng cặp này

**Alternative đã cân nhắc:**
- (50, 200) — Golden/Death Cross: quá chậm cho Sprint đầu học
- (10, 30) — quá nhạy: nhiều whipsaw
- (5, 15) — test ở live test 2: cho thấy phí ăn mòn lợi nhuận

### 3.2 Vì sao Long-only (không Long-Short)?

**Educational scaffolding:**
- Long-only đơn giản hơn: 2 states (LONG, FLAT) thay vì 3 (LONG, SHORT, FLAT)
- Học vấn không giảm: có thể chuyển Long-Short chỉ bằng 1 dòng code
- Tránh complexity trước khi handle được (borrow cost, short squeeze)

**Rebuttal cho "tại sao không Long-Short?":**
- Long-Short trên 1 cổ phiếu = short squeeze risk cực cao
- Backtest chưa tính borrow cost → optimistic
- Chờ Module 3 có infrastructure phù hợp

### 3.3 Vì sao State-based (không Event-based)?

**Đây là quyết định có tác động dây chuyền cho Module 3 (Backtest Engine).**

**State-based advantages:**
- **Vectorized backtest:** `strategy_return = signal.shift(1) × return` bằng 1 dòng code
- **Numpy-friendly:** Không cần for-loop, chạy nhanh trên large datasets
- **Cumulative P/L trivial:** `(1 + strategy_return).cumprod() - 1`
- **Consistent với industry:** Pandas idiom là vectorized

**Event-based disadvantages:**
- Cần for-loop để maintain state
- Chậm khi backtest nhiều tickers × nhiều strategies
- Nhưng: dễ handle non-vectorizable logic (position sizing, stop-loss)

**Trade-off chấp nhận:** State-based cho backtest historical (Module 2-3). Event-based có thể revisit cho live trading (Module 5).

### 3.4 Vì sao `>` chứ không `>=`?

Trường hợp cực hiếm nhưng có thể xảy ra: `SMA_short == SMA_long`.

- **Dùng `>=`:** Khi bằng nhau → signal = 1 (LONG) → mỗi lần cross tạo signal
- **Dùng `>` (chọn):** Khi bằng nhau → signal = 0 (FLAT) → không có ambiguity

**Lý do chọn `>`:**
- Nhất quán: signal LONG chỉ khi short **THỰC SỰ** trên long
- Đối xứng với logic future: nếu sau này thêm SHORT, sẽ dùng `<`
- Ít false signals trong sideways market

---

## 4. Trade-off & những gì bị loại bỏ

### Đã loại bỏ:

**Long-Short:**
- Lý do: Chưa có infrastructure xử lý borrow cost + dividend liability
- **Migration trigger:** Sprint 3.3 (Transaction Costs) sẽ implement realistic short handling

**Event-based signal:**
- Lý do: Không compatible với vectorized backtest
- **Migration trigger:** Nếu chuyển sang live trading (Module 5), có thể cần

**Tham số động (adaptive lookback):**
- Lý do: Chưa có framework walk-forward (Sprint 3.6)
- **Migration trigger:** Module 3.6 walk-forward analysis

### Chấp nhận trade-offs:

**Lagging signal:**
- SMA(50) cần 50 ngày → miss phần đầu của mọi trend
- Trade-off cố hữu của Momentum strategy — không thể tránh
- Chấp nhận vì đây là "phí" của việc filter noise

**Whipsaw trong sideways:**
- SMA cắt nhau qua lại → nhiều false signals → phí giao dịch cao
- Trade-off cố hữu — sẽ giải quyết ở Sprint 2.5 (regime filter)

---

## 5. Verification & Insights

### 5.1 Live test ORCL 2020-2024

**SMA(20, 50):**
- Total return: +54.57% gross → +51.77% net (28 trades × 0.1%)
- Days LONG: 816 (64.9%)
- Days FLAT: 392 (31.2%)
- Days NaN (burn-in): 49 (3.9%)

**SMA(5, 15) — Sensitivity test:**
- Total return: +109.04% gross → +98.74% net (103 trades × 0.1%)
- Trades gấp 3.7× → phí gấp 3.7×
- Return gross gấp 2× → **phí ăn 9.4% lợi nhuận** (so với 5.1% của cấu hình 20/50)

**Insight:** Tham số "nhạy hơn" không tự động tốt hơn — cần balance giữa sensitivity và transaction cost.

### 5.2 So sánh với Buy & Hold

- Buy & Hold ORCL 2020-2024: +234.20%
- SMA(20, 50): +51.77% net → **thua Buy & Hold 4.5 lần**

**Đây KHÔNG phải bug — đây là feature của Momentum strategy trong strong uptrend regime.**

**Vì sao thua:** Trong strong uptrend, mỗi lần SMA Crossover phát tín hiệu thoát, chiến lược bỏ lỡ một phần uptrend. Mỗi lần "ra ngoài rồi vào lại", giá đã cao hơn → mua lại đắt hơn.

**Ẩn dụ:** Đứng trên thang cuốn đi lên. Buy & Hold = đứng yên trên thang. SMA Crossover = thỉnh thoảng nhảy xuống "kiểm tra thang có dừng không", rồi nhảy lại lên. Mỗi lần nhảy xuống — mất vài bậc.

---

## 6. Bài học rút ra

### 6.1 Bài học Financial

**Bài học 1: Momentum có 4 cơ chế cụ thể — không phải "may mắn"**

Underreaction, Disposition, Herding, FOMO — mỗi cơ chế có bằng chứng academic riêng. Momentum là hiện tượng có cơ sở khoa học, không phải "voodoo technical analysis".

**Bài học 2: Strategy performance PHỤ THUỘC vào regime**

SMA thua Buy & Hold trên ORCL 2020-2024 KHÔNG có nghĩa "SMA vô dụng". Đó là mismatch giữa strategy (designed for trending changes) và regime (single-direction strong uptrend).

**Bài học 3: Sensitivity vs Cost trade-off**

Tham số càng nhạy → càng nhiều signals → càng nhiều phí giao dịch. Không có "optimal lookback" universal — phụ thuộc vào phí broker và regime thị trường.

### 6.2 Bài học Technical

**Bài học 4: Anti look-ahead bias là PATTERN CHUẨN**

`signal.shift(1) × return` không phải "một cách" — nó là **CÁCH DUY NHẤT ĐÚNG**. Bất kỳ backtest nào không có shift(1) đều có look-ahead bias tinh vi.

**Bài học 5: State-based signals compatible với vectorized backtest**

Quyết định state-based ở Sprint 2.2 định hình toàn bộ Module 3 (Backtest Engine). Nếu chọn event-based, Module 3 sẽ phải viết custom loop cho từng strategy → chậm gấp 100 lần.

**Bài học 6: Guard clauses at function entry**

```python
if short_window >= long_window:
    raise ValueError(...)
if not df.index.is_monotonic_increasing:
    raise ValueError(...)
```

Fail fast tại entry point > silent bugs sau này. Đây là pattern được áp dụng cho mọi module Module 2+.

### 6.3 Bài học Architecture — Parameter Tuning Trap ⚠️

**Bài học 7 (QUAN TRỌNG):** Live test với 2 configs (20/50 vs 5/15) đã cho thấy **cám dỗ overfitting**.

**Cám dỗ:** Config 5/15 có gross return cao hơn (+109% vs +54%) → *"Ừ config này tốt hơn!"*

**Sự thật:** 5/15 có 103 trades vs 28 trades → nếu phí cao hơn (retail VN 0.3%) → 5/15 bắt đầu thua 20/50.

**Rule vàng cho Architect:**
> *"Khi thử nhiều parameters trên cùng dataset, đó là khởi đầu của OVERFITTING. Phải tách in-sample vs out-of-sample TRƯỚC khi tune."*

Đây là **cảnh báo trước** cho Sprint 3.6 (Walk-forward Analysis) — chính thức xử lý parameter tuning trap.

---

## 7. Side Architectural Decisions

### 7.1 `results/backtest/` folder

Ban đầu tôi (Claude, senior dev) tự tạo `data/backtest/` — Architect challenge đúng: **`data/` chỉ chứa input, không chứa output**.

Refactor:
```
data/          ← INPUT layer (raw, cache, processed)
results/       ← OUTPUT layer
    backtest/  ← parquet files từ backtest
    plots/     ← charts
    reports/   ← metrics reports
```

**Lý do:** Semantic đúng (input vs output separation). Chuẩn bị cho Module 3 sẽ sinh nhiều loại output.

### 7.2 Notebook vs src/ separation

```
src/features/momentum.py   ← library code (stable, reusable)
notebooks/02_02_*.py       ← exploration scripts (throwaway)
```

**Lý do:** Notebook chứa hard-coded params cho exploration. Src chứa reusable functions.

---

## 8. Deferred Decisions cho Module 3+

- **Long-Short:** Module 3.3 (Transaction Costs) + Module 3.5 (Risk Controls)
- **Multiple tickers backtest:** Module 3.6 (Walk-forward)
- **Adaptive lookback (dynamic parameters):** Module 4
- **Position sizing beyond binary (1/0):** Module 3.4 (Position Sizing)

---

## 9. Signature Insight của Sprint 2.2

> *"SMA Crossover không phải chiến lược 'tốt nhất' — nó là chiến lược ĐƠN GIẢN NHẤT dạy được ĐẦY ĐỦ concepts của momentum trading: lookback windows, state machine, anti look-ahead bias, sensitivity trade-off, và regime dependency. Hiểu SMA sâu = có vocabulary cho MỌI momentum strategy phức tạp hơn (MACD, ADX, adaptive trend)."*

---

**Kết luận:** Sprint 2.2 tạo signal đầu tiên, nhưng quan trọng hơn — nó set patterns (state-based, anti look-ahead, guard clauses) cho toàn Module 2+. SMA(20,50) không tạo alpha thần thánh, nhưng **cách implement nó** là template cho mọi strategy sau.
