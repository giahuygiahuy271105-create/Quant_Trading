# Lộ trình Quant Trading System — v3.1

> Version 3.1 | Updated: 2026-08-24
> Mô hình làm việc: Architect (Huy Bùi) + Senior Dev (Claude)
> **v3.0 → v3.1:** cập nhật 8 sprint đã hoàn thành, +1 sprint mới (3.5c), ghi lại
> các thay đổi so với kế hoạch, thêm mục "Bài học tích luỹ"

---

## Triết lý lộ trình (giữ nguyên từ v2)

- **Đào sâu từng concept** trước khi kết hợp — không lướt
- Mỗi Sprint = 1 chu trình **Theory → Specs → Challenge → Implement → Review**
- Mỗi Module kết thúc bằng **ADR** do Architect tự viết
- Ưu tiên hiểu **bản chất tài chính** trước, kỹ thuật code sau

**Bổ sung v3:**
- Mỗi sprint mới đều **neo vào 1 defer/discovery thật** từ các ADR đã viết — không thêm kiến thức vô định
- Mỗi phần có **sách tham khảo cụ thể** (chương/mục nếu có)
- **QUY TẮC TRỰC QUAN HÓA (mới):** mọi bước thực nghiệm phải có biểu đồ — xem mục riêng bên dưới

---

## QUY TẮC TRỰC QUAN HÓA (Visualization Rule) 🆕

> **Nguyên tắc:** Bảng số cho biết *cái gì*. Biểu đồ cho biết *tại sao* và *khi nào*.

### Vì sao là quy tắc bắt buộc?

Nhìn lại Module 3, có những insight **bảng số không thể hiện được**:

- **Discovery 3 (ADR-3.1):** MDD -11% vs -40% chỉ là 2 con số. Nhưng vẽ **equity curve + drawdown underwater plot** sẽ thấy rõ Regime-Aware "phẳng" trong khi Buy&Hold "lao dốc rồi hồi" — hai trải nghiệm tâm lý hoàn toàn khác.
- **Discovery 9 (ADR-3.2):** ρ=0.915 là 1 con số. Nhưng **scatter plot Sharpe vs Calmar** sẽ thấy ngay các điểm nằm gần đường thẳng — và những outlier nào lệch ra (chính là các case đáng nghiên cứu).
- **Discovery 12 (ADR-3.3):** "MR drag 20%" là con số. Nhưng vẽ **gross vs net equity curve** sẽ thấy 2 đường tách nhau dần theo thời gian — cost là quá trình tích lũy, không phải sự kiện.

### Quy tắc

**Bắt buộc ở Bước 5 (REVIEW) của mọi sprint có thực nghiệm:**

1. Notebook thực nghiệm phải xuất **cả bảng số VÀ biểu đồ**
2. Mỗi biểu đồ phải trả lời 1 câu hỏi cụ thể — không vẽ cho đẹp
3. Biểu đồ lưu vào `results/figures/{sprint}_{tên}.png`
4. Insight rút ra từ biểu đồ phải được ghi vào ADR (có thể embed hình)

### Bộ biểu đồ chuẩn theo loại sprint

| Loại sprint | Biểu đồ bắt buộc | Câu hỏi trả lời |
|---|---|---|
| **Backtest/Strategy** | Equity curve (log scale) | Strategy tăng trưởng thế nào theo thời gian? |
| | Drawdown underwater plot | Đau sâu bao nhiêu, kéo dài bao lâu? |
| | Rolling Sharpe (252d) | Edge có ổn định hay chỉ tập trung 1 giai đoạn? |
| **Metrics** | Scatter matrix giữa các metrics | Metrics có thực sự orthogonal không? |
| | Bar chart ranking | Strategy nào top theo từng lens? |
| | Return distribution histogram + QQ plot | Fat tails? Skew? Normal assumption có đúng? |
| **Cost** | Gross vs Net equity (overlay) | Cost ăn mòn theo thời gian thế nào? |
| | Cost breakdown stacked bar | Commission/slippage/borrow — cái nào chiếm chính? |
| | Drag vs turnover scatter | Quan hệ turnover ↔ cost có tuyến tính? |
| **Position Sizing** | Position size over time | Sizing method phản ứng thế nào với thị trường? |
| | Kelly fraction distribution | Kelly đòi bet bao nhiêu? Bị cap bao nhiêu lần? |
| | Growth vs fraction curve | Đỉnh Kelly ở đâu? Đường cong phẳng cỡ nào? |
| **Regime Detection** | Hurst/TNR theo thời gian + regime shading | Regime đổi khi nào? |
| | Strategy performance by regime (box plot) | Strategy nào hợp regime nào? |
| **Walk-Forward** | IS vs OOS Sharpe scatter | Degradation bao nhiêu? |
| | Performance by window (time series) | Có window nào bất thường? |
| **Portfolio** | Efficient frontier | Trade-off return/risk nhìn thế nào? |
| | Correlation heatmap | Assets tương quan ra sao? |
| | Weight allocation over time (stacked area) | Portfolio dịch chuyển thế nào? |
| | Risk contribution breakdown | Ai đóng góp risk chính? |

### Công cụ

- **matplotlib** — mặc định, đủ cho mọi biểu đồ trên
- **seaborn** — heatmap, distribution plots
- Style: đơn giản, có title/label/legend rõ ràng, grid nhẹ
- Luôn ghi rõ đơn vị và period trên biểu đồ

### Nguyên tắc đọc biểu đồ (Architect rèn)

1. **Nhìn shape trước, số sau** — đường cong nói nhiều hơn endpoint
2. **Tìm outlier** — điểm lệch khỏi pattern là chỗ có insight
3. **So sánh có baseline** — luôn overlay Buy&Hold hoặc benchmark
4. **Log scale cho equity** — tăng trưởng compound nhìn đúng hơn trên log
5. **Hoài nghi biểu đồ đẹp** — equity curve thẳng tắp là dấu hiệu đáng ngờ (look-ahead? overfit?)

---

## Vì sao có v3? — Nợ kiến thức tích lũy

Sau 3 sprints Module 3, các ADR đã defer 5 nhóm kiến thức mà roadmap v2 **không có chỗ chứa**:

| Defer từ | Nội dung | Sprint mới giải quyết |
|---|---|---|
| ADR-3.2 Discovery 9 (Sharpe-Calmar ρ=0.915) | Orthogonal metrics | **3.2b** |
| ADR-3.1 Discovery 4 ("trending có nhịp thở") | Regime detection (H, TNR) | **3.5b** |
| ADR-3.2 Discovery 10, ADR-3.3 Discovery 15 | Spurious detection | **3.6b, 3.6c** |
| Sprint 3.4 Challenge Q3×Q5 | Leverage + funding | **3.7** |
| Sprint 3.4 câu hỏi Architect | Markowitz, covariance Σ | **Module P** |

v3 lấp đủ 5 gaps này.

### Cập nhật v3.1 — trạng thái 5 gaps

| Gap | Sprint | Trạng thái |
|---|---|---|
| Orthogonal metrics | 3.2b | ✅ Xong — 11 metric → **4 chiều thật** (D29) |
| Regime detection | 3.5b + **3.5c** | ✅ Xong — **KẾT LUẬN ÂM**, hướng đã khép |
| Spurious detection | 3.6b, 3.6c | ⬜ Chưa — nợ đã TĂNG (xem 3.6b) |
| Leverage + funding | 3.7 | ⬜ Chưa — gộp thêm circuit breaker từ 3.5 |
| Markowitz, covariance Σ | Module P | ⬜ Chưa |

---

## TUẦN 1 — DATA ENGINEERING ✅ HOÀN THÀNH

Pipeline 3 tầng raw → cache → processed. ADR-001 hoàn thành.

**Sách nền tảng:**
- *Python for Finance* (Hilpisch) — Ch. 6-8: data handling với pandas
- *Trading and Exchanges* (Harris) — Ch. 2-3: market structure, ai tạo ra data

---

## TUẦN 2 — ALPHA GENERATION ✅ HOÀN THÀNH

Sprint 2.1-2.5. ADR-002 hoàn thành. 7 strategies: Buy&Hold, SMA, MR Z-score, RSI, NaiveAvg, RegimeV1/V2.

**Sách nền tảng:**
- *Quantitative Trading* (Chan) — Ch. 2-3: tìm và test ý tưởng
- *101 Formulaic Alphas* (Kakushadze) — kho alpha thực chiến
- *Advances in Financial ML* (Lopez de Prado) — Ch. 17-19: structural breaks, entropy, microstructure

---

## TUẦN 3 — BACKTEST & RISK MANAGEMENT (mở rộng)

> **Trọng tâm:** Công cụ kiểm chứng. Đây là module quan trọng nhất — mọi thứ Module 2 sinh ra đều phải qua đây.
>
> **Tiến độ: 8/12 sprints hoàn thành** | 202 tests pass | Dữ liệu chuẩn: **SPY 2007-2024** (4529 bar)

### Sprint 3.1: Vectorized Backtest Engine ✅ HOÀN THÀNH
- **Lý do tồn tại:** Công cụ kiểm chứng mọi tín hiệu. Không có backtest = ý tưởng chỉ là phỏng đoán.
- **Output:** ADR-3.1-polished, `engine.py` + `wrapper.py`, 28 tests
- **Contract khoá vĩnh viễn:** Engine sở hữu `.shift(1)`; signal module trả tín hiệu THÔ.

### Sprint 3.2: Performance Metrics ✅ HOÀN THÀNH
- **Lý do tồn tại:** "Lãi 50%" vô nghĩa nếu drawdown 80%. Metrics đo chất lượng lợi nhuận.
- **Output:** ADR-3.2-polished, `metrics.py`, 11 tests
- **Discovery 9:** Sharpe–Calmar ρ = 0.915 → sinh ra Sprint 3.2b

### Sprint 3.3: Transaction Costs ✅ HOÀN THÀNH
- **Lý do tồn tại:** Giết chết chiến lược "đẹp trên giấy" nhiều nhất.
- **Output:** ADR-3.3-polished, cost model (commission + slippage + borrow), 44 tests
- **Discovery 12:** MR drag ~20% — mean-reversion cực nhạy với chi phí

### Sprint 3.4: Position Sizing (Kelly, Fixed %, Vol Target) ✅ HOÀN THÀNH
- **Lý do tồn tại:** "Tín hiệu mua/bán" chỉ là 30% câu chuyện. **Vào lệnh bao nhiêu** mới quyết định sống hay chết.
- **Output:** ADR-3.4-polished, `src/sizing/` (base, kelly, fixed_fractional, volatility_target)
- **Discovery 22 (nền tảng):** **Sizing KHUẾCH ĐẠI edge, không TẠO edge** — "cơn gió tăng lực"
- **Kelly bị cap [-1,+1] vô hiệu hoá mục tiêu học full Kelly** → defer sang 3.7
- **Meta-15:** μ estimation là gót chân Achilles — sai số 512% vs σ 9%

### Sprint 3.5: Risk Controls (ATR Stop-loss, Trailing, Re-entry Lock) ✅ HOÀN THÀNH
- **Lý do tồn tại:** Phòng thủ. Mất 50% cần lãi 100% để hoà; mất 90% cần lãi 900%.
- **Output:** ADR-3.5-polished, `src/risk/` (atr, stops), 153 tests
- **Grid:** 164 backtest (k × mode × trigger × lock × 4 biến thể chiến lược)
- **⚠️ THAY ĐỔI so với kế hoạch:** circuit breaker cấp tài khoản **defer sang 3.7** (cần equity path, cùng nhà CPPI). Sprint 3.5 chỉ làm stop cấp **vị thế**.
- **Discoveries:**
  - **D23** — "con cua 2 càng" áp cho cả cơ chế LOCK: lock thắng 100% ở momentum, thua 100% ở mean-reversion
  - **D24** — Stop-loss khuếch đại edge, không tạo edge (bản risk-control của D22)
  - **D25** — "Diminishing returns theo k" là ảo tưởng: SMA cho quan hệ TUYẾN TÍNH `[9,8,7,6,5]`
  - **D26** — Trigger `close` luôn thoát đau hơn, nhưng không phải lúc nào cũng ít bị quét
- **Quy ước kiến trúc chốt tại đây:** `scripts/` (máy xét nghiệm) → `notebooks/` (giấy giải phẫu bệnh) → `docs/adr/` (giấy chẩn đoán)

### Sprint 3.2b: Orthogonal Metrics ✅ HOÀN THÀNH
- **Lý do tồn tại:** Discovery 9 chứng minh Sharpe–Calmar ρ=0.915 — chúng đo **cùng 1 thứ**.
- **Output:** ADR-3.2b-polished, refactor `metrics.py` → package `src/backtest/metrics/` (7 file theo TRỤC ĐO), 165 tests
- **⚠️ THAY ĐỔI so với kế hoạch:**
  - **Ulcer Index đã xây ở 3.5**, không làm lại
  - **Bỏ parametric VaR ngây thơ**, thay bằng **mVaR Cornish-Fisher** (Architect nâng cấp) — parametric giả định phân phối chuẩn trong khi kurtosis 15.2
  - Thêm **TIM floor** (nợ từ 3.5): TIM < 10% → `cagr_per_exposure = NaN` + cờ `low_sample`
- **Kết quả 5 đúng / 1 bác bỏ:**
  - **D27** — Trên tài sản đuôi dày, rủi ro đuôi là chuyện ĐỘ DÀY (kurtosis ρ=0.874) **không phải HƯỚNG LỆCH** (skewness ρ=0.409). Lật trực giác "CVaR = chuyện lệch trái".
  - **D28** — CVaR trực giao với *hiệu quả* (ratio, ρ~0.25) nhưng trùng *độ lớn rủi ro* (cụm vol/maxDD/Ulcer)
  - **D29** — **11 metric → 4 chiều độc lập.** Skewness & kurtosis là hai metric duy nhất đứng riêng → giá trị thêm cao nhất
  - **Meta-21** — mVaR Cornish-Fisher **vô dụng ở kurtosis cực đoan** (NaN 164/164). Guard NaN là TÍNH NĂNG.
  - **Meta-22** — "Số chiều trực giao" là kết luận **CÓ ĐIỀU KIỆN** (trong bộ metric đã đo)
- **Đối chiếu research:** dashboard cần ~8 chiều; ta có 4. Thiếu cấp thiết nhất: **DSR** → 3.6b

### Sprint 3.5b: Regime Detection (rule-based) ✅ HOÀN THÀNH — **KẾT LUẬN ÂM**
- **⚠️ THAY ĐỔI LỚN so với kế hoạch v3.0:** kế hoạch ban đầu là **Hurst / TNR / autocorrelation**. Thực tế làm **ma trận 3×2 (hướng × biến động)** dùng SMA cross chuẩn hoá ATR + ATR rolling percentile. Lý do: hai công cụ này đã có sẵn (Module 2 + Sprint 3.5), đúng nguyên tắc "đơn giản nhất hoạt động được".
- **⚠️ ĐỔI DỮ LIỆU:** ORCL 2020-2024 → **SPY 2007-2024**. Regime detector cần thấy nhiều regime; ORCL thiếu bear market dài. Chấp nhận chi phí: kết quả không nối trực tiếp với ADR 3.1–3.2b.
- **Output:** ADR-3.5b-polished, `src/features/regime.py`, 183 tests
- **KẾT QUẢ: 0/6 biến thể đạt |t| ≥ 3.5** — regime detection rule-based **không có giá trị dự báo** trên SPY daily
- **Discoveries:**
  - **D30** — Mọi regime cho forward return DƯƠNG; không ô nào nói "phòng thủ". t = 0.58 (trend) / 0.15 (vol)
  - **D31** — **Độ trễ KHÔNG phải nguyên nhân.** Spearman(trễ, |t|) = **−0.03** trên dải trễ 7→90 bar
  - **D32** — Detector **MÙ với cú sập nhanh**: trễ ~50-80 bar không đổi; nhãn đúng khi cú sập DÀI hơn trễ (2008: 356 bar ✅), sai khi NGẮN hơn (COVID: 24 bar ❌)
  - **Meta-24** — **Phân tách ĐỒNG THỜI ≠ phân tách DỰ BÁO** (trục vol phân tách return cùng kỳ rất mạnh, dự báo ~0)
  - **Meta-25** — **Cửa sổ chồng lấn thổi phồng t-stat ~4.5 lần.** Bắt buộc `n_eff = n/horizon`
  - **Meta-26** — Dữ liệu giả thiếu volatility clustering → **cảnh báo giả**
  - **Meta-27** — **Tiền đăng ký** là thứ bảo vệ một kết luận âm
- **Trả nợ kỹ thuật:** `DataHandler(config=None)` — config injection, tương thích ngược tuyệt đối

### Sprint 3.5c: Markov Regime-Switching (HMM) ✅ HOÀN THÀNH — **KẾT LUẬN ÂM MẠNH NHẤT**
- **🆕 SPRINT MỚI, không có trong v3.0.** Sinh ra vì 3.5b có lỗ hổng: cả 6 biến thể đều chia sẻ giả định "regime = ngưỡng cứng trên giá". HMM bỏ giả định đó.
- **Output:** ADR-3.5c-polished, `src/features/regime_hmm.py`, 202 tests, dependency mới `hmmlearn 0.3.3`
- **KẾT QUẢ: t = −0.78 < ngưỡng 3.69.** HMM thất bại kể cả khi ép regime bền bằng sticky prior.
- **Discoveries:**
  - **D33** — **Tiêu chí thống kê và tiêu chí kinh tế ngược hướng HOÀN HẢO.** BIC giảm đơn điệu (21706→20412) khi thời gian sống state cũng giảm đơn điệu (9.1→4.1 bar). ⟹ **Kiểm tra sức khoẻ kinh tế phải có quyền PHỦ QUYẾT tiêu chí thống kê.**
  - **D34** — Model selection **chạm biên lưới** = kết luận vô hiệu ("cái lưới 10m trong hồ 100m")
  - **D35** — **Dữ liệu TỪ CHỐI regime bền.** Sticky κ=500 chỉ đạt 12.1/20 bar; ngoại suy cần κ≈990 = **23% trọng lượng dữ liệu** → ở mức đó ta ÁP ĐẶT chứ không PHÁT HIỆN regime
  - **D36** — HMM **mịn hơn nhưng không mới**: thang biến động 4 mức, cùng trục vol của 3.5b, với 35 tham số thay vì 3
  - **Meta-28** — **Look-ahead làm kết quả SAI, không phải ĐẸP.** Fit toàn mẫu +0.34% (t=0.09) vs expanding-window −1.22% (t=−0.78) — **đổi cả dấu**
  - **Meta-29** — **Không tin tên hàm/docstring.** `hmmlearn.predict_proba()` là SMOOTHED (dùng tương lai) dù docstring nói "posterior". Kèm bài học kép: **test phải đủ khó để phân biệt được thứ nó định phân biệt**
- **Ngưỡng Bonferroni chuẩn hoá:** chuẩn ngành t=3.0 ↔ α=0.0027 → m=6: **3.51** | m=12: **3.69** | m=18: **3.79** | m=24: **3.86**

> ### 🚪 HƯỚNG REGIME DETECTION ĐÃ KHÉP
>
> | Cửa | Đóng bởi | Bằng chứng |
> |---|---|---|
> | Chỉ báo sai? | 3.5b | 6 biến thể, 0/6 đạt |
> | Độ trễ? | D31 | Spearman(trễ, \|t\|) = **−0.03** |
> | Phương pháp (rule vs HMM)? | 3.5c | HMM t = −0.78 |
> | Độ bền regime? | D35 | Sticky κ=500 chỉ đạt 12/20 bar |
>
> **Không mở lại nếu không có lý do mới.** Hướng còn ngỏ: khung weekly/monthly, biến ngoại sinh (VIX, credit spread).

### Sprint 3.6: Walk-Forward Analysis ⬜ TIẾP THEO
- **Lý do tồn tại (đã MẠNH HƠN v3.0):**
  - *(a)* Nợ từ Sprint 2.2: "SMA(20,50), RSI(14) có generalize không?" — chưa trả lời
  - *(b)* **Meta-28 đổi bản chất vấn đề:** look-ahead làm kết quả SAI và ĐỔI DẤU, không chỉ làm đẹp. Walk-forward không chỉ chống lạc quan — nó chống **sai**.
  - *(c)* Tổng nợ tham số 8 sprint: SMA(20,50), RSI(14/30/40/60/70), Kelly fraction, vol target, ATR k, mode/trigger/lock, ngưỡng sideway, vol percentile, window 252 — **tất cả chọn trên cùng một bộ dữ liệu**
- **Nội dung:** Rolling vs anchored window, IS/OOS degradation, purged CV
- **Ngưỡng khoá trước (từ research):** **OOS degradation < 0.5 → overfit nặng**
- **⚠️ Cảnh báo trung tâm:** Walk-forward **KHÔNG loại bỏ** overfitting, nó chỉ **ĐO** overfitting. Chạy nhiều thiết kế rồi chọn cái đẹp nhất = overfit chính walk-forward.
- **Sách:** *AFML* (Lopez de Prado) — **Ch. 7** (vì sao k-fold SAI với time series), **Ch. 12** (combinatorial purged CV)

### Sprint 3.6b: Deflated Sharpe Ratio & PBO ⬜
- **Lý do tồn tại (đã MẠNH HƠN v3.0):** ngoài Discovery 10/15 ban đầu, giờ có thêm:
  - **D29:** DSR là chiều thiếu **cấp thiết nhất** trong dashboard (trực giao với TẤT CẢ)
  - **Nợ 3.5b/3.5c:** Bonferroni giả định phép thử độc lập — của ta thì không (6 biến thể cùng chuỗi giá). DSR là công cụ đúng, và sẽ **áp ngược lại** cho kết luận 3.5b/3.5c
  - Tổng trial đã chạy: 164 (3.5) + 6 (3.5b) + 6 (3.5c) — cần đếm chính thức
- **Nội dung:** DSR, PBO, Bonferroni/FDR, Minimum Backtest Length, Sharpe kèm SE `√((1+SR²/2)/T)`
- **Ngưỡng:** DSR < 0.95 hoặc PBO > 0.5 → loại strategy
- **Sách:** *AFML* Ch. 11, 14, 15, 16; papers Bailey & Lopez de Prado (2014)

### Sprint 3.6c: Bootstrap & Permutation Tests ⬜
- **Lý do tồn tại:** DSR là **analytical**, bootstrap là **empirical** — không giả định phân phối. Đặc biệt cần với dữ liệu đuôi dày (SPY excess kurtosis **14.09**, ORCL 15.20) nơi giả định chuẩn vỡ.
- **Nội dung:** MC permutation test, block bootstrap, stationary bootstrap (Politis-Romano), CI cho Sharpe/Calmar, White's Reality Check
- **Sách:** *AFML* Ch. 12; McNeil Ch. 4; Efron & Tibshirani; Aronson Ch. 6-7

### Sprint 3.7: Leverage, Funding & Risk of Ruin ⬜
- **Lý do tồn tại:** Cap [-1,+1] vô hiệu hoá mục tiêu học full Kelly (Sprint 3.4). Leverage là chỗ full Kelly được thở đầy đủ.
- **⚠️ Gộp thêm từ 3.5:** **circuit breaker cấp tài khoản** (defer từ Sprint 3.5 — cần equity path, cùng nhà CPPI). Ẩn dụ: "cầu chì vs cầu dao tổng".
- **Nội dung:** leverage math, funding cost (vay tiền ≠ vay cổ phiếu), margin call simulation, Risk of Ruin, circuit breaker, Reg T
- **Sách:** Harris Ch. 25; McNeil Ch. 2; MacLean/Thorp/Ziemba Part III

**Output Module 3:** ADR-003 (tổng hợp 12 sprints)

---

## 📚 BÀI HỌC TÍCH LUỸ — Nguyên tắc vận hành 🆕

> Rút ra từ 8 sprint Module 3. Đây là phần **áp dụng cho mọi sprint sau**, không chỉ Module 3.

### A. Kỷ luật thực nghiệm (bắt buộc)

1. **Tiền đăng ký (pre-registration)** — khoá danh sách biến thể, ngưỡng chấp nhận, cách hiệu chỉnh **TRONG CODE**, trước khi thấy số. Mã hoá bằng `assert len(VARIANTS) == N_VARIANTS`.
2. **Báo cáo TOÀN BỘ kết quả**, cả tốt lẫn xấu. Không khoe cái tốt nhất.
3. **Luôn có baseline** — "nhóm giả dược" của backtest. Không có baseline thì mọi con số đẹp đều vô nghĩa.
4. **Hypothesis viết TRƯỚC khi chạy.** Chỗ đoán sai là chỗ học được nhiều nhất — tỷ lệ bác bỏ cao là dấu hiệu đoán thật.
5. **Kết luận âm là kết quả hợp lệ và có giá trị.** 3.5b và 3.5c đều âm, và đó là hai sprint dạy nhiều nhất.

### B. Bẫy thống kê đã gặp

| Bẫy | Bài học | Cách chặn |
|---|---|---|
| Cửa sổ chồng lấn | t-stat phồng ~4.5 lần | `n_eff = n / horizon` (Meta-25) |
| Look-ahead | Làm kết quả **SAI**, không phải ĐẸP; đổi cả dấu | Expanding-window refit (Meta-28) |
| Multiple testing | m=12 → ngưỡng t phải là 3.69 | Bonferroni; DSR ở 3.6b là công cụ đúng |
| Mẫu nhỏ | Ô đói dữ liệu cho số đẹp nhất bảng | Cờ `low_sample` / `low_regime_sample` |
| Biên lưới | "N=4 tốt nhất" = artifact của việc dừng ở 4 | Đọc là "trong phạm vi đã thử" (D34) |
| Đồng thời vs dự báo | Phân tách cùng kỳ ≠ phân tách tương lai | Luôn nói rõ đang đo cái nào (Meta-24) |
| Thống kê vs kinh tế | AIC/BIC không biết "regime 4 ngày là vô nghĩa" | Kiểm tra sức khoẻ kinh tế có **quyền phủ quyết** (D33) |

### C. Kỷ luật kỹ thuật

- **Tái sử dụng, KHÔNG định nghĩa lại.** Đã dính 2 lần trong một sprint (CAGR, signal).
- **`_compute_cagr` là SINGLE SOURCE OF TRUTH** ở `metrics/_core.py`.
- **Grep SNAPSHOT trước khi sửa cấu trúc.** Đã có 3 lần lỗi vì sửa mù.
- **Đổi schema hàm có regression test → sửa test CÙNG LÚC** (Meta-23).
- **Metric mới phải kiểm ở VÙNG BIÊN** (Meta-19: `cagr_per_exposure` nổ khi TIM→0).
- **Không tin tên hàm/docstring — phải kiểm chứng** (Meta-29).
- **Test phải NHANH.** Suite mất 5 phút là suite không ai chạy trước commit.
- **`shift(-h)` chỉ dùng khi ĐO giá trị dự báo**, tuyệt đối không trong signal/engine.
- **Artifact có `meta.json` chứa sha256** file nguồn; notebook kiểm hash trước khi đọc.

### D. Nguyên lý tài chính đã xác lập

- **D22/D24 — Sizing và stop-loss KHUẾCH ĐẠI edge, không TẠO edge.** Hai sprint liên tiếp, hai tầng khác nhau, cùng một kết luận.
- **D23 — "Con cua 2 càng":** cùng một công cụ, hai càng ngược chiều tuỳ loại chiến lược.
- **D29 — 11 metric chỉ có 4 chiều thật.** "Ba metric cùng đồng ý" thường là một metric tự đồng ý ba lần.
- **Meta-15 — μ estimation là gót chân Achilles** (sai số 512% vs σ 9%). Mọi thứ dựa trên ước lượng μ đều mong manh.


---

> **Vị trí:** Giữa Module 3 và Module 4
> **Trọng tâm:** Chuyển từ "N assets độc lập" sang "1 portfolio thật"

**Vì sao cần module riêng?**

Hiện tại `MultiAssetBacktestWrapper` (Sprint 3.1b) chạy N tickers **hoàn toàn độc lập** — mỗi ticker vốn riêng, không aggregate (Diễn dịch C). Đây **KHÔNG phải portfolio** — đó là N backtest song song.

Portfolio thật cần:
- **Ma trận hiệp phương sai Σ** — biết assets tương quan thế nào
- **Weight optimization** — chia vốn tối ưu, không phải chia đều
- **Diversification math** — σ_p² = wᵀΣw

Đây là **50% công việc của quant fund thật**. Module 3 dạy "1 strategy tốt thế nào", Module P dạy "kết hợp N strategies/assets thế nào".

### Sprint P.1: Covariance Matrix Σ — Estimation & Shrinkage 🆕
- **Lý do tồn tại:** Σ là **nền tảng của mọi portfolio math**. Nhưng nó cực khó ước lượng: N assets → N(N+1)/2 tham số. Với 100 assets = 5,050 tham số từ vài trăm data points → Σ noisy khủng khiếp. Đây là chỗ Shrinkage (Architect đã hỏi ở Sprint 3.4) thực sự tỏa sáng.
- **Nội dung:**
  - **Sample covariance** và tại sao nó fail khi N lớn
  - **Ledoit-Wolf shrinkage** — shrink về structured target (constant correlation)
  - **Random Matrix Theory** — phân biệt eigenvalue "thật" vs noise (Marchenko-Pastur)
  - **Correlation breakdown trong crisis** — ρ → 1 khi thị trường sập (diversification biến mất đúng lúc cần nhất)
  - **EWMA covariance** — time-varying Σ
  - **Ứng dụng:** ước lượng Σ cho 4 tickers hiện có (ORCL, MSFT, XOM, JPM)
- **Quyết định Architect:** Shrinkage method? Window? Rebalance frequency?
- **Sách:**
  - *Quantitative Risk Management* (McNeil) — **Ch. 3** (multivariate models), **Ch. 6** (copulas — dependence beyond correlation)
  - *Advances in Financial ML* (Lopez de Prado) — **Ch. 2** (denoising covariance matrices)
  - Paper: Ledoit & Wolf "Honey, I Shrunk the Sample Covariance Matrix" (2004)

### Sprint P.2: Markowitz Mean-Variance & Efficient Frontier 🆕
- **Lý do tồn tại:** Architect đã hỏi trực tiếp ở Sprint 3.4. Markowitz (Nobel 1990) là **nền tảng lý thuyết portfolio hiện đại** — mọi thứ sau đó (CAPM, Black-Litterman, risk parity) đều xây trên hoặc phản ứng với nó. Cũng là chỗ hiểu Kelly ↔ Markowitz: **Kelly = Markowitz với risk aversion λ=1** (log utility).
- **Nội dung:**
  - **Mean-variance optimization** — max μᵀw - (λ/2)wᵀΣw
  - **Efficient Frontier** — đường tối ưu return/risk
  - **Minimum Variance Portfolio** — điểm ít risk nhất
  - **Tangency Portfolio** — Sharpe cao nhất (với risk-free asset)
  - **Kết nối Kelly ↔ Markowitz** — chứng minh Kelly là 1 điểm trên frontier (λ=1)
  - **"Error Maximization" problem** — tại sao Markowitz naive cho portfolio tệ trong thực tế (khuếch đại sai số μ)
  - **Constraints thực tế** — no short, max weight, sector limits
- **Quyết định Architect:** Có constraint gì? Risk aversion λ? Rebalance khi nào?
- **Sách:**
  - *Quantitative Risk Management* (McNeil) — Ch. 2 (portfolio basics)
  - **Bổ sung:** *Portfolio Selection* (Harry Markowitz, 1959) — bản gốc, đọc để hiểu tư duy; *Active Portfolio Management* (Grinold & Kahn) — **Ch. 3-5**, chuẩn ngành, kết nối với Fundamental Law đã học ở Module 2; *Modern Portfolio Theory and Investment Analysis* (Elton & Gruber) — textbook đầy đủ

### Sprint P.3: Risk Parity & Alternative Allocation 🆕
- **Lý do tồn tại:** Markowitz (P.2) có bệnh nặng: nhạy sai số μ ("error maximizer"). Risk Parity giải quyết bằng cách **bỏ μ hoàn toàn** — chỉ dùng Σ (ước lượng tốt hơn nhiều, verify Sprint 3.4: σ sai số 9% vs μ sai số 512%). Đây là logic đằng sau Bridgewater All Weather — quỹ hedge fund lớn nhất thế giới.
- **Nội dung:**
  - **Equal weight** (1/N) — baseline đơn giản, thực tế khó đánh bại (DeMiguel et al. 2009)
  - **Risk Parity** — mỗi asset đóng góp risk bằng nhau
  - **Hierarchical Risk Parity (HRP)** — Lopez de Prado, dùng clustering thay vì ma trận nghịch đảo
  - **Black-Litterman** — kết hợp market equilibrium + views của mình (giải quyết error maximization)
  - **Diversification math** — σ_p² = wᵀΣw, tại sao benefit bắt đầu từ ρ < 1
  - **So sánh empirical** — 4 phương pháp trên 4 tickers, ai thắng?
- **Quyết định Architect:** Phương pháp nào implement? Risk contribution đo thế nào?
- **Sách:**
  - *Advances in Financial ML* (Lopez de Prado) — **Ch. 16** (Hierarchical Risk Parity) — quan trọng nhất
  - **Bổ sung:** *Risk Parity Fundamentals* (Edward Qian) — chuyên sâu risk parity; *Asset Management: A Systematic Approach to Factor Investing* (Andrew Ang) — góc nhìn factor; *Principles* (Ray Dalio) — triết lý All Weather (không kỹ thuật nhưng hiểu tư duy)

**Output Module P:** ADR-P (tổng hợp portfolio construction)

---

## TUẦN 4 — INTEGRATION & DECISION (giữ nguyên v2)

### Sprint 4.1: Order Simulator (Market vs Limit)
- **Lý do tồn tại:** Hiểu khác biệt "giá thấy được" vs "giá khớp lệnh". Rào cản backtest → live.
- **Sách:** *Trading and Exchanges* (Harris) — **Ch. 4-6** (order types, market structure), **Ch. 14-15** (bid-ask spread, liquidity) — đây là kinh thánh về microstructure

### Sprint 4.2: Event-driven vs Vectorized
- **Lý do tồn tại:** Quyết định kiến trúc cuối. Vectorized nhanh cho research, event-driven thực tế cho live.
- **Sách:** *Algorithmic Trading* (Chan) — Ch. 5 (backtesting infrastructure); *Python for Finance* (Hilpisch) — Ch. 15-16

### Sprint 4.3: Logging System
- **Lý do tồn tại:** Không log = không debug. Khi thua live, log là bằng chứng pháp y duy nhất.

### Sprint 4.4: Full Pipeline Integration
- **Lý do tồn tại:** 4 module ráp thành sinh thể sống. Phát hiện điểm yếu giữa các module.

### Sprint 4.5: Stress Test + Tự Kiểm Điểm
- **Lý do tồn tại:** Tư duy "phá hệ thống của chính mình" — phẩm chất quan trọng nhất của Quant.
- **Nội dung bổ sung v3:** Áp dụng lại toàn bộ công cụ đã học — DSR (3.6b), bootstrap (3.6c), regime detection (3.5b), risk of ruin (3.7) để **tự tấn công** hệ thống.
- **Output:** ADR-004 + Final review

**Sách tổng kết:**
- *Advances in Financial ML* (Lopez de Prado) — Ch. 11 (dangers of backtesting) — đọc lại cuối cùng, sẽ hiểu sâu hơn nhiều so với lần đầu
- *Fooled by Randomness* (Nassim Taleb) — tư duy hoài nghi với kết quả

---

## Bản đồ Sách theo Chủ đề

### Đã có trong project (7 cuốn)
| Sách | Dùng cho | Chương trọng tâm |
|---|---|---|
| **Trading and Exchanges** (Harris) | Market structure, execution | Ch. 2-6, 14-15, 21, 25 |
| **Quantitative Trading** (Chan) | Ý tưởng, Kelly, thực hành | Ch. 2-3, 6 |
| **Algorithmic Trading** (Chan) | Mean reversion, momentum, Hurst | Ch. 2, 5 |
| **Quantitative Risk Management** (McNeil) | VaR, CVaR, Σ, copulas | Ch. 2-4, 6-7 |
| **Python for Finance** (Hilpisch) | Implementation | Ch. 6-8, 15-16 |
| **101 Formulaic Alphas** (Kakushadze) | Alpha ideas | Toàn bộ |
| **Advances in Financial ML** (Lopez de Prado) | Backtest rigor, HRP, denoising | **Ch. 2, 7, 10-12, 14-17** |

### Đề xuất bổ sung (theo priority)

**Tier 1 — Nên có sớm:**
1. **Active Portfolio Management** (Grinold & Kahn) — Chuẩn ngành cho portfolio + Fundamental Law. Kết nối trực tiếp với Meta-lesson Module 2 (IR = IC × √Breadth). **Đọc trước Module P.**
2. **Evidence-Based Technical Analysis** (David Aronson) — Permutation test cho trading rules, cực thực chiến. **Đọc trước Sprint 3.6c.**
3. **The Kelly Capital Growth Investment Criterion** (MacLean/Thorp/Ziemba) — Kelly đầy đủ: fractional, drawdown-constrained, risk of ruin. **Đọc cho Sprint 3.4 + 3.7.**

**Tier 2 — Đào sâu:**
4. **Asset Management: A Systematic Approach to Factor Investing** (Andrew Ang) — Factor investing, góc nhìn hiện đại
5. **Machine Learning for Asset Managers** (Lopez de Prado) — Ngắn gọn, thực chiến, bổ sung cho AFML
6. **Empirical Asset Pricing** (Bali, Engle, Murray) — Cross-sectional, factor testing rigorous

**Tier 3 — Tư duy & bối cảnh:**
7. **Fortune's Formula** (Poundstone) — Lịch sử Kelly, Thorp, Shannon. Dễ đọc, truyền cảm hứng.
8. **Fooled by Randomness** (Taleb) — Hoài nghi với kết quả, luck vs skill
9. **The Man Who Solved the Market** (Zuckerman) — Renaissance/Jim Simons, hiểu quỹ quant thật vận hành

---

## Quy trình mỗi Sprint (LOẠI 2 — Financial Logic)

```
┌─────────────────────────────────────────────────────┐
│ BƯỚC 1 — THEORY (Senior Dev giải thích)              │
│ • Bản chất tài chính: tại sao concept này tồn tại?   │
│ • Ẩn dụ Feynman: hình dung concept bằng đời thường   │
│ • Toán học: công thức + ý nghĩa từng biến            │
├─────────────────────────────────────────────────────┤
│ BƯỚC 2 — SPECS (Architect ra quyết định)              │
│ • Tham số nào? Ngưỡng nào? Quy tắc nào?              │
│ • Edge case nào cần xử lý?                            │
├─────────────────────────────────────────────────────┤
│ BƯỚC 3 — CHALLENGE (Senior Dev phản biện thẳng thắn)  │
│ • Specs có rủi ro overfitting không?                  │
│ • Có thiếu cơ chế risk management nào không?          │
│ • Có "chén thánh" hứa hẹn phi thực tế không?          │
├─────────────────────────────────────────────────────┤
│ BƯỚC 4 — IMPLEMENT (Senior Dev viết code)             │
│ • Mỗi dòng code = mapping với một biến công thức     │
│ • Comment liên kết rõ ràng                            │
├─────────────────────────────────────────────────────┤
│ BƯỚC 5 — REVIEW (Architect thẩm định)                 │
│ • ☐ Mỗi biến công thức → dòng code nào?              │
│ • ☐ Edge case nào chưa xử lý?                         │
│ • ☐ Output format đúng kỳ vọng?                       │
│ • ☐ Logic phản ánh đúng Specs?                        │
│ • ☐ BIỂU ĐỒ: đủ bộ chuẩn cho loại sprint chưa?  🆕   │
│ • ☐ Mỗi biểu đồ trả lời 1 câu hỏi cụ thể?       🆕   │
│ • ☐ Insight từ biểu đồ đã ghi vào ADR chưa?     🆕   │
└─────────────────────────────────────────────────────┘
```

---

## Lộ trình tổng thể (Tracker v3)

```
✅ Module 1: Data Engineering              — ADR-001
✅ Module 2: Alpha Generation              — ADR-002
🔄 Module 3: Backtest & Risk (12 sprints)  — ADR-003     [8/12 · 202 tests]
   ✅ 3.1  Backtest Engine                 — ADR-3.1-polished
   ✅ 3.2  Performance Metrics             — ADR-3.2-polished
   ✅ 3.3  Transaction Costs               — ADR-3.3-polished
   ✅ 3.4  Position Sizing                 — ADR-3.4-polished
   ✅ 3.5  Risk Controls                   — ADR-3.5-polished
   ✅ 3.2b Orthogonal Metrics              — ADR-3.2b-polished
   ✅ 3.5b Regime Detection                — ADR-3.5b-polished   ⚠️ ÂM
   ✅ 3.5c Markov Regime-Switching     🆕  — ADR-3.5c-polished   ⚠️ ÂM
   ⬜ 3.6  Walk-Forward                ← TIẾP THEO
   ⬜ 3.6b Deflated Sharpe & PBO
   ⬜ 3.6c Bootstrap & Permutation
   ⬜ 3.7  Leverage & Risk of Ruin (+ circuit breaker từ 3.5)
⬜ Module P: Portfolio Construction     🆕 — ADR-P
   ⬜ P.1 Covariance Matrix & Shrinkage
   ⬜ P.2 Markowitz & Efficient Frontier
   ⬜ P.3 Risk Parity & Alternatives
⬜ Module 4: Integration (5 sprints)       — ADR-004
```

**Ước tính thời gian:** v2 là 30 ngày → v3 khoảng **45-55 ngày** (tùy độ sâu mỗi sprint).

**Ghi chú v3.1:** Module 3 tăng từ 9 → 12 sprint do thêm 3.5c. Hai sprint regime
(3.5b, 3.5c) cho kết luận ÂM — không sinh tính năng nhưng sinh 7 discoveries và
6 meta-lessons. Dữ liệu chuẩn đổi từ ORCL 2020-2024 sang **SPY 2007-2024**.

---

## Nguyên tắc thực hành "như quỹ Quant thật"

Bổ sung v3 — những thói quen ngành cần rèn:

1. **Mọi claim phải có test thống kê** — không nói "strategy tốt", nói "Sharpe 1.2, DSR 0.8, PBO 15%"
2. **Mọi thực nghiệm phải có biểu đồ** — bảng số cho biết *cái gì*, biểu đồ cho biết *tại sao* và *khi nào* (xem Quy tắc Trực quan hóa)
3. **Out-of-sample là thiêng liêng** — không bao giờ nhìn test set khi tuning
4. **Cost trước, alpha sau** — luôn hỏi "sau cost còn gì không?"
5. **Regime awareness** — không có strategy universal, chỉ có strategy phù hợp regime
6. **Document mọi decision** — ADR là bằng chứng pháp y khi strategy fail
7. **Tự tấn công trước khi thị trường tấn công** — stress test là bắt buộc
8. **Turnover là enemy** — mỗi trade phải justify cost của nó
9. **Ước lượng μ luôn đáng ngờ** — σ tin được, μ thì không (Sprint 3.4 verify: sai số 9% vs 512%)

---

**Ghi chú:** ROADMAP v3 giữ nguyên toàn bộ nội dung v2, chỉ bổ sung. Không có sprint nào bị xóa hay đổi thứ tự.
