# ADR-3.5b: Regime Detection — Kết luận âm có tiền đăng ký

**Date:** [Architect điền]
**Status:** Accepted
**Sprint:** 3.5b (Module 3 — Backtest & Risk Management)
**Author:** Huy Bùi (Architect)

**Type:** Short update — extends ADR-3.5, ADR-3.2b | **Kết quả: NEGATIVE RESULT**

> ⚠️ **ADR này ghi lại một KẾT LUẬN ÂM.** Sprint không tạo ra tính năng mới cho hệ thống giao dịch. Nó chứng minh — có phương pháp — rằng một ý tưởng phổ biến KHÔNG hoạt động trên dữ liệu này, và giải thích tại sao. Đây là kết quả có giá trị: nó ngăn ta xây một tầng phức tạp vô ích, và cho lý do chính đáng để thử phương pháp khác ở 3.5c.

---

## 1. Mục tiêu Sprint

Năm sprint trước để lộ một khoảng trống. D23 ("con cua 2 càng"): lock thắng 100% ở momentum, thua 100% ở mean-reversion. D24 ("chiếc áo mưa"): stop-loss chỉ hợp một loại thời tiết. D27: kết luận về CVaR gắn chặt với ORCL. Cả ba nói cùng một điều:

> **Không có chiến lược tốt mọi lúc. Chỉ có chiến lược tốt cho từng LOẠI THỜI TIẾT thị trường.**

Nhưng suốt 5 sprint, ta chạy backtest như thể thị trường là **một khối đồng nhất** — trộn chung COVID crash, hồi phục, và sideway vào một con số Sharpe.

**Câu hỏi cốt lõi Sprint 3.5b trả lời:**

> *"Có thể nhận diện được 'thời tiết' thị trường bằng luật đơn giản không — và nếu có, việc biết thời tiết có giúp dự báo tương lai không?"*

**Vì sao tôi muốn làm sprint này.** Hiểu thị trường đang ở đâu cũng giống câu *biết người biết ta, trăm trận không bại*. Nhào vào lúc bão và nghỉ ngơi lúc trời êm là thứ mang lại hậu quả khôn lường — mà đó chính xác là điều một hệ thống mù regime đang làm mỗi ngày mà không biết.

---

## 2. Thiết kế đã chọn

### 2.1 Specs decisions

| # | Spec | Chọn | Lý do |
|---|---|---|---|
| Q1 | Trường phái | Rule-based; Markov → **Sprint 3.5c mới** | Phải có "mắt" rule-based để sau này thẩm định HMM |
| Q2 | Số regime | Ma trận **3×2 = 6 ô** | Hai trục trực giao: hướng × biến động |
| Q3 | Trục hướng | SMA 50/200 + vùng sideway | Thực tế thị trường CÓ sideway |
| Q4 | Ngưỡng sideway | **\|SMA₅₀−SMA₂₀₀\| / ATR < 1.0** | Architect đề xuất — xem 2.2 |
| Q5 | Trục vol | ATR rolling percentile ≥ 70th, **window 252** | 20 quá ngắn để định nghĩa "chế độ" |
| Q6 | Mục tiêu | (b) regime-switching → **hạ xuống (a)** sau khi có bằng chứng | Xem mục 7.1 |
| Q7 | Dữ liệu | **Đổi ORCL → SPY 2007-2024** | Xem 2.3 |
| — | Baseline | Bắt buộc so với "không phân regime" | Nhóm giả dược của backtest |

### 2.2 Chuẩn hoá ngưỡng sideway bằng ATR (Architect đề xuất)

Dev ban đầu đề xuất `|SMA₅₀−SMA₂₀₀| / giá < 2%`. Architect thay bằng:

```
|SMA₅₀ − SMA₂₀₀| / ATR₁₄ < 1.0
```

**Vì sao tốt hơn:** ngưỡng "%giá" gắn với **độ đắt** của cổ phiếu, không gắn với **nhịp thở** của nó. Cổ phiếu ATR 1%/ngày: chênh 2% = 2 ngày biến động → thật sự sát. Cổ phiếu ATR 4%/ngày: chênh 2% = nửa ngày biến động → đang dính chặt, nhưng ngưỡng %/giá lại bảo "không sideway".

Chia cho ATR → **không thứ nguyên, tự co giãn** theo từng mã. Cùng nguyên lý `k × ATR` của stop-loss ở Sprint 3.5. Có test khoá hành vi này (`test_atr_normalisation_scales_with_volatility`).

**Cách tôi hình dung.** Dùng ngưỡng %/giá giống như đo khoảng cách giữa hai con kiến và giữa hai con voi bằng cùng một cây thước mét. Một mét là một mét — nhưng với hai con kiến thì đó là xa lắc, còn với hai con voi thì chúng đang chạm nhau. Cây thước không sai, nó chỉ **không phù hợp với kích thước của vật được đo**. ATR chính là cây thước co giãn theo kích thước từng mã.

### 2.3 Đổi dữ liệu: ORCL → SPY 2007-2024

Architect nhận ra ORCL 2020-2024 (1257 bar) làm phai mờ kết quả thực nghiệm. Đúng, và Regime Detection là sprint **bắt buộc** phải đổi: regime detector cần thấy nhiều regime để có ý nghĩa — như dạy trẻ phân biệt bốn mùa mà chỉ cho xem ảnh mùa hè.

| | ORCL | SPY |
|---|---|---|
| Số bar | 1257 | **4529** (18 năm) |
| Max drawdown | ~−35% | **−55.2%** (GFC 2008) |
| Bear market dài | ❌ | ✅ 2008, 2022 |
| Excess kurtosis | 15.20 | **14.09** |

**Chi phí đã chấp nhận:** kết quả 3.5b không nối trực tiếp được với ADR 3.1–3.2b.

⚠️ **Dev dự đoán SAI:** Dev nói SPY sẽ có "đuôi bình thường hơn để mVaR hoạt động". Thực tế kurtosis 14.09 ≈ 15.20 — **index không hề hiền hơn cổ phiếu đơn lẻ về đuôi**. Meta-21 (mVaR vô dụng ở kurtosis cực đoan) mạnh hơn tưởng: nó không phải đặc thù ORCL mà là đặc thù **dữ liệu tài chính daily nói chung**.

### 2.4 Kiến trúc

```
src/features/regime.py                 (mới)
  ├── detect_trend_regime()    trục hướng — SMA cross chuẩn hoá ATR
  ├── detect_vol_regime()      trục vol   — ATR rolling percentile
  ├── detect_regime_2d()       kết hợp    — 6 ô
  ├── summarize_regimes()      phân bố + cờ low_regime_sample
  └── count_regime_episodes()  ĐỘ ỔN ĐỊNH — số đoạn, không phải số bar

scripts/fetch_spy_extended.py          dữ liệu SPY 18 năm
scripts/experiment_sprint_3_5b.py      3 câu hỏi nền: phân bố / ổn định / ý nghĩa
scripts/diagnose_regime_lag.py         Q_A đảo pha, Q_B độ trễ, Q_C giá trị dự báo
scripts/experiment_trend_lag.py        kiểm định H_lag — 6 biến thể tiền đăng ký
```

**Nguyên tắc thiết kế:** Sprint 3.5b **không tạo chiến lược mới**. Nó hỏi: *"nếu cắt kết quả theo regime, bức tranh có đổi không?"* — và quan trọng hơn: *"regime có dự báo được gì không?"*

---

## 3. Verification

### 3.1 Test suite — 183 pass (178 cũ + 5 mới về config injection)

| File | Tests | Nội dung |
|---|---|---|
| test_regime.py | 13 | trend/vol/2D, ATR-normalisation, warm-up, **anti-look-ahead** |
| test_data_handler_config.py | 5 | config injection, tương thích ngược |

### 3.2 Anti-look-ahead — verified

`test_future_data_does_not_change_past_labels`: cắt 900→700 bar, assert mọi nhãn trước điểm cắt **giống hệt**. Nếu đỏ, mọi phân tích regime vô nghĩa.

### 3.3 Kiểm tra vòng lại detector

`storm` phải có vol cao hơn `calm` cùng hướng — **✓ cả 3/3**:

| | calm | storm |
|---|---:|---:|
| bull | 11.7% | 22.1% |
| sideway | 14.7% | 35.7% |
| bear | 21.0% | 39.6% |

Đây là kiểm tra **ý nghĩa**, không phải tính đúng — loại lỗi mà không unit test nào bắt được.

### 3.4 Trả nợ kỹ thuật: `DataHandler(config=None)`

Nợ phát sinh đầu sprint (cần fetch SPY mà không phá cấu hình ORCL/JPM), trả ngay trong cùng sprint.

```python
def __init__(self, config: dict | None = None):
    if config is None:
        config = load_config()      # nhánh CŨ, y hệt
```

Tương thích ngược tuyệt đối — grep xác nhận cả 3 lời gọi hiện có đều không tham số. Loại bỏ workaround ghi-đè-`settings.yaml`. Test khoá: inject **không được** chạm vào file config; nhiều ticker sống song song trong một phiên.

---

## 4. Discoveries — Sprint 3.5b

### 4.0 Diễn tiến điều tra (đọc theo thứ tự — mỗi bước bác bỏ bước trước)

| Bước | Phát hiện | Hệ quả |
|---|---|---|
| 1 | 6 ô phân bố lệch: sideway chỉ 8.1%, 2/6 ô đói dữ liệu | ⚠️ cảnh báo mẫu nhỏ |
| 2 | `bear_calm` +14.8%, `bull_storm` −5.2% — nhãn có vẻ NGƯỢC | giả thuyết "đảo pha" |
| 3 | Q_A: đảo pha **chỉ ở cú sập nhanh**, không phải luôn | → H_lag: trễ là nguyên nhân |
| 4 | Q_C: **mọi regime cho forward return DƯƠNG**; t=0.58 | ⚠️ có thể vô giá trị |
| 5 | H_lag test: 0/6 biến thể đạt \|t\|≥3.5; ρ(trễ,\|t\|)=**−0.03** | **H_lag BÁC BỎ** |

### 4.1 Discovery 30: Regime detection rule-based KHÔNG có giá trị dự báo trên SPY daily

Forward return trung bình theo regime (SPY, 4529 bar):

| Regime | fwd 20d | fwd 60d |
|---|---:|---:|
| bull_calm | +1.10% | +3.20% |
| bull_storm | +0.91% | +2.76% |
| sideway_calm ⚠️ | +1.55% | +5.72% |
| sideway_storm ⚠️ | +1.16% | +5.23% |
| bear_calm | +0.28% | +0.05% |
| bear_storm | +0.71% | +2.25% |

**Mọi regime đều DƯƠNG.** Không ô nào nói "hãy phòng thủ". Kiểm định:

| Trục | Chênh lệch 20d | t (đúng) |
|---|---:|---:|
| trend up vs down | 0.55% | **0.58** |
| vol calm vs storm | 0.12% | **0.15** |

Ngưỡng research: t < 3.0 → không có edge thật.

⚠️ Hai ô ⚠️ (sideway, 143 & 202 bar) cho forward return **cao nhất bảng** — gần như chắc chắn là artifact mẫu nhỏ. Nếu xây regime-switching, thuật toán tối ưu sẽ chọn đúng hai ô này và cho backtest rực rỡ.

**Nhận xét của tôi.** Điều làm tôi giật mình không phải con số t nhỏ, mà là việc **không có ô nào âm**. Tôi vào sprint này với hình dung rằng ít nhất `bear_storm` sẽ là vùng nên đứng ngoài — hoá ra nó vẫn +0.71% cho 20 ngày tới. Nhìn lại thì hợp lý: SPY 18 năm đi lên, nên bất kỳ cách chia nào cũng cho các ô dương; cái nhãn regime chỉ đang chia lại một xu hướng tăng chung chứ không tìm ra điều gì mới. Và hai ô sideway đói dữ liệu lại đẹp nhất bảng — đó chính là cái bẫy đang phát sáng mời gọi, nếu tôi tin nó thì đã tự tay dựng một hệ thống overfit.

### 4.2 Discovery 31: Độ trễ KHÔNG phải nguyên nhân (H_lag bác bỏ)

6 biến thể tiền đăng ký, phủ dải trễ **7 → 90 bar** (gấp 13 lần):

| Biến thể | Trễ | #đổi nhãn | t (đúng) |
|---|---:|---:|---:|
| cumret_20 | 7 | 668 | −0.68 |
| sma_10_30 | 17 | 309 | −1.32 |
| cumret_60 | 20 | 438 | −0.25 |
| slope_50 | 22 | 205 | −0.46 |
| sma_20_50 | 34 | 205 | −1.69 |
| sma_50_200 | 90 | 240 | +0.50 |

**Spearman(trễ, |t|) = −0.03** — phẳng tuyệt đối. **0/6 đạt ngưỡng 3.5.**

Nếu H_lag đúng, |t| phải tăng rõ khi trễ giảm. Không hề. Biến thể nhanh nhất (7 bar) cho |t|=0.68, còn *thấp hơn* vài biến thể chậm.

⟹ **Vấn đề không ở chỉ báo. Nó ở chính ý tưởng.** Ta quét cả đường cong trễ↔nhiễu và thấy **toàn bộ đường cong nằm dưới ngưỡng** — kết luận mạnh hơn nhiều so với thử một chỉ báo rồi bỏ.

Bonus: **Spearman(trễ, #đổi nhãn) = −0.75** xác nhận đánh đổi trễ↔nhiễu là ràng buộc vật lý.

**Nhận xét của tôi.** Phần thử nghiệm này xác nhận một điều: **nếu sai ở ý tưởng thì nên bỏ ngay.** Việc điều chỉnh tham số để kiểm nghiệm lại là rất tốt — và chính vì đã điều chỉnh đủ rộng mà kết luận càng chắc. Đổi độ nhạy lấy nhiễu là sai lầm ở đây, vì nó không đúng về bản chất: hai thứ tỷ lệ âm với nhau, ta trả giá bằng nhiễu mà **không đổi được gì, lại còn mất thêm**.

### 4.3 Discovery 32: Detector MÙ với cú sập nhanh — đúng loại nguy hiểm nhất

Độ trễ đỉnh→bear gần như **không đổi (~50-80 bar ≈ 3 tháng)**. Nhãn đúng hay sai phụ thuộc cú sập dài hơn hay ngắn hơn độ trễ:

| Đợt | Pha sụt | Trễ | Nhãn khi sụt | |
|---|---:|---:|---|---|
| 2007-2009 | 356 bar | 70 | `bear_storm` | ✅ |
| 2022 | 196 bar | 79 | `bear_storm` | ✅ |
| 2015-2016 | 144 bar | 49 | `sideway_storm` | ~ |
| **2018 Q4** | **66 bar** | 69 | `bull_storm` 70% | ❌ |
| **2020 COVID** | **24 bar** | 39 | `bull_storm` 75% | ❌ |

2/5 đợt: tín hiệu bear đến **SAU khi đáy đã hình thành**.

**Feynman — chuông báo cháy trễ 3 phút:** cháy âm ỉ 30 phút thì chuông kêu kịp, hữu ích. Cháy bùng trong 1 phút thì chuông kêu lúc anh đã ra khỏi nhà hoặc đã chết. Chuông không "sai" — nó vô dụng **đúng lúc cần nhất**.

**Nhận xét của tôi.** Kiểu bắt nhịp chậm thế này nhìn qua thì không sao, nhưng thực tế nó là thứ **chí mạng nhất**. Trong thời đại hiện nay, biến động xảy ra với tần suất ngày càng nhanh và nhiều hơn — đủ để làm cháy tài khoản trước khi detector kịp nhận diện một regime dài. Nói cách khác, cái detector này chỉ hữu ích với đúng những cuộc khủng hoảng mà ta có thừa thời gian để phản ứng, tức là những cuộc khủng hoảng không cần nó.

### 4.4 Quan sát chưa đủ mạnh để thành Discovery

**5/6 biến thể có t ÂM** — trend "up" dự báo forward return *thấp hơn* trend "down", ngược logic momentum. `sma_20_50` giữ dấu âm nhất quán ở 5d (−1.29) và 20d (−1.69). Chữ ký của **mean-reversion ngắn hạn** ở index.

⚠️ **KHÔNG kết luận.** |t|=1.69 xa ngưỡng 3.5; với 6 phép thử, tìm được một cái ~1.7 do ngẫu nhiên là bình thường. Nếu theo đuổi, phải là hypothesis riêng **trên dữ liệu khác** — không dùng lại chính mẫu đã sinh ra nó.

---

## 5. Meta-Bài học Sprint 3.5b

### 5.1 Meta-lesson 24: Phân tách ĐỒNG THỜI ≠ phân tách DỰ BÁO

Trục vol phân tách return **cùng kỳ** cực mạnh (`bull_calm` +19.03% vs `bull_storm` −5.20%). Dev dựa vào đó dự đoán "trục vol hữu ích hơn trục trend". **Sai** — dự báo t=0.15, gần bằng 0.

Lý do: vol cao *theo định nghĩa* nghĩa là return dao động mạnh **hôm nay**. Nó không nói gì về **ngày mai**. Mô tả quá khứ trông hệt như dự báo.

⟹ Từ nay mọi khẳng định "metric X phân tách tốt" phải nói rõ: **đồng thời hay dự báo?**

### 5.2 Meta-lesson 25: Cửa sổ chồng lấn thổi phồng t-stat ~4.5 lần

forward-20d của ngày t và t+1 chồng lấn 19/20 ngày — gần như **cùng một quan sát**.

| | SE | t |
|---|---:|---:|
| Ngây thơ (n=3133) | 0.211% | **2.61** |
| Đúng (n_eff = n/20 = 157) | 0.942% | **0.58** |

2.61 trông "gần có ý nghĩa"; 0.58 thì không. **Quy tắc bắt buộc từ nay:** mọi phép đo forward-return chia n cho horizon.

### 5.3 Meta-lesson 26: Dữ liệu giả thiếu tính chất thống kê thật → cảnh báo giả

Trên dữ liệu giả (`rng.normal` từng đoạn), các ô `storm` nhấp nháy **5.7 bar/đoạn** → Dev cảnh báo có thể phải thêm hysteresis. **Dữ liệu thật bác bỏ**: không ô nào dưới 10 bar/đoạn (thấp nhất 12.5).

Nguyên nhân: dữ liệu giả không có **volatility clustering**. Vol thật kết cụm nên ATR ở trên ngưỡng nhiều ngày liên tục; vol giả dao động quanh ngưỡng → nhấp nháy.

⟹ Smoke test bằng dữ liệu giả kiểm được **code chạy không lỗi**, không kiểm được **kết luận đúng hay sai**. Bớt được một tham số (hysteresis) là tin tốt cho chống overfit.

### 5.4 Meta-lesson 27: Tiền đăng ký là thứ bảo vệ một KẾT LUẬN ÂM

Sprint này khoá trước — trong code, trước khi thấy bất kỳ con số nào — ba thứ: danh sách 6 biến thể, ngưỡng chấp nhận |t| ≥ 3.5, và cách hiệu chỉnh chồng lấn.

Nhờ vậy, khi kết quả ra "0/6 đạt ngưỡng", không ai (kể cả tôi) có thể nghi ngờ rằng tiêu chí được chọn *sau* khi thấy kết quả xấu. Nếu không tiền đăng ký, tôi hoàn toàn có thể hạ ngưỡng xuống 1.5, tuyên bố `sma_20_50` "gần đạt", và xây tiếp — một cách tự lừa mình rất khó phát hiện.

Kỷ luật này được mã hoá thành `assert len(VARIANTS) == N_VARIANTS`: nếu ai đó thêm biến thể thứ 7 sau khi thấy kết quả, script **gãy ngay**. Đây là điểm khác nhau giữa một ghi chú tốt và một chốt chặn thật.

---

## 6. Signature Concepts

### 6.1 Concept — "Bốn mùa của thị trường"

> Nông dân không trồng lúa giữa mùa đông. Nhưng hệ thống "một chiến lược cho mọi mùa" thì đang làm đúng chuyện đó — chạy momentum cả trong sideway (bị whipsaw), chạy mean-reversion cả trong bear (bắt dao rơi).

Sprint 3.5b định làm cỗ máy nhận ra mùa. Kết quả: **cỗ máy nhận ra được mùa VỪA QUA, không nhận ra được mùa SẮP TỚI.**

### 6.2 Concept — "Chuông báo cháy trễ ba phút"

> Detector trễ ~3 tháng. Khủng hoảng âm ỉ (2008: 356 bar) thì nó kêu kịp. Khủng hoảng bùng nhanh (COVID: 24 bar) thì nó kêu lúc mọi chuyện đã xong. Chuông không sai — nó vô dụng đúng lúc cần nhất.

### 6.3 Concept — "Cây thước mét đo kiến và voi"

> Ngưỡng tính theo %/giá giống như dùng chung một cây thước mét để đo khoảng cách giữa hai con kiến và giữa hai con voi. Một mét vẫn là một mét — nhưng với kiến đó là xa lắc, còn với voi thì chúng đang chạm nhau.

Cây thước không sai, nó chỉ **không phù hợp với kích thước của vật được đo**. Chia cho ATR biến cây thước cứng thành cây thước co giãn theo nhịp thở của từng mã — cùng một nguyên lý với `k × ATR` của stop-loss ở Sprint 3.5.

---

## 7. Quyết định & Deferred

### 7.1 Quyết định: KHÔNG xây regime-switching (hạ Q5 từ (b) xuống (a))

Architect ban đầu chọn (b). Bằng chứng thu được không ủng hộ:

1. Detector **mù với cú sập nhanh** — vô dụng đúng lúc cần nhất (D32).
2. Forward return **dương ở mọi regime** — không có tín hiệu phòng thủ (D30).
3. t = 0.58 và 0.15 — **không phân biệt được với nhiễu** (D30).
4. Hai ô sideway đói dữ liệu lại cho forward return cao nhất — **cái bẫy đang phát sáng mời gọi** (D30).

⟹ Xây regime-switching lúc này tạo ra hệ thống **overfit**, không phải hệ thống tốt hơn.

**Nhận xét của tôi.** Kết quả thực nghiệm đã bác bỏ một cách chính xác việc xây regime-switching. Nếu mắt nhắm mắt mở xây tiếp thì đó sẽ là một thảm hoạ — và là loại thảm hoạ không lộ ra ngay, vì backtest vẫn sẽ đẹp. Đổi quyết định từ (b) sang (a) không phải là lùi bước; nó là việc để dữ liệu quyết định thay vì để cái ý định ban đầu quyết định.

### 7.2 Deferred

| Nội dung | Lý do | Sprint |
|---|---|---|
| **Markov Regime-Switching (HMM)** | Rule-based đã kiểm & bác bỏ có phương pháp → lý do chính đáng | **3.5c** |
| Hypothesis mean-reversion ngắn hạn | Cần dữ liệu khác, không dùng lại mẫu đã sinh ra nó | sau |
| Regime trên khung thời gian khác (weekly) | Có thể regime daily quá nhiễu | sau |
| DSR / PSR | Áp cho mọi kết luận thống kê từ nay | 3.6b |

### 7.3 Hạn chế đã biết

- **"Quen dần với bão"** — khi bão kéo dài gần bằng window 252, chính nó thành "bình thường mới" → rank tụt dưới 70th → báo VOL THẤP **giữa khủng hoảng**. Đo trên dữ liệu giả: đầu bão 100% nhãn HIGH, cuối bão ~64%. Bản chất của **mọi thước đo tương đối**. GFC 2008 (bão >1 năm) bị ảnh hưởng đúng kiểu này. Architect chốt **chấp nhận** — ngưỡng tuyệt đối sẽ mất tính co giãn giữa tài sản.
- **Một ticker, một thị trường.** Kết luận từ SPY daily 2007-2024. Chưa biết đúng với tài sản/khung thời gian khác không.
- **Hiệu chuẩn ngưỡng sideway** trong `experiment_trend_lag` dùng phân vị toàn mẫu → nhìn tới trước **nhẹ**. Chấp nhận vì đang *đo* giá trị dự báo (không sinh tín hiệu), không tối ưu hoá t-stat, và áp đồng nhất cả 6 biến thể.
- **`shift(-h)` nhìn tới trước** dùng trong đo forward return — hợp lệ vì đo giá trị dự báo, KHÔNG bao giờ được dùng trong signal/engine.

---

## 8. Kết luận

Sprint 3.5b không tạo ra tính năng nào cho hệ thống, nhưng cho một kết luận vững: **regime detection rule-based không có giá trị dự báo trên SPY daily.**

Điều quý nhất không phải kết luận đó, mà là biết **TẠI SAO**. Nếu chỉ thử một chỉ báo rồi thất bại, tôi vẫn sẽ băn khoăn liệu có phải mình chọn nhầm công cụ. Nhưng H_lag bị bác bỏ với ρ = −0.03 trên dải trễ gấp 13 lần — nghĩa là vấn đề nằm ở **chính ý tưởng**, không ở chỉ báo. Đó là loại kết luận có thể dựa vào để ra quyết định tiếp theo.

Tiền đăng ký là thứ đã bảo vệ kết luận này. Khoá 6 biến thể và ngưỡng 3.5 **trước** khi thấy số, nên "bác bỏ" không thể bị nghi là chọn tiêu chí sau khi thấy kết quả xấu.

Bài học cá nhân đáng nhớ nhất: tôi đã suýt xây một hệ thống overfit. Thứ cứu tôi không phải trực giác — trực giác của tôi lúc chọn (b) là sai — mà là **quy trình**: ba câu hỏi nền trước khi xây, baseline bắt buộc, và t-stat có hiệu chỉnh chồng lấn.

Và đây mới là lý do chính đáng để sang Markov ở 3.5c: không phải vì nó hiện đại hơn, mà vì rule-based đã được kiểm và bác bỏ một cách có phương pháp.

**Trạng thái Module 3:** 7/12 sprints hoàn thành.

```
✅ 3.1 Backtest Engine      ✅ 3.2 Performance Metrics
✅ 3.3 Transaction Costs    ✅ 3.4 Position Sizing
✅ 3.5 Risk Controls        ✅ 3.2b Orthogonal Metrics
✅ 3.5b Regime Detection    ⬜ 3.5c Markov Regime-Switching
⬜ 3.6 Walk-Forward         ⬜ 3.6b Deflated Sharpe
⬜ 3.6c Bootstrap           ⬜ 3.7 Leverage & Risk of Ruin
```

**Tests:** 183 pass. **Dữ liệu:** SPY 2007-2024 (4529 bar) thay ORCL làm chuẩn từ đây.
**Artifacts:** `sprint_3_5b_regime_summary.csv`, `_regime_returns.csv`, `_sensitivity.csv`, `_lag_episodes.csv`, `_forward_returns.csv`, `_forward_by_axis.csv`, `_trend_lag.csv` + meta.
