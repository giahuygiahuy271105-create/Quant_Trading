# ADR-3.3: Transaction Costs — Commission, Slippage & Borrow

**Date:** [31-07-2026]
**Status:** Accepted
**Sprint:** 3.3 (Module 3 — Backtest & Risk Management)
**Author:** [Architect: Huy Bùi]

**Type:** Short update — extends ADR-3.1, ADR-3.2

---

## 1. Mục tiêu Sprint

Sprint 3.3 là **reality check sprint** — rời khỏi thế giới frictionless lý tưởng (Sprint 3.1-3.2) và đối mặt với sự thật: **mọi giao dịch đều tốn tiền**.

Mục tiêu:
- Refactor engine để tính 3 loại cost: commission + slippage (per-execution), borrow (per-time khi SHORT)
- Stress test các discoveries Sprint 3.1-3.2 dưới cost realistic — framework "3 loại hổ" có survive không?
- Reveal strategy nào "chết net" dù "sống gross"

**Câu hỏi cốt lõi Sprint 3.3 trả lời:**

> *"Sau khi trừ cost thật (0.15% txn + 3% borrow), strategy nào còn sống sót? Framework 'lens matters' và '3 loại hổ' có phải ảo ảnh frictionless không?"*

---

## 2. Thiết kế đã chọn

### 2.1 6 Specs decisions

| # | Spec | Chọn |
|---|---|---|
| Q1 | Commission | 0.1% |
| Q2 | Slippage | 0.05% |
| Q3 | Borrow rate | 3% (realistic) + 10% (stress) — 2 scenarios |
| Q4 | Cost structure | **Refactor sạch** — bỏ `cost_per_trade`, dùng 3 params |
| Q5 | Cost model | Fixed % (không volatility-based) |
| Q6 | Round-trip | Per-execution (txn) + per-time (borrow) |

### 2.2 Cost Model — 3 loại, 2 cơ chế

```
TRANSACTION COST (per-execution):
    transaction_cost[t] = (commission + slippage) × |Δ position[t]|
    - Flip full (+1 → -1): trade_size = 2 → cost gấp đôi

BORROW COST (per-time, chỉ khi SHORT):
    borrow_cost[t] = (borrow_rate / 252) × max(0, -position[t])
    - Proportional với short size (continuous, không binary)
    - Per-bar tự cộng dồn → tổng = per-holding-period
```

### 2.3 Refactor sạch — bỏ `cost_per_trade`

Ở bước Challenge Q4, tôi phát hiện đề xuất ban đầu của Senior Dev có 1 flaw tiềm ẩn: công thức `total = cost_per_trade + commission + slippage` tạo ra **double-counting risk**. Nếu ai đó set cả `cost_per_trade=0.001` VÀ `commission=0.001`, cost sẽ bị cộng đôi thành 0.002.

**Quan điểm của tôi:** thà không dùng thì nên bỏ hẳn. Vì nếu giữ `cost_per_trade` như 1 alias, một lúc nào đó trong tương lai nó có thể tạo lỗi tiềm ẩn (gấp đôi cost) → và hậu quả là **loại nhầm các strategy tốt** (strategy bị tính cost gấp đôi → tưởng thua lỗ → loại bỏ oan). Đây là loại bug nguy hiểm vì nó im lặng và dẫn đến quyết định sai.

**Quyết định:** refactor sạch hoàn toàn — bỏ `cost_per_trade`, thay bằng 3 params riêng biệt (`commission`, `slippage`, `borrow_rate`).

**Trade-off:** phải update code cũ (tests, notebooks Sprint 3.1-3.2). Nhưng đằng nào cũng phải sửa (cả 2 cách đều break code cũ) → sửa cho sạch luôn, không để lại tech debt.

**Meta-lesson:** "single source of truth" cho mỗi loại cost — nguyên tắc giữ từ Module 1 (raw data là source of truth duy nhất). Mỗi loại cost chỉ có 1 cách biểu đạt, không ambiguity.

**Vai trò của Challenge step:** Đây là ví dụ điển hình về giá trị của phản biện. Tôi agree cả 6 specs của Dev, nhưng đến bước Challenge vẫn bắt được flaw trong chính đề xuất của Dev. Nếu bỏ qua Challenge, chúng ta đã ship 1 double-counting bug tiềm ẩn.

### 2.4 Output DataFrame — 6 cột → 8 cột

Thêm 2 cột cost cho traceability (Q4 tách riêng):
- `transaction_cost` — commission + slippage per execution
- `borrow_cost` — borrow per time khi short

`strategy_return` đã trừ CẢ 2. Tách riêng để thấy contribution từng loại.

---

## 3. Verification — 3-Layer Validation (Defense in Depth)

Sprint 3.3 nâng cấp validation từ 2-layer (Architect design ban đầu) lên **3-layer** sau khi đánh giá điểm mạnh/yếu.

### 3.1 Vì sao nâng cấp lên 3-layer?

Ban đầu tôi thiết kế validation 2-layer: Layer 1 (unit hardcode 3-bar) + Layer 2 (regression recompute Module 2 để tách "convention vs bug"). Sau khi Senior Dev đánh giá điểm mạnh/yếu, tôi quyết định nâng cấp lên 3-layer.

**Điểm mạnh của 2-layer ban đầu (giữ nguyên):**
Tư duy "tách convention vs bug" là insight đúng — đây là controlled experiment. Khi thấy 2 con số khác nhau, thay vì hoảng "có bug", ta cô lập biến: recompute cùng signals qua cùng engine với cùng convention. Nếu vẫn khác → chắc chắn bug. Nếu khớp → chỉ là convention. Đây là tư duy khoa học từ Sprint 3.1 §1.1.

**3 điểm yếu được phát hiện:**

1. **Layer 1 chỉ 3-bar → miss edge cases.** Kịch bản [0, +1, -1] không test được borrow accumulation (cần nhiều bars SHORT liên tiếp) và continuous position (0.5, -0.3). 3 bars quá ngắn để cover cost mechanics đầy đủ.

2. **Layer 2 recompute Module 2 dùng CÙNG engine mới → blind spot.** Nếu engine mới có bug ở signal processing (không phải cost), cả "reference" và "test" đều dùng engine mới sai cùng cách → so sánh vẫn "khớp" → bug không lộ. Layer 2 chỉ validate cost layer, KHÔNG validate toàn engine.

3. **Thiếu known-answer cho cost magnitude tuyệt đối.** "Net = Gross - cost" đúng về cấu trúc, nhưng nếu cost tính sai magnitude (VD nhân 2 lần), Layer 2 vẫn thấy "Net < Gross" và tưởng đúng.

**Giải pháp 3-layer:** giữ tư duy "convention vs bug", thêm 2 lớp:
- **Layer 2 (mới):** anchor tới Sprint 3.1a Gross — independent ground truth. Engine 3.3 zero-cost phải khớp Module 2 results. Nếu refactor break signal processing, layer này bắt ngay (vì so với anchor độc lập).
- **Layer 3 (mới):** known-answer magnitude. Buy & Hold 1 trade → cost tính tay = 0.15%. Verify tuyệt đối.

**Meta-lesson:** Validation không bao giờ "xong". Luôn có thể defense sâu hơn. Điều quan trọng là hỏi "phương án nào tốt hơn" thay vì assume design của mình hoàn hảo. Chính câu hỏi đó dẫn đến việc phát hiện 3 điểm yếu và nâng cấp.

### 3.2 Kết quả 3-Layer

**Layer 1 — Unit micro-tests (pytest):**
4 golden tests trong `test_engine.py`, 44/44 PASS:
- `test_transaction_cost_reduces_returns` (flip → trade_size 2)
- `test_borrow_cost_only_when_short` (long=0, short>0)
- `test_borrow_cost_proportional_to_short_size` (continuous -0.5)
- `test_borrow_cost_accumulates_over_holding` (9 bars short)

**Layer 2 — Anchor to Sprint 3.1a Gross (independent ground truth):**

Engine 3.3 với ZERO cost phải = Sprint 3.1a results. Kết quả:

| Combo | Engine 3.3 | Sprint 3.1a | Diff | Status |
|---|---|---|---|---|
| BuyHold_ORCL | +234.20% | +234.20% | -0.0022% | ✅ |
| SMA_ORCL | +54.57% | +54.57% | +0.0049% | ✅ |
| MR_ORCL | -15.29% | -15.29% | +0.0019% | ✅ |
| RSI_ORCL | +38.84% | +38.84% | -0.0002% | ✅ |
| NaiveAvg_ORCL | +13.92% | +13.92% | -0.0041% | ✅ |
| RegimeV1_ORCL | +8.12% | +8.12% | +0.0002% | ✅ |
| RegimeV2_ORCL | +14.10% | +14.10% | -0.0044% | ✅ |

**7/7 MATCH.** Refactor KHÔNG break signal processing. Đây là điều quan trọng nhất — cost là thứ DUY NHẤT thay đổi.

**Layer 3 — Cost magnitude known-answer:**

Buy & Hold có đúng 1 trade → cost tính tay:
```
trade_size = 1 (chỉ entry)
txn_cost = (0.001 + 0.0005) × 1 = 0.0015 (0.15%)
```
Engine đo: trade_size = 1.000000, txn_cost = 0.001500. ✅ Khớp tuyệt đối.

**Verdict: 3/3 layer PASS → Engine 3.3 fully validated.**

---

## 4. Discoveries — Bài học riêng Sprint 3.3

Sprint 3.3 phát hiện **6 discoveries mới** (12-17, kế thừa 11 discoveries từ ADR-3.1 và 3.2).

### 4.1 Discovery 12: MR bị "hành quyết" bởi cost

**Cost Drag by Strategy (avg across 4 tickers):**

| Strategy | Avg Drag | Max Drag | Diagnosis |
|---|---|---|---|
| **MR** | **+20.17%** | **+34.55%** | 🔴 CRUSHED |
| RSI | +9.12% | +15.25% | ⚠️ Significant |
| NaiveAvg | +8.86% | +12.00% | ⚠️ Significant |
| SMA | +6.14% | +6.67% | ⚠️ Significant |
| RegimeV2 | +2.65% | +3.61% | 🟡 Moderate |
| RegimeV1 | +2.13% | +3.14% | 🟡 Moderate |
| BuyHold | +0.38% | +0.50% | ✅ Resilient |

MR với 123-132 trades bị cost ăn mòn tàn khốc:
- MR_MSFT: Gross +60.93% → Net +26.38% (mất hơn nửa)
- MR_XOM: Gross -45.68% → Net -57.18% (thảm hoạ)

**Meta-lesson:** MR Z-score trong trending regime = double death. Vừa sai regime (Sprint 3.2), vừa bị cost giết (Sprint 3.3).

### 4.2 Discovery 13: Borrow cost "invisible@3%, deadly@10%"

**Ở borrow 3% (realistic):** MR_JPM borrow 5.3%, nhỏ so với transaction cost (~20%) → borrow bị lấn át. Đúng như dự đoán ở Challenge Q3: borrow 3% gần như invisible bên cạnh commission/slippage.

**Ở borrow 10% (stress):** MR_JPM borrow 17.7%, gần bằng transaction cost → borrow thành killer riêng. Borrow scale tuyến tính với rate (3% → 10% = 3.33× borrow cost).

**Long-only strategies (BuyHold):** borrow = 0, miễn nhiễm hoàn toàn.

**Ẩn dụ "con đập":**
Việc stress test borrow cost giống như tính toán 1 con đập. Ta không chỉ tính lượng nước trung bình đổ về (borrow 3% realistic), mà còn phải tính luôn cả những trường hợp cực đoan — cổ phiếu bị bán khống nhiều, kém free float, bị đầu cơ (borrow 10-25%) — để xem cái đập (strategy) chịu lực tới đâu trước khi vỡ.

Từ đó rút ra 1 nguyên tắc: **trước khi chạy strategy có SHORT, phải kiểm tra tính khả thi của borrow cost cho universe cụ thể.** Nếu test trên mid-cap (borrow thấp) mà lại deploy thật trên small-cap (borrow cao), thì sẽ vỡ mộng — strategy trông đẹp trong backtest nhưng chết khi trade thật vì borrow ăn hết lợi nhuận.

**Insight kiến trúc:** Strategy short-heavy không robust across borrow regimes. Đây là rủi ro ẩn mà backtest large-cap không phơi bày.

### 4.3 Discovery 14: Framework "3 loại hổ" ROBUST với cost

SMA classification KHÔNG đổi tier sau cost (4/4):

| Ticker | Gross tier | Net tier | Đổi? |
|---|---|---|---|
| ORCL | ⚪ mixed | ⚪ mixed | Không |
| MSFT | 🔥 lửa-nước | 🔥 lửa-nước | Không |
| XOM | 🐅 da heo | 🐅 da heo | Không |
| JPM | 🐅 mọc cánh | 🐅 mọc cánh | Không |

Mọi Sharpe giảm (~0.03-0.05) nhưng chưa đủ đẩy qua ranh giới tier. Vì SMA ít trade (21-28) → cost drag nhỏ.

**Ẩn dụ "cost như trận mưa":**
- Hổ thật (SMA regime fit) chịu được mưa cost
- Hổ giấy (MR high-turnover) tan trong mưa (drag 20%)

**Ý nghĩa:** Framework capture bản chất regime fit thật, không phải noise frictionless. Validation gián tiếp cho Discovery 6 (ADR-3.1).

### 4.4 Discovery 15: NaiveAvg_MSFT unicorn SỐNG SÓT cost — 2 loại spurious

Ở Sprint 3.2, chúng ta cảnh báo NaiveAvg_MSFT là spurious pattern (Discovery 10) và predict cost sẽ giết nó. Nhưng nó **SỐNG SÓT**: Gross +66.36% → Net +54.36%, giữ RANK #1 Sharpe post-cost (0.893).

**Tại sao sống sót?** Borrow 0.000% (hầu như không SHORT) + 50 trades (vừa phải) → cost drag chỉ 12%. Cơ chế: voting deadlock (SMA long, MR/RSI short → average ≈ flat) vô tình tạo ra strategy conservative — ít trade, ít short.

**Insight quan trọng — 2 loại spurious pattern:**

Đây là điểm sâu nhất Sprint 3.3. Có 2 loại "đẹp giả":

1. **Turnover-spurious** — đẹp gross vì không tính cost (VD MR_MSFT +60% gross). Bản chất là **sự lạm dụng sự nhanh nhẹn — "dục tốc bất đạt"**: trade quá nhiều để tạo return, nhưng khi qua kiểm nghiệm cost thì lộ ra. Cost stress test **GIẾT được** loại này.

2. **Regime-spurious** — đẹp vì luck 1 window (VD NaiveAvg_MSFT). Bản chất là **sự lạm dụng việc hiểu người — fit data quá mức**: strategy vô tình khớp với structure của 1 ticker trong 1 giai đoạn cụ thể. Cost **KHÔNG giết được** loại này, vì nó không phụ thuộc turnover — cần walk-forward (Sprint 3.6) để phơi bày.

**Meta-lesson:** Mỗi loại validation bắt 1 loại lỗi. Cost stress test bắt turnover-spurious. Walk-forward bắt regime-spurious. Không có "1 validation trị mọi lỗi" — cần nhiều tầng validation khác nhau, mỗi tầng 1 chức năng.

**Cảnh báo vẫn đứng vững:** NaiveAvg_MSFT sống sót cost KHÔNG có nghĩa nó hết spurious. Nó vẫn là 1/4 tickers, single window, cơ chế "may mắn" (deadlock). Sprint 3.6 walk-forward mới là moment truth.

### 4.5 Discovery 16: Net Ranking reshuffled — "Cost là hòn đá thử vàng"

Top 5 Sharpe Gross (3.2) vs Net (3.3):

| Rank | Gross | Net | Drag |
|---|---|---|---|
| 1 | NaiveAvg_MSFT (1.052) | NaiveAvg_MSFT (0.893) | 0.159 |
| 2 | BuyHold_ORCL (0.833) | BuyHold_ORCL (0.831) | **0.002** |
| 3 | SMA_JPM (0.811) | SMA_JPM (0.775) | 0.036 |

BuyHold_ORCL drag gần 0 (chỉ 1 trade). Low-turnover strategies "tự động" leo rank sau cost — không phải vì tốt hơn, mà vì đối thủ bị cost đánh.

**Không strategy nào đánh bại Buy&Hold về absolute return sau cost.** Confirm Meta-lesson Module 2 "strong bull market khó đánh bại Buy&Hold" — cost làm điều này ĐÚNG HƠN.

### 4.6 Discovery 17: RegimeV1 "nho sĩ" cost-resilient

RegimeV1 avg drag +2.13% (resilient thứ 2). Borrow chỉ 0.012% (hầu như không short).

**Kết nối "nho sĩ an nhàn" (ADR-3.2):** Nho sĩ không chỉ "chắc chắn" (Sprint 3.2), mà còn **"ít bị đời vặt tiền"** (Sprint 3.3) — trade ít nên broker không moi được phí.

**Meta-lesson:** Low turnover có 2 lợi ích ẩn: cost-resilient + borrow-resilient. Turnover là enemy đa chiều.

---

## 5. Meta-Bài học Sprint 3.3

### 5.1 Meta-lesson 10: Cost là "reality filter"

Backtest gross là "thế giới lý tưởng" — nơi mọi giao dịch miễn phí. Cost phơi bày strategy nào phụ thuộc turnover. MR +60% gross → +26% net là bài học kinh điển: **luôn nhìn net, không bao giờ quyết định trên gross.**

**Ẩn dụ "cây cần phân thuốc":**
Strategy high-turnover để tạo ra return giống như 1 giống cây cần phải bón nhiều phân thuốc để đậu trái cao. Nó cho ra sản lượng tốt (return gross đẹp), nhưng khi đưa qua phòng kiểm nghiệm (cost) thì lộ ra đầy chất độc — trái không ăn được.

Việc lạm dụng và phụ thuộc vào turnover cao để kiếm return sẽ phải trả 1 giá đắt ở những thị trường cần kiểm nghiệm (cost cao, borrow cao, liquidity thấp). Cây "sạch" (low-turnover như Buy&Hold, RegimeV1) tuy sản lượng thấp hơn nhưng qua kiểm nghiệm vẫn nguyên vẹn.

**Liên hệ triết học Sprint 3.1:** "Backtest = thí nghiệm khoa học". Cost là 1 tầng reality của thí nghiệm — nó biến "kết quả phòng lab lý tưởng" thành "kết quả thực địa". Chỉ kết quả qua được tầng cost mới đáng tin để deploy.

### 5.2 Meta-lesson 11: Turnover là multi-dimensional enemy

High turnover không chỉ tốn transaction cost. Nó còn:
1. Tăng borrow cost nếu short
2. Tăng fragility across regimes
3. Giảm robustness

Low-turnover strategies "tự động" thắng sau cost. Liên hệ Grinold's Law (Module 2): breadth cần **independent bets**, không phải raw trade count. Trade nhiều mà không độc lập = tốn cost vô ích.

### 5.3 Meta-lesson 12: Mỗi validation bắt 1 loại lỗi

Cost stress test loại được **turnover-spurious** (MR), KHÔNG loại **regime-spurious** (NaiveAvg_MSFT). Cần walk-forward (Sprint 3.6) cho regime-spurious.

Bài học: không có "1 validation trị mọi lỗi". Defense in depth — nhiều tầng, mỗi tầng 1 chức năng. Giống 3-layer validation của chính Sprint 3.3.

---

## 6. Signature Concepts Sprint 3.3

Ẩn dụ / concept mới Architect đóng góp trong Sprint 3.3:

### 6.1 Concept 1 — "Con đập": Stress test cực đoan

Việc stress test borrow cost (3% vs 10%) giống như tính toán 1 con đập. Ta không chỉ tính lượng nước trung bình đổ về (realistic case), mà còn tính cả trường hợp cực đoan — lũ lớn, cổ phiếu bị đầu cơ, kém free float — để biết đập (strategy) chịu lực tới đâu trước khi vỡ. Thiết kế cho trung bình là ngây thơ; thiết kế cho cực đoan mới là kỹ thuật thật.

### 6.2 Concept 2 — "Cây cần phân thuốc": High turnover là sản lượng độc

Strategy high-turnover giống giống cây cần bón nhiều phân thuốc để đậu trái cao. Sản lượng gross đẹp, nhưng qua phòng kiểm nghiệm (cost) thì lộ ra đầy chất độc. Lạm dụng turnover để kiếm return sẽ trả giá đắt ở thị trường cần kiểm nghiệm (cost cao, borrow cao). Cây "sạch" (low-turnover) sản lượng thấp hơn nhưng qua kiểm nghiệm vẫn nguyên vẹn.

### 6.3 Concept 3 — "2 loại spurious": Dục tốc bất đạt vs Fit data quá mức

Có 2 loại "đẹp giả" trong backtest, mỗi loại 1 bản chất triết học:

- **Turnover-spurious** = lạm dụng sự nhanh nhẹn — **"dục tốc bất đạt"**. Trade quá nhiều để tạo return, nhưng vội thì hỏng. Cost giết được loại này.
- **Regime-spurious** = lạm dụng việc "hiểu người" — **fit data quá mức**. Strategy vô tình khớp structure 1 ticker 1 giai đoạn. Cost không giết được, cần walk-forward.

Hai loại này đòi hỏi 2 loại validation khác nhau — không có "1 thuốc trị bách bệnh".

### 6.4 Concept 4 — "Nho sĩ tự đi bộ xuống núi": Turnover là bom nổ chậm

Mở rộng ẩn dụ "nho sĩ an nhàn" (ADR-3.2): Nho sĩ nhẹ nhàng, tỉnh táo nên không vội mà mua hớ (ít trade → ít slippage), lại tự đi bộ xuống núi không tốn tiền xe (không short → không borrow cost). Nên ông "ít bị vặt tiền".

Từ đây rút ra 1 điểm cốt lõi trong Quant: **turnover là thứ phải để ý — nếu không kiểm soát, nó là 1 quả bom nổ chậm.** Bom này không nổ trong backtest gross (không thấy cost), chỉ nổ khi trade thật (cost tích lũy ăn hết lợi nhuận). Nho sĩ tránh được bom vì bản tính "an nhàn" — không tham gia trò chơi turnover ngay từ đầu.

---

## 7. Deferred cho Sprint sau

**Từ Discovery 13 (Borrow regime):**
- Sprint 3.4+: khi deploy short strategy, check borrow availability của universe
- Module 4: dynamic borrow rate theo ticker (không flat 3%)

**Từ Discovery 15 (Regime-spurious):**
- Sprint 3.6: walk-forward verify NaiveAvg_MSFT là luck hay edge

**Từ Discovery 12 (MR crushed):**
- Sprint 3.4: position sizing có thể giảm MR turnover? Hoặc MR chính thức loại bỏ?

**Universal:**
- Volatility-based slippage (Module 4)
- Tiered commission theo volume (Module 4)
- Market impact model cho large orders (Module 4)

---

## 8. Kết luận

Sprint 3.3 là **reality check** — cost phơi bày sự thật mà frictionless backtest che giấu:

**Về validation:**
- 3-layer defense (nâng cấp từ 2-layer của Architect) — cả 3 pass
- Layer 2 anchor confirm refactor KHÔNG break signal processing (7/7 MATCH Sprint 3.1a)

**Về discoveries:**
- MR crushed (Discovery 12) — high-turnover chết dưới cost
- Borrow invisible@3% deadly@10% (Discovery 13) — universe selection matters
- Framework "3 loại hổ" robust (Discovery 14) — không phải ảo ảnh frictionless
- NaiveAvg_MSFT sống sót → 2 loại spurious (Discovery 15) — cost không trị regime-luck
- Net ranking reshuffled (Discovery 16) — cost là hòn đá thử vàng
- RegimeV1 nho sĩ cost-resilient (Discovery 17) — turnover là enemy đa chiều

**Về triết học:**
- Meta-lesson 10: Cost là reality filter — luôn nhìn net
- Meta-lesson 11: Turnover là multi-dimensional enemy
- Meta-lesson 12: Mỗi validation bắt 1 loại lỗi, cần defense in depth

Sprint 3.4 tiếp theo: Position Sizing. Cost từ Sprint 3.3 là input cho sizing — bet nhỏ hơn để giảm turnover cost. Continuous position (Sprint 3.1 Q3) cuối cùng được exercise lần đầu.
