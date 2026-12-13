# ADR-3.2b: Orthogonal Metrics — Distribution, Tail & Meta-Correlation

**Date:** 23/08/2026
**Status:** Accepted
**Sprint:** 3.2b (Module 3 — Backtest & Risk Management)
**Author:** Huy Bùi (Architect)

**Type:** Short update — extends ADR-3.2, ADR-3.5

---

## 1. Mục tiêu Sprint

Sprint 3.2 xây 6 core metric và phát hiện Sharpe–Calmar tương quan ρ=0.915 (Discovery 9) một cách **tình cờ**. Sprint 3.2b biến phát hiện đó thành **công cụ hệ thống**: đo trực tiếp mức độ trực giao của cả bộ thước đo, và thêm các chiều mà Sharpe mù (moment 3-4, đuôi trái).

Đây là sprint đầu tiên **đo chính bộ thước đo**, không đo chiến lược.

**Câu hỏi cốt lõi Sprint 3.2b trả lời:**

> *"Trong ~11 metric đang dùng, thực sự có bao nhiêu CHIỀU thông tin độc lập? Cái nào là bản sao của cái nào — và Sharpe đang bỏ sót chiều nào?"*

**Vì sao tôi muốn làm sprint này.** Trong thực tế có rất nhiều loại metric, nhưng nếu đưa tất cả vào để đọc và rút ra ý nghĩa thì không hiệu quả — càng nhiều con số càng dễ tạo cảm giác "đã phân tích kỹ" trong khi phần lớn chỉ lặp lại nhau. Nên phải tìm ra và chọn những metric **trực giao** với nhau; chỉ khi đó mới có một dashboard chất lượng, mỗi con số nói một điều mà không con số nào khác nói được.

---

## 2. Thiết kế đã chọn

### 2.1 Specs decisions

| # | Spec | Chọn | Lý do |
|---|---|---|---|
| Q1 | Scope | Skewness, Kurtosis, VaR, CVaR, corr-matrix, TIM floor | Ulcer đã có ở 3.5 |
| Q2 | TIM floor | TIM<10% → NaN **chỉ** `cagr_per_exposure` + cờ `low_sample` | Metric khác vẫn có giá trị minh hoạ |
| Q3 | Mức tin cậy | 95% (bỏ 99%) | 1197 bar: VaR 99% chỉ ~12 quan sát, quá nhiễu |
| Q4 | Phương pháp VaR | Historical + **mVaR Cornish-Fisher** (bỏ parametric ngây thơ) | Đuôi dày → giả định chuẩn vô nghĩa |
| Q5 | Cờ tương quan | Hai mức: vàng 0.80 / đỏ 0.90, báo cáo cả ma trận | Bỏ gánh "chọn ngưỡng thần thánh" |
| Q6 | Dữ liệu corr | Tái dùng 164 cấu hình từ `sprint_3_5_equity.parquet` | Không chạy lại grid |
| Q7 | Kiến trúc | (C) thêm hàm vào `metrics.py` trước, refactor package sau khi test xanh | Tách "thêm tính năng" khỏi "đổi cấu trúc" |

### 2.2 Cornish-Fisher — parametric "biết xấu hổ"

mVaR không vứt bỏ parametric mà **sửa** nó bằng chính skewness & kurtosis:

```
z_CF = z + (1/6)(z²-1)S + (1/24)(z³-3z)K - (1/36)(2z³-5z)S²
mVaR = -(μ + z_CF·σ)
```

Khi S=0, K=0 → z_CF=z (quay về parametric chuẩn). Đây là lý do kiến trúc: `tail.py` **phụ thuộc** `distribution.py` — phải tính S, K trước.

**Guard phi-monotonic (Q4):** khi z_CF > z (CF "gấp ngược" ở kurtosis cực cao), trả NaN thay vì số rác. Kiểm định monotonic đầy đủ để dành sprint sau.

### 2.3 Kiến trúc: metrics.py → package metrics/

Refactor `metrics.py` (621 dòng, một file) thành package theo **TRỤC ĐO của phân phối**:

```
src/backtest/metrics/
├── _core.py          hằng số + validate + _compute_cagr (SINGLE SOURCE OF TRUTH)
├── ratios.py         Sharpe/Sortino/Calmar        — moment 1-2 (thân)
├── distribution.py   Skewness/Kurtosis            — moment 3-4 (hình dạng)
├── tail.py           VaR/CVaR/mVaR Cornish-Fisher — đuôi trái
├── drawdown.py       Ulcer/Martin/TIM             — đường đi
├── orthogonality.py  ma trận tương quan + cờ      — meta
└── batch.py          gộp nhiều backtest
```

Cấu trúc file **chính là** cấu trúc khái niệm (bản đồ 4 moment). `__init__.py` re-export mọi symbol công khai **kèm hằng số** (`MIN_DATA_POINTS`...) → mọi import cũ không gãy. Refactor as non-event: 165 test xanh trước và sau.

**Lý do tách.** Gộp mọi metric vào một file là để quản lý hiệu quả *lúc đầu*, nhưng đến khi file phình to thì nó thành gánh nặng: mỗi lần thêm một metric là phải mở lại một file tổng hợp dài, dễ đụng nhầm phần khác. Tách theo trục đo khiến việc thêm metric mới chỉ chạm đúng một file — thêm chiều đuôi thì sửa `tail.py`, thêm hình dạng thì sửa `distribution.py`, không ai đụng ai. Cấu trúc thư mục trở thành tấm bản đồ: nhìn tên file là biết metric đó đo phần nào của phân phối.

---

## 3. Verification

### 3.1 Test suite — 165 tests pass (153 cũ + 12 mới)

| File | Tests | Nội dung |
|---|---|---|
| test_orthogonal_metrics.py | 12 | skew/kurt, VaR/CVaR ordering, CF reduces-to-normal, TIM floor, corr flags |
| (cũ) | 153 | Không đổi — bao gồm regression test schema `low_sample` |

### 3.2 Backward compat — verified

`compute_metrics` khớp **từng con số** với bản trước refactor (`assert_series_equal`). `_compute_cagr` là **cùng một object** khi import qua `_core`/`ratios`/`drawdown` — CAGR một nguồn thật sự, Meta-17 được mã hoá vào cấu trúc.

### 3.3 CF reduces-to-normal

`test_cf_reduces_to_normal_when_symmetric`: skew=0, kurt=0 → z_CF quay đúng về −1.645. Khẳng định mVaR là "parametric biết xấu hổ": không lệch thì không sửa.

---

## 4. Discoveries — Bài học riêng Sprint 3.2b

Kết quả hypothesis: **5 đúng, 1 bác bỏ** (H4). Grid: 164 cấu hình, ma trận 11 metric.

### 4.0 Bảng đối chiếu dự đoán vs thực tế

| | Nội dung | Dự đoán | Thực tế |
|---|---|---|---|
| H1 | khối ratio dính đỏ | Đúng | **ĐÚNG** — 6/6 cặp ρ≥0.95 |
| H2 | CVaR trực giao ratio | Đúng | **ĐÚNG** — ρ 0.21–0.30 |
| H3 | Skewness cô đơn nhất | Đúng | **ĐÚNG** — mean\|ρ\|=0.33 (nhưng dính Ulcer nhất, không phải CVaR) |
| H4 | Kurtosis–CVaR 0.5–0.8 | Đúng | **BÁC BỎ** — ρ=0.874, vượt khoảng |
| H5 | mVaR NaN phần lớn | Đúng | **ĐÚNG cực đoan** — 164/164 (100%) |
| H6 | dashboard 3-4 chiều | Đúng | **ĐÚNG** — 4 cụm |

### 4.1 Discovery 27: Trên tài sản đuôi dày, rủi ro đuôi là chuyện ĐỘ DÀY, không phải HƯỚNG LỆCH (H4 bác bỏ)

```
|ρ(kurtosis, CVaR)|  = 0.874       |ρ(kurtosis, VaR)| = 0.885
|ρ(skewness, CVaR)|  = 0.409
```

Dự đoán ρ(kurtosis,CVaR) = 0.5–0.8; thực tế **0.874**, gần chạm ngưỡng đỏ. Trên ORCL (excess kurtosis 15.2), VaR/CVaR bị **kurtosis** lái gần như hoàn toàn, gần trực giao với **skewness**.

Diễn giải: ngày thảm hoạ lớn đến mức chi phối đuôi, và xảy ra **cả hai phía** (kurtosis bắt), không thiên một phía (skewness bỏ lỡ). **Lật trực giác thông thường** rằng "CVaR là chuyện lệch trái" — với tài sản này, CVaR là chuyện *dày*.

**Nhận xét của tôi.** Tôi dự đoán đúng thứ tự — kurtosis dính CVaR mạnh hơn skewness — nhưng sai độ lớn, tưởng chỉ 0.5–0.8. Bài học ở đây là đừng đọc một con số tương quan chỉ ở mức "cao hay thấp"; phải đọc nó *cao tới đâu*, vì 0.874 và 0.6 dẫn tới hai kết luận khác nhau về việc có nên giữ cả hai metric hay không. Và quan trọng hơn: kết luận "rủi ro đuôi = độ dày" này gắn chặt với ORCL. Trên một index có kurtosis thấp hơn nhiều, rất có thể skewness sẽ trồi lên và quan hệ này yếu đi — nên tôi coi D27 là *giả thuyết cần kiểm trên regime khác*, không phải quy luật phổ quát.

### 4.2 Discovery 28: CVaR trực giao với "hiệu quả" nhưng trùng "độ lớn rủi ro"

Cluster 4 chiều:
```
Cụm 1 (ratio):    sharpe, sortino, calmar, martin        → đại diện sharpe
Cụm 2 (rủi ro):   vol, maxDD, ulcer, VaR, CVaR           → đại diện vol
Cụm 3:            excess_kurtosis (đứng riêng)
Cụm 4:            skewness (đứng riêng)
```

CVaR trực giao với **ratio** (H2, ρ~0.25) nhưng DÍNH nhóm vol/drawdown (cụm 2). Nó không phải chiều hoàn toàn mới — nó là "đo độ lớn lỗ" nhìn từ góc đuôi.

**Nhận xét của tôi.** CVaR chắc chắn tương quan với nhóm rủi ro, vì bản chất nó đo độ thua lỗ khi xảy ra trong điều kiện khắc nghiệt (đuôi dày). Nói cách khác, vol/maxDD/Ulcer/CVaR đều đang trả lời cùng một câu hỏi — "khi mọi thứ tệ, tệ đến mức nào" — chỉ khác góc nhìn. Điều đáng nhớ là CVaR **trực giao với hiệu quả nhưng không trực giao với độ lớn rủi ro**: nó độc lập với Sharpe (thân), nhưng trùng với nhóm đo biên độ lỗ. Vậy nếu dashboard đã có Ulcer/maxDD rồi, CVaR thêm vào chủ yếu để nhìn *đuôi* rõ hơn, chứ không mở ra một chiều hoàn toàn mới.

### 4.3 Discovery 29: Dashboard tối thiểu = 4 chiều (có điều kiện)

11 metric → **4 chiều độc lập**: ratio + độ-lớn-rủi-ro + skewness + kurtosis. Skewness & kurtosis là hai metric duy nhất đứng một mình → **giá trị thêm cao nhất**.

⚠️ Điều kiện quan trọng: "4 chiều" là số chiều độc lập TRONG 11 metric đã chọn, **không phải toàn bộ chiều tồn tại**. Đối chiếu bài research "dashboard tối thiểu" (Eling-Schuhmacher + Lopez de Prado) cần ~8 chiều — còn thiếu: DSR, exposure, turnover, concentration.

**Nhận xét của tôi.** Con số "4 chiều" dễ gây hiểu nhầm là "đã đủ", nên phải nói rõ: đây là 4 chiều *trong những gì tôi đã đo*, không phải 4 chiều của toàn bộ vũ trụ metric. Cluster chỉ thấy được thứ mình đưa vào — chưa tính DSR thì DSR không thể hiện lên, dù nó là chiều quan trọng nhất còn thiếu. Bài học thực dụng cho dashboard của tôi: giữ **một** đại diện mỗi cụm (Sharpe cho ratio, Ulcer hoặc CVaR cho rủi ro), và ưu tiên thêm **skewness + kurtosis** vì đó là hai metric duy nhất đứng riêng — đắt xắt ra miếng.

---

## 5. Meta-Bài học Sprint 3.2b

### 5.1 Meta-lesson 21: mVaR Cornish-Fisher vô dụng ở kurtosis cực đoan — và guard NaN là TÍNH NĂNG

164/164 cấu hình mVaR = NaN. Đây không phải thất bại — guard biến "công thức sai cho dữ liệu này" thành một **kết luận đọc được**, thay vì số rác gây hiểu lầm.

Ba hướng xử lý nếu cần mVaR tin được (để dành sprint sau):
1. Winsorize trước khi tính S,K — đơn giản, nhưng vứt đúng dữ liệu quan tâm.
2. EVT / Generalized Pareto cho riêng đuôi (McNeil Ch.7) — chuẩn ngành.
3. Chấp nhận Historical CVaR là đủ — nó đã dính kurtosis 0.874, đã bắt thông tin đuôi.

**Quyết định:** dùng Historical CVaR làm metric đuôi chính; mVaR không phù hợp ORCL.

### 5.2 Meta-lesson 22: "Số chiều trực giao" là kết luận CÓ ĐIỀU KIỆN

Cluster chỉ gộp metric ĐÃ TÍNH. "4 chiều" đúng, nhưng đúng *trong phạm vi 11 metric*. Thêm DSR/exposure/turnover sẽ ra nhiều chiều hơn. Bài học: mọi kết luận về trực giao phải kèm mệnh đề "trong bộ metric nào" — nếu không sẽ tưởng đã đủ trong khi mới chỉ đo một góc.

### 5.3 Meta-lesson 23: Đổi schema của hàm có regression test → phải sửa test CÙNG LÚC

Khi thêm cột `low_sample` vào `compute_drawdown_shape_metrics`, test `test_drawdown_metrics_keys_and_exposure_normalisation` (Sprint 3.5) đỏ ngay vì nó khẳng định schema đúng 4 cột. Đây là test **làm đúng việc** — nó bắt được sự thay đổi contract. Bài học: khi một hàm đã có regression test khoá schema, mọi thay đổi schema phải đi kèm cập nhật test *trong cùng một lần giao*, không để phát hiện lúc chạy `pytest`. Khác với lỗi CAGR ở Meta-17 (test *không* bắt được vì đó là lỗi nhất quán liên-module), lần này test bắt gọn vì đó là lỗi contract của một hàm — đúng loại việc regression test sinh ra để làm.

---

## 6. Signature Concepts

### 6.1 Concept — "Bảng khảo sát 10 câu 3 ý"

> Dùng dashboard nhiều metric mà chúng tương quan cao = phát một bảng khảo sát 10 câu, nhưng 8 câu thực ra hỏi cùng một điều theo cách diễn đạt khác nhau. Người làm khảo sát tưởng thu được 10 chiều dữ liệu, thực chất chỉ có 3-4. Ma trận tương quan là công cụ phát hiện điều đó — nó chỉ ra câu nào là bản sao của câu nào, để ta bỏ bớt mà không mất thông tin.

### 6.2 Concept — "Parametric biết xấu hổ"

> Parametric VaR ngây thơ giả định thị trường phân phối chuẩn — một giả định nó *biết* là sai nhưng vẫn dùng. Cornish-Fisher là phiên bản **biết xấu hổ về giả định của mình**: khi phân phối cân đối (S=0, K=0) thì nó không sửa gì; khi phát hiện lệch hoặc đuôi dày, nó tự đẩy ngưỡng lỗ sâu xuống để thừa nhận. Nhưng ở ORCL (kurtosis 15.2), độ lệch lớn tới mức phép sửa "gấp ngược" — lúc đó nó thành thật luôn: trả NaN, tự nhận "tôi không đo được cái này".

---

## 7. Deferred cho Sprint sau

| Nội dung | Lý do | Sprint |
|---|---|---|
| **DSR / PSR** (độ tin cậy thống kê) | Chiều thiếu cấp thiết nhất; trực giao với TẤT CẢ; bắt buộc sau 164 trial | **3.6b** |
| Sharpe kèm SE `√((1+SR²/2)/T)` | Rẻ, trả lời "Sharpe có ý nghĩa thống kê không" | 3.6b |
| EVT / Generalized Pareto cho đuôi | Thay mVaR khi cần con số đuôi chính xác | sau |
| Kiểm định monotonic đầy đủ cho CF | Hiện chỉ có guard NaN | sau |
| Turnover / break-even cost metric | Đã có cost model 3.3, chưa đóng gói thành metric | sau |
| %P&L top-trades (concentration) | Đo độ mong manh/tập trung | sau |

### 7.1 Hạn chế đã biết

- **Một ticker, một regime.** Ma trận tương quan từ ORCL 2020-2024. Trên tài sản khác (kurtosis thấp hơn), quan hệ kurtosis-CVaR có thể khác.
- **time_in_market xấp xỉ** trong script 3.2b (tái tạo từ equity, không có signal gốc) → đã loại `cagr_per_exposure` khỏi ma trận.
- **mVaR = NaN 100%** nên không đưa vào được ma trận tương quan — chiều "mVaR" thực tế trống.

---

## 8. Kết luận

Sprint 3.2b trả lời được câu hỏi gốc: trong 11 metric tôi đang dùng, chỉ có **4 chiều thông tin thật**. Phần lớn cảm giác "phân tích đa chiều" trước đây là ảo — bốn cái ratio chỉ là một chiều nói bốn lần.

Hai metric đáng thêm nhất là **skewness và kurtosis**, vì chúng là hai chiều duy nhất đứng riêng, không trùng ai. Và H4 bị bác bỏ dạy tôi một điều ngược trực giác: trên tài sản đuôi dày, "rủi ro đuôi" là chuyện **độ dày** chứ không phải **hướng lệch** — dù tôi vẫn phải nhớ đây là kết luận của riêng ORCL, cần kiểm lại trên regime khác.

Nhưng 4 chiều **chưa đủ**. Đối chiếu bài research, chiều thiếu cấp thiết nhất là **DSR** — thứ đo "con số này có thật không" thay vì "con số này đẹp cỡ nào", và nó trực giao với tất cả những gì tôi đang có. Việc tôi vừa chạy 164 cấu hình khiến DSR càng cấp thiết. Điều đáng mừng là nó đã nằm sẵn trong ROADMAP ở Sprint 3.6b — nghĩa là thứ tự tôi đặt ra từ đầu vốn đã đúng, và bài research chỉ xác nhận lại con đường.

**Trạng thái Module 3:** 6/11 sprints hoàn thành.

```
✅ 3.1 Backtest Engine      ✅ 3.2 Performance Metrics
✅ 3.3 Transaction Costs    ✅ 3.4 Position Sizing
✅ 3.5 Risk Controls        ✅ 3.2b Orthogonal Metrics
⬜ 3.5b Regime Detection    ⬜ 3.6 Walk-Forward
⬜ 3.6b Deflated Sharpe     ⬜ 3.6c Bootstrap
⬜ 3.7 Leverage & Risk of Ruin
```

**Tests:** 165 pass. **Artifacts:** `sprint_3_2b_metrics.csv` (164×22), `_corr.csv`, `_flags.csv`, `_meta.json`, corr heatmap.
