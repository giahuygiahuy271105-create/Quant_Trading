# ADR-3.4: Position Sizing — Fixed Fractional, Kelly & Volatility Targeting

**Date:** [Architect điền]
**Status:** Accepted
**Sprint:** 3.4 (Module 3 — Backtest & Risk Management)
**Author:** [Architect: Huy Bùi]

**Type:** Short update — extends ADR-3.1, 3.2, 3.3

---

## 1. Mục tiêu Sprint

Sprint 3.4 trả lời câu hỏi mà 3 sprint trước bỏ ngỏ: **"BAO NHIÊU?"**

Từ Module 2 tới Sprint 3.3, mọi strategy chỉ trả lời "HƯỚNG NÀO?" (long/short/flat). Sprint 3.4 thêm layer quyết định **độ lớn** mỗi bet — thứ quyết định survival và growth.

Đây cũng là sprint **đầu tiên exercise continuous position [-1, +1]** mà Sprint 3.1 Q3 chuẩn bị sẵn. 3 sprint hội tụ: engine (3.1) chạy, metrics (3.2) đo, cost (3.3) phạt turnover → giờ quyết bao nhiêu vốn mỗi bet.

**Câu hỏi cốt lõi Sprint 3.4 trả lời:**

> *"3 phương pháp sizing (Fixed Fractional, Kelly, Vol Targeting) khác nhau thế nào? Cái nào tốt nhất — và 'tốt nhất' có phụ thuộc asset/regime không?"*

---

## 2. Thiết kế đã chọn

### 2.1 Specs decisions

| # | Spec | Chọn |
|---|---|---|
| Q0 | Sizing layer | Riêng `src/sizing/`, transform signal TRƯỚC engine |
| Q1 | Phương pháp | Cả 3, tuần tự (3.4a → 3.4b → 3.4c) |
| Q2 | Fixed Fractional | f ∈ {0.25, 0.5, 1.0} |
| Q3a | Kelly | Test full + half + quarter |
| Q3b | Ước lượng | σ: EWMA span=60 \| μ: window=120 + shrinkage δ=0.3 |
| Q3c | Shrinkage | Test cả có/không |
| Q4 | Vol Target | 15% + EWMA span=60 |
| Q5 | Cap | [-1, +1], report Kelly TRƯỚC cap |
| Q6 | Tests | 10+ golden, có anti-look-ahead |
| Scope | Strategies | SMA + BuyHold × 4 tickers |

### 2.2 Kiến trúc — Sizing là layer độc lập

```
Signal Layer (Module 2)   → raw signal {-1, 0, +1}
        ↓
SIZING LAYER (Sprint 3.4) → sized signal [-1, +1] continuous
        ↓
Engine Layer (Sprint 3.1) → position = shift(1) → PnL
```

Contract `SizingResult`:
- `.sized_signal` — đã cap [-1,+1], đưa vào engine
- `.raw_fraction` — TRƯỚC cap (giải quyết Challenge Q3×Q5)
- `.n_capped`, `.pct_capped`, `.max_raw_fraction` — diagnostics

### 2.3 3 phương pháp — 3 triết lý

| Method | Công thức | Bet theo | Triết lý |
|---|---|---|---|
| Fixed Fractional | `signal × f` | Vốn | Đơn giản, kỷ luật |
| Kelly | `k × μ/σ²` | Edge | Tối đa growth |
| Vol Targeting | `target/current_vol` | Risk | Ổn định risk |

### 2.4 Quyết định "sizing KHÔNG đảo hướng"

Nếu fraction < 0 (VD Kelly với μ<0) → sizing set = 0 (FLAT), KHÔNG flip signal. Strategy quyết HƯỚNG, sizing quyết ĐỘ LỚN — separation of concerns.

---

## 3. Verification

### 3.1 Test suite — 100 tests pass

| File | Tests | Nội dung |
|---|---|---|
| test_sizing.py | 24 | Architecture + Fixed Fractional + anti-look-ahead |
| test_kelly.py | 18 | f*=μ/σ² exact, shrinkage, fractional, cap |
| test_volatility_target.py | 14 | target/current, asymmetric cap |
| (cũ: engine/metrics/wrapper) | 44 | Không đổi |

### 3.2 Anti-look-ahead — verified

Golden test dùng **spike +50%** để verify μ, σ tại bar t chỉ dùng data tới t-1:
- `compute_lagged_returns()` shift(1) TRƯỚC rolling/ewm
- Spike ở bar t → σ chỉ jump SAU bar t (không phải tại bar t)

### 3.3 Golden test Kelly — f* = μ/σ² exact

Verify quan hệ (không phải giá trị): raw_fraction = μ_estimate / σ²_estimate chính xác.

---

## 4. Discoveries — Bài học riêng Sprint 3.4

Sprint 3.4 phát hiện **5 discoveries mới** (18-22, kế thừa 17 từ ADR trước). Đặc biệt: **3 discoveries đến từ hypothesis bị BÁC BỎ** — chúng dạy nhiều hơn hypothesis đúng.

### 4.1 Discovery 18: Cap ĐẢO NGƯỢC Fractional Kelly (H3 bác bỏ)

**Prediction (cả Architect và Dev đồng ý):** quarter ≥ half ≥ full (Monte Carlo Bước Theory ủng hộ).

**Thực tế: 0/4 tickers theo thứ tự đó.**

| Ticker | full | half | quarter | Winner |
|---|---|---|---|---|
| ORCL | 0.491 | **0.512** | 0.457 | half |
| MSFT | 0.654 | **0.685** | 0.529 | half |
| JPM | **0.831** | 0.751 | 0.655 | **full** |
| XOM | 0.017 | -0.049 | -0.014 | ~0 |

**Tại sao prediction sai? — Cap là "thủ phạm giấu mặt".**

Nhớ H1: full Kelly bị cap **85% bars**. Nghĩa là 85% thời gian, full Kelly = 1.0 (đụng trần). Vậy "full Kelly" thực tế **KHÔNG phải full Kelly** — nó là **"long tối đa liên tục"**.

Monte Carlo ở Bước Theory giả định **không có cap** — full Kelly bet 2-5x, variance drag giết nó (prob loss 15%). Nhưng ở đây cap [-1,+1] **chặn mất phần nguy hiểm** của full Kelly. Cap vô tình biến full Kelly thành 1 chiến lược an toàn hơn chính nó.

Trong bull market 2020-2024, "long tối đa liên tục" (= full Kelly sau cap) là chiến lược tốt. Quarter Kelly bet nhỏ → **bỏ lỡ uptrend** khi edge mạnh (như JPM) → Sharpe thấp hơn. Đây là điểm bổ sung quan trọng: **fraction nhỏ làm giảm tính adaptive với edge** — quarter Kelly "an toàn" nhưng bỏ lỡ cơ hội khi edge thật sự lớn.

**Meta sâu hơn — cap có HAI mặt:**
Cap không phải "giới hạn vô hại". Nó thay đổi bản chất kết luận theo hai chiều: (1) **giảm tính tối đa hóa growth dài hạn** (chặn phần Kelly muốn bet lớn để tận dụng edge mạnh), và (2) **che mất sự tàn phá khủng khiếp của việc bet lớn** — vì nó đã giới hạn khoảng bet, ta không thấy được điều gì xảy ra nếu thực sự dùng leverage bet 2-5x.

Đây chính là lý do **Sprint 3.7 (Leverage, bỏ cap) cần thiết** — chỉ khi bỏ cap, ta mới thấy full Kelly thật sự nguy hiểm thế nào khi được bet 5x, và mới kiểm chứng được lý thuyết Fractional Kelly (quarter > full) trong môi trường không bị cap che khuất.

### 4.2 Discovery 19: Vol bull 2020-2024 thực tế CAO (H4 bác bỏ)

**Prediction:** Vol Target cap 20-50% (vì "bull = yên tĩnh = vol thấp → lever up → cap").

**Thực tế: chỉ 2.2% cap.** Vol Target max_raw chỉ 1.03-1.26.
 
**Giả định sai:** "bull = ít biến động". Thực tế bull 2020-2024 vol CAO — COVID crash 2020, rate hike 2022 đều tạo biến động lớn. Large-cap vol thực tế ~18-30%, hiếm khi < 15%.

Vì current_vol hầu như luôn > 15%, Vol Target chủ yếu **giảm** bet (position < 1), gần như không bao giờ muốn lever up → không chạm cap. Nó hoạt động như **"risk REDUCER"**, gần như không dùng đến chức năng "risk increaser".

JPM cap 7.3% (cao nhất trong 4 tickers) — cho thấy hướng "ticker vol thấp cap nhiều hơn" ĐÚNG (JPM bank có giai đoạn vol thấp hơn tech/energy), chỉ là **magnitude sai** (7% không phải 30%).

**Bài học cốt lõi:** đừng giả định vol regime, phải **ĐO**. Trực giác "bull yên tĩnh" sai hoàn toàn với data thật. Đây là một góc nhìn quá chủ quan — và nó dẫn tới một nguyên tắc lớn hơn của Sprint 3.4: không thể dùng trực giác trong Quant rồi khẳng định, mà luôn phải thực nghiệm để đưa ra kết luận (xem Meta-lesson 16).

### 4.3 Discovery 20: Sizing shine trên strategy ĐƠN GIẢN hơn (H6 bác bỏ)

**Prediction:** Sizing tác động lên SMA > BuyHold (vì SMA có tín hiệu).

**Thực tế NGƯỢC:** BuyHold spread 0.377 > SMA spread 0.341.

Với **BuyHold** (luôn +1), sizing tác động **thuần túy** — signal không đổi, nên mọi khác biệt Sharpe đến 100% từ sizing. Với **SMA**, signal đã dao động (long/short/flat), sizing chồng lên tín hiệu biến động → tác động bị **"pha loãng"** bởi noise của signal.

**Ẩn dụ "sơn lên tường":** Nước sơn là sizing. Bức tường bột trắng chưa tô màu là BuyHold (signal sạch), bức tường cũ đã nhiều màu là SMA (signal nhiễu). Muốn biết nước sơn lên màu có đẹp không, phải sơn lên **tường trắng** (BuyHold) — trên tường đã nhiều màu (SMA), màu sơn mới bị các màu cũ làm nhiễu, khó thấy hiệu quả thật.

**Meta:** Sizing effect **dễ đo nhất trên strategy đơn giản**, không phải phức tạp. Strategy phức tạp đã có nhiều nguồn biến động, sizing chỉ là 1 trong số đó — hiệu ứng bị che.

### 4.4 Discovery 21: Đường cong Kelly CỰC PHẲNG quanh đỉnh

Top-5 sizing trung bình (SMA, 4 tickers) chỉ chênh **0.023** Sharpe:
```
Kelly_full_shrink    +0.498
Kelly_full_noshrink  +0.496
FF_0.25              +0.494
Kelly_half_noshrink  +0.490
Kelly_half_shrink    +0.475
```

**Ý nghĩa:** Lý thuyết Kelly có 1 đỉnh tối ưu, nhưng quanh đỉnh đường cong **rất phẳng** — bet lệch khỏi đỉnh không phạt nặng. Chart 3 (Sharpe vs multiplier) xác nhận các đường gần như ngang.

**Bài học thực tế:** Không cần tìm Kelly fraction "chính xác". Bet trong vùng [quarter, half] là "đủ tốt". Đây là lý do **half Kelly phổ biến** — không phải vì tối ưu tuyệt đối, mà vì vùng quanh nó an toàn.

### 4.5 Discovery 22: Sizing KHUẾCH ĐẠI edge, không TẠO edge

XOM (Sharpe ~0, no edge) có đường Kelly phẳng ở ~0 bất kể multiplier (Chart 3). Không sizing method nào cứu được XOM.

**Ý nghĩa:** Sizing là "bộ khuếch đại" — nhân edge có sẵn lên. Nếu edge = 0, khuếch đại 0 vẫn = 0. Sizing KHÔNG tạo ra alpha, chỉ điều chỉnh cách khai thác alpha có sẵn.

**Liên hệ:** Đây là lý do Module 2 (alpha generation) phải đến TRƯỚC Module 3 sizing. Không có edge thì sizing vô nghĩa.

---

## 5. Kelly & Markowitz — Ghi chú lý thuyết


Kelly (Sprint 3.4) và Markowitz Mean-Variance (MVP) giải hai bài toán khác scope:

- **Kelly** là single-asset sizing: "bet bao nhiêu % vốn vào 1 strategy?"
- **Markowitz** là multi-asset allocation: "chia vốn thế nào giữa N assets?"

Vì khác scope, Markowitz thuộc **Module P (Portfolio Construction)**, KHÔNG phải Sprint 3.4. Đưa vào đây sẽ lẫn lộn single-asset và multi-asset.

**Kết nối đẹp về mặt toán học:** Kelly là 1 điểm đặc biệt trên Markowitz efficient frontier — điểm tương ứng risk aversion λ=1 (log utility):
```
Kelly:          f* = μ/σ²
Markowitz λ=1:  f  = μ/(λσ²) = μ/σ²   ← BẰNG Kelly
```
Markowitz cho CẢ frontier (mọi λ), Kelly chọn 1 điểm cụ thể (λ=1, max geometric growth dài hạn).

**Cả 2 cùng bệnh "error maximizer":** đều nhạy khủng khiếp với sai số μ (verify: sai 1% μ → f lệch 12.5%). Đây là lý do cả 2 đều cần "thuốc chống noise": Kelly dùng Fractional + shrinkage, Markowitz dùng shrinkage Σ (Ledoit-Wolf) + risk parity.

**Deferred:** Markowitz → Module P.2, sau khi có covariance matrix Σ (Module P.1).

---

## 6. Meta-Bài học Sprint 3.4

### 6.1 Meta-lesson 13: Cap thay đổi bản chất kết luận


Lý thuyết Fractional Kelly (quarter > full) đúng **khi không có cap**. Nhưng với cap [-1,+1] trong bull market, kết luận **đảo ngược** (full > quarter). Constraint (cap) không phải "chi tiết phụ" — nó có thể **lật ngược cả kết luận**.

**Cap như con dao 2 lưỡi:** một mặt bảo vệ (chặn full Kelly bet 2-5x nguy hiểm), mặt kia che giấu (không cho thấy bản chất thật của full Kelly). Trong bull 2020-2024, lưỡi "bảo vệ" vô tình biến full Kelly thành chiến lược an toàn và thắng cuộc — nhưng đó là "thắng nhờ bị chặn", không phải "thắng vì tốt".

**Bài học:** phải test thực nghiệm với constraint thật, không tin lý thuyết trần trụi (không constraint). Một lý thuyết đúng trong môi trường lý tưởng có thể cho kết luận ngược khi thêm 1 ràng buộc thực tế.

### 6.2 Meta-lesson 14: Hypothesis bị bác bỏ dạy nhiều hơn hypothesis đúng

3/8 hypothesis bị bác bỏ (H3, H4, H6). Chính 3 cái sai reveal insight sâu nhất:
- H3 sai → hiểu cap tương tác với Kelly
- H4 sai → hiểu vol regime thật của bull
- H6 sai → hiểu signal noise pha loãng sizing effect

**Giá trị của predict TRƯỚC:** thấy rõ chỗ trực giác lệch thực tế. Nếu không predict, sẽ "gật gù" với kết quả mà không nhận ra chỗ phản trực giác.

### 6.3 Meta-lesson 15: μ estimation là gót chân Achilles

Verify: μ sai số 512% ở 60-day window (σ chỉ 9%). Kelly f*=μ/σ² thừa hưởng noise của μ → Kelly fraction dao động dữ dội (Chart 1 đường đỏ răng cưa). Đây là lý do:
- Fractional Kelly (giảm k)
- Shrinkage μ (giảm noise)
- Dynamic Kelly (future)
tất cả tồn tại để chống noise của μ.

### 6.4 Meta-lesson 16: Trực giác trong Quant phải qua thực nghiệm mới thành kết luận

Sprint 3.4 là bằng chứng mạnh nhất từ trước tới nay: **3/8 hypothesis mà cả Architect và Dev cùng tin đều bị bác bỏ.** Không phải vì tư duy kém — mà vì trực giác (dù hợp lý) không thay thế được data.

- Trực giác "quarter > full" (H3) → sai vì bỏ qua tương tác với cap
- Trực giác "bull yên tĩnh, vol thấp" (H4) → sai vì không đo vol thật
- Trực giác "sizing shine trên strategy có tín hiệu" (H6) → sai vì bỏ qua signal noise

**Nguyên tắc rút ra:** Trong Quant, KHÔNG được dùng trực giác rồi khẳng định. Trực giác chỉ là **hypothesis** — nó phải qua thực nghiệm mới thành **kết luận**. Đây là extension của triết lý Sprint 3.1 ("backtest = thí nghiệm khoa học") lên cả tầng tư duy: mọi niềm tin về thị trường đều là giả thuyết chờ kiểm chứng, kể cả những niềm tin "hiển nhiên" nhất.

Đây là lý do quy trình Sprint đặt **Hypothesis TRƯỚC thực nghiệm** — để buộc ta phơi bày trực giác ra giấy, rồi để data phán xử. Nếu không predict trước, ta sẽ "gật gù" với mọi kết quả và không bao giờ phát hiện chỗ trực giác lệch thực tế.

---

## 7. Signature Concepts Sprint 3.4

Ẩn dụ / concept mới Architect đóng góp trong Sprint 3.4:

### 7.1 Concept 1 — "3 người đi đường": 3 tính cách sizing

Cùng 1 tín hiệu, 3 method tiếp xúc thị trường như 3 người đi đường khác tính cách (nhìn rõ trên Chart 1):

- **Fixed Fractional** — đi bước nào vững bước đó, rất ít chuyển đường, mặc kệ đường tắt, chỉ đi con đường đã vạch ra. Kỷ luật cứng (bậc thang phẳng).
- **Kelly** — luôn muốn đi nhanh dù đường rất nguy hiểm. Tham lam, luôn dính trần (nhảy dựng, bị cap ghìm).
- **Vol Target** — rất biết để ý thời tiết: trời mưa bão thì không đi thuyền qua sông dù nhanh hơn đường bộ. Thận trọng theo risk (bò lên mượt). Nhưng điểm yếu là **nhạy cảm quá** — dễ đổi đường (turnover cao) → tốn nhiều lộ phí đi đường (cost).

Đây là bằng chứng trực quan cho nguyên tắc "sizing là layer riêng": nó không chỉ nhân tín hiệu, mà **định hình cách bạn tiếp xúc thị trường**.

### 7.2 Concept 2 — "Cơn gió tăng lực": Sizing khuếch đại, không tạo edge

Sizing là **cơn gió tăng lực** cho đường cung (đường bay) mà ta đã nhắm đến — nó đẩy mạnh thêm quỹ đạo có sẵn, nhưng không tạo ra quỹ đạo. Nếu strategy không có edge (XOM, Discovery 22), không có "đường bay" nào để gió đẩy → sizing vô nghĩa. Gió mạnh đến đâu cũng không thổi bay được thứ đứng yên.

Đây là lý do Module 2 (alpha) phải đến TRƯỚC Module 3 (sizing): phải có đường bay (edge) trước, rồi mới có gió (sizing) đẩy.

### 7.3 Concept 3 — "Vùng nước đầy cá": Đường cong Kelly phẳng

Đường cong Sharpe quanh đỉnh Kelly rất phẳng (Discovery 21) giống như **một vùng nước đầy cá** — bạn thả lưới ngay điểm nào cũng thu được lượng cá gần gần bằng nhau. Không cần tìm "điểm tối ưu chính xác"; bet đâu đó trong vùng [quarter, half] đều cho kết quả xấp xỉ. Đây là lý do half Kelly phổ biến: không phải vì nó là điểm cá nhiều nhất, mà vì cả vùng quanh nó đều nhiều cá — thả lưới sai chút không mất mát đáng kể.


---

## 8. Deferred cho Sprint sau

**Dynamic/Adaptive Kelly (Architect đề xuất ở H3):**
- Fraction động theo edge hiện tại (edge mạnh → gần full, yếu → quarter)
- Dùng Monte Carlo tìm điểm đẹp, hoặc regime-aware fraction
- Thuộc tinh thần Sprint 3.5b (Regime Detection) + 3.7

**Vol band giảm turnover (từ Discovery H5):**
- Chỉ điều chỉnh Vol Target position khi vol đổi > ngưỡng (no-trade zone)
- Giảm turnover mà giữ risk control

**Leverage (Challenge Q3×Q5):**
- Sprint 3.7: bỏ cap, thấy full Kelly đốt tài khoản thật qua equity curve
- Funding cost, margin call, risk of ruin

**Markowitz (Kelly-Markowitz connection):**
- Module P.2: multi-asset, cần covariance Σ (P.1)

**Walk-forward sizing (Discovery H7):**
- Sprint 3.6: verify "sizing tối ưu per ticker" ổn định qua windows hay spurious

---

## 9. Kết luận

Sprint 3.4 hoàn thành Position Sizing — layer cuối "quyết định bao nhiêu":

**Về code:**
- 3 methods (Fixed Fractional, Kelly, Vol Targeting), 100 tests pass
- Sizing layer độc lập, continuous position exercise lần đầu
- Anti-look-ahead verified, report trước cap (giải quyết Challenge Q3×Q5)

**Về discoveries (5 mới, 3 từ hypothesis bác bỏ):**
- D18: Cap đảo ngược Fractional Kelly (full thắng trong bull + cap)
- D19: Vol bull 2020-2024 thực tế cao → Vol Target chỉ reducer
- D20: Sizing shine trên strategy đơn giản (BuyHold > SMA)
- D21: Đường cong Kelly cực phẳng → bet [quarter,half] đều OK
- D22: Sizing khuếch đại edge, không tạo edge

**Về triết học:**
- Meta 13: Cap thay đổi bản chất kết luận
- Meta 14: Hypothesis bác bỏ dạy nhiều hơn đúng
- Meta 15: μ estimation là gót chân Achilles

**Về lý thuyết:**
- Kelly = Markowitz λ=1, Markowitz deferred Module P

Module 3 tiếp theo: Sprint 3.5 (Risk Controls — stop-loss, drawdown limit), rồi các sprint mới trong ROADMAP v3 (3.2b, 3.5b, 3.6, 3.6b, 3.6c, 3.7) → ADR-003 → Module P (Portfolio).
