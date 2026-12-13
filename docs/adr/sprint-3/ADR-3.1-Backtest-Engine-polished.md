# ADR-3.1: Vectorized Backtest Engine — Single-Asset Core & Multi-Asset Wrapper

**Date:** [26-7-2026]
**Status:** Accepted
**Sprint:** 3.1 (Sub-sprints 3.1a + 3.1b, Module 3 — Backtest & Risk Management)
**Author:** [Architect: Huy Bùi]

---

## 1. Mục tiêu Module

Sprint 3.1 mở màn Module 3 bằng cách xây dựng **nền tảng infrastructure** mà mọi sprint sau (3.2 metrics, 3.3 cost, 3.4 sizing, 3.5 risk controls, 3.6 walk-forward) sẽ build lên trên.

Sprint chia làm 2 phần:
- **Sprint 3.1a (Single-Asset Core):** Xây `BacktestEngine` — thay thế 5 hàm `backtest_signal*` rải rác trong Module 2, tạo single source of truth
- **Sprint 3.1b (Multi-Asset Wrapper):** Extend engine sang multi-asset qua composition (wrapper), không phá kiến trúc core

Đây là Sprint **NỀN TẢNG NHẤT** Module 3 về mặt kiến trúc — không dạy chiến lược mới, mà tạo **infrastructure để đánh giá mọi chiến lược một cách công bằng**.

**Câu hỏi cốt lõi Sprint 3.1 trả lời:**

> *"Làm sao để backtest 1 chiến lược một cách **không gian lận** (anti look-ahead), **có thể so sánh** (unified engine), và **đủ nhanh** (cho phép walk-forward + Monte Carlo Sprint 3.6)?"*

---

## 2. Thiết kế đã chọn

### 2.1 Sprint 3.1a — Single-Asset Core Engine

**Kiến trúc:** `src/backtest/engine.py`
- Class `BacktestEngine` với method `run(price_data, signal)`
- Functional wrapper `run_backtest()` cho notebook tiện dụng
- Output DataFrame chuẩn 6 cột: `signal`, `position`, `asset_return`, `strategy_return`, `equity_curve`, `drawdown`

**5 Specs decisions (Bước 2 của quy trình):**

| # | Quyết định | Chọn |
|---|---|---|
| Q1 | Ai chịu trách nhiệm `.shift(1)`? | **Engine layer** (fail-safe by default) |
| Q2 | Return type canonical? | **Simple return** (log convert cục bộ khi cần) |
| Q3 | Signal domain? | **Continuous [-1, +1]** (state-based là subset) |
| Q4 | Multi-asset support? | **Single-core + wrapper** (composition, không native) |
| Q5 | Storage convention? | **Optional save** (default in-memory, chaining pipeline) |

**Anti Look-ahead invariant:**
```
position_t = signal_{t-1}   (engine shift, không phải strategy shift)
strategy_return_t = position_t × asset_return_t - cost_t
```

### 2.2 Sprint 3.1b — Multi-Asset Wrapper

**Kiến trúc:** `src/backtest/wrapper.py`
- Class `MultiAssetBacktestWrapper` — loop engine core qua N tickers
- KHÔNG aggregate — mỗi ticker chạy với capital riêng, N kết quả độc lập
- Save: mỗi ticker → 1 parquet file riêng

**Interaction Q3 × Q4 (Diễn dịch C):**
```
Mỗi ticker chạy độc lập với capital riêng $10,000
Tổng "portfolio" chỉ là sum của N độc lập
→ Naive, không cross-asset interaction (đợi Module 4)
```

### 2.3 Risk Mitigation Convention

**Risk 1 — Index alignment:**
```
Strategy Layer: đồng bộ signal.index với price.index
Engine Layer:   assert index equal, reject on mismatch
                signal NaN → position 0 (FLAT)
                Warning nếu NaN ratio > 30%
```

**Risk 2 — Reference validation:** 3 Golden tests + 17 edge cases (20 total engine tests) + 8 wrapper tests

**Risk 3 — Cost placeholder:** `cost_per_trade=0.0` mặc định, mechanics ready cho Sprint 3.3

### 2.4 Refactor Module 2 (Backward Compatibility)

5 files Module 2 (`momentum.py`, `mean_reversion.py`, `rsi.py`, `naive_combination.py`, `regime_aware_combination.py`):
- **KHÔNG đụng 7 signal functions** — đã đúng convention "engine shift" ngay từ đầu
- **Deprecate 5 backtest functions** — thêm docstring block DEPRECATED, giữ code cho backward compat
- KHÔNG runtime warning — chỉ docstring (tránh spam khi re-run notebooks cũ)

---

## 3. Lý do lựa chọn

### 3.1 Vì sao Vectorized over Event-driven?

**Tốc độ là biên giới, không phải tiện lợi.** Vectorized nhanh ~1000x so với Event-driven cho daily data:

- Sprint 3.6 walk-forward 50 windows × 20 parameters: Vectorized 5s vs Event-driven **83 phút**
- Monte Carlo 10,000 permutations: Vectorized 50s vs Event-driven **13.9 giờ**

Điều này không chỉ là "nice-to-have" — nó là **biên giới giữa cái LÀM ĐƯỢC và KHÔNG LÀM ĐƯỢC** tầng 3 Epistemological (statistical significance testing).

**Chuẩn ngành 2-phase workflow:**
- Research phase → **Vectorized** (screen ideas, tìm alpha)
- Deploy phase → **Event-driven** (live trading, precise execution)

Sprint 3.1 = Research phase → Vectorized là lựa chọn đúng chuẩn ngành. Sprint 4.2 sẽ revisit khi chuẩn bị deploy.

### 3.2 Vì sao Engine chịu trách nhiệm `.shift(1)` (Q1)?

**Vấn đề gặp phải:** Khi backtest, ta có toàn bộ dữ liệu từ đầu đến cuối. Điều này khiến strategy dễ vô tình "lấy dữ liệu của ngày mai rồi đưa ra tín hiệu cho hôm nay" — tạo ra look-ahead bias. Nguy hiểm nhất của loại bug này là **tính "silent"** — nó im lặng, không throw error, khiến backtest trả ra những return đẹp như mơ và ta ảo tưởng về strategy đó.

**"Fail-safe by default" nghĩa là gì?** Đây là **tấm khiên an toàn mặc định**. Engine được chọn làm người chịu trách nhiệm chính cho toàn bộ hệ thống anti look-ahead; còn strategy layer chỉ có nhiệm vụ tính toán và bắn ra các signal thô. Từ đó:

```
position = signal.shift(1)  → tính P&L
```

Việc shift `signal → position` xảy ra ở duy nhất 1 chỗ (engine), không thể vi phạm.

**So sánh với option "Strategy shift":** Strategy shift nghĩa là mỗi strategy tự shift(1) trong signal function trước khi trả về. Cách này vẫn hợp lý về mặt logic, nhưng mang theo **hệ luỵ chết người**: các dev strategy tiếp theo phải nhớ shift(1) mỗi lần viết strategy mới. Nếu quên, đây sẽ là bug silent không phát ra tiếng — backtest vẫn chạy, kết quả vẫn "đẹp", chỉ là kết quả gian lận.

**Cost so sánh:**
- Engine shift: cost 1 lần refactor Module 2 (đã làm ở Sprint 3.1, zero-risk vì signal functions đã đúng convention)
- Strategy shift: cost vĩnh viễn của silent bug potential ở mọi strategy tương lai

**Liên hệ Meta-lesson từ Sprint 2.4/2.5 (professional grade):** Sprint 2.4 established convention validate strategies bằng TA-Lib reference. Sprint 3.1 extend triết lý này: **không chỉ validate output, mà validate ARCHITECTURE**. Anti look-ahead không thể vi phạm được — dù strategy dev cẩu thả — vì kiến trúc đã prevent.

Đây là design principle Lopez de Prado gọi là *"make the wrong thing hard to do"*.

---

### 3.3 Vì sao Simple Return canonical (Q2)?

**Khớp convention Handover Note:**
- Alpha modules đọc `log_return` (statistical properties tốt)
- Portfolio/reporting modules đọc `simple_return` (trực quan, weighted average)
- Engine thuộc portfolio/reporting side → simple

**Trực quan cho human review:** "Chiến lược lãi 5%" = simple 5%. Không cần convert exp() để hiểu.

**Sprint 3.4 sizing dễ hơn:** portfolio-level weighted average simple returns. Kelly formula dùng simple.

**Log convert cục bộ:** khi Sprint 3.2 cần Sharpe classical formula (annualize với √252), convert 1 dòng:
```python
log_returns = np.log(1 + simple_returns)
```

### 3.4 Vì sao Continuous [-1, +1] (Q3)?

**Tại sao "state-based là subset của continuous"?** Nói đơn giản là **risk management**: với state-based {-1, 0, +1}, signal -1 và signal -0.1 đều là cùng 1 size — điều này phá vỡ nguyên tắc risk management. Một signal ở -1 là signal **mạnh** → phải đi size lớn; một signal ở -0.1 là signal **yếu** → phải đi size nhỏ. Continuous domain cho phép biểu đạt cường độ signal, state-based là trường hợp đặc biệt của continuous.

**Sprint 3.4 (Kelly, Vol Target) sẽ produce loại signal nào?** Continuous position variable ∈ (0, 1) hoặc [-1, +1] tuỳ direction. Kelly Criterion nói "position size = 25% equity" — đây là số float, không phải state. Vol targeting cũng tương tự — output là fractional position phụ thuộc volatility hiện tại.

**Cost extra ở Sprint 3.1 là bao nhiêu?** Gần như 0. Engine chỉ cần đổi vài dòng validate (accept float thay vì strict {-1, 0, +1}) và thêm `.clip(-1, +1)` defense. Module 2 strategies vẫn hoạt động vì {-1, 0, +1} là subset hợp lệ của [-1, +1]. Không cần điều chỉnh lại state-based đã sử dụng ở Module 2.

**Cost refactor engine ở Sprint 3.4 nếu chọn state-only là bao nhiêu?** Rất lớn:
- Refactor `_validate_inputs` (đổi domain check từ discrete sang continuous)
- Refactor `.clip()` logic (từ không có sang có)
- Refactor position tracking (state transitions sang continuous transitions)
- Refactor test suite (thêm continuous test cases)
- **Risk introducing bugs ở phần đã "chạy ổn"** — đây là rủi ro lớn nhất, vì Sprint 3.4 sẽ phải sửa engine đã được validate 20/20 tests

Chọn continuous ngay Sprint 3.1 = **preparation cho known upcoming need**, không phải imaginary future need. Đây khác YAGNI thuần túy — YAGNI cấm build cho "có thể cần", nhưng cho phép build cho "chắc chắn cần sau 3 sprints".

**Có bao giờ nên mở rộng ra [-N, +N] (leverage)? Vì sao Sprint 3.1 chưa mở?** Có, nhưng chỉ khi có infrastructure đi kèm: borrow cost cho SHORT, margin call simulation, funding rate. Sprint 3.1 chưa có những cái này — mở leverage bây giờ = tạo backtest gian lận (lãi trên đòn bẩy free). Deferred đến khi có cost infrastructure (Sprint 3.3+ hoặc Module 4).

---

### 3.5 Vì sao Single-core + Wrapper (Q4)?

**YAGNI mà không dồn tường sau.** Native multi-asset (MultiIndex DataFrames, portfolio-level constraints) là hố sâu:
- Data structure phức tạp (long vs wide format debate)
- Cross-asset shift bug potential (nếu dùng long format cần group-wise shift)
- Sprint 3.2 metrics phải handle "portfolio of N tickers" — thêm 1 layer aggregation

**Wrapper qua composition:**
- Core đơn giản, dễ audit (28 tests total pass)
- Multi-asset là composition, không rewriting
- Không lock chúng ta vào long/wide format sớm — quyết định deferred đến Sprint 4.x

**Mở đường cho Sprint 3.6 walk-forward multi-ticker:** loop 4 tickers × 50 windows × 20 params — wrapper handle tự nhiên.

### 3.6 Vì sao Optional Save + In-memory chaining (Q5)?

**Engine giữ functional purity by default:**
- Test dễ (không mock filesystem)
- Không tạo file rác khi parameter sweep 100 lần
- Sprint 3.2 metrics tiêu thụ DataFrame in-memory (Pattern B chaining)

**Save chỉ khi cần archive:**
- Live test notebook → luôn save (evidence cho ADR)
- Exploratory scratch → không save

Convention Architect chốt: **"Live test luôn save, dev scratch không save"** — balance giữa clean codebase và ADR discipline.

---

## 4. Trade-off & những gì bị loại bỏ

### Đã loại bỏ trong Sprint 3.1a:

**Event-driven engine:**
- Chậm 1000x, không justify cho Research phase
- Deferred Sprint 4.2 khi chuẩn bị deploy

**Native multi-asset (MultiIndex DataFrames):**
- Chọn wrapper thay vào — composition over inheritance
- Deferred Module 4 hoặc sau

**Log return trong engine output:**
- Convert cục bộ ở downstream module khi cần
- Tránh dual storage confusion (Sprint 3.1a đã tránh anti-pattern này)

**Runtime DeprecationWarning cho Module 2 functions:**
- Chọn docstring-only để không spam khi re-run notebooks cũ
- Trade-off: less "forcing" migration, nhưng respect Architect workflow

### Đã loại bỏ trong Sprint 3.1b:

**Portfolio-level aggregation trong wrapper:**
- Wrapper naive: mỗi ticker N độc lập, không aggregate
- Tránh premature abstraction — chưa có portfolio-level constraint

**Cross-asset correlation aware sizing:**
- Deferred Sprint 3.4+
- Requires: chọn correlation window, decay factor, minimum sample — quá nhiều decision ở giai đoạn này

**Multi-asset benchmark strategies (equal-weight, market-cap-weight):**
- Deferred Module 4 khi có portfolio thinking
- Sprint 3.1b chỉ so với Buy & Hold per-ticker (Option B)

### Chấp nhận limitations:

**Vectorized "fake" 6 giả định** (perfect execution, infinite liquidity, no market impact, no cash management, no partial fills, ignore microstructure):
- OK với daily data + liquid tickers (ORCL, MSFT) + no leverage
- Sẽ vỡ với HFT/illiquid/leverage — biết trước, không apply engine cho những use case đó

**Continuous positions [-1, +1] chưa được stress test:**
- Module 2 strategies đều discrete {-1, 0, +1}
- Sprint 3.4 (Kelly) sẽ là lần đầu continuous exercised → cần watch bugs

**Engine không track cash balance chi tiết:**
- Chỉ track equity curve = initial × cumprod(1 + return)
- OK cho no-leverage backtest, KHÔNG OK cho margin/short với borrow cost
- Sprint 3.3 sẽ add borrow cost cho SHORT

---

## 5. Verification & Insights

### 5.1 Sprint 3.1a Validation Results (ORCL 2020-2024, 1257 days)

Engine reproduce 7 strategies Module 2 với accuracy < 0.005%:

| Strategy | Engine Gross | Module 2 Ref | Diff | Trades (Engine/Ref) | Verdict |
|---|---|---|---|---|---|
| Buy & Hold | +234.20% | +234.20% | -0.002% | 1 / 0 | ✅ MATCH |
| SMA Crossover (20, 50) | +54.57% | +54.57% | +0.005% | 28 / 28 | ✅ MATCH |
| RSI Long-Short (14) | +38.84% | +38.84% | -0.000% | 58 / 58 | ✅ MATCH |
| Regime-Aware V2 Loose | +14.10% | +14.10% | -0.004% | 14 / 14 | ✅ MATCH |
| Naive Avg Voting | +13.92% | +13.92% | -0.004% | 54 / 54 | ✅ MATCH |
| Regime-Aware V1 Strict | +8.12% | +8.12% | +0.000% | 12 / 12 | ✅ MATCH |
| Mean Reversion Z (1.5/0.5) | -15.29% | -15.29% | +0.002% | 123 / 123 | ✅ MATCH |

**Verdict: 7/7 MATCH.** Engine không phải "code mới" mà là **"code cũ được unified"**. Numerical equivalence confirmed.

### 5.2 Sprint 3.1b Cross-Ticker Results (4 tickers, 2020-2024)

**SMA Crossover (20, 50) vs Buy & Hold:**

| Ticker | SMA Return | B&H Return | Alpha | SMA MDD | B&H MDD | MDD Reduction | Verdict |
|---|---|---|---|---|---|---|---|
| ORCL | +54.57% | +234.20% | **-179.62pp** | -33.57% | -40.36% | -6.79pp | ❌ LOSE |
| MSFT | +25.69% | +176.53% | **-150.83pp** | -43.50% | -37.15% | **+6.35pp (worse)** | ❌ LOSE |
| XOM | +61.23% | +90.11% | **-28.88pp** | -27.70% | -55.00% | **-27.30pp (huge protect)** | ❌ LOSE |
| JPM | +115.26% | +96.00% | **+19.27pp** | -23.82% | -43.63% | **-19.81pp (huge protect)** | ✅ BEAT |

**RSI Long-Short (14) vs Buy & Hold:**

| Ticker | RSI Return | B&H Return | Alpha | RSI MDD | Verdict |
|---|---|---|---|---|---|
| ORCL | +38.84% | +234.20% | -195.36pp | -23.58% | ❌ LOSE |
| MSFT | +20.83% | +176.53% | -155.70pp | -14.94% | ❌ LOSE |
| XOM | **-42.29%** | +90.11% | -132.40pp | -52.22% | ❌ LOSE |
| JPM | **-23.16%** | +96.00% | -119.16pp | -37.59% | ❌ LOSE |

### 5.3 Test Suite

- **Engine tests:** 20/20 PASS (3 golden + 2 continuous + 9 edge + 4 constructor + 1 API + 1 pending Module 2 ref)
- **Wrapper tests:** 8/8 PASS (3 contract + 1 independence + 3 save + 1 API)
- **Total:** 28/28 PASS

### 5.4 Sanity Check Cross-Sprint

ORCL results khớp 100% giữa Sprint 3.1a và Sprint 3.1b:
- SMA on ORCL: +54.57% (3.1a) vs +54.57% (3.1b) ✅
- RSI on ORCL: +38.84% (3.1a) vs +38.84% (3.1b) ✅

**→ Wrapper KHÔNG có cross-asset leakage. Engine identity preserved qua composition.**

---

## 6. Discoveries — Bài học riêng của Sprint 3.1

Ngoài validate engine, Sprint 3.1 phát hiện **6 discoveries** đáng ghi lại. Discovery 1-3 từ 3.1a, 4-6 từ 3.1b.

### 6.1 Discovery 1: Buy & Hold trade count convention

**Engine:** đếm trade từ `position.diff()`. Buy & Hold có 1 trade (entry transition 0 → 1 ở bar 1).
**Module 2:** đếm trade từ `signal.diff()`. Buy & Hold có 0 trade (signal luôn = 1, không đổi).

**Insight:** Engine convention **tài chính đúng hơn** — Buy & Hold thực sự có 1 trade (mua ban đầu). Module 2 không count entry vì signal không đổi giữa các bar (mà 1 → 1). Cả 2 valid, engine chuẩn hơn.

### 6.2 Discovery 2: Numerical Equivalence ≠ Exact Match

Bảng Handover Note ghi 234.20%, engine tính +234.197793%. Sai lệch < 0.005% cho tất cả 7 strategies. Đây là **numerical equivalence** (khác nhau do rounding của bảng report), không phải logic bug.

**Meta-principle:** Precision reporting ≠ precision computation. Sprint tương lai nên report precision cao hơn (4-6 chữ số) để tránh rounding-induced false alarms trong regression tests.

### 6.3 Discovery 3: Max Drawdown xác nhận Meta-lesson 4 Module 2

Handover Note Meta-lesson 4: "Regime-Aware là risk management tool, không phải return maximizer" — bằng chứng ẩn dụ ("chân phanh vs chân ga"). Sprint 3.1 **quantify bằng số:**

| Strategy | Return | MDD | Ratio |
|---|---|---|---|
| Regime-Aware V1 Strict | +8.12% | **-11.09%** | Best MDD |
| Regime-Aware V2 Loose | +14.10% | **-11.09%** | Best MDD |
| SMA Crossover | +54.57% | -33.57% | Trade-off |
| Buy & Hold | +234.20% | -40.36% | Max upside/downside |
| Mean Reversion | -15.29% | **-51.24%** | Worst — MR trong trending |

**Chân phanh vs chân ga** không còn là ẩn dụ mà đã có **bằng chứng số học**: return giảm 3x đổi lấy MDD giảm 3.6x.

### 6.4 Discovery 4: "Trending có nhịp thở" — Metric của Goldilocks Zone cho SMA

**Bối cảnh:** SMA on JPM là **1/4 ticker beat Buy & Hold**. Câu hỏi: JPM khác 3 tickers còn lại như thế nào?

**Intuition đầu tiên** (không đủ chính xác): "JPM biến động nhẹ hơn"
**Bằng chứng bác bỏ:** JPM Buy&Hold MDD -44%, cao hơn ORCL -40%. JPM **biến động không nhẹ hơn.**

**Refined explanation — "Trending có nhịp thở":**

SMA có "Goldilocks zone" — cần trend đủ rõ (không random như XOM) nhưng không quá monotonic (không phóng thẳng như ORCL/MSFT). 3 metrics đo định lượng:

| Metric | Định nghĩa | Ý nghĩa cho SMA |
|---|---|---|
| **Autocorrelation ρ₁** | `Corr(r_t, r_{t-1})` | > 0: momentum regime (SMA có cửa) |
| **Hurst Exponent H** | Đo trend persistence | H > 0.5: trending; **[0.55, 0.65]** = Goldilocks |
| **Trend-to-Noise Ratio** | `\|μ\| / σ` (mean/std daily return) | Cao quá: SMA chậm; Thấp quá: SMA whipsaw; **Vừa: catch được** |

**Prediction cho Sprint 3.6:**
| Ticker | Kỳ vọng H | Kỳ vọng TNR | SMA verdict thực tế |
|---|---|---|---|
| ORCL | ~0.65+ | Cao | ❌ LOSE (quá mạnh) |
| MSFT | ~0.65 | Cao | ❌ LOSE (tương tự) |
| XOM | ~0.5 | Thấp | ❌ LOSE (noise áp đảo) |
| JPM | ~0.55-0.6 | Vừa | ✅ BEAT (Goldilocks!) |

**Meta-lesson refined:** Module 2 Meta-lesson 2 "Every strategy has a regime" → refine thành **"SMA has a Goldilocks zone: H ∈ [0.55, 0.65] AND TNR vừa phải"**. Đây không phải intuition mà là **hypothesis testable ở Sprint 3.6**.

### 6.5 Discovery 5: Single-Ticker Backtest có thể HIDE HARMFUL BEHAVIOR

**Bối cảnh:** Nhìn RSI results cross-ticker:

| Ticker | RSI Return | Diagnosis nhanh |
|---|---|---|
| ORCL | +38.84% | "Có vẻ OK" (dương) |
| MSFT | +20.83% | "Marginal" |
| XOM | **-42.29%** | "Wait... âm 42%?!" |
| JPM | **-23.16%** | "Cũng âm!" |

**Tại sao ORCL "có vẻ OK"?** Vì nó có return dương so với các tickers khác. Nhưng sự khác biệt này buộc phải **rethinking** về việc có phải RSI on ORCL đang bị survivorship bias hay không.

**Liên hệ với survivorship bias ở tầng ticker:** Rõ ràng. Nếu chỉ test RSI trên ORCL, ta sẽ kết luận "RSI hoạt động, dù thua Buy&Hold nhưng vẫn có lãi 38%". Kết luận này là **survivorship bias ở tầng ticker** — ORCL vô tình có structure phù hợp với RSI (đủ pullback để RSI thắng lại phần lỗ), nhưng ORCL không đại diện cho tất cả tickers uptrend regime 2020-2024.

**Cognitive trap — "positive return = strategy works" tại sao SAI?** Vì cũng có thể return đẹp đến từ:
- Backtest ngay đoạn giá đã ở đáy (timing bias)
- Structure của ticker vô tình phù hợp với calculate của strategy (structural bias)
- Chỉ có 1 sample size = ticker cụ thể (statistical insignificance)

Positive return chỉ nói **"strategy không hoàn toàn phá sản trên ticker này"** — nó KHÔNG nói **"strategy generalize được"**.

**Wilder's warning empirical evidence:** Wilder (1978) đã cảnh báo *"Movement above 70 is not a signal to sell, but a warning that a top may be near"*. Sprint 3.1b confirm ông đã nói đúng — trên 4 tickers 2020-2024, RSI SHORT ở > 70 gặp strong uptrend và bị đè liên tục. Junior trader thường bỏ qua chữ "warning" trong câu Wilder → coi RSI > 70 = guaranteed reversal → thảm hoạ.

**Meta-principle mới:** Cần **cross-sectional evidence** trước khi claim generalization. Single-ticker positive return không đủ. **Rule of thumb:** càng nhiều tickers càng tốt (theo tôi). Chan gợi ý > 30 tickers cho robustness claim; Lopez de Prado gợi ý walk-forward + multiple regimes.

**Áp dụng ngược cho Module 2:** Các strategies Module 2 (SMA, MR, Regime-Aware) chỉ test ORCL — liệu chúng có "hide harmful behavior" trên tickers khác? Bảng Sprint 3.1b đã cho thấy SMA on MSFT làm MDD **tệ hơn** Buy&Hold. Đây có thể chỉ là "tip of iceberg". **Sprint 3.6 walk-forward multi-ticker BẮT BUỘC test cả 5 strategies Module 2 trên 3+ tickers khác ORCL** trước khi bất kỳ generalization claim nào được ghi vào ADR-003 (Module 3 Summary).

---

### 6.6 Discovery 6: SMA có DUAL ROLE — Return Maximizer OR Risk Manager?

**Bằng chứng số:**

| Ticker | SMA Return | Buy&Hold | Alpha | SMA MDD | B&H MDD | MDD Reduction |
|---|---|---|---|---|---|---|
| ORCL | +54.57% | +234.20% | -179.62pp | -33.57% | -40.36% | -6.79pp (nhỏ) |
| **JPM** | **+115.26%** | **+96.00%** | **+19.27pp** | **-23.82%** | **-43.63%** | **-19.81pp (lớn)** |
| **XOM** | **+61.23%** | **+90.11%** | **-28.88pp** | **-27.70%** | **-55.00%** | **-27.30pp (rất lớn)** |
| **MSFT** | +25.69% | +176.53% | -150.83pp | -43.50% | -37.15% | **+6.35pp (WORSE)** |

**SMA thực chất có 2 vai trò khác nhau tùy regime:**

**Vai trò 1 — Return maximizer:** Thất bại 3/4 tickers. ORCL/MSFT có trend quá mạnh (SMA chậm entry), XOM có return kém cả Buy&Hold. Chỉ JPM SMA vượt Buy&Hold về return.

**Vai trò 2 — Downside protector:** Thành công 3/4 tickers. XOM giảm MDD 27pp (từ -55% xuống -28%) — bảo vệ vốn cực mạnh. JPM giảm MDD 20pp. ORCL giảm nhẹ. Chỉ MSFT là anomaly — SMA làm MDD **tệ hơn**.

**MSFT anomaly — tại sao SMA làm MDD tệ hơn?** Có thể do MSFT có 1-2 sharp reversal periods mà SMA exit **sai timing** — sell ở đáy, mua lại ở đỉnh. Fake-out patterns cụ thể mà SMA(20, 50) parameters không capture được. Có thể SMA(50, 200) sẽ tốt hơn — parameter tuning riêng, chưa test.

**Extension của Meta-lesson 4 (Module 2):** Handover Note ghi "Regime-Aware combinations là risk management tool, không phải return maximizer". Discovery 6 **extend** ý này: **single strategies (SMA) cũng có tính chất dual role**, không phải chỉ regime-aware combinations. Cross-ticker evidence cho thấy SMA on JPM/XOM có value chủ yếu qua downside protection, không phải return maximization.

**3 ẩn dụ "hổ" cho 3 case của SMA:**

**🐅 SMA on JPM — "Hổ mọc thêm cánh"**
Vừa mang lại lợi nhuận vượt trội Buy&Hold vừa giảm được drawdown 20pp. Như hổ mọc thêm cánh — vừa dùng đôi cánh tấn công kẻ địch trên cao (return upside), vừa tránh được các động vật săn mồi nhanh nhẹn dưới đất (downside protection). Đây là **ideal case** cho SMA.

**🐅 SMA on XOM — "Hổ có thêm lớp da của heo rừng"**
Mặc dù không mang lại return vượt trội như Buy&Hold, nhưng nó giảm drawdown gần 50% (-55% → -28%). Như hổ có thêm lớp da của heo rừng (rất cứng) — chịu ít sát thương khi bị tấn công. Đây là **risk protection thuần túy**, đổi return lấy bảo vệ vốn.

**🐅 SMA on MSFT — "Lửa chơi với nước"**
Không thắng Buy&Hold về return, mà còn tăng drawdown. Chiến lược này sinh ra không dành cho các công ty có structure như MSFT. Như **lửa chơi với nước** — regime mismatch triệt để, không có value nào tạo ra được.

**Framework mới cho diagnose future strategies:** Với mỗi (strategy × ticker) pair, có thể phân loại thành 3 loại:
- **Hổ mọc cánh** (both roles work): return + protection
- **Hổ da heo** (only protection): sacrifice return for safety
- **Lửa gặp nước** (regime mismatch): avoid this combination

Framework này sẽ dùng cho Sprint 3.6 walk-forward để classify từng (strategy × ticker × regime) combo, không phải chỉ report absolute numbers.

---

## 7. Meta-Bài học Sprint 3.1

### 7.1 Từ Sprint 3.1a (Engine Design)

**Meta-lesson 1: Anti Look-ahead là INVARIANT KIẾN TRÚC, không phải kỷ luật cá nhân**

Kỷ luật cá nhân dễ bị vi phạm khi refactor, hoặc khi có strategy dev mới join team. Đưa `.shift(1)` vào engine layer = **biến compliance thành architectural property**. Impossible để vi phạm — trừ khi ai đó đi refactor engine (và có test bắt lại).

Đây là design principle Lopez de Prado gọi là *"make the wrong thing hard to do"*.

**Meta-lesson 2: "Engine mù về strategy"**

Engine không biết SMA/MR/RSI là gì. Nó chỉ nhận Series signals và làm việc với con số. Mọi strategy Module 2 dùng chung engine — zero refactor logic sinh signal.

Đây là **Single Responsibility Principle** áp dụng cho quant system.

**Meta-lesson 3: "Numerical equivalence ≠ exact match"**

7/7 MATCH với diff < 0.005% ban đầu tưởng "có bug nhỏ". Sự thật: rounding của bảng report. Precision reporting ≠ precision computation.

Sprint sau: implement regression tests với absolute tolerance rõ ràng, không phải strict equality.

### 7.2 Từ Sprint 3.1b (Multi-Asset & Cross-Ticker)

**Meta-lesson 4: Composition over Inheritance cho multi-asset**

Wrapper qua composition (loop engine) đơn giản hơn native (MultiIndex + group-wise operations). Cost: performance hit không đáng kể với daily data + vài chục tickers.

Áp dụng lại: pattern này sẽ dùng cho Sprint 3.6 walk-forward — loop windows qua engine, không cần native "walk-forward engine".

**Meta-lesson 5: Single-Ticker Deception**

Đây là **meta-lesson quan trọng nhất Sprint 3.1**, kết nối trực tiếp Discovery 5.

**Áp dụng cho toàn ngành Quant:** Tại sao published research thường suspicious khi chỉ test 1 asset? Khi test chỉ 1 asset mà claim "strategy này hoạt động hiệu quả" thì thật quá thiếu tính khách quan. Nói dễ hiểu hơn: đây giống như **claim 1 loại mồi mà mọi con cá trên thế giới đều muốn ăn** — chỉ vì thấy 1 con cá trong 1 hồ nhất định thích. Không có evidence cho universality.

**Rule of thumb — cần bao nhiêu tickers?** Theo tôi, **càng nhiều càng tốt**. Chan gợi ý > 30 tickers cho robustness claim; Lopez de Prado gợi ý walk-forward + multiple regimes như là điều kiện tối thiểu.

**Áp dụng thực tế cho dự án:**
- Module 2 test 5 strategies chỉ trên ORCL → mọi kết luận Module 2 tạm thời chỉ có giá trị single-ticker
- Sprint 3.1b mở rộng lên 4 tickers → phát hiện ngay MSFT anomaly, XOM protection, JPM dual-role. **1 ticker sang 4 ticker đã tăng insight lên nhiều lần.**
- Sprint 3.6 walk-forward multi-ticker sẽ là moment of truth — sau đó mới có thể claim "strategy generalize được"

Meta-lesson này đổi tay cách Architect đọc mọi backtest kết quả từ đây trở đi: **không bao giờ trust single-ticker positive return làm generalization claim**. Đây là shift từ "vui vì lãi" sang "nghi ngờ vì lãi cô đơn".

---

**Meta-lesson 6: Strategy có DUAL ROLE — Return vs Risk**

Sprint 3.1b reveal SMA on XOM/JPM có value chủ yếu qua **downside protection**, không phải return maximization. Extend Meta-lesson 4 Module 2:

- Module 2: **Regime-aware combinations** là risk management tool
- Sprint 3.1: **Single strategies** cũng có tính chất dual role, tùy regime

**Áp dụng cho Sprint 3.2 (Performance Metrics):** phải đo cả return AND downside protection. Sharpe, Sortino, Calmar không chỉ là "metrics" — chúng phản ánh **2 vai trò khác nhau** của strategy.

### 7.3 Meta-Meta-Lesson: Sprint 3.1 = "Nhìn mọi thứ qua lens INFRASTRUCTURE"

Sprint 3.1 không sinh alpha mới. Nhưng nó **change how we look at every strategy going forward**:
- Từ "backtest như 1 báo cáo" → "backtest như 1 thí nghiệm khoa học có contract"
- Từ "single-ticker result" → "cross-sectional evidence"
- Từ "chân phanh hoặc chân ga" → "measure regime bằng H, TNR, ρ₁"

Đây là **shift từ tactical (chiến lược) sang systemic (cách đánh giá chiến lược)**.

---

## 8. Side Architectural Decisions

### 8.1 Test Suite Structure

Sprint 3.1 tạo pattern test suite chuẩn cho Module 3+:

```
tests/
├── test_engine.py     ← 20 tests (3 golden + edge + constructor + API)
├── test_wrapper.py    ← 8 tests (contract + independence + save + API)
├── test_rsi.py        ← 8 tests (Sprint 2.4 legacy, kept)
```

**Golden test convention (established):**
- Test 1: Perfect Foresight → nếu engine sai (không shift), FAIL ngay
- Test 2: Buy & Hold reference → equity = price ratio, analytical check
- Test 3: Module 2 SMA reference → cross-sprint validation

**Sprint 3.2+ nên follow pattern này:** Golden tests cho metrics (Sharpe của known series = known value), edge cases, constructor validation, functional API.

### 8.2 Results Folder Structure

```
results/backtest/
├── 03_01a_*.parquet                  ← Sprint 3.1a validation artifacts
├── 03_01a_validation_summary.parquet ← Sprint 3.1a summary
├── 03_01b_buyhold/                   ← Sprint 3.1b Buy & Hold per-ticker
├── 03_01b_sma/                       ← Sprint 3.1b SMA per-ticker
├── 03_01b_rsi/                       ← Sprint 3.1b RSI per-ticker
└── 03_01b_multi_asset_summary.parquet ← Sprint 3.1b summary
```

**Naming convention chuẩn:** `{sprint}_{strategy}_{ticker}_backtest.parquet` — sortable, greppable.

### 8.3 Refactor as Non-Event

5 files Module 2 refactored (deprecate 5 backtest functions) — zero functional change vì signal functions đã đúng convention. Đây là "refactor as non-event": max clarity gain, zero risk.

**Áp dụng lại:** Khi refactor tương lai, ưu tiên "non-event refactors" — thay đổi mà không thay đổi behavior. Test suite phải xác nhận.

### 8.4 Config Discovery — pyproject.toml

Trong quá trình setup, phát hiện `pyproject.toml` là **explicit contract** cho pytest rootdir + pythonpath. Module 2 đã setup từ Sprint 2.4 (khi tạo `test_rsi.py`) nhưng chưa document.

**Ghi nhận:** Sprint 2.4 đã establish infrastructure này — Sprint 3.1 kế thừa. Không phải discovery mới, nhưng đáng note trong ADR để tương lai không lặp lại "diagnose pytest ModuleNotFoundError".

---

## 9. Deferred Decisions cho Module 3+

**Từ Sprint 3.1a (Engine Core):**
- Continuous position stress testing (waiting for Sprint 3.4 Kelly/Vol Target)
- Regression test framework với absolute tolerance (Sprint 3.2 hoặc 3.6)
- Cost mechanics detailed (Sprint 3.3)

**Từ Sprint 3.1b (Multi-Asset):**
- Portfolio-level constraints (max % per asset) — Module 4
- Cross-asset correlation aware sizing — Sprint 3.4+
- True aggregated portfolio return — Sprint 4.1 (order simulator)
- Native multi-asset (long vs wide format decision) — Sprint 4.x or later

**Từ Discoveries:**
- Discovery 4: Compute H, TNR, ρ₁ cho 4 tickers → predict SMA performance regime — **Sprint 3.6 (walk-forward regime detection)**
- Discovery 5: Test SMA/MR/Regime-Aware trên 3+ tickers khác ORCL — **Sprint 3.6**
- Discovery 6: Compare "downside protection value" của single vs regime-aware strategies — **Sprint 3.2 (metrics) + 3.6**

**Universal deferrals:**
- Multi-ticker basket portfolio backtest — Module 4
- Machine Learning ensemble — Module 4+
- Structural break detection cho regime change — Module 4+

---

## 10. Signature Concepts Sprint 3.1

Ẩn dụ / concept mới Architect đóng góp trong Sprint 3.1:

### 10.1 Concept 1 — "Máy kiểm tra hạt giống": Invariant kiến trúc

**Ẩn dụ:** Ta có 1 khu vườn nhiều trái cây. Có 1 hạt giống mới đem về do 1 nông dân mới vào. Ta không để anh ấy tự kiểm tra hạt giống — mà phải thông qua **1 cái máy**. Máy là **nguồn xác thực chính**.

**Áp dụng cho Sprint 3.1:**
- **Khu vườn** = quant system
- **Nông dân mới** = strategy dev mới (hoặc chính chúng ta sau 6 tháng quên convention)
- **Hạt giống mới** = strategy mới
- **Máy kiểm tra** = BacktestEngine với `.shift(1)` invariant
- **Nguồn xác thực chính** = single source of truth cho anti look-ahead

Điều này khác với "kỷ luật cá nhân": kỷ luật cá nhân phụ thuộc trí nhớ và ý thức của mỗi nông dân, còn máy là **impossible to bypass**. Đây là bản chất "invariant kiến trúc" — biến compliance thành architectural property.

**Áp dụng rộng hơn:** Framework này có thể apply cho mọi loại bug silent trong Quant system:
- Data leakage → có máy validate data pipeline
- Hyperparameter overfitting → có máy walk-forward
- Position sizing risk → có máy Kelly cap

Mọi thứ silent + dangerous đều nên có "máy kiểm tra" là single source of truth.

### 10.2 Concept 2 — "Bước đi / Chạy / Sprint": Trending có nhịp thở

**Ẩn dụ:** Mỗi cách vận động (bước đi, chạy, sprint) có riêng cách các bộ phận cơ thể phản ứng lại với hành động đó:
- **Đi bộ** → thở đều
- **Chạy** → thở mạnh
- **Sprint** → thở hỗn hển

Chính hình thái đó ta sẽ phải tìm ra những cách luyện tập phù hợp với từng loại hình thể dục thể thao.

**Áp dụng cho SMA (Goldilocks Zone):**
- **Ticker "đi bộ"** (XOM, TNR thấp): trend không rõ, thở đều nhưng random → SMA whipsaw
- **Ticker "chạy"** (JPM, TNR vừa): trend rõ, có nhịp thở đều đặn → SMA catch được (**Goldilocks!**)
- **Ticker "sprint"** (ORCL/MSFT, TNR cao): trend cực mạnh, hỗn hển → SMA quá chậm entry

**Bài học kiến trúc:** Không có "cách luyện tập universal". Mỗi strategy có regime lý tưởng — SMA không phải "trend following" mơ hồ, mà là "trend following với nhịp thở vừa" cụ thể. Sprint 3.6 walk-forward sẽ đo H (Hurst Exponent) và TNR để **classify ticker theo nhịp thở** trước khi apply SMA — không phải apply mù rồi mới nhìn kết quả.

### 10.3 Concept 3 — "1 loại mồi mà mọi con cá đều muốn ăn": Single-ticker deception

**Ẩn dụ:** Claim "strategy này hoạt động" từ single-ticker backtest = claim "1 loại mồi mà mọi con cá trên thế giới đều muốn ăn" chỉ vì thấy 1 con cá trong 1 hồ nhất định thích.

**Áp dụng:** Đây là warning cho Architect (và người đọc ADR tương lai): không bao giờ trust generalization claim từ single-ticker evidence. Cross-sectional test (nhiều ticker) là điều kiện tối thiểu.

### 10.4 Concept 4 — "3 loại hổ": Framework diagnose strategy × ticker

**Ẩn dụ:** Mỗi (strategy × ticker) pair có thể phân loại thành:
- **Hổ mọc thêm cánh** (both roles work): return upside + downside protection
- **Hổ có da heo rừng** (only risk protection): sacrifice return for safety
- **Lửa gặp nước** (regime mismatch): avoid this combination

**Framework này sẽ dùng cho Sprint 3.6** để classify từng (strategy × ticker × regime) combo, không phải chỉ report absolute numbers. Đây là bước từ **"số học đơn thuần"** sang **"regime classification"** — nền tảng cho walk-forward analysis.

---

## 11. Chuẩn bị cho ADR-003 (Module 3 Summary)

Sprint 3.1 đóng góp cho ADR-003 (viết cuối Module 3):

**Về mặt Infrastructure:**
- BacktestEngine + Wrapper = nền tảng cho toàn Module 3
- 5 Specs decisions (Q1-Q5) sẽ được reference lại xuyên suốt Sprint 3.2-3.6
- Test suite pattern (28 tests) sẽ scale khi thêm Sprint 3.2-3.6 tests

**Về mặt Insights:**
- 6 Discoveries — 3 về engine internal, 3 về cross-ticker behavior
- 6 Meta-lessons — 3 về design, 3 về cross-sectional evaluation
- Framework: 3 metrics (H, TNR, ρ₁) cho regime detection Sprint 3.6

**Về mặt Deferred debt (đã document):**
- Native multi-asset refactor (Sprint 4.x)
- Continuous position stress testing (Sprint 3.4)
- Golden test pattern for Sprint 3.2+ metrics

---

**Kết luận:** Sprint 3.1 là Sprint QUAN TRỌNG NHẤT về mặt kiến trúc — không sinh alpha, nhưng **định hình cách toàn bộ Module 3 sẽ vận hành**. 28 tests pass + 7/7 numerical equivalence + 1/4 cross-ticker validation = engine không phải "code mới", mà là **"Module 2 backtest logic được lift up thành infrastructure có discipline"**.

Discoveries 4-6 (đặc biệt Discovery 5 "Single-Ticker Deception") **thay đổi cách Architect đọc mọi backtest kết quả từ đây trở đi**: không bao giờ trust single-ticker positive return làm generalization claim.

Đây là **shift từ chiến lược sang cách đánh giá chiến lược** — investment lớn nhất Module 3.
