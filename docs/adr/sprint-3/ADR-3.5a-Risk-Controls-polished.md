# ADR-3.5: Risk Controls — ATR Stop-Loss, Trailing & Re-entry Lock

**Date:** [Architect điền]
**Status:** Accepted
**Sprint:** 3.5 (Module 3 — Backtest & Risk Management)
**Author:** Huy Bùi (Architect)

**Type:** Short update — extends ADR-3.1, 3.2, 3.3, 3.4

---

## 1. Mục tiêu Sprint

Sprint 3.5 trả lời câu hỏi mà 4 sprint trước bỏ ngỏ: **"KHI NÀO THÌ DỪNG?"**

Từ Module 2 tới Sprint 3.4, hệ thống đã biết "HƯỚNG NÀO?" (signal) và "BAO NHIÊU?" (sizing). Nhưng cả hai đều là **chân ga**. Chưa có **chân phanh** — cơ chế thoát lệnh khi thị trường chứng minh ta sai.

Lý do tồn tại nằm ở một sự thật toán học bất đối xứng: mất 50% vốn cần lãi 100% để hoà, mất 90% cần lãi 900%. Risk control tồn tại không phải để lãi nhiều hơn, mà để **giữ ta không bao giờ rơi vào vùng phi tuyến đó**.

**Câu hỏi cốt lõi Sprint 3.5 trả lời:**

> *"Stop-loss (ATR-fixed vs trailing) có thực sự cải thiện hiệu suất không — và câu trả lời có phụ thuộc loại strategy (momentum vs mean-reversion) không?"*

**Vì sao tôi muốn làm sprint này.** Trong trading, có được signal thì mới đi được 50% quãng đường tới lợi nhuận. 50% còn lại — control risk — có khi còn quan trọng hơn. Thắng liên tiếp nhiều lệnh nhưng cuối cùng cháy tài khoản vì không biết quản trị rủi ro thì chẳng khác gì **bắt cá bỏ vào cái rọ bị lủng**: cá vào bao nhiêu cũng trôi hết ra ngoài.

---

## 2. Thiết kế đã chọn

### 2.1 Specs decisions

| # | Spec | Chọn |
|---|---|---|
| Q1 | Loại stop | ATR-fixed **và** trailing (thử nghiệm cả hai) |
| Q2 | Grid k | {1.0, 1.5, 2.0, 2.5, 3.0} — mở rộng từ ý ban đầu {1.5, 1.6} |
| Q3 | ATR lookback N | 14 (cố định, không quét) |
| Q4 | Exit price | `min(stop, Open_t)` gap-aware + freeze ATR tại entry |
| Q5 | Trailing anchor | Trail theo `High`, ATR **freeze** (không dynamic) |
| Q6 | Trigger | `intrabar` **và** `close` (thêm ở vòng review) |
| Q7 | Re-entry | Signal-reset lock, có cờ `lock_after_stop` bật/tắt |
| Q8 | Stop cắt | Toàn bộ position + cột `exit_reason` |
| Q9 | Slippage | Engine lo (chặn cứng `exit_slippage != 0`) |
| Q10 | Warm-up | Cắt 60 bar đầu ở **cả** baseline lẫn stop |
| Scope | Strategies | 4 biến thể × 2 canonical Module 2 |
| Defer | Circuit breaker | → Sprint 3.7 (cần equity path, cùng nhà CPPI) |

### 2.2 Kiến trúc — Risk là layer riêng, nhưng CHẠY trong engine

```
Signal Layer (Module 2)    → raw signal {-1, 0, +1}
        ↓
Sizing Layer (Sprint 3.4)  → sized signal [-1, +1] continuous
        ↓
Engine .shift(1)           → position nắm giữ trong bar t
        ↓
RISK LAYER (Sprint 3.5)    → position_out + override return  ← MỚI
        ↓
Engine PnL                 → strategy_return → equity → drawdown
```

**Nghịch lý kiến trúc đã giải:** code ở `src/risk/` độc lập (test riêng, hàm thuần), nhưng logic phải chạy **sau** `.shift(1)` vì stop cần biết vị thế đang mở. Engine vẫn sở hữu `.shift(1)` — contract Sprint 3.1 không bị phá.

### 2.3 Ba lá chắn chống look-ahead

| # | Lá chắn | Nội dung |
|---|---|---|
| L1 | Freeze tại entry | ATR và entry price đều lấy tại `t-1` |
| L2 | Thứ tự trong bar | Kiểm trigger **TRƯỚC**, nâng trailing **SAU** |
| L3 | Fill bi quan | Không bao giờ fill tốt hơn Open → gap luôn làm ta thiệt |

**Vì sao L2 quan trọng:** nếu nâng stop bằng `High_t` rồi mới so `Low_t` trong cùng bar, ta ngầm giả định đỉnh xảy ra trước đáy — daily OHLC không cho biết thứ tự đó.

### 2.4 Ba thay đổi trong engine (C1/C2/C3)

| # | Thay đổi | Nội dung |
|---|---|---|
| C1 | Position override | `position` sau shift đi qua `apply_stops()` |
| C2 | Return override | Bar bị stop dùng `P_fill / Close_{t-1} - 1`, không dùng close-to-close |
| C3 | Two-leg trade_size | Tách vị thế đầu bar / cuối bar → phí thoát book đúng tại bar `t` |

Tất cả **no-op khi `stop_config=None`** — verified bằng `assert_frame_equal` với bản engine 3.3.

### 2.5 Quy ước mới: Scripts → Notebook → ADR

Sprint 3.5 là sprint đầu tiên có **grid experiment** (164 backtest). Ở quy mô đó, gộp tính toán và diễn giải vào một notebook gây hai vấn đề: (1) mỗi lần muốn đổi cách nhìn phải chạy lại toàn bộ, (2) chạy lâu nên ta ngại chạy lại và ngồi nhìn output cũ tưởng còn đúng.

| Tầng | Vai trò | Vòng đời |
|---|---|---|
| `scripts/` | Phòng thí nghiệm — **CÁCH TÍNH** | Sống lâu, tái sử dụng ở sprint sau |
| `notebooks/` | Sổ tay thí nghiệm — **QUÁ TRÌNH NGHĨ** | Gắn 1 sprint, giữ cả vết sai |
| `docs/adr/` | Báo cáo chính thức — **KẾT LUẬN** | Đọc lại sau nhiều tháng |

**Cách tôi hiểu ba tầng này — như một quy trình y tế:**

`scripts/` là **cái máy xét nghiệm** đã được cài đặt sẵn để tính ra các chỉ số. Nó không giải thích gì, chỉ chạy và cho ra số.

`notebooks/` là lúc **bác sĩ đọc các chỉ số đó** và viết giấy giải phẫu bệnh — tình trạng tim thế nào, gan thế nào, từng chỉ số nói lên điều gì.

`docs/adr/` là **giấy kết luận chẩn đoán và điều trị** — tổng hợp từ nhiều giấy giải phẫu bệnh để đưa ra quyết định cuối cùng.

Ba tầng, ba mức độ chưng cất khác nhau. Máy không diễn giải, giấy giải phẫu không kết luận, và giấy chẩn đoán không lặp lại từng con số.

**Hợp đồng nối script ↔ notebook:** `sprint_3_5_grid.csv` + `_equity.parquet` + `_meta.json`. Notebook kiểm **sha256** của 7 file nguồn trước khi đọc — kế thừa contract Module 1 *"cache không được sống lâu hơn nguồn gốc"*.

**Tiêu chí tách (không bắt buộc mọi sprint):** tách khi thoả ít nhất một — (a) >30 lần chạy hoặc >1 phút, (b) kết quả tái dùng ở sprint sau, (c) muốn thử nhiều cách nhìn trên cùng bộ kết quả.

---

## 3. Verification

### 3.1 Test suite — 153 tests pass (100 cũ + 53 mới)

| File | Tests | Nội dung |
|---|---|---|
| test_stops.py | 21 | ATR, state machine, gap fill, trailing, lock, anti-look-ahead |
| test_engine_risk.py | 11 | Backward compat, two-leg cost timing, guardrails |
| test_risk_extensions.py | 14 | Trigger intrabar/close, lock flag, Ulcer/Martin/TIM |
| (cũ: engine/metrics/wrapper/sizing) | 100+ | Không đổi |

### 3.2 Anti-look-ahead — verified

`test_future_data_does_not_change_past_decisions`: cắt chuỗi 300→200 bar, assert mọi quyết định trước điểm cắt **giống hệt**. Đây là test quan trọng nhất của sprint — nếu nó đỏ, mọi con số phía sau vô nghĩa.

### 3.3 Golden test gap — backtest phải BIẾT ĐAU

Dựng kịch bản: giá đứng 100, hôm sau **gap mở cửa 80** rồi hồi lên đóng 95.

- `asset_return` = −5% (thị trường)
- `strategy_return` = **−20%** (ta thoát tại 80)

Nếu con số này ra −5%, backtest đang nói dối.

### 3.4 Guardrail chống double-count

Engine **raise ValueError** nếu `StopConfig.exit_slippage != 0` khi engine đã có slippage. Bài học Sprint 3.3 được mã hoá thành chốt chặn, không phải ghi chú.

---

## 4. Discoveries — Bài học riêng Sprint 3.5

Sprint 3.5 phát hiện **4 discoveries mới** (23-26, kế thừa 22 từ ADR trước). Kết quả hypothesis: **2 bác bỏ hoàn toàn, 3 bác bỏ một nửa, 1 đúng** — tỷ lệ bác bỏ còn cao hơn Sprint 3.4.

### 4.0 Bảng đối chiếu dự đoán vs thực tế

| | Nội dung | Dự đoán | Thực tế |
|---|---|---|---|
| H1 | SMA: stop cải thiện CAGR/TIM | Đúng | **Một nửa** — longonly ĐÚNG (13/20), longshort BÁC BỎ (6/20) |
| H2 | RSI: stop làm giảm CAGR/TIM | Đúng | **ĐÚNG mạnh** — 0/20 vượt baseline ở cả hai biến thể |
| H3 | lock tốt hơn free | Đúng | **BÁC BỎ** — free thắng 5/8 |
| H4 | n_stops giảm đơn điệu + chậm dần | Đúng | **Một nửa** — đơn điệu 14/16 ✅, chậm dần 3/16 ❌ |
| H5 | close ít quét hơn, thoát tệ hơn | Đúng | **Một nửa** — "thoát tệ hơn" 4/4 ✅, "ít quét hơn" chỉ đúng ở RSI |
| H6 | tồn tại vùng k phẳng | Đúng | **BÁC BỎ** — 16/16 DỐC, nhưng SMA đơn điệu = quy luật thật |
| 7b | vế short làm hiệu ứng stop rõ hơn | (mới) | Nhiều stop hơn (24 vs 11) nhưng **tệ hơn** |

### 4.1 Discovery 23: "Con cua 2 càng" áp cho cả cơ chế LOCK (H3 bác bỏ)

**Prediction:** lock=True tốt hơn free trên cả hai chiến lược (tránh mua-bán liên tục).

**Thực tế: free thắng 5/8, và pattern hoàn toàn có quy luật.**

| Strategy | mode | lock | free | Winner |
|---|---|---:|---:|---|
| SMA_longonly | atr_fixed | **+20.19%** | +12.42% | lock |
| SMA_longonly | trailing | **+11.46%** | +5.45% | lock |
| SMA_longshort | atr_fixed | **−11.91%** | −15.08% | lock |
| SMA_longshort | trailing | −26.92% | **−19.69%** | free |
| RSI_longonly | atr_fixed | −12.13% | **+32.64%** | free |
| RSI_longonly | trailing | −33.74% | **+27.24%** | free |
| RSI_longshort | atr_fixed | −23.78% | **−7.23%** | free |
| RSI_longshort | trailing | −29.95% | **−12.01%** | free |

**Bằng chứng quyết định:** `RSI_longonly` có **cùng 2 lần bị quét** ở cả lock lẫn free, nhưng chênh **45 điểm phần trăm**. Khác biệt KHÔNG đến từ cú cắt — nó đến từ **những gì xảy ra SAU cú cắt**.

**Diễn giải.** Nhìn kỹ vào `RSI_longonly`: lock và free đều có đúng 2 lần stop nhưng hiệu suất chênh lệch rất lớn. Nếu nói stop phát huy hiệu quả thì không đúng — cái tạo ra khác biệt là **bản chất hành động của strategy sau khi stop**.

Ngay lúc bị stop, với mean-reversion thì đường giá đang ở chỗ **xa mean nhất** — vào lệnh lúc này mới là lúc có nhiều return nhất. Lock chặn đúng khoảnh khắc đó. Với momentum thì ngược hẳn: bị stop nghĩa là xu hướng đã gãy, vào lại là tự nộp mạng.

⟹ **"Con cua 2 càng" không chỉ áp cho stop-loss, nó áp cho cả cơ chế lock.** Cùng một công cụ, hai càng ngược chiều nhau tuỳ loại chiến lược.

### 4.2 Discovery 24: Stop-loss KHUẾCH ĐẠI edge, không TẠO edge (7b)

| Biến thể | baseline CAGR/TIM | TIM | Δ do stop |
|---|---:|---:|---:|
| **SMA_longonly** | **+12.66%** | 68% | **+2.24%** |
| SMA_longshort | −13.38% | 100% | −4.53% |
| RSI_longshort | −1.01% | 24% | −25.66% |
| RSI_longonly | +36.83% | 3% ⚠️ | −54.46% |

`SMA_longonly` là biến thể **duy nhất có edge dương thật**, và cũng là biến thể duy nhất stop cải thiện được. Phanh không làm xe chạy nhanh hơn.

**Vì sao SMA_longshort mất edge:** ORCL 2020-2024 là bull market. Vế short (thay FLAT bằng SHORT) là cược ngược xu hướng dài hạn — nó phá huỷ edge mà vế long tạo ra. Stop-loss không cứu được điều đó.

**Diễn giải.** Stop-loss giống hệt sizing ở điểm cốt lõi: **cả hai đều là khuếch đại, không cái nào đưa ra edge.** Sprint 3.4 đã học điều này ở tầng position sizing (D22), Sprint 3.5 gặp lại đúng nó ở tầng risk control. Hai sprint liên tiếp, hai tầng khác nhau, cùng một kết luận — điều đó khiến tôi tin đây là một nguyên lý chứ không phải trùng hợp.

### 4.3 Discovery 25: "Chậm dần" theo k là ảo tưởng (H4 bác bỏ một nửa)

**Prediction (từ trực giác Bước 2):** "1→1.5 giảm rất lớn, 1.5→2 giảm không đáng kể" — quy luật hiệu suất giảm dần.

**Thực tế: đơn điệu 14/16 ✅ nhưng chậm dần chỉ 3/16.**

Dòng phản bác rõ nhất:

```
SMA_longonly  atr_fixed  close   [9, 8, 7, 6, 5]   ← tuyến tính hoàn hảo
```

Chỉ RSI_longshort có chậm dần thật (`[16, 12, 8, 7, 6]`) — 1 trong 16.

**Ý nghĩa phương pháp:** đây chính là trực giác khiến tôi từng muốn thu grid về {1.5, 1.6}. Nếu chạy grid hẹp, ta sẽ **không bao giờ biết** trực giác này sai. Grid rộng thắng grid hẹp không phải vì tìm được k tốt hơn, mà vì nó cho phép **bác bỏ** một niềm tin.

**Diễn giải.** Khi có một giả thuyết, hoặc khi đọc được một lý thuyết trong sách, phải kiểm chứng bằng thực nghiệm rồi mới đi đến kết luận — không áp dụng thẳng vào trading. Có rất nhiều yếu tố khiến một giả thuyết đúng trên giấy không còn đúng trong thực tế: strategy nào? regime nào? tài sản nào? Bài học này lặp lại Meta-16, nhưng lần này chính trực giác của tôi là thứ bị bác bỏ.

### 4.4 Discovery 26: Trigger `close` luôn thoát đau hơn, nhưng không phải lúc nào cũng ít bị quét (H5 bác bỏ một nửa)

| Strategy | quét intrabar | quét close | thoát intrabar | thoát close |
|---|---:|---:|---:|---:|
| RSI_longonly | 2 | **1** | −2.00% | **−2.23%** |
| RSI_longshort | 13 | **10** | −2.00% | **−2.23%** |
| SMA_longonly | 11 | 11 | −11.55% | **−13.50%** |
| SMA_longshort | 24 | 24 | −11.55% | **−13.50%** |

"Thoát tệ hơn" đúng **4/4**. "Ít quét hơn" chỉ đúng với RSI; SMA **bằng nhau**.

Giải thích: SMA nắm vị thế dài và ít đổi hướng, nên cú thủng stop của nó thường đủ lớn để **cả hai trigger cùng bắt được** — râu nến không tạo khác biệt. RSI vào/ra liên tục ở vùng biên nên nhạy với nhiễu intraday hơn.

**Diễn giải.** Kết luận này chưa đủ vững để đưa vào hệ thống thật. Cần kiểm chứng trên nhiều ticker và nhiều regime hơn rồi mới dám nói `close` hay `intrabar` tốt hơn — hiện tại ta chỉ có một cổ phiếu trong một thị trường tăng.

---

## 5. Ghi chú lý thuyết — Ba thứ stop-loss KHÔNG làm được

Phần này ghi lại các cảnh báo lý thuyết mà backtest daily **không mô phỏng được**, để không đọc kết quả sprint này lạc quan quá mức.

**5.1 Gap risk — stop-loss không cap được lỗ.** Chan dẫn Flash Crash 6/5/2010: sell-stop trên Accenture (doanh thu tỷ đô) khớp ở **$0.01** vì market maker rút thanh khoản. Trong dữ liệu ORCL, cú thoát đau nhất là **−11.55%** trong khi stop lý thuyết chỉ cách entry ~3.15% (k=1.5 × ATR 2.1%) — **gấp 3.7 lần**. Ngày 17/03/2020: ta bị quét ở −8.05% trong khi thị trường ngày đó **+9.69%**.

**5.2 Stop hunting.** HFT cố tình đẩy giá tới vùng round-number nơi stop tụ lại, kích hoạt hàng loạt, rồi đảo chiều. Backtest daily không mô phỏng được.

**5.3 Survivorship bias trong kết luận "MR không hợp stop".** Ta thấy stop hại MR vì catalog chỉ chứa các MR *sống sót*. Một chuỗi MR có thể **đổi phe** thành trending vĩnh viễn — lúc đó stop là thứ duy nhất cứu khỏi lỗ 100%. Khuyến nghị của Chan: với MR đặt stop **rộng hơn max intraday drawdown lịch sử** — bình chữa cháy treo tường, không phải công cụ dùng hằng ngày.

---

## 6. Meta-Bài học Sprint 3.5

### 6.1 Meta-lesson 17: Test kiểm tính đúng CỤC BỘ, không kiểm tính nhất quán HỆ THỐNG

153 test xanh vẫn không phát hiện được **hai lỗi cùng loại** trong một sprint:

1. `drawdown_metrics.py` định nghĩa CAGR bar-based, `metrics.py` calendar-based → lệch 0.4 điểm %
2. Script experiment tự viết lại signal, khác với `src/features/` của Module 2

Cả hai đều do **Architect phát hiện bằng câu hỏi kiến trúc**, không phải do test.

> Test hỏi *"module này có làm đúng việc của nó không?"*
> Chỉ con người mới hỏi *"hai module có đang nói cùng một ngôn ngữ không?"*

**Hành động:** `SOURCE_FILES` trong script hash cả `momentum.py`/`rsi.py`; thêm assert `cagr_per_exposure == cagr / TIM` để chặn định nghĩa CAGR thứ hai.

### 6.2 Meta-lesson 18: BA hình dạng bề mặt, không phải hai

Tiêu chí ban đầu ("biên độ <15% = phẳng = quy luật") **quá thô** — nó gộp nhầm quan hệ thật vào nhóm nhiễu.

| Hình dạng | Ý nghĩa | Hành động |
|---|---|---|
| Phẳng | k không quan trọng | Chọn k nào cũng được |
| **Dốc + đơn điệu** | k có quan hệ **thật** | Chọn theo hướng, tin được |
| Dốc + **loạn** | nhiễu | Không tin ô nào |

Ví dụ: `SMA_longonly trailing intrabar` Ulcer `[6.9, 9.0, 9.9, 10.5, 12.7]` — biên độ 59% nên bị máy dán nhãn "DỐC", nhưng tăng đơn điệu tuyệt đối ⟹ quy luật thật. Còn `RSI_longonly atr_fixed intrabar` `[5.4, 5.1, 7.6, 8.5, 5.1]` — nhảy loạn ⟹ nhiễu.

**Architect đọc đúng cả hai bằng mắt; tiêu chí máy đọc sai cả hai.**

### 6.3 Meta-lesson 19: Metric mới phải được kiểm ở VÙNG BIÊN trước khi tin

`cagr_per_exposure` giải quyết được confound time-in-market, nhưng **nổ khi TIM → 0**.

`RSI_longonly` có TIM = **3%** (≈36 bar trên 1197 trong 5 năm). Chia CAGR cho 0.03 phồng con số lên 33 lần:

- Hiển thị: 36.83% → **CAGR thật ≈ 1.1%**
- SMA_longonly: 12.66% × 0.68 → **CAGR thật ≈ 8.6%**

RSI_longonly **không hề tốt hơn** — đó là ảo ảnh mẫu số nhỏ.

**Hành động:** chỉ so sánh `cagr_per_exposure` khi TIM > 10%, và luôn báo cáo CAGR thô kèm theo.

### 6.4 Meta-lesson 20: Heatmap chỉ được đọc THEO HÀNG NGANG

Bài học về việc đọc heatmap: chỉ được đọc **theo hàng ngang** — cùng một strategy, k thay đổi. So sánh **theo cột dọc** giữa các strategy khác nhau là vô nghĩa, vì mỗi strategy có baseline khác nhau và tính chất giao dịch khác nhau.

Ví dụ cụ thể trong sprint này: `RSI_longonly` có Ulcer ~5 còn `SMA_longshort` có Ulcer ~30. Nhìn thoáng qua tưởng RSI tốt hơn gấp 6 lần, nhưng thực ra RSI chỉ ở trong thị trường 3% thời gian — nó không có cơ hội để tạo drawdown. Hai ô ở hai hàng khác nhau không so sánh trực tiếp được, dù chúng nằm trên cùng một thang màu.

---

## 7. Signature Concepts Sprint 3.5

### 7.1 Concept 1 — "Chiếc áo mưa": stop-loss chỉ hợp với đúng thời tiết

> *Stop-loss như một chiếc áo mưa — chỉ phù hợp khi đi dưới mưa, không phù hợp khi đi dưới trời nắng.*
>
> *Nếu cố chấp mặc áo mưa lúc trời nắng thì sẽ bị **nóng** (chi phí giao dịch mỗi lần bị quét) và **chậm lại** (mất những cú hồi tự nhiên trong lúc bị khoá).*
>
> *Áo mưa chỉ thật sự hữu ích khi trời mưa — tức khi strategy có edge dương.*
>
> ⟹ **Mỗi strategy có một loại stop-loss riêng, và có khi không dùng lại hiệu quả hơn.**

Bằng chứng số: RSI mặc áo mưa lúc nắng kéo CAGR/TIM từ −1.01% xuống −26.67%. SMA_longonly đi trong mưa được áo mưa che, +2.24%.

### 7.2 Concept 2 — "Cầu chì vs cầu dao tổng"

Stop-loss cấp **vị thế** = cầu chì cho một ổ điện: một thiết bị chập, cầu chì đó nhảy, phần còn lại của nhà vẫn sáng.

Circuit breaker cấp **tài khoản** = cầu dao tổng: khi tổng dòng vượt ngưỡng nguy hiểm, cắt sạch — chấp nhận tối để tránh cháy nhà.

Đây là lý do circuit breaker **không** thuộc Sprint 3.5: khác đối tượng bảo vệ, khác tần suất (liên tục vs một lần trong đời chiến lược).

### 7.3 Concept 3 — "Cái rọ bị lủng"

> *Có signal tốt mà không có risk control thì như **bắt cá bỏ vào cái rọ bị lủng** — cá vào bao nhiêu cũng trôi hết ra ngoài.*

Ẩn dụ này bổ sung cho "chiếc áo mưa" ở một góc khác: áo mưa nói về *khi nào nên dùng* stop-loss, còn cái rọ nói về *vì sao phải có* một cơ chế giữ lại lợi nhuận. Signal là công đoạn bắt cá; risk control là chất lượng cái rọ. Hai việc khác nhau, và làm giỏi việc thứ nhất không bù được việc thứ hai.

---

## 8. Deferred cho Sprint sau

| Nội dung | Lý do defer | Sprint |
|---|---|---|
| Circuit breaker cấp tài khoản | Cần equity path; cùng nhà với CPPI & Risk of Ruin | 3.7 |
| Dynamic ATR cho trailing | Thêm một chiều biến động + mầm look-ahead mới | 3.5b? |
| Stop cho MR đặt rộng hơn max intraday DD | Cần walk-forward để tránh fit vào quá khứ | 3.6 |
| Kiểm định kết luận trên regime khác | ORCL 2020-2024 là bull market — kết luận có thể regime-specific | 3.6 |
| Ngưỡng sàn TIM cho `cagr_per_exposure` | Metric mới cần kiểm ở vùng biên | 3.2b |

### 8.1 Hạn chế đã biết của Sprint 3.5

- **Một ticker, một regime.** Mọi kết luận đến từ ORCL 2020-2024 (bull market). Chưa biết chúng có sống sót ở regime khác không.
- **Heatmap chỉ đọc được THEO HÀNG NGANG.** So sánh dọc giữa các strategy vô nghĩa vì baseline khác nhau.
- **Timing borrow cost tại bar bị stop** vẫn tính đủ 1 bar (bảo thủ, hơi dư ~0.012% mỗi lần stop khi đang short).
- **`RSI_longonly` với TIM 3%** có mẫu quá nhỏ để kết luận thống kê.

---

## 9. Kết luận

Sprint 3.5 lắp được chân phanh cho hệ thống, nhưng bài học lớn nhất lại là: **phanh không thay thế được kĩ năng lái xe(signal).** Chỉ có `SMA_longonly` — biến thể duy nhất có edge dương thật — được stop-loss cải thiện. Ba biến thể còn lại đều tệ đi.

Vì vậy câu hỏi tôi đặt ra ở đầu sprint, *"stop-loss có tốt không?"*, hoá ra là **câu hỏi sai**. Câu hỏi đúng phải là: *"stop-loss có hợp với LOẠI chiến lược này, trong REGIME này, với mức edge sẵn có này không?"*

Về mặt phương pháp, đây là sprint có tỷ lệ bác bỏ cao nhất từ đầu dự án: 2 bác bỏ hoàn toàn, 3 bác bỏ một nửa, chỉ 1 đúng trọn vẹn. Và điều đáng giá nhất là **grid rộng đã tự chứng minh giá trị của nó** — nếu tôi giữ ý ban đầu chỉ quét k ∈ {1.5, 1.6}, tôi sẽ không bao giờ biết trực giác "hiệu suất giảm dần" của mình là sai.

Meta-16 được xác nhận thêm một lần: trong Quant, trực giác phải đi qua thực nghiệm mới thành kết luận — kể cả khi trực giác đó là của chính mình và nghe rất hợp lý.

**Trạng thái Module 3:** 5/10 sprints hoàn thành.

```
✅ 3.1 Backtest Engine      ✅ 3.2 Performance Metrics
✅ 3.3 Transaction Costs    ✅ 3.4 Position Sizing
✅ 3.5 Risk Controls        ⬜ 3.2b Orthogonal Metrics
⬜ 3.5b Regime Detection    ⬜ 3.6 Walk-Forward
⬜ 3.6b Deflated Sharpe     ⬜ 3.6c Bootstrap
⬜ 3.7 Leverage & Risk of Ruin
```

**Tests:** 153 pass. **Artifacts:** `sprint_3_5_grid.csv` (164 backtest), `_equity.parquet`, `_meta.json`, 7 figures.
