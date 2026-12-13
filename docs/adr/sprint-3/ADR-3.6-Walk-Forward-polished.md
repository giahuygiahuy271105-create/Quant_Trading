# ADR-3.6 — Walk-Forward Analysis

| | |
|---|---|
| **Sprint** | 3.6 — Walk-Forward Analysis |
| **Trạng thái** | ĐÃ CHỐT |
| **Ngày** | 2026-09-05 |
| **Dữ liệu** | SPY 2007-01-03 → 2024-12-30, 4.529 bar |
| **Tests** | 202 → **233** pass |
| **Kết quả** | **ÂM** — thứ ba liên tiếp, sau 3.5b và 3.5c |

---

## 1. Mục tiêu module

Sprint này ra đời từ ba lý do hội tụ.

**(a) Món nợ Sprint 2.2.** ADR-2.2 kết lại bằng một câu hỏi treo: *"SMA(20,50),
RSI(14) có generalize từ 2020–2022 sang 2023–2024 không?"* Treo suốt bốn sprint
vì chưa có công cụ để trả lời.

**(b) Meta-28 đổi bản chất vấn đề.** Look-ahead ở Sprint 3.5c làm kết quả **SAI**
chứ không làm **ĐẸP** — nó đổi cả dấu. Walk-forward do đó không chỉ chống lạc
quan; nó chống **sai**.

**(c) Nợ tham số tích luỹ tám sprint.** SMA(20,50), RSI(14) với bốn ngưỡng, Kelly
fraction, vol target, ATR k, ngưỡng sideway, vol percentile — tất cả được chọn
trên **cùng một bộ dữ liệu**, chưa từng kiểm out-of-sample một cách có hệ thống.

Nhưng lý do sâu nhất khiến tôi cho sprint này là cấp thiết không nằm ở ba gạch
đầu dòng trên. Nó nằm ở một nguyên lý:

> **Không có một bộ tham số hay một cấu hình cho tất cả. Nó phải thay đổi dựa
> theo cái bản chất game mà nó muốn thắng — tất cả mọi thứ đều chung một nguyên
> lý như vậy.**

Nếu nguyên lý đó đúng, thì việc đi tìm "bộ tham số tốt nhất" trên một khúc lịch
sử là một hành động cần được nghi ngờ ngay từ đầu, chứ không phải một quy trình
đương nhiên đúng. Sprint 3.6 tồn tại để kiểm chính hành động đó.

### Câu hỏi cốt lõi

> *"Tham số chọn trên quá khứ có còn hoạt động ở tương lai không — và ta mất bao
> nhiêu hiệu suất khi kiểm một cách trung thực?"*

### Điều phải giữ trong đầu suốt tài liệu này

Walk-forward **không đo chiến lược, nó đo QUY TRÌNH chọn tham số**. Nó chấm điểm
chính hàm `argmax` mà ta viết ra.

**Ẩn dụ: ông trạch viên.** Ta không hỏi *"Messi có giỏi không?"* — ta hỏi *"ông
tuyển trạch viên chọn cầu thủ có giỏi không?"* Không xem một cầu thủ cụ thể nào
cả. Xem: mùa 2020 ổng chọn ai, mùa 2021 người đó chơi thế nào; mùa 2021 ổng chọn
ai, mùa 2022 người đó chơi thế nào. Làm mười bốn lần rồi tổng kết.

Hệ quả trực tiếp: **sprint này không sản xuất ra một bộ tham số nào để đem đi
dùng.** Rút một θ\* ra khỏi đây là hiểu sai công cụ.

---

## 2. Specs đã khoá (tiền đăng ký, trước khi thấy số)

| # | Quyết định | Giá trị đã chốt |
|---|---|---|
| Q1 | Thiết kế | **rolling = CHÍNH** (chọn bằng lý thuyết), anchored = tham chiếu |
| Q2 | train / test / step | 1.008 / 252 / 252 → **14 fold** |
| Q3 | Lưới | Phương án A đối xứng, 3 trục, **119 điểm** |
| Q4 | Chiến lược | RSI canonical (long/short) |
| Q5 | Metric | Sharpe **số học** (`compute_sharpe_arithmetic`) |
| Q6 | Tiêu chí | **Trung vị + phân tán** của Degradation; < 0,5 → overfit nặng |
| Q7 | Baseline | RSI canonical cố định + buy-and-hold, đo trên **cùng lát test** |
| Q8 | Purge / embargo | 21 bar / 0 (embargo inert trong walk-forward tuần tự) |
| Q11 | Biên fold | **Thừa kế** vị thế |
| Q12 | Chi phí | ADR-3.3: commission 0,1%, slippage 0,05%, borrow 3% |
| Q13 | Stop / sizing | TẮT |
| Q14 | argmax | bỏ NaN → max → phá hoà bằng **gần canonical nhất** → toàn NaN: fallback |

**Lý do chọn rolling bằng lý thuyết, ghi trước khi chạy:** RSI là mean-reversion
holding ngắn; edge của nó đến từ vi cấu trúc thị trường **hiện tại** — mức nhiễu,
tốc độ hồi giá — nên dữ liệu 2008 không nói gì về cách SPY hồi giá năm 2023.

### Câu Specs khó quyết nhất

Q2 — chia train và test.

> Vấn đề khó quyết nhất là việc chia train và test sao cho cân bằng và hợp lý.
> Không để train quá ít thì không đủ tin cậy bộ tham số, nhưng quá dài thì có
> thể sẽ ít đi tập test. Tôi dựa vào độ tối ưu của cả hai, làm sao cho cân bằng
> để vừa đủ tin cậy vừa đủ cho tập test.

Kết quả của cân bằng đó: 14 fold, mỗi lát test 252 bar. Cái giá phải trả nằm ở
mục Giới hạn (4).

---

## 3. Bước CHALLENGE

| # | Dev bắt được | Kết quả |
|---|---|---|
| C1 | Baseline SMA mâu thuẫn với chiến lược RSI | Sửa sang RSI canonical |
| C2 | Q5 chưa thực sự trả lời (mới đồng ý "khoá trước") | Chốt Sharpe |
| C3 | `sharpe = (CAGR − r_f)/vol` méo theo độ dài cửa sổ | Thêm `compute_sharpe_arithmetic` |
| C4 | Purge/embargo của Lopez de Prado không ánh xạ được — hệ thống không có nhãn | Purge 21 bar cố định; embargo raise |
| C5 | "Thử cả hai thiết kế" chính là Bẫy 1 | Khoá quy tắc quyết định số 2 |
| C6 | Q2 và Q6 kéo ngược nhau → chỉ 14 fold | Chấp nhận, ghi làm giới hạn |
| C7 | Chưa nói đếm **cái gì** để bàn giao 3.6b | Ghi cả ba con số có nhãn |

**Dev tự đính chính một lập luận của chính mình.** Monte Carlo tiền kiểm cho thấy
xu hướng giả theo fold có mặt ở **cả hai** định nghĩa Sharpe, không riêng bản đi
qua CAGR — lợi ích của việc thêm hàm mới nhỏ hơn Dev đã trình bày khi thuyết phục.
Quyết định vẫn đúng, nhưng vì lý do khác: bất biến theo độ dài cửa sổ, và là định
nghĩa mà DSR ở Sprint 3.6b bắt buộc phải có.

---

## 4. Hai vòng — báo cáo SONG SONG, không thay thế

### Vòng 1 và lý do phải có vòng 2

| | rolling (CHÍNH) | anchored (tham chiếu) |
|---|---:|---:|
| WFE | 0,029 | 0,325 |
| Degradation trung vị | −0,071 | **+0,883** |
| Fold không đo được OOS | 5/14 | — |
| Fold có hoà | 5/14 | 2/14 |

Chẩn đoán qua Hình 2 và Hình 5: nguyên nhân **không phải** "thị trường đổi", mà
là **lỗ hổng trong thước đo**.

Sharpe đếm **BAR**, không đếm **LỆNH**. Một bộ tham số đứng ngoài 95% thời gian
có 987 quan sát nhưng khoảng 940 trong đó là số 0 tuyệt đối. Mean nhỏ, std cũng
nhỏ, và tỉ số giữa hai số nhỏ có thể rất lớn — dựng lên từ vài chục quan sát thật.

Với 119 lựa chọn, `argmax` tìm ra đúng thứ nó được thưởng: **bộ tham số giao dịch
ít nhất và may nhất**. Nó dồn về `d_entry = 30` (ngưỡng RSI 20/80) kèm
`window = 28`; RSI cửa sổ dài nén về 50 nên gần như không chạm biên. Kết quả:
**5/14 fold, θ\* không vào một lệnh nào trong cả năm test.**

Chế độ hỏng này **không mới**. Sprint 3.2b đã gặp đúng nó ở `cagr_per_exposure`
(Meta-19) và dựng `MIN_TIM_FLOOR = 0.10`. Vòng 1 hỏng vì chốt chặn đó **không
được mang theo** sang Sharpe.

### Vòng 2 — chốt chặn phơi nhiễm, và cái giá của nó

Thêm điều kiện vào bước **chọn**: `TIM(train) < 0,10 → NaN`, loại khỏi `argmax`.

**Cái giá, không giấu:** thiết kế này được sửa **SAU** khi đã thấy kết quả vòng 1,
nên kém tin cậy hơn vòng 1 về mặt phương pháp. Điều duy nhất giữ lại được tính tin
cậy là `0.10` **không do vòng 2 bịa ra** — nó là `MIN_TIM_FLOOR` đã tồn tại trong
`_core.py` từ Sprint 3.2b, và **chỉ đúng một giá trị được thử**.

### Đánh giá của Architect về quyết định chạy vòng 2

> Tôi cảm thấy không thoải mái lắm, vì ta không rào trước về vấn đề TIM của bộ
> tham số được chọn. Ta phải suy nghĩ kĩ ở đoạn tiền thực nghiệm, suy nghĩ và đưa
> ra các tiền đề rồi mới chạy. Mà nếu chạy rồi mới lên vấn đề thì điều chỉnh.

Ghi lại nguyên văn vì nó là bài học đắt nhất của sprint về mặt quy trình: bước
Specs phải bao gồm cả **ràng buộc về hành vi** của tham số được chọn, không chỉ
ràng buộc về công thức và cấu trúc fold.

---

## 5. Kết quả vòng 2

| | rolling (CHÍNH) | anchored (tham chiếu) |
|---|---:|---:|
| **WFE** | **−0,465** | −1,059 |
| **Degradation trung vị** | **−0,254** (n = 8) | −1,556 |
| IQR / biên độ | 1,162 / [−5,43 ; +3,68] | — |
| Bộ qua chốt chặn | 65–88 / 119 | 70–76 / 119 |
| TIM(train) của θ\* | 10% – 63% | 10% – 67% |
| Fold θ\* KHÔNG giao dịch OOS | **3**/14 | — |
| Fold θ\* giao dịch quá mỏng để đo | **3**/14 | — |
| Fold có hoà | **0**/14 | 0/14 |
| θ\* khác nhau / số lần đổi | 9 / 8 | — |
| Fold chọn đúng canonical | **0**/14 | — |

`n_tied = 0` ở mọi fold là xác nhận cơ học cho chẩn đoán vòng 1: hoà chỉ xảy ra
khi nhiều bộ tham số cùng sinh ra tín hiệu rỗng. Bỏ nhóm bất động đi thì hoà biến
mất hoàn toàn.

### Lợi nhuận trên vùng OOS (2011–2024)

| | |
|---|---:|
| Buy-and-hold | **+498,18%** |
| Walk-forward rolling (CHÍNH) | **+11,92%** — khoảng 0,81%/năm |
| Baseline RSI canonical cố định | −11,03% |
| Walk-forward anchored | −11,23% |

**Nghịch lý cần ghi rõ.** WFE tụt (0,029 → −0,465) mà lợi nhuận lại tăng
(+6,45% → +11,92%). Hai đại lượng không mâu thuẫn — chúng trả lời hai câu hỏi
khác nhau. Degradation đo **chất lượng quyết định theo từng fold**, mỗi fold một
phiếu. Tổng lợi nhuận bị chi phối bởi vài fold phơi nhiễm cao (fold 7: 50,4%;
fold 8: 67,5%). Quy trình kiếm được chút tiền ở vài năm nó tình cờ ở trong thị
trường nhiều, trong khi chất lượng quyết định là âm ở đa số năm. **Đó là beta rơi
rớt, không phải edge.**

---

## 6. Kết luận

> Walk-forward trên SPY 2007–2024, lớp chiến lược RSI ngưỡng đối xứng (lưới 119
> điểm), train trượt 4 năm, tiêu chí chọn là Sharpe số học có chốt chặn phơi nhiễm
> 10%:
>
> **Quy trình chọn tham số không chỉ thất bại trong việc tổng quát hoá — nó tạo ra
> giá trị ÂM.** Sharpe out-of-sample có xu hướng **ngược dấu** với Sharpe in-sample,
> chứ không phải suy giảm về 0. Trung vị Degradation = **−0,254** trên 8 fold đo
> được (IQR 1,162; biên độ −5,43 đến +3,68); WFE = −0,465. Bộ tham số tốt nhất
> trong 4 năm train có xu hướng trở thành bộ thua trong năm kế tiếp — rõ nhất ở
> **fold 7: IS +0,50 → OOS −2,69**, với phơi nhiễm test 50,4%, nên không phải hiệu
> ứng mẫu mỏng.
>
> Kèm một chế độ thất bại **thứ hai, độc lập**: 3/14 fold, θ\* **mất hoàn toàn hành
> vi giao dịch** trên test dù đạt ≥10% phơi nhiễm trên train; thêm 3 fold giao dịch
> quá mỏng để đo được.
>
> Tiêu chí kinh tế nói **cùng hướng** — D33 lần này là xác nhận, không phải phủ
> quyết: +11,92% qua 14 năm ≈ 0,81%/năm, so với buy-and-hold +498%.

### "Mất edge" và "đảo dấu" — phân biệt trung tâm

- **Mất edge** = lời khuyên trở nên **vô nghĩa**. IS dương, OOS quanh 0. Bỏ đi thì
  hoà vốn.
- **Đảo dấu** = lời khuyên trở nên **có hại**. IS dương, OOS âm. Nghe theo thì tệ
  hơn không nghe ai cả.

Ta thấy vế thứ hai. Cơ chế:

> Sự "đảo dấu" xuất hiện, nhìn vào ta thấy được bản chất của nó là việc đi tìm
> tham số tốt nhất, chuyên biệt hoá cho một regime → qua test regime khác →
> hiện tượng đảo dấu, chứ không giảm dần chất lượng.

**Ẩn dụ: không đem theo áo mưa, nhưng ngày mai đã bắt đầu chuyển sang mùa mưa.**

Ẩn dụ này nối thẳng vào **"chiếc áo mưa"** của ADR-3.5. Ở 3.5, câu hỏi là *"có
nên mặc áo mưa không?"* — và câu trả lời là *chỉ khi trời mưa, tức chỉ khi có edge
dương*. Ở 3.6, câu hỏi lùi thêm một bước: ta đã **chọn trang phục tối ưu cho mùa
khô** dựa trên bốn năm quan sát mùa khô. Trang phục ấy không "kém hiệu quả hơn một
chút" khi mùa mưa đến — nó **sai hoàn toàn**. Và ta càng tối ưu nó cho mùa khô,
nó càng sai khi mùa đổi.

Đây cũng là **"con cua 2 càng"** ở một tầng mới. Ở 3.5, cái càng bất đối xứng nằm
ở **công cụ** (stop-loss, lock re-entry). Ở 3.6, nó nằm ở **chính hành động đi tìm
tham số**: RSI luôn làm cùng một việc — mua khi giá xuống sâu — và việc đó kiếm
tiền trong thị trường dập dềnh, mất tiền trong thị trường có xu hướng. Khi `argmax`
chọn bộ ngưỡng khớp nhất với bốn năm dập dềnh, nó đang mài cái càng hợp regime đó
cho thật sắc. Sang năm sau regime đổi, đúng cái càng vừa được mài sắc là cái đang
gây hại.

### ⚠️ Đảo dấu KHÔNG phải cơ hội giao dịch

Không được đọc thành *"vậy làm ngược lại thì lãi"*. Bốn lý do: trung vị âm nhưng
fold 4 (+0,94) và fold 10 (+0,81) dương rõ; IQR 1,162 lớn hơn tín hiệu nhiều lần;
n = 8; chưa có mốc null; và chi phí giao dịch không đảo dấu.

"Đảo dấu" là một phát biểu **chẩn đoán**. Nó **không** là một phát biểu về cơ hội.

### Trả lời món nợ Sprint 2.2

Món nợ được trả **một phần**, và phải ghi rõ phần nào chưa trả.

**Đã trả:** với RSI, câu trả lời là **không** — và mạnh hơn "không". Quy trình
chọn tham số RSI từ dữ liệu quá khứ không chỉ mất tác dụng ở giai đoạn sau; nó
tạo ra giá trị âm.

**Chưa trả, hai chỗ lệch so với câu hỏi gốc:**

| ADR-2.2 hỏi | Sprint 3.6 trả lời trên |
|---|---|
| ORCL, 2020–2022 → 2023–2024 | **SPY, 2007–2024** (đổi dữ liệu chuẩn từ 3.5b) |
| **SMA(20,50)** *và* RSI(14) | **chỉ RSI** (Q4) |

**SMA chưa được kiểm walk-forward lần nào.** Câu hỏi gốc được *tái khung* rồi mới
trả lời — trên tài sản khác, giai đoạn dài hơn, và chỉ cho một trong hai chiến
lược. Không được đọc ADR này thành "nợ 2.2 đã trả xong".

---

## 7. Giới hạn

*(Đặt ở đây, không đẩy xuống cuối — người đọc lại sau nhiều tháng phải biết những
điều này TRƯỚC khi trích dẫn con số −0,254.)*

**(1) Vòng 2 là thiết kế sửa sau khi thấy kết quả.** Kém tin cậy hơn vòng 1 về
phương pháp. Chỉ một giá trị floor được thử, và giá trị đó kế thừa từ Sprint 3.2b.

**(2) Tồn tại một chốt chặn NGẦM khoảng 11,9% trên lát test.** Engine tuân thủ quy
ước "NaN over zero" nên `strategy_return` là NaN ở bar đứng ngoài;
`compute_sharpe_arithmetic` gọi `.dropna()` rồi gặp `MIN_DATA_POINTS = 30`, tức cần
≥ 30/252 ≈ **11,9%** phơi nhiễm mới đo được. Chốt chặn này **không được tiền đăng
ký** và **nghiêm ngặt hơn** cái 10% đã khai báo cho train — thiết kế thực tế bất
đối xứng **ngược chiều** với thiết kế đã ghi. Đây là lý do 3 fold (3, 5, 6) trả NaN
dù có giao dịch.

⟹ **Chiều** của kết luận vững; **độ lớn** −0,254 thì không.
⟹ Quyết định: **ghi làm giới hạn, KHÔNG chạy vòng 3.** Mỗi lần sửa thiết kế sau khi
thấy kết quả lại làm loãng thêm tính tin cậy vốn đã mỏng của vòng 2.

**(3) Chưa hiệu chuẩn mốc null.** Monte Carlo tiền kiểm — DGP dừng, không có gì để
overfit — cho Degradation ~0,81 ở cửa sổ train 987 bar. Mốc thật **không phải 1,0**;
ngưỡng 0,5 đang được so với mốc sai. Hiệu chuẩn tử tế bằng bootstrap khối → Sprint
3.6c. *(−0,254 nằm rất xa dưới 0,81, nên chiều kết luận không đổi.)*

**(4) 14 fold là mẫu nhỏ**, và trung vị chỉ tính trên **8**. Đây là cái giá trực
tiếp của quyết định Q2 — ưu tiên độ tin cậy mỗi fold thay vì số lượng fold.

**(5) Phạm vi hẹp.** Một tài sản (SPY), một họ chiến lược (RSI), ngưỡng **đối xứng**
quanh 50, phơi nhiễm ≥10%, lưới 119 điểm. Chiến lược sự kiện hiếm — vào lệnh 3%
thời gian nhưng vào đúng — bị loại **bằng thiết kế**, không phải bằng bằng chứng.

**(6) Chưa thiết lập:** rằng "anchored không phù hợp với RSI về lý thuyết". Cả hai
thiết kế đều âm; và ít nhất **hai cơ chế** cùng dự đoán đúng thứ tự này — (a) thị
trường không dừng, (b) train dài hơn → `argmax` tìm cực trị sắc hơn → overfit mạnh
hơn. Thí nghiệm này **không tách được** hai cơ chế. Phát biểu đúng phạm vi: *"kết
quả không mâu thuẫn với lý thuyết đã dùng để chọn rolling"*.

---

## 8. Discoveries & Meta-lessons

**D35 — "Mất edge" và "đảo dấu" là hai chẩn đoán khác nhau.** Degradation quanh 0
nghĩa là vô nghĩa; Degradation âm nghĩa là có hại. Chỉ cái thứ hai nói rằng tối ưu
hoá đang **cực đại hoá mức độ phù hợp với một regime** và do đó cực đại hoá luôn
sai số khi regime đổi.

**D36 — Phơi nhiễm không dừng, đo được trực tiếp.** Cùng bộ ngưỡng RSI, cùng tài
sản, khác một năm: fold 7 TIM 14% → **50%**; fold 11 TIM 21% → **0%**. Tính không
dừng không phải suy ra từ Sharpe — nhìn thẳng vào **hành vi**.

**D37 — Tiền đăng ký có giá trị ĐO ĐƯỢC, không phải lập luận suông.** Vòng 1
anchored ra Degradation **+0,883**, hấp dẫn nhất bảng; vòng 2 ra **−1,556**, tệ nhất
bảng. Nếu vòng 1 đảo sang anchored vì "số đẹp hơn", ADR-3.6 bây giờ đang đóng dấu
một kết luận ngược, và nó sẽ được mang sang 3.6b, 3.7, Module P.
**Thứ cứu dự án không phải sự thông minh, mà là một dòng `assert` viết trước khi
thấy số. Dây an toàn.** Nó không làm ta lái giỏi hơn; nó chỉ có tác dụng đúng một
lần, đúng lúc ta không kịp phản ứng.

**Meta-30 — Một giá trị NaN phải kèm LÝ DO nó là NaN.**
`compute_sharpe_arithmetic` có hai đường sinh NaN (mẫu quá nhỏ, σ = 0) gộp vào một
ký hiệu duy nhất → mất thông tin ngay tại chỗ. Vòng 1 mất trọn một lượt vì đọc
"θ\* thua" trong khi thực tế là "θ\* không chơi". Quy ước **"NaN over zero" chống
được lỗi TÍNH TOÁN, nhưng không chống được lỗi DIỄN GIẢI** nếu không kèm chẩn đoán
(`tim_train`, `tim_test`, `n_eligible`).

**Meta-31 — Chốt chặn dựng cho metric A phải được rà lại cho mọi metric cùng chế độ
hỏng.** `MIN_TIM_FLOOR` sinh ra ở 3.2b cho `cagr_per_exposure`. Sharpe có **đúng
cùng** chế độ hỏng — mẫu số nhỏ khi phơi nhiễm → 0 — nhưng không được bảo vệ.
**Meta-17 tái diễn:** 226 test xanh không phát hiện được, vì test kiểm tính đúng
**cục bộ**, không kiểm tính nhất quán **hệ thống**.

**Meta-32 — Ràng buộc do mình đặt ra sẽ bị `argmax` ép sát.** Dựng rào ở 10% thì
8/14 fold chọn θ\* có TIM 10,1%–14,1%. Chốt chặn đổi được **giới hạn**, không đổi
được **khẩu vị**. Mọi kết luận chạm biên ràng buộc chỉ đúng "với ràng buộc đó" —
**"cái lưới 10m trong hồ 100m"** ở dạng mới.

---

## 9. Trade-off & những gì bị loại bỏ

| Đã chọn | Đã loại | Lý do |
|---|---|---|
| Rolling làm CHÍNH | Anchored làm chính | Lý thuyết: RSI mean-reversion, edge từ vi cấu trúc hiện tại |
| 14 fold, mỗi fold 252 bar | ~32 fold, mỗi fold 126 bar | Q2 ưu tiên độ tin cậy mỗi fold |
| Lưới A đối xứng, 119 điểm | Lưới B bất đối xứng, ~500–900 | "Hẹp và sạch"; giảm 5× số trial vào DSR |
| Thêm `compute_sharpe_arithmetic` | Giữ Sharpe-qua-CAGR / ràng buộc test ≥ 252 | Bất biến độ dài cửa sổ; là định nghĩa DSR cần ở 3.6b |
| Purge 21 bar cố định | Purge = max trade duration | Hệ thống không có nhãn; max duration phụ thuộc tham số → vòng tròn |
| Chốt chặn CHỈ trên train | Chốt chặn đối xứng cả test | Nhiệm vụ là ngăn `argmax` bị lừa khi CHỌN, không phải phủ nhận phơi nhiễm mỏng OOS |
| Ghi giới hạn (2), không chạy vòng 3 | Vòng 3 với `min_data_points` tường minh | Sửa thiết kế lần ba sau khi thấy kết quả sẽ làm loãng hết tính tin cậy |
| Không hiệu chuẩn null ở 3.6 | Hiệu chuẩn ngay bằng Monte Carlo IID | Meta-26: dữ liệu giả thiếu volatility clustering → mốc null sai. Bootstrap khối thuộc 3.6c |
| borrow 3% (realistic) | borrow 10% (stress) | Giữ "hẹp và sạch"; borrow là trục thiết kế thật vì RSI có vế short |

---

## 10. Bàn giao sang 3.6b / 3.6c

**Số phép thử ghi trong `meta.json`, ba con số có nhãn:**

| Nhãn | Giá trị | Dùng cho |
|---|---:|---|
| `grid_size` | **119** | **DSR ở 3.6b** (Bailey & Lopez de Prado 2014) |
| `argmax_calls_per_design` | 1.666 | chỉ truy vết, KHÔNG dùng cho DSR |
| `wfa_designs` | 2 | Bonferroni cấp kết luận sprint |

⚠️ Hai thiết kế dùng **các lát test giống hệt nhau**, chỉ khác train → tương quan
rất mạnh, **không phải hai phép thử độc lập**. Nhân đôi ngưỡng Bonferroni là quá
bảo thủ.

**Không cộng dồn** với 3.5b/3.5c: giả thuyết gốc khác nhau — *"tối ưu tham số có
tạo giá trị không"* ≠ *"regime detection có tạo giá trị không"*.

**Việc 3.6c phải làm:** hiệu chuẩn mốc null bằng **bootstrap khối** trên chính
return của SPY (giữ volatility clustering), thay vì Monte Carlo IID.

---

## 11. Artifact & mã nguồn

```
src/validation/__init__.py
src/validation/splitters.py          sinh fold, purge, kiểm rò rỉ
src/validation/walk_forward.py       panel, argmax, chốt chặn, WFE, ghép equity
src/backtest/metrics/ratios.py       + compute_sharpe_arithmetic (schema cũ nguyên vẹn)
scripts/experiment_sprint_3_6.py     tiền đăng ký + artifact + meta.json (sha256)
notebooks/03_06_walk_forward.py      6 hình
tests/test_walk_forward.py           31 test
results/backtest/sprint_3_6_*.{csv,parquet,json}
```

**Sáu hình:** (1) cấu trúc fold — (2) IS vs OOS theo fold — (3) phân phối
Degradation — (4) equity vs 2 baseline — (5) bản đồ nhiệt θ\* — (6) phơi nhiễm của
θ\*. *Hình 6 không có ở vòng 1, và chính vì thiếu nó mà vòng 1 mất một lượt để nhận
ra "θ\* thua" thực chất là "θ\* không chơi" (Meta-30).*

---

## 12. Ẩn dụ dùng trong ADR này

| Ẩn dụ | Ý nghĩa |
|---|---|
| **Ông trạch viên** | Walk-forward đo quy trình chọn tham số, không đo chiến lược |
| **Không đem theo áo mưa nhưng ngày mai đã bắt đầu chuyển sang mùa mưa** | Đảo dấu: tối ưu cho một regime → regime đổi → sai hoàn toàn, không phải kém dần |
| **Con cua 2 càng** *(kế thừa ADR-3.5)* | Bất đối xứng — lần này cái càng nằm ở hành động đi tìm tham số |
| **Chiếc áo mưa** *(kế thừa ADR-3.5)* | Công cụ chỉ hợp một loại thời tiết |
| **Dây an toàn** | Tiền đăng ký: không giúp lái giỏi hơn, chỉ cứu đúng một lần |
| **Cái lưới 10m trong hồ 100m** *(kế thừa D34)* | Kết luận chạm biên chốt chặn 10% (Meta-32) |

---

## 13. Việc tiếp theo

- **3.6b — Deflated Sharpe Ratio, PBO, Minimum Backtest Length.** Nhận
  `grid_size = 119`. Câu hỏi: IS Sharpe 0,16–0,84 sau khi khử 119 phép thử thì
  còn lại bao nhiêu?
- **3.6c — Bootstrap khối**, mốc null cho Degradation, Combinatorial Purged CV
  (nơi `embargo` mới có ý nghĩa).
- **Module P** — borrow 10% stress; "tự tấn công hệ thống".

### FUTURE WORK — Meta-labeling / phát hiện dịch chuyển phân phối

Ý tưởng nảy ra từ chính kết luận đảo dấu: nếu tối ưu hoá là chuyên biệt hoá vào
một regime, thì cần một **tầng nhận thức** biết rằng tham số đã được fit cho
regime nào, và ngừng dùng nó khi regime hiện tại đã khác.

**Phải ghi rõ nó KHÁC 3.5b/3.5c ở chỗ nào**, để không ai tưởng ta mở lại cửa đã đóng:

| | 3.5b / 3.5c đã kiểm và bác bỏ | Đề xuất này |
|---|---|---|
| Regime dùng để | **dự báo return** (alpha filter) | **kiểm tính hợp lệ của tham số** (kill-switch) |
| Câu hỏi | *"regime nào thì giá đi hướng nào?"* | *"phân phối hôm nay có khác lúc fit không?"* |
| Cần đúng về | **hướng** | **sự khác biệt** |
| Tên trong ngành | regime-based alpha | **meta-labeling** (AFML Ch. 3) / distribution shift |

**Bốn lỗ hổng đã nhận diện, phải giải quyết trước khi làm:**
1. Ngưỡng "đã đổi" là một tham số mới — fit ở đâu? Rất dễ chỉ **đẩy overfitting lên
   một tầng** thay vì xoá nó.
2. Độ trễ — *"chuông báo cháy trễ ba phút"*. 3.5b đã đo: sửa trễ không cứu được
   (Spearman −0,03).
3. Mẫu sụp đổ: đã chỉ có 14 fold, trung vị trên 8. Thêm một chiều regime là chia
   nhỏ tiếp.
4. **Meta-labeling khuếch đại edge, không tạo ra edge** — cùng bài học với stop-loss
   và sizing ở ADR-3.4/3.5 (*"cơn gió tăng lực"*). IS Sharpe hiện tại chỉ 0,16–0,84
   và đó đã là bộ tốt nhất trong 65–88 bộ, đo in-sample. Không có gì để khuếch đại
   thì ba cơn gió cộng lại vẫn bằng không.

⟹ **Thứ tự: 3.6b trước.** Nếu DSR nói "không còn edge sau khi khử 119 phép thử",
thì việc đúng là đổi tài sản hoặc đổi họ chiến lược, không phải xây thêm tầng.

### Về việc tiếp tục với RSI/SMA làm chiến lược nền

> Với tôi thì sẽ có thể [đổi] — khi nào hai chiến lược đó không thể cho tôi những
> bài học tôi cần học khi sang một sprint mới.

Tiêu chí này đáng giữ nguyên văn, vì nó định nghĩa lại thước đo thành công của cả
dự án: chiến lược nền được giữ **chừng nào nó còn dạy được điều gì**, không phải
chừng nào nó còn hứa hẹn lợi nhuận. Ba kết quả âm liên tiếp không phải lý do để
bỏ; việc chúng ngừng sinh ra bài học mới thì mới là.
