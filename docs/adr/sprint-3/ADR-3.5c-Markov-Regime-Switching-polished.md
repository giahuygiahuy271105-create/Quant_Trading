# ADR-3.5c: Markov Regime-Switching — Đóng nốt cửa cuối

**Date:** [Architect điền]
**Status:** Accepted
**Sprint:** 3.5c (Module 3 — Backtest & Risk Management)
**Author:** Huy Bùi (Architect)

**Type:** Short update — extends ADR-3.5b | **Kết quả: NEGATIVE RESULT (mạnh nhất)**

> ⚠️ **ADR này khép lại toàn bộ hướng REGIME DETECTION** với một kết luận âm. Khác 3.5b (kết luận âm về *một phương pháp*), 3.5c đóng nốt các cửa còn lại: không phải chỉ báo, không phải độ trễ, không phải phương pháp, không phải độ bền regime. Ta đã kiểm hết và ghi lại vì sao.

---

## 1. Mục tiêu Sprint

Sprint 3.5b bác bỏ regime detection rule-based — nhưng kết luận đó có **một lỗ hổng**: cả 6 biến thể đã thử đều chia sẻ cùng một giả định ngầm:

> *"Regime = NGƯỠNG CỨNG trên một chỉ báo tính từ GIÁ."*

Nếu khuôn đó sai, thử 6 hay 60 biến thể cũng vậy.

**Câu hỏi cốt lõi Sprint 3.5c trả lời:**

> *"Nếu bỏ giả định 'ngưỡng cứng trên giá' và thay bằng 'trạng thái ẩn có xác suất, suy ngược từ phân phối (return, volume)' — kết quả có khác không?"*

**Vì sao tôi muốn làm sprint này.** Sprint này đi tìm regime detection dựa vào **bản chất của toán thống kê**, thay vì dựa vào ngưỡng do người đặt ra. Sprint 3.5b đã cho thấy ngưỡng cứng không phù hợp với bản chất của regime nên không bắt được nó. Nếu regime thật sự tồn tại, một mô hình suy ngược từ phân phối phải có cơ hội tìm ra — và nếu nó cũng không tìm ra, thì câu trả lời rõ hơn nhiều.

---

## 2. Thiết kế đã chọn

### 2.1 Specs decisions

| # | Spec | Chọn | Lý do |
|---|---|---|---|
| Q1 | Số state | Thử N ∈ {2,3,4}; **bất đồng AIC/BIC → theo BIC** | BIC nhất quán thống kê, thiên về đơn giản |
| Q2 | Biến quan sát | **z_ret + z_vol** (HMM đa biến) | Architect chấp nhận chi phí tham số |
| Q3 | Xác suất | **FILTERED bắt buộc**; smoothed chỉ để minh hoạ bẫy | Xem 2.3 |
| Q4 | Look-ahead tầng 2 | **Expanding-window refit**, báo cáo cả hai | Trung thực hơn |
| Q5 | Ngưỡng | **\|t\| ≥ 3.69** | Xem 2.2 |
| Q6 | Kiểm tra chéo 3.5b | Bắt buộc, cờ nếu trùng > 80% | Tránh lặp lại thất bại cũ |
| Q7 | Thư viện | `hmmlearn` (đa biến thật) | statsmodels chỉ univariate |
| — | Sticky HMM | Thêm sau D33; thang κ khoá trước | Xem 2.4 |

### 2.2 Ngưỡng 3.69 — nguồn gốc, không phải con số tuỳ tiện

```
chuẩn ngành t = 3.0   ↔   α = 0.0027 cho MỘT phép thử
Bonferroni với m = 12   →   α/12 = 0.000225   →   t = 3.69
```

m = 12 vì **6 biến thể trend ở 3.5b + 6 nhánh ở 3.5c**, và cả hai sprint đang kiểm **cùng một giả thuyết gốc**: *"regime detection có giá trị dự báo trên SPY daily không?"* Architect chọn đếm phép thử **xuyên sprint** (Cách B) — giả vờ đây là câu hỏi mới là tự lừa mình.

*(Đối chiếu: ngưỡng 3.5 của 3.5b = cùng công thức với m=6.)*

⚠️ **Hạn chế của Bonferroni:** nó giả định các phép thử độc lập. Của ta thì không — 6 biến thể trend đều tính từ cùng chuỗi giá. Khi phép thử tương quan, Bonferroni **quá bảo thủ**. Công cụ đúng là **DSR (Sprint 3.6b)**, và ta sẽ áp nó ngược lại cho kết luận 3.5b/3.5c.

### 2.3 🔴 Cái bẫy trung tâm: filtered vs smoothed

| | Dùng dữ liệu | Kết luận |
|---|---|---|
| **filtered** | `P(Sₜ \| r₁..rₜ)` — chỉ quá khứ | HỢP LỆ để dự báo |
| **smoothed** | `P(Sₜ \| r₁..r_T)` — **cả tương lai** | LOOK-AHEAD |

⚠️ **`hmmlearn.predict_proba()` trả SMOOTHED.** Đã kiểm chứng bằng thực nghiệm — fit chuỗi 450 bar, so `predict_proba` toàn chuỗi vs chỉ 200 bar đầu:

```
bar 195 (lùi 4 bar):  có tương lai 0.1028  |  không tương lai 0.1031   lệch 0.0003
bar 199 (bar cuối):   có tương lai 0.1339  |  không tương lai 0.1981   lệch 0.0641
```

Độ lệch **tăng dần khi tiến về bar cuối** — chữ ký không thể nhầm của forward-backward.

⟹ Module **tự cài forward algorithm** để lấy filtered. Đây là lỗi phổ biến nhất trong blog/paper về HMM regime: biểu đồ đẹp mê hồn vì state trùng khớp hoàn hảo với bull/bear lịch sử — vì dùng smoothed.

**Cặp test đối chứng** khoá hành vi này:
- `test_filtered_does_not_use_future` — filtered[:n] phải GIỐNG HỆT
- `test_smoothed_DOES_use_future` — smoothed[:n] phải KHÁC

Test thứ hai **cố ý assert rằng smoothed sai**. Nếu một ngày nó pass nhầm thành "giống hệt", ta biết ngay `filtered_probabilities` đã bị thay bằng `predict_proba`.

### 2.4 Sticky HMM — đưa hiểu biết kinh tế vào mô hình

Sau D33 (thống kê chọn N=4 nhưng mọi state chỉ sống 4-5 bar), Architect yêu cầu ràng buộc độ bền. Cách cài:

```
prior[k,k] = 1 + κ      (thiên về Ở LẠI state k)
prior[k,j] = 1          (j ≠ k)
```

`hmmlearn` dùng prior này ở bước M: `transmat = max(prior − 1 + n_chuyển, 0)` — nên κ hoạt động như **pseudo-count**: *"trước khi nhìn dữ liệu, ta đã thấy κ lần state k ở lại chính nó."*

**Quy tắc KHOÁ TRƯỚC:** thang κ ∈ {0, 10, 50, 100, 500}, dừng ở giá trị **đầu tiên** cho mọi state sống ≥ 20 bar. **Không** chọn κ theo hiệu suất — đó là data-snooping.

### 2.5 Kiến trúc

```
src/features/regime_hmm.py             (mới)
  ├── build_features()          z_ret + z_vol, chuẩn hoá ROLLING (chống look-ahead)
  ├── fit_hmm() / fit_hmm_best_of()    nhiều seed vì EM chỉ cho cực trị địa phương
  ├── canonical_order()         chống LABEL SWITCHING — sắp theo σ tăng dần
  ├── filtered_probabilities()  🔴 TỰ CÀI forward algorithm
  ├── smoothed_probabilities()  chỉ để minh hoạ bẫy
  ├── sticky_prior() / fit_sticky_ladder()
  ├── information_criteria()    AIC/BIC + đếm tham số
  └── expanding_window_states() refit định kỳ, chỉ dùng quá khứ

scripts/experiment_sprint_3_5c.py      7 mục: chọn N → sticky → bẫy → 4A/4B/4C → chéo → verdict
```

---

## 3. Verification

### 3.1 Test suite — 202 pass (196 cũ + 6 sticky; 19 test riêng cho HMM)

| Nhóm | Nội dung |
|---|---|
| Đặc trưng | 2 cột, warm-up, **chuẩn hoá rolling không đổi khi thêm tương lai** |
| Filtered/smoothed | **cặp đối chứng** (xem 2.3), tổng xác suất = 1 |
| Label switching | `canonical_order` sắp đúng theo σ |
| Sticky | κ cao → regime dài hơn; thang **dừng đúng chỗ**; thang là hằng số khoá |
| Đánh đổi | `test_sticky_trades_likelihood_for_persistence` — logL PHẢI giảm khi κ tăng |

### 3.2 Bài học về tốc độ test

Bản đầu gọi `fit_hmm_best_of` trong **từng** test → ~30 lần fit HMM → **treo** trên máy Architect. Sửa: fixture module-scope fit **một lần**, dữ liệu test nhỏ hơn (800 bar), `n_iter=30`, 1 seed. Từ treo → **3 giây**.

⟹ Test phải nhanh, nếu không người ta sẽ ngừng chạy nó. Một suite mất 5 phút là suite không ai chạy trước mỗi commit.

---

## 4. Discoveries — Sprint 3.5c

### 4.1 Discovery 33: Tiêu chí thống kê và tiêu chí kinh tế ngược hướng HOÀN HẢO

| N | Tham số | BIC | Thời gian sống ngắn nhất |
|---:|---:|---:|---:|
| 2 | 13 | 21706 | 9.1 bar |
| 3 | 23 | 20777 | 5.0 bar |
| 4 | 35 | **20412** | **4.1 bar** |

**BIC giảm đơn điệu, thời gian sống cũng giảm đơn điệu.** Không ngoại lệ. AIC và BIC **đồng thuận** chọn N=4 — mô hình có 4 "chế độ thị trường", mỗi chế độ tồn tại trung bình **4 ngày**.

Một regime 4 ngày không phải regime. Đó là nhiễu được dán nhãn.

**Cơ chế:** cách RẺ NHẤT để mô hình khớp dữ liệu tài chính tốt hơn là **chia nhỏ chuỗi thành nhiều đoạn ngắn**, không phải tìm ra chế độ thật. AIC/BIC chỉ hỏi *"khớp tốt hơn không?"* — chúng **không biết** rằng regime 4 ngày là vô nghĩa với người giao dịch.

⚠️ Và **kể cả N=2 cũng chỉ được 9.1 bar** — không N nào đạt 20. Vấn đề không phải "chọn nhầm N".

⟹ **Kiểm tra sức khoẻ kinh tế phải có quyền PHỦ QUYẾT tiêu chí thống kê.**

**Nhận xét của tôi.** Đây giống hệt chuyện lý thuyết và thực tiễn. Ta không thể nói rằng cái này **đúng lý thuyết** thì sẽ tạo ra được giá trị kinh tế. Giá trị kinh tế mới là cái sống còn — nếu một mô hình đúng khuôn lý thuyết mà không tạo ra hiệu quả kinh tế thì bỏ ngay. Thực dụng.

Điều đáng nhớ ở đây là hai tiêu chí không chỉ bất đồng ngẫu nhiên; chúng **ngược nhau có hệ thống**. Càng theo tiêu chí thống kê thì càng xa tiêu chí kinh tế. Nên không thể "cân bằng" hai bên — phải quyết định cái nào có quyền phủ quyết, và tôi chọn kinh tế.

### 4.2 Discovery 34: Model selection chạm BIÊN LƯỚI = kết luận vô hiệu

BIC vẫn đang **giảm** ở N=4 (biên của lưới {2,3,4}). Nếu cho thử N=5, 6 nó nhiều khả năng chọn tiếp.

⟹ "N=4 tốt nhất" là **artifact của việc dừng lưới ở 4**, không phải phát hiện.

**Quyết định:** KHÔNG chạy lại với lưới rộng hơn. Hai lý do: (1) kiểm tra sức khoẻ đã thất bại ở N=4, N=5-6 sẽ còn tệ hơn; (2) mở rộng lưới **sau khi thấy kết quả** là vi phạm tiền đăng ký. Ghi lại như hạn chế đã biết.

**Nhận xét của tôi.** Giống như việc có một cái hồ dài 100m nhưng ta chỉ có cái lưới 10m, đánh bắt một lần rồi kết luận "hồ này chỉ có 100kg cá". Thực chất chiếc lưới 10m đã cho ra con số không đúng với lượng cá thật trong hồ — không phải vì đếm sai, mà vì **phạm vi đo không phủ hết vật được đo**. Lưới N ∈ {2,3,4} của tôi cũng vậy: nó không nói được BIC dừng ở đâu, chỉ nói được BIC chưa dừng trong khoảng tôi nhìn.

### 4.3 Discovery 35: Dữ liệu TỪ CHỐI regime bền

```
kappa      min_duration      loglik
    0            4.08     -10059.86
   10            4.24     -10060.12
   50            4.86     -10064.71
  100            5.61     -10074.34
  500           12.08     -10161.26   ← xa nhất, vẫn không tới 20
```

Ngay cả prior mạnh nhất trong thang cũng chỉ ép được lên **12.1 bar**. Ngoại suy từ đoạn cuối: cần **κ ≈ 990** để đạt 20 bar — với 4277 quan sát thật, prior đó nặng bằng **23% lượng dữ liệu**.

⟹ Ở mức κ đó, ta **không còn PHÁT HIỆN regime — ta đang ÁP ĐẶT regime.** Mô hình sẽ cho ra state bền vì ta *bảo* nó phải bền, không vì dữ liệu nói vậy.

Thang κ khoá trước đã dừng đúng chỗ. Nếu leo tiếp, ta sẽ có biểu đồ đẹp và kết luận rỗng.

**Giá phải trả cũng rõ:** κ=500 tốn **100 đơn vị log-likelihood** (−10060 → −10161) chỉ để mua từ 4.1 lên 12.1 bar. Đắt, và vẫn không đủ. Sticky mua độ bền bằng cách hy sinh độ khớp — đúng bản chất của prior.

**Nhận xét của tôi.** Nhìn một cách trực diện thì vấn đề cuối cùng vẫn nằm ở **bản chất dữ liệu**. Ta đã thử đủ mọi cách để buộc dữ liệu thừa nhận có regime bền, kể cả áp một niềm tin tiên nghiệm rất mạnh vào mô hình, và nó vẫn từ chối. Đến một ngưỡng nào đó thì việc cố thêm không còn là nghiên cứu nữa.

### 4.4 Discovery 36: HMM mịn hơn nhưng KHÔNG mới

```
state 0:  mean_z_vol = −1.10
state 1:  mean_z_vol = −0.13
state 2:  mean_z_vol = +0.96
state 3:  mean_z_vol = +2.48
```

Đây là một **thang bậc biến động 4 mức**, không phải bull/bear. HMM tìm ra đúng thứ trục vol của 3.5b tìm ra — chỉ chia mịn hơn, với **35 tham số thay vì 3**.

Kiểm tra chéo báo trùng 59.4% (< ngưỡng cờ 80%), nhưng ⚠️ **đọc thận trọng**: phép ánh xạ 4 state về nhị phân rất thô (gộp cả state 1 vào "storm" dù `z_vol` của nó âm), nên gần như chắc chắn **đánh giá thấp** mức trùng thật.

**Nhận xét của tôi.** HMM chỉ tăng **độ phân giải** so với 3.5b, chứ không tìm ra chiều thông tin nào khác. Trục vol chia làm 2 mức ở 3.5b, chia làm 4 mức ở 3.5c — vẫn là một trục. Ta trả 35 tham số thay vì 3 để nhìn cùng một thứ rõ nét hơn, mà thứ đó vốn đã không dự báo được gì.

### 4.5 Quan sát chưa đủ mạnh để thành Discovery

Expanding-window, forward return theo state:

| State | fwd 5d | fwd 20d | fwd 60d |
|---|---:|---:|---:|
| 0 (êm nhất) | 0.18% | 0.74% | 2.49% |
| 1 | 0.28% | 1.12% | 3.50% |
| 2 | 0.45% | 1.48% | 3.86% |
| 3 (bão nhất) | 0.37% | **1.96%** | **4.75%** |

**Đơn điệu tăng theo biến động**, nhất quán cả 3 horizon. Nếu có gì ở đây, nó là **volatility risk premium** (mua sau biến động cao được đền bù) — **ngược hoàn toàn** với động cơ phòng thủ ban đầu của regime detection.

⚠️ **KHÔNG kết luận.** t = −0.78, xa ngưỡng 3.69. `state 3` chỉ 340 bar → n hiệu dụng = 340/20 = **17 quan sát độc lập**. Cùng cái bẫy mẫu nhỏ như hai ô sideway ở 3.5b.

---

## 5. Meta-Bài học Sprint 3.5c

### 5.1 Meta-lesson 28: Look-ahead làm kết quả SAI, không phải làm kết quả ĐẸP

| | chênh 20d | t (đúng) |
|---|---:|---:|
| A. fit toàn mẫu (có look-ahead) | **+0.34%** | +0.09 |
| B. expanding-window (trung thực) | **−1.22%** | −0.78 |

Look-ahead làm tín hiệu **YẾU ĐI** và **ĐỔI DẤU**, không thổi phồng.

**Cơ chế:** fit toàn mẫu bao gồm cả 2008 → định nghĩa state khác hẳn (state cực đoan hơn) → cách phân nhóm khác → kết quả khác. Không nhất thiết tốt hơn.

⟹ Giả định phổ biến *"look-ahead luôn thổi phồng kết quả"* là **SAI**. Nó bóp méo theo hướng **không đoán trước được**. Đây là lý do walk-forward (3.6) không phải nghi thức thừa — nó không chỉ chống lạc quan, nó chống **sai**.

*(Dev đã viết nhầm dòng diễn giải mục 5 với giả định "look-ahead luôn thổi phồng", in ra "thổi phồng gấp 0.11 lần" — vô nghĩa. Đã sửa để phân biệt ba trường hợp: đổi dấu / thổi phồng / làm yếu.)*

### 5.2 Meta-lesson 29: Không tin tên hàm — phải KIỂM CHỨNG nó làm đúng thứ mình nghĩ

`hmmlearn.predict_proba()` có docstring *"compute the posterior probability for each state"*. Nghe hoàn toàn hợp lý, và một người vội sẽ dùng ngay. Nhưng "posterior" ở đây là **forward-backward** — dùng dữ liệu tương lai.

Nếu tin docstring mà không kiểm, toàn bộ sprint đã có look-ahead bias, cho ra biểu đồ đẹp và kết luận sai — mà **không có test nào bắt được**, vì code chạy đúng, chỉ là đang tính sai thứ.

Cách kiểm rất rẻ: chạy hàm trên toàn chuỗi và trên một nửa chuỗi, so phần chồng nhau. Nếu khác → nó dùng tương lai. Mất 5 phút, cứu cả sprint.

⚠️ Chi tiết đáng nhớ: lần kiểm **đầu tiên** của tôi thất bại — tôi dựng hai state quá tách bạch (σ=0.5 vs 3.0) nên cả filtered lẫn smoothed đều hội tụ về 0/1, chênh lệch 1e-13, và tôi suýt kết luận "predict_proba an toàn". Phải dựng lại với hai state **chồng lấn** mới lộ ra chênh lệch 0.064. Bài học kép: **test phải đủ khó để phân biệt được thứ nó định phân biệt.**

---

## 6. Signature Concepts

### 6.1 Concept — "Hai cái bình sau bức màn"

> Có hai cái bình đựng bi: bình A 90 trắng/10 đen, bình B 40 trắng/60 đen. Người sau màn mỗi ngày chọn một bình, rút một viên, đưa anh xem — **không cho biết dùng bình nào**. Và không chọn ngẫu nhiên: hôm nay dùng A thì mai 85% vẫn A.
>
> Bình = regime (ẩn). Viên bi = return hằng ngày (quan sát được). Tỷ lệ bi = phân phối return của regime. Xác suất đổi bình = ma trận chuyển tiếp.

Khác 3.5b ở chỗ: rule-based **tự bịa ra** regime bằng ngưỡng SMA; HMM **suy ngược** từ dữ liệu về nguyên nhân. Kết quả: cả hai đều không dự báo được gì.

### 6.2 Concept — "Xem lại băng ghi hình cả trận"

> Smoothed probability giống như xem lại băng cả trận rồi phán *"phút thứ 10 đội A đã bắt đầu đuối"*. Đúng — nhưng vô dụng nếu anh cần đặt cược **ở phút thứ 10**.

### 6.3 Concept — "Cái lưới 10m trong hồ 100m"

> Có một cái hồ dài 100m nhưng ta chỉ có cái lưới 10m. Kéo một lần rồi kết luận "hồ này có 100kg cá". Con số đó không sai về số học — nhưng nó chỉ nói về **phạm vi cái lưới**, không nói về cái hồ.

Lưới N ∈ {2,3,4} cũng vậy: nó không cho biết BIC dừng ở đâu, chỉ cho biết BIC **chưa dừng trong khoảng tôi nhìn**. Mọi kết luận từ một model-selection chạm biên lưới đều mang tính chất này — phải đọc nó như *"trong phạm vi đã thử"*, không phải *"nói chung"*.

---

## 7. Quyết định & Deferred

### 7.1 Quyết định: KHÉP hướng regime detection

Ba sprint (3.5b, 3.5c) đã đóng lần lượt mọi cửa:

| Cửa | Đóng bởi | Bằng chứng |
|---|---|---|
| Chỉ báo sai? | 3.5b | 6 biến thể, 0/6 đạt |
| Độ trễ? | 3.5b (D31) | Spearman(trễ, \|t\|) = **−0.03** |
| Phương pháp (rule vs HMM)? | 3.5c | HMM t = −0.78 |
| Độ bền regime? | 3.5c (D35) | Sticky κ=500 chỉ đạt 12/20 bar |

⟹ **Kết luận âm mạnh nhất có thể** cho regime detection trên SPY daily. Không phải "ta chưa tìm ra cách đúng", mà là "ta đã loại trừ có hệ thống mọi giải thích thay thế".

**Nhận xét của tôi.** Vấn đề thật sự nằm ở **ý tưởng**, chứ không phải ở phương pháp hay ở kỹ thuật. Nhìn vào toàn bộ hai sprint, nguyên nhân chính gây ra sự không phù hợp là tính **cứng nhắc** của mọi công cụ ta dùng: rule-based cứng nhắc ở ngưỡng, còn HMM cứng nhắc ở chỗ giả định phân phối Gaussian và một ma trận xác suất chuyển tiếp cố định cho toàn bộ 18 năm.

Cả hai đều đang áp một cái khuôn cố định lên một thứ có thể không có hình dạng cố định. Đó là lý do tôi coi đây là giới hạn của ý tưởng, không phải giới hạn của công cụ.

### 7.2 Deferred

| Nội dung | Lý do | Sprint |
|---|---|---|
| **DSR / PSR** | Áp ngược lại cho kết luận 3.5b + 3.5c (Bonferroni quá bảo thủ khi phép thử tương quan) | **3.6b** |
| Walk-forward đầy đủ | Meta-28 cho thấy look-ahead làm SAI, không chỉ làm đẹp | **3.6** |
| Regime khung weekly/monthly | Regime daily có thể quá nhiễu; chưa kiểm | sau |
| Volatility risk premium | Quan sát 4.5, cần dữ liệu khác để kiểm | sau |
| Regime với biến ngoại sinh (VIX, spread tín dụng) | Chỉ dùng giá+volume có thể là giới hạn | sau |

### 7.3 Hạn chế đã biết

- **N=4 chạm biên lưới** (D34) — không biết BIC dừng ở đâu nếu mở rộng.
- **Ánh xạ 4-state → nhị phân thô** ở kiểm tra chéo → 59.4% có thể thấp hơn thực tế.
- **Mất GFC 2008** do warm-up 756 bar của expanding-window — chi phí đã chấp nhận, nhưng đó là regime giàu thông tin nhất.
- **Bonferroni giả định độc lập**, phép thử của ta tương quan → quá bảo thủ. DSR ở 3.6b là công cụ đúng.
- **Chỉ SPY daily.** Chưa biết đúng với tài sản/khung thời gian khác.
- **EM chỉ cho cực trị địa phương.** Đã chạy 5 seed và lấy likelihood cao nhất, nhưng không đảm bảo toàn cục.

---

## 8. Kết luận

Sprint 3.5c khép lại hướng regime detection bằng cách đóng nốt cửa cuối cùng. Sau 3.5b tôi vẫn còn một nghi ngờ hợp lý — rằng có thể chỉ là công cụ chưa đúng. Giờ thì không còn: rule-based, HMM, chỉ báo nhanh, chỉ báo chậm, prior ép regime bền — tất cả đều cho cùng một kết quả.

Bài học phương pháp lớn nhất là **D33**. Tiêu chí thống kê không biết gì về ý nghĩa kinh tế, và trên dữ liệu này chúng còn ngược hướng nhau một cách có hệ thống. Nếu tôi chỉ theo BIC như đã khoá ban đầu, tôi đã chọn N=4 và xây tiếp trên một mô hình có bốn "chế độ thị trường" mỗi cái sống bốn ngày.

**D35** cho một giới hạn đẹp và dễ nhớ: khi phải áp một prior nặng bằng 23% lượng dữ liệu mới ép được regime bền, thì ta đã ngừng phát hiện và bắt đầu áp đặt. Đó là ranh giới giữa nghiên cứu và tự thuyết phục.

Và **Meta-28** sửa một hiểu lầm của chính tôi: look-ahead làm kết quả **sai**, không phải làm kết quả **đẹp**. Nó đổi cả dấu của kết luận. Điều này khiến Sprint 3.6 (Walk-Forward) trở nên cấp thiết hơn tôi nghĩ ban đầu.

Giá trị của hai sprint âm liên tiếp không nằm ở thứ chúng xây được, mà ở chỗ tôi biết **chắc chắn** cái gì không hoạt động và **tại sao** — thay vì mang một tầng phức tạp vô ích vào hệ thống và chỉ phát hiện ra khi giao dịch thật.

**Trạng thái Module 3:** 8/12 sprints hoàn thành.

```
✅ 3.1 Backtest Engine      ✅ 3.2 Performance Metrics
✅ 3.3 Transaction Costs    ✅ 3.4 Position Sizing
✅ 3.5 Risk Controls        ✅ 3.2b Orthogonal Metrics
✅ 3.5b Regime Detection    ✅ 3.5c Markov Regime-Switching
⬜ 3.6 Walk-Forward         ⬜ 3.6b Deflated Sharpe
⬜ 3.6c Bootstrap           ⬜ 3.7 Leverage & Risk of Ruin
```

**Tests:** 202 pass. **Dependency mới:** `hmmlearn` 0.3.3.
**Artifacts:** `sprint_3_5c_model_selection.csv`, `_sticky_ladder.csv`, `_state_summary.csv`, `_forward_fullsample.csv`, `_forward_expanding.csv`, `_states.parquet`, `_meta.json`.
