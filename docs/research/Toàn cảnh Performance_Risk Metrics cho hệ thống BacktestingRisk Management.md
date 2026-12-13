# Toàn cảnh Performance & Risk Metrics cho hệ thống Backtesting/Risk Management

## TL;DR
- Không có metric đơn lẻ nào "đúng"; mỗi metric là một **thấu kính (lens)** soi một chiều rủi ro khác nhau. Sharpe và Sortino có tương quan hạng gần như hoàn hảo (~0.98 trong Eling & Schuhmacher 2007 trên 2.763 hedge fund), nên dashboard tối thiểu phải chọn metric **trực giao**, không chọn metric trùng lặp.
- Khác biệt lớn nhất giữa quant chuyên nghiệp và retail KHÔNG nằm ở return metric mà ở **tầng chống overfitting**: Deflated Sharpe Ratio, Probability of Backtest Overfitting (PBO), Minimum Backtest Length, haircut Sharpe (Harvey-Liu). Retail gần như bỏ hoàn toàn tầng này.
- Đề xuất một dashboard tối thiểu trực giao (8 metric) + tầng "professional" bổ sung sau. Cảnh báo overfitting là bắt buộc ở mọi bước chọn tham số — thử 128 cấu hình vô nghĩa đủ tạo ra Sharpe > 2.6 thuần do may rủi.

## Key Findings
Toàn bộ hệ thống metric được tổ chức theo 9 thấu kính. Với mỗi metric, trình bày theo nguyên tắc Feynman: giải thích "metric này sinh ra để giải quyết nỗi đau thị trường gì" TRƯỚC, rồi mới đến công thức.

---

## Details

### LENS 1 — ĐO LƯỜNG LỢI NHUẬN (Return Measurement)

**Nỗi đau:** "Trung bình" của chuỗi lợi nhuận có nhiều nghĩa, và chọn sai loại trung bình sẽ nói dối về tốc độ làm giàu thực.

- **Arithmetic mean** (trung bình cộng): cộng các return chia số kỳ. Đúng khi bạn muốn *kỳ vọng của một kỳ đơn lẻ*, nhưng phóng đại tốc độ tăng trưởng thực khi tái đầu tư.
- **Geometric mean / CAGR**: tốc độ tăng trưởng kép thực sự. CAGR = (V_end/V_begin)^(1/số_năm) − 1. Đây là con số duy nhất khi áp lại lên vốn ban đầu sẽ tái tạo đúng giá trị cuối.
- **TWR (Time-Weighted Return)**: loại bỏ ảnh hưởng của nạp/rút tiền, đo *kỹ năng của chiến lược*. Chuẩn GIPS yêu cầu TWR để so sánh manager công bằng.
- **MWR/IRR (Money-Weighted Return)**: tính cả timing của dòng tiền, đo *trải nghiệm thực của nhà đầu tư*. Dùng khi bản thân nhà đầu tư kiểm soát dòng tiền vào/ra.

**Nguyên tắc chọn:** đánh giá alpha của strategy → TWR/CAGR; đánh giá kết quả thực của account có nạp rút → MWR.

**Log return vs simple return:**
- Simple return: R = P_t/P_{t-1} − 1. Cộng gộp được theo *danh mục* (cross-section) tại một thời điểm: return danh mục = Σ w_i·R_i.
- Log return: r = ln(P_t/P_{t-1}). Cộng gộp được theo *thời gian* (r_tổng = Σ r_i), nên tiện cho annualization và mô hình thống kê. Log return KHÔNG cộng gộp được theo danh mục — đây là lý do phải phân biệt rõ hai loại tùy ngữ cảnh.

**Volatility drag / variance drain (số hạng −σ²/2):** Đây là "thuế biến động". Tăng trưởng kép G xấp xỉ:

> **G ≈ μ − σ²/2**

trong đó μ là arithmetic mean, σ² là phương sai. Số hạng này đến từ khai triển Taylor bậc 2 của ln(1+r), và cũng chính là drift của log(S) trong bổ đề Itô (μ − σ²/2). Hệ quả: **gấp đôi biến động thì thuế biến động gấp bốn** (vì bậc 2). Jacquier, Kane & Marcus, "Geometric or Arithmetic Mean: A Reconsideration," *Financial Analysts Journal* (2003) 59(6):46–53, chỉ ra rằng "với chân trời đầu tư 40 năm, chênh lệch trong dự báo hiệu suất tích lũy có thể dễ dàng vượt hệ số 2" — nghĩa là bỏ qua variance drain khi chiếu dài hạn có thể sai gấp đôi. Đây là lý do sâu xa vì sao quản trị rủi ro (giảm σ) trực tiếp làm tăng tốc độ làm giàu.

**Kelly-optimal growth rate:** Kelly tối đa hóa kỳ vọng log-wealth, tức tối đa hóa G. Với chiến lược có Sharpe S, tỷ lệ đòn bẩy Kelly tối ưu f* ≈ μ/σ² và tốc độ tăng trưởng tại Kelly ≈ r_f + S²/2. Ernest Chan (Quantitative Trading / Algorithmic Trading) nhấn mạnh dùng half-Kelly để giảm rủi ro drawdown, vì ước lượng μ và σ có sai số lớn khiến full-Kelly thường quá liều.

**Path-dependency & bar-based vs calendar-based CAGR:** compounding phụ thuộc thứ tự vì drawdown sâu cần lợi nhuận lớn hơn để hồi (mất 50% cần +100%). CAGR tính theo *số bar* (giả định 252 ngày/năm) có thể lệch với CAGR theo *lịch* (số ngày thực tế 365) khi strategy không giao dịch liên tục — cùng một chuỗi trade có thể ra hai CAGR khác nhau tùy quy ước mẫu số thời gian. Phải cố định quy ước và ghi rõ.

---

### LENS 2 — RỦI RO / BIẾN ĐỘNG (Risk / Volatility)

**Nỗi đau:** "Rủi ro" không phải một con số. Có rủi ro dao động thường ngày, rủi ro đuôi thảm họa, và rủi ro sụt vốn kéo dài — mỗi loại cần thấu kính riêng.

**Standard deviation & quy tắc căn bậc hai của thời gian:** σ_annual = σ_period × √T (T=252 cho daily). Giả định ngầm: returns **i.i.d.** (độc lập, cùng phân phối). Quy tắc này VỠ khi có tự tương quan (autocorrelation).

**Điều chỉnh Lo (2002) — "The Statistics of Sharpe Ratios" (Financial Analysts Journal 58(4):36–52):** Andrew Lo chứng minh nhân √12 để annualize Sharpe từ dữ liệu tháng chỉ đúng trong điều kiện rất đặc biệt (i.i.d.). Khi returns có tự tương quan dương (thường gặp ở hedge fund do tài sản kém thanh khoản, làm returns bị "làm mượt"), theo nguyên văn Lo, "Sharpe ratio năm của một hedge fund có thể bị phóng đại tới 65% do sự hiện diện của tự tương quan trong returns tháng." Hệ số điều chỉnh đúng phụ thuộc cấu trúc autocorrelation:

> η(q) = q / √( q + 2·Σ_{k=1}^{q-1}(q−k)·ρ_k )

với ρ_k là autocorrelation bậc k. Với tự tương quan âm (mean-reversion), Sharpe thực lại *cao hơn* con số naïve. Bài học: một strategy mean-reversion và một strategy momentum cùng Sharpe naïve KHÔNG cùng chất lượng thực.

**Downside deviation / semivariance / target semi-deviation:** Nhà đầu tư không sợ biến động lên, chỉ sợ biến động xuống. Downside deviation chỉ tính các return dưới ngưỡng MAR (minimum acceptable return):

> DD = √( (1/N)·Σ min(R_i − MAR, 0)² )

Semivariance là DD² với MAR = mean. Target semi-deviation dùng MAR do người dùng đặt (vd = 0 hoặc = r_f).

**VaR (Value at Risk)** — "Trong điều kiện bình thường, mức lỗ tối đa ở độ tin cậy α là bao nhiêu?"
- **Historical VaR**: phân vị thực nghiệm của chuỗi lỗ (không giả định phân phối).
- **Parametric/Gaussian VaR**: VaR_α = −(μ + z_α·σ). Nhanh nhưng sai khi đuôi dày.
- **Cornish-Fisher / Modified VaR**: điều chỉnh phân vị Gaussian theo skewness (S) và excess kurtosis (K):
> z_CF = z + (z²−1)·S/6 + (z³−3z)·K/24 − (2z³−5z)·S²/36
> mVaR = −(μ + σ·z_CF)

Khi S=0, K=0 thì mVaR quy về Gaussian VaR. Lưu ý miền hợp lệ của khai triển Cornish-Fisher bị giới hạn (skewness/kurtosis không quá lớn); ngoài miền này ước lượng kém.

**Expected Shortfall / CVaR:** trung bình của các khoản lỗ vượt VaR. Trả lời "khi đã thủng VaR thì trung bình lỗ bao nhiêu" — nắm được độ dày đuôi mà VaR bỏ sót. Luôn ES_α ≥ VaR_α.

**Axiom rủi ro coherent (Artzner et al. 1999) & vì sao VaR không subadditive:** Một risk measure "coherent" phải thỏa 4 tiên đề: monotonicity, translation invariance, positive homogeneity, và **subadditivity** ρ(X+Y) ≤ ρ(X)+ρ(Y) (đa dạng hóa không làm tăng rủi ro). VaR **vi phạm subadditivity** khi phân phối lệch/đuôi dày: gộp hai danh mục có thể làm VaR *tăng*, mâu thuẫn với chính nguyên lý đa dạng hóa. ES/CVaR luôn coherent (là tổ hợp lồi của các VaR). Đây là lý do Basel FRTB chuyển chuẩn vốn thị trường từ VaR 99% sang ES 97.5%. Tham chiếu chuẩn mực: McNeil, Frey & Embrechts, *Quantitative Risk Management* (định lý 8.28: VaR chỉ subadditive cho phân phối elliptical với α < 0.5).

**Higher moments (đuôi dày làm sụp giả định Gaussian):**
- **Skewness** (moment 3): độ lệch. Âm = đuôi trái dày (nguy hiểm nhất cho long).
- **Kurtosis** (moment 4): độ nhọn/đuôi dày. Chuẩn Gauss = 3; >3 là fat tails.
- **Tail ratio**: |phân vị 95%| / |phân vị 5%|.
- **Jarque-Bera test**: kiểm định normality: JB = (n/6)·(S² + (K−3)²/4), phân phối χ² với 2 bậc tự do.
- Taleb: fat tails làm mọi giả định Gaussian (Sharpe, Gaussian VaR) sụp đổ ở đúng thời điểm quan trọng nhất — khi có sự kiện đuôi. Đây là lý do phải luôn kèm một metric đuôi vào dashboard.

**Họ Drawdown (thấu kính path-dependent — Sharpe hoàn toàn không thấy):**
- **Max Drawdown (MDD)**: sụt đỉnh-đáy sâu nhất.
- **Average Drawdown**, **Drawdown Duration** (thời gian dưới nước), **Time-to-Recovery**.
- **Ulcer Index**: √(trung bình bình phương các % drawdown) — phạt drawdown vừa sâu vừa dài. Nền tảng của Martin ratio.
- **Pain Index**: trung bình độ sâu drawdown theo thời gian.
- **CDaR (Conditional Drawdown at Risk)** — Chekhlov, Uryasev & Zabarankin (2005, *International Journal of Theoretical and Applied Finance* 8(1):13–58): trung bình của (1−α)·100% các drawdown tệ nhất; chính là CVaR áp lên chuỗi drawdown. MDD và Average Drawdown là hai trường hợp giới hạn của CDaR. Ưu điểm: giải được bằng quy hoạch tuyến tính nên dùng được trong tối ưu danh mục.
- **MAR ratio**: CAGR / MDD (dùng nhiều với CTA/trend follower).

**Beta, downside beta, correlation, tracking error:**
- Beta = Cov(R_p, R_m)/Var(R_m) — độ nhạy với benchmark.
- Downside beta: beta chỉ tính các kỳ market giảm (bắt rủi ro bất đối xứng).
- Tracking error = σ(R_p − R_benchmark) — thước đo độ lệch chủ động, mẫu số của Information Ratio.

---

### LENS 3 — HIỆU QUẢ ĐIỀU CHỈNH RỦI RO (Risk-Adjusted / Efficiency)

**Nỗi đau:** Return cao vô nghĩa nếu rủi ro cao tương xứng. Nhưng "chia return cho rủi ro" có hàng chục biến thể tùy định nghĩa "rủi ro".

**Sharpe Ratio:** SR = (μ_p − r_f)/σ_p. Giả định: returns i.i.d. gần Gaussian.
- **Phân phối thống kê & standard error:** Sharpe là *ước lượng* có sai số. Với returns i.i.d. Gaussian, SE(SR) ≈ √((1 + SR²/2)/T). Mẫu nhỏ → Sharpe cực nhiễu; đây là lý do KHÔNG BAO GIỜ báo cáo Sharpe không kèm khoảng tin cậy.
- **Probabilistic Sharpe Ratio (PSR)** — Bailey & Lopez de Prado (2012, *The Sharpe Ratio Efficient Frontier*, Journal of Risk 15(2)): xác suất SR thực vượt ngưỡng SR*:
> PSR(SR*) = Φ( (SR − SR*)·√(T−1) / √(1 − γ₃·SR + ((γ₄−1)/4)·SR²) )
> với γ₃ = skewness, γ₄ = kurtosis, Φ = CDF chuẩn. Mẫu số phồng lên khi returns lệch/đuôi dày — đúng điều Sharpe cổ điển bỏ qua.
- **Deflated Sharpe Ratio (DSR)** — Bailey & Lopez de Prado (2014, *Journal of Portfolio Management* 40(5):94–107): thay ngưỡng SR* bằng **ngưỡng "deflated"** phản ánh số lần thử N và variance của các SR. Sửa CẢ hai nguồn thổi phồng: non-normality và selection bias khi thử nhiều chiến lược. Diễn giải: "xác suất SR thực > 0, sau khi tính đến việc ta đã chọn cái tốt nhất trong N chiến lược".

**Kỳ vọng maximum Sharpe do may rủi** (nền tảng toán học của DSR và MinBTL):
> E[max SR] ≈ √V[SR] · ( (1−γ)·Z⁻¹[1 − 1/N] + γ·Z⁻¹[1 − 1/(N·e)] )
> γ ≈ 0.5772 (hằng số Euler-Mascheroni), Z⁻¹ là inverse Gaussian CDF.
Hệ quả sốc (Bailey, Borwein, Lopez de Prado & Zhu, "Pseudo-Mathematics and Financial Charlatanism", *Notices of the AMS* 2014, 61(5):458–471): thử 128 cấu hình (chỉ 7 tham số nhị phân) đã cho E[max SR] > 2.6 hoàn toàn do may rủi trong khi Sharpe thực = 0.

**Các ratio biến thể (denominator khác nhau = câu hỏi khác nhau):**
- **Sortino** = (μ − MAR)/downside deviation. Chỉ phạt biến động xuống.
- **Calmar** = CAGR/MDD.
- **Sterling** = CAGR/(average drawdown + 10%) (hoặc biến thể theo nguồn).
- **Burke** = excess return/√(Σ drawdown²).
- **Martin ratio (Ulcer Performance Index)** = excess return/Ulcer Index.
- **Omega** = (kỳ vọng gain trên ngưỡng)/(kỳ vọng loss dưới ngưỡng) — dùng toàn bộ hình dạng phân phối, không chỉ moment 2.
- **Kappa ratios**: tổng quát hóa dùng lower partial moment bậc n (Sortino là Kappa-2, Omega liên hệ Kappa-1).
- **Treynor** = (μ_p − r_f)/beta — return trên rủi ro hệ thống (chỉ dùng cho danh mục đa dạng hóa tốt).
- **Information Ratio** = (μ_p − μ_benchmark)/tracking error — thước đo alpha chủ động chuẩn của institutional.
- **Modigliani M²** = SR_p·σ_benchmark + r_f — đưa return về cùng mức rủi ro benchmark để so sánh trực tiếp bằng %.

**Fundamental Law of Active Management (Grinold & Kahn, *Active Portfolio Management*):**
> **IR ≈ IC × √breadth**
- IC (information coefficient): tương quan giữa dự báo và thực tế (kỹ năng); IC ∈ [−1, 1], manager không kỹ năng có IC = 0.
- Breadth (BR): số quyết định độc lập mỗi năm.
- **Transfer coefficient (TC)** — Clarke, de Silva & Thorley: bản mở rộng IR = TC × IC × √BR; TC đo mức độ ràng buộc (no-short, giới hạn tập trung) làm suy giảm việc chuyển tín hiệu thành vị thế. TC=1 khi không ràng buộc.
- Bài học cốt lõi: **breadth quan trọng ngang IC** — "gấp đôi IC bằng gấp bốn số bet". Đây là lý do quỹ quant thích nhiều bet nhỏ độc lập hơn vài bet lớn (Renaissance là ví dụ điển hình — xem Lens 7).

**Metric cấp độ trade:**
- **Gain-to-pain ratio** = Σ returns / |Σ negative returns|.
- **Profit factor** = tổng lãi / tổng lỗ.
- **Expectancy** = (win rate × avg win) − (loss rate × avg loss).
- **Win rate vs payoff ratio:** win rate ĐƠN LẺ gây hiểu lầm — một strategy thắng 90% nhưng lỗ thảm 10% còn lại (bán option "nhặt xu trước xe lu") vẫn phá sản. Phải luôn xét cùng payoff ratio (avg win/avg loss). Một strategy trend-following thắng 35% nhưng payoff 3:1 lại xuất sắc.

---

### LENS 4 — CHẤT LƯỢNG THỰC THI (Trading / Execution Quality)

**Nỗi đau:** Backtest giả định giao dịch tại giá lý tưởng, không mất phí. Thực tế mọi lệnh đều làm dịch giá và tốn chi phí — đủ để xóa sạch edge. Đây là nơi retail chết nhiều nhất.

- **Turnover, holding period, time-in-market/exposure**: turnover cao = chi phí giao dịch cao; cần kiểm soát để chiến lược "sống sót" sau phí.
- **Capacity constraints**: quy mô vốn tối đa trước khi market impact ăn hết alpha. Retail bỏ qua hoàn toàn; institutional coi là ràng buộc bậc nhất.

**Chi phí giao dịch:**
- **Implementation shortfall**: chênh lệch giữa giá thực hiện trung bình và giá tại thời điểm ra quyết định (arrival price). Thước đo tổng chi phí thực thi chuẩn của institutional.
- **Slippage vs arrival price**.
- **Market impact — quy luật căn bậc hai (square-root law):** chi phí impact của một metaorder xấp xỉ:
> S(Q) ≈ Y · σ · √(Q/V) · Q   (Y hằng số ~1, σ biến động, Q khối lượng lệnh, V khối lượng thị trường)
Nghiên cứu thực nghiệm (Tóth, Bouchaud, CFM) xác nhận impact per share tỷ lệ √(Q/V) trên nhiều thị trường và nhiều bậc độ lớn của Q/V. Lưu ý: một số nghiên cứu gần đây (Zarinelli, Treccani, Farmer, Lillo) thấy dạng **logarit** khớp tốt hơn ở đuôi khối lượng — nên dùng square-root như ước lượng bậc nhất, không tuyệt đối.
- **Participation rate** (γ = Q/V_thị_trường): impact tăng theo √γ khi γ đủ lớn.

**Break-even cost analysis:** tính chi phí tối đa mỗi trade mà strategy còn edge dương. Nếu edge trung bình mỗi trade là e (bps) và chi phí là c (bps), strategy chết khi c ≥ e. Đây là bài kiểm tra sống-còn quan trọng nhất mà retail hay bỏ. Với strategy high-turnover, khoảng cách e−c cực mỏng.

**Bet sizing quality:** average trade P&L, phân phối return của các trade (không chỉ trung bình mà cả độ lệch, đuôi, và tương quan giữa các trade).

---

### LENS 5 — ROBUSTNESS / PHÁT HIỆN OVERFITTING (khoảng cách nghề nghiệp then chốt)

**Nỗi đau — quan trọng nhất toàn báo cáo:** Với đủ số lần thử, BẤT KỲ ai cũng tìm được một equity curve đẹp thuần túy do may rủi. Đây là lỗ hổng lớn nhất phân biệt quant chuyên nghiệp với retail.

**Lopez de Prado — bộ công cụ cốt lõi (Advances in Financial Machine Learning):**
- **PBO (Probability of Backtest Overfitting)** — Bailey, Borwein, Lopez de Prado & Zhu: xác suất mà chiến lược tốt nhất in-sample lại xếp DƯỚI median out-of-sample. Non-parametric, áp cho bất kỳ performance statistic. Ngưỡng cảnh báo: PBO > 0.5.
- **CSCV (Combinatorially Symmetric Cross-Validation)**: cách hiện thực PBO — chia chuỗi thành S block, thử mọi tổ hợp train/test đối xứng, so sánh rank IS vs OOS.
- **Deflated Sharpe Ratio** (đã nêu ở Lens 3).
- Hai luật của Lopez de Prado: "Backtesting không phải công cụ nghiên cứu — feature importance mới là" và "Mọi backtest phải báo cáo kèm TẤT CẢ các trial đã thực hiện".

**Minimum Backtest Length (Bailey, Borwein, Lopez de Prado, Zhu):** cần bao nhiêu năm backtest để tránh false discovery khi thử N cấu hình độc lập:
> MinBTL (năm) ≈ [ (1−γ)·Z⁻¹(1−1/N) + γ·Z⁻¹(1−1/(N·e)) ]² / (E[max_N])²
Kết quả định lượng nguyên văn (Notices of the AMS 2014): "nếu chỉ có 5 năm dữ liệu, không nên thử quá **45 cấu hình mô hình độc lập**, nếu không ta gần như chắc chắn tạo ra chiến lược có Sharpe IS = 1 nhưng Sharpe OOS kỳ vọng = 0".

**Multiple testing / familywise error:**
- **Bonferroni**: chia ngưỡng α cho số test (bảo thủ nhất, single-step).
- **Holm**: tuần tự, ít bảo thủ hơn Bonferroni.
- **Benjamini-Hochberg-Yekutieli (BHY)**: kiểm soát false discovery rate, phù hợp khi số test lớn.
- **Haircut Sharpe (Harvey & Liu 2015, "Backtesting", công bố qua Man Group)**: chuyển Sharpe → t-ratio → điều chỉnh p-value cho multiple testing → chuyển ngược thành Sharpe đã "cắt tóc". Haircut **phi tuyến**: Sharpe cao chỉ bị phạt nhẹ, Sharpe biên bị phạt nặng. Cảnh báo nguyên văn: dùng quy tắc ngón tay cái "haircut 50%" là "sai lầm nghiêm trọng".
- **Ngưỡng t-stat > 3.0** — Harvey, Liu & Zhu (2016), "…and the Cross-Section of Expected Returns," *Review of Financial Studies* 29(1):5–68, lập danh mục 316 factor. Nguyên văn: "Một factor mới cần vượt một rào cản cao hơn nhiều, với t-statistic lớn hơn 3.0... phần lớn các phát hiện nghiên cứu trong tài chính học có khả năng là sai." Ngưỡng thông thường 2.0 KHÔNG còn đủ khi hàng trăm factor đã được đào.

**Cross-validation đúng cho tài chính (Lopez de Prado AFML Ch.7 & 12):**
- **Vì sao K-fold thường VỠ**: dữ liệu tài chính KHÔNG i.i.d. — features tự tương quan và **nhãn chồng lấn thời gian** (label tính trên một khoảng tương lai, vd Triple-Barrier). Train và test kề nhau chia sẻ khoảng nhãn → rò rỉ thông tin → performance bị thổi phồng ảo.
- **Purging**: loại khỏi tập train mọi quan sát có nhãn chồng lấn thời gian với nhãn của tập test.
- **Embargo**: bỏ thêm một vùng đệm nhỏ quan sát train NGAY SAU mỗi test set để chặn rò rỉ do serial correlation; kích thước khoảng **1% tổng số quan sát** (h ≈ 0.01·T).
- **CPCV (Combinatorial Purged CV, Ch.12)**: chia T quan sát thành N nhóm không xáo trộn, chọn k nhóm làm test mỗi lần, sinh nhiều **đường backtest** thay vì một lịch sử duy nhất. Số tổ hợp train/test = C(N,k); số đường backtest = **φ[N,k] = (k/N)·C(N,k)**. Ví dụ N=6, k=2 → C(6,2)=15 splits, φ = (2/6)·15 = **5 đường backtest** → cho cả một *phân phối* Sharpe thay vì một điểm.

**Walk-forward analysis**: train rolling/expanding window rồi test trên đoạn kế tiếp, lặp — mô phỏng việc tái ước lượng tham số trong thực tế.

**Monte Carlo / bootstrap:**
- Resample equity curve / xáo trộn thứ tự trade để dựng phân phối kết quả thay vì điểm ước lượng.
- **White's Reality Check (2000)** & **Hansen's SPA test (2005)**: kiểm định data-snooping — chiến lược tốt nhất trong N chiến lược có thực sự vượt benchmark hay chỉ do may. SPA mạnh hơn (ít bảo thủ hơn) Reality Check vì ít nhạy với việc đưa thêm mô hình kém vào rổ. Có bản mở rộng stepwise (Romano-Wolf, Hsu et al.) kiểm soát familywise error mà vẫn xác định được tất cả rule vượt trội.

**Out-of-sample degradation ratio**: Sharpe OOS / Sharpe IS. Chênh lệch lớn = overfit; đây là chỉ báo trực quan nhất.

**Parameter sensitivity / plateau analysis**: tham số tốt nên nằm trên một *cao nguyên* ổn định (các tham số lân cận đều tốt), không phải một *đỉnh nhọn* (chỉ một điểm tốt = overfit gần như chắc chắn).

**Feature importance (MDI, MDA, SFI)** — vai trò metric của chúng theo Lopez de Prado:
- **MDI (Mean Decrease Impurity)**: in-sample, dựa cấu trúc cây; nhanh nhưng thiên vị feature có nhiều giá trị (high-cardinality).
- **MDA (Mean Decrease Accuracy)**: hoán vị từng feature trên OOS, đo mất mát accuracy; đáng tin hơn MDI.
- **SFI (Single Feature Importance)**: đánh giá từng feature riêng lẻ, tránh hiệu ứng substitution giữa các feature tương quan.

---

### LENS 6 — ATTRIBUTION / CHẨN ĐOÁN

**Nỗi đau:** "Alpha" của bạn có thể chỉ là beta của một factor đã biết được ngụy trang — bạn tưởng mình giỏi nhưng thực ra chỉ đang gánh rủi ro factor được thị trường trả công.

- **Factor exposure attribution** (Fama-French 3/5 factor, Carhart 4 factor thêm momentum, factor kiểu AQR): hồi quy return strategy lên các factor. Alpha thực = hệ số chặn (intercept) còn lại sau khi trừ mọi beta factor.
- **Bẫy alpha-ngụy-beta**: nếu return giải thích được gần hết bởi value/momentum/size, thì "alpha" biến mất — bạn chỉ cần mua factor ETF rẻ hơn. Kiểm tra bằng t-stat trên intercept (yêu cầu > 3.0 theo Harvey-Liu-Zhu).
- **Regime-conditional performance**: đo performance theo chế độ biến động (VIX cao/thấp), bull/bear, chế độ lãi suất. Strategy chỉ kiếm tiền trong một regime là rủi ro ẩn — cần biết trước khi regime đổi.
- **Marginal contribution to risk (MCTR)**: mỗi vị thế/strategy đóng góp bao nhiêu vào tổng rủi ro danh mục (MCTR_i = w_i·∂σ_p/∂w_i). Nền tảng của risk parity và risk budgeting.
- **Concentration metrics:**
  - **HHI (Herfindahl-Hirschman Index)** trên trọng số vị thế hoặc trên nguồn P&L: HHI = Σ w_i².
  - **Effective Number of Bets (Meucci, "Managing Diversification" 2009)**: entropy của phân phối rủi ro trên các bet KHÔNG tương quan (qua PCA hoặc minimum-torsion). Một danh mục "10 tài sản" có thể chỉ là 1 bet thực sự nếu chúng tương quan cao. ENB = exp(entropy của phân phối đóng góp rủi ro) ∈ [1, N].
  - **% P&L từ top N ngày/trade**: nếu 80% lợi nhuận đến từ 5 ngày, strategy cực mong manh và phụ thuộc timing may rủi.

---

### LENS 7 — QUANT CHUYÊN NGHIỆP DÙNG GÌ MÀ RETAIL KHÔNG

**Đây là câu hỏi then chốt của bạn.** Kết quả nghiên cứu cụ thể:

**Gần như phổ biến ở institutional, gần như vắng mặt ở retail:**
- Deflated Sharpe Ratio, PBO, Minimum Backtest Length, haircut Sharpe.
- Capacity và market-impact-adjusted returns (retail bỏ qua capacity hoàn toàn).
- Marginal contribution to risk, Effective Number of Bets, alpha đã trực giao hóa factor.
- Investor-facing: Information Ratio vs benchmark, tracking error budget, drawdown ở cấp quỹ vs cấp strategy, risk budgeting.
- Grinold-Kahn IR/IC/breadth framework (BlackRock/nhiều quỹ multi-tỷ USD dùng làm khung).
- Kiểm định ý nghĩa thống kê trên returns, t-stat trên alpha, khoảng tin cậy bootstrap thay vì điểm ước lượng.
- Metric ý thức chi phí prime-broker/đòn bẩy/financing: borrow cost (phí vay chứng khoán để short), funding cost.

**Các quỹ danh tiếng nói gì công khai (nguồn có tên):**
- **AQR (Cliff Asness)** — "Lies, Damned Lies, and Data Mining" (AQR Insights): "Data mining, tìm ra in-sample returns không thực mà ngẫu nhiên, là vấn đề thực trong ngành của chúng ta, với nhiều nguy hiểm." AQR dùng bộ factor cốt lõi robust (value, momentum, quality, carry). Nghiên cứu "How Do Factor Premia Vary Over Time? A Century of Evidence" (Ilmanen, Israel, Moskowitz, Thapar, Wang) test factor trên ~100 năm dữ liệu (từ 1926) trên nhiều asset class *chính là* để phát hiện overfitting: "overfitting hàm ý tương quan out-of-sample yếu hơn giữa các asset class... nhưng tương quan không cao hơn ở giai đoạn out-of-sample." Asness (phỏng vấn Hoover 2025) đặt quy tắc ngón tay cái: "nếu chúng tôi nhận được một nửa backtest khi chạy thật, chúng tôi đã mừng, vì biết có p-hacking."
- **Man Group / Man AHL** — công bố "Backtesting" của Harvey & Liu (Harvey là cố vấn chiến lược của Man Group từ 2005), đúng framework haircut multiple-testing: "Thực hành phổ biến là chiết khấu Sharpe 50%... Chúng tôi cho rằng dùng quy tắc ngón tay cái 50% là sai lầm nghiêm trọng. Kết quả của chúng tôi cho thấy haircut multiple-testing là phi tuyến."
- **Two Sigma**: cách tiếp cận data-driven, unsupervised learning trên dữ liệu factor dài (Two Sigma Factor Lens, factor returns về đầu 1970s), thừa nhận rõ giới hạn mô hình ("mô hình này không có tính dự báo"). Ít tài liệu công khai chuyên biệt về overfitting hơn AQR/Man.
- **Renaissance Technologies**: không công bố research; qua Gregory Zuckerman, *The Man Who Solved the Market* (2019): thêm signal chỉ khi p-value < 0.01, cảnh giác "data overfitting". Robert Mercer (nguyên văn Zuckerman): "Chúng tôi đúng 50.75% số lần... nhưng chúng tôi đúng 100% ở 50.75% số lần đó. Bạn có thể kiếm hàng tỷ theo cách đó" — minh họa hoàn hảo edge nhỏ nhưng **breadth khổng lồ** (đúng Grinold-Kahn). Nick Patterson (cựu researcher RenTech): "công cụ thống kê quan trọng nhất của chúng tôi là hồi quy đơn giản với một target và một biến độc lập" — kỷ luật đơn giản chống overfit.

**Retail lạm dụng gì và vì sao gây hiểu lầm:**
- **Raw total return**: bỏ qua rủi ro và đường đi (một strategy +300% với MDD −90% là rác).
- **Win rate**: che giấu payoff ratio và rủi ro đuôi.
- **Profit factor trên mẫu nhỏ**: nhiễu cực mạnh, dễ bị vài trade may mắn thao túng.
- **Curve-fitted equity curve**: đường vốn đẹp là *kết quả* của tối ưu tham số, không phải bằng chứng edge.
- **Sharpe không có khoảng tin cậy**: điểm ước lượng vô nghĩa khi SE lớn; Sharpe 1.5 trên 1 năm có thể không khác biệt thống kê với 0.

---

### LENS 8 — TÍNH TRỰC GIAO CỦA METRIC

**Nỗi đau:** Dashboard 30 metric mà 25 cái nói cùng một điều thì tệ hơn 6 metric trực giao — vì tạo ảo giác "xác nhận đa chiều" trong khi thực chất chỉ đo một chiều.

**Bằng chứng học thuật:** Eling & Schuhmacher (2007), "Does the choice of performance measure influence the evaluation of hedge funds?", *Journal of Banking & Finance* 31(9):2632–2647 — nghiên cứu 2.763 hedge fund, so sánh Sharpe với 12 measure khác. Tương quan hạng với Sortino ~0.98. Nguyên văn: "so sánh Sharpe ratio với các measure khác cho ra thứ hạng gần như y hệt trên các hedge fund." Kết luận thực dụng: chọn thêm nhiều ratio "return/risk" biến thể là dư thừa.
- **Phản biện quan trọng:** Zakamulin ("The Choice of Performance Measure Does Influence the Evaluation of Hedge Funds") và Ornelas chỉ ra rằng với phân phối phi chuẩn mạnh, lựa chọn metric CÓ ảnh hưởng đáng kể đến thứ hạng — nên vẫn cần giữ một metric bắt fat tails.

**Nhóm trực giao thực sự (mỗi nhóm bắt một chiều độc lập):**
1. **Tăng trưởng**: CAGR.
2. **Return/volatility**: Sharpe (đại diện cho cả cụm Sharpe-Sortino-Omega vì tương quan ~0.95–0.98).
3. **Đường đi/nỗi đau drawdown**: Ulcer Index hoặc MDD (Sharpe KHÔNG thấy chiều này).
4. **Rủi ro đuôi**: CVaR/ES hoặc skewness+kurtosis.
5. **Độ phơi nhiễm thị trường**: time-in-market/exposure, beta.
6. **Độ tin cậy thống kê**: DSR/PSR (chiều hoàn toàn độc lập với mọi return metric — trả lời "con số này có thật không").
7. **Chi phí thực thi**: turnover / break-even cost.
8. **Tập trung**: % P&L từ top trades / ENB.

Ulcer Index và time-in-market bắt được điều Sharpe hoàn toàn bỏ sót (đường đi và mức phơi nhiễm), nên chúng trực giao với Sharpe — đúng như trực giác của bạn. DSR trực giao với TẤT CẢ vì nó đo *độ tin cậy* chứ không đo *hiệu suất*.

---

### LENS 9 — GHI CHÚ TRIỂN KHAI THỰC TẾ

**Pitfall thường gặp:**
- **Hệ số annualization (252 vs 365)**: cổ phiếu dùng 252 ngày giao dịch; crypto dùng 365. Trộn lẫn làm sai Sharpe và vol ~20%. Phải cố định và ghi rõ.
- **Xử lý risk-free rate**: phải trừ r_f nhất quán ở tử số; nhiều lib mặc định r_f=0, sai lệch khi lãi suất cao.
- **Survivorship bias trong benchmark**: index đã loại công ty phá sản làm benchmark bị thổi phồng, khiến alpha của bạn trông tệ hơn thực (Ernest Chan nhấn mạnh điểm này).
- **Look-ahead trong tính metric**: dùng dữ liệu tương lai (vd chuẩn hóa feature bằng mean/std của TOÀN BỘ mẫu) là lỗi rò rỉ kinh điển; phải chuẩn hóa rolling.
- **Overlapping windows**: cửa sổ chồng lấn tạo tự tương quan giả, vi phạm i.i.d., làm SE bị đánh giá thấp.
- **NaN handling trong burn-in**: giai đoạn khởi động indicator (vd MA 200 cần 200 bar đầu) phải loại NaN, không tính vào metric.

**Thư viện tham chiếu:**
- **empyrical** (Quantopian): metric cốt lõi (Sharpe, Sortino, max_drawdown, alpha/beta, capture ratio). Không còn được bảo trì tích cực (cập nhật cuối ~2020); có fork empyrical-reloaded.
- **pyfolio**: tear sheet trực quan; suy giảm bảo trì, vấn đề tương thích pandas mới. Tính toán performance đã tách sang empyrical.
- **quantstats**: báo cáo HTML/PDF, API sạch hơn, có Monte Carlo tích hợp (qs.stats.montecarlo); phổ biến làm bản thay thế pyfolio hiện nay.
- **ffn**: thư viện phân tích tài chính nhẹ, tính từ equity curve.
- **mlfinlab / mlfinpy**: hiện thực trực tiếp Lopez de Prado (purged CV, PBO, DSR) — dùng nếu cần tầng professional.
- **Vấn đề đã biết**: các lib định nghĩa Sharpe khác nhau (hệ số annualization, ddof của std là 0 hay 1) → cùng một chuỗi có thể ra số khác nhau giữa các engine. Luôn tự kiểm chứng công thức. **Không lib phổ thông nào (empyrical/pyfolio/quantstats) tính DSR/PBO sẵn** — phải tự implement theo Bailey-Lopez de Prado hoặc dùng mlfinlab.

---

## Recommendations

### Giai đoạn 1 — Dashboard tối thiểu trực giao (làm ngay, personal-scale)
Cài đúng **8 metric**, mỗi cái một thấu kính độc lập, tránh trùng lặp:
1. **CAGR** (tăng trưởng)
2. **Sharpe** kèm **standard error / khoảng tin cậy** (return/vol + độ tin cậy) — SE(SR) ≈ √((1+SR²/2)/T)
3. **Max Drawdown + Ulcer Index** (đường đi/nỗi đau — Sharpe không thấy; bạn đã có sẵn)
4. **CVaR 95%** (rủi ro đuôi)
5. **Time-in-market / exposure** (phơi nhiễm; bạn đã có CAGR-per-exposure — rất tốt)
6. **Turnover + break-even cost per trade** (sống sót sau phí)
7. **% P&L từ top 5 ngày/trade** (mong manh/tập trung)
8. **Out-of-sample degradation ratio** (Sharpe OOS/IS)

Bạn đã có CAGR, Sharpe, Max Drawdown, Ulcer, Martin, time-in-market, CAGR-per-exposure — chỉ cần bổ sung **CVaR, break-even cost, %P&L top-days, OOS degradation** là hoàn chỉnh tầng 1. Giữ Sortino/Calmar/Omega như metric *phụ tùy chọn* (đừng đưa vào dashboard chính vì trùng Sharpe theo Eling-Schuhmacher).

### Giai đoạn 2 — Tầng "professional" (thêm khi hệ thống trưởng thành)
- **Deflated Sharpe Ratio + PSR**: BẮT BUỘC nếu bạn thử >1 cấu hình tham số. Ngưỡng chấp nhận: DSR > 0.95.
- **Minimum Backtest Length check**: TRƯỚC khi chạy grid search, tính N cấu hình tối đa cho phép với độ dài dữ liệu hiện có (nhớ: 5 năm → tối đa ~45 trial độc lập).
- **PBO qua CSCV**: ngưỡng cảnh báo PBO > 0.5 = strategy nhiều khả năng overfit.
- **Walk-forward + Purged K-fold với embargo (~1% T)**; dùng CPCV nếu có nhãn chồng lấn để lấy phân phối Sharpe.
- **Factor attribution** (Fama-French/Carhart): xác nhận alpha không phải beta ngụy trang; kiểm t-stat intercept > 3.0.
- **Haircut Sharpe** (Harvey-Liu) nếu tham chiếu factor đã được publish.
- **Bootstrap confidence interval** cho mọi metric quan trọng thay vì điểm ước lượng đơn.
- **Regime-conditional performance** và **Effective Number of Bets** khi lên danh mục nhiều strategy.

### Ngưỡng kích hoạt thay đổi quyết định (decision thresholds)
- DSR < 0.95 hoặc PBO > 0.5 → **loại strategy**, không deploy.
- OOS degradation < 0.5 (Sharpe OOS < nửa Sharpe IS) → nghi overfit nặng, quay lại thiết kế.
- Break-even cost < chi phí giao dịch thực tế → strategy chết, dừng ngay.
- t-stat của alpha < 3.0 sau khi trừ factor → coi như không có edge thực, chỉ là factor beta.
- Số trial vượt MinBTL cho phép với dữ liệu hiện có → dừng grid search, thu thêm dữ liệu.

## Caveats
- **Cảnh báo overfitting (bắt buộc):** MỌI bước tối ưu tham số đều làm phồng metric in-sample. Số cấu hình bạn thử phải được ĐẾM và khai báo; áp DSR/MinBTL tương ứng. E[max Sharpe] > 2.6 hoàn toàn khả thi từ 128 trial vô nghĩa (Bailey et al. 2014).
- **Tương quan hạng cao giữa các ratio (Eling-Schuhmacher, ~0.98)** có phản biện (Zakamulin, Ornelas): với phân phối phi chuẩn mạnh, lựa chọn metric CÓ ảnh hưởng. Đừng vì thế mà bỏ hoàn toàn metric đuôi (CVaR/skew/kurtosis).
- **Square-root law của market impact** là gần đúng; nghiên cứu gần đây (Zarinelli, Farmer, Lillo) thấy dạng logarit khớp tốt hơn ở đuôi khối lượng. Dùng như ước lượng bậc nhất.
- **Quy tắc √T và Sharpe** giả định i.i.d.; với autocorrelation phải áp điều chỉnh Lo (2002) — Sharpe hedge fund/strategy kém thanh khoản có thể phồng >65%.
- **Renaissance quotes** là nguồn thứ cấp (sách Zuckerman, phỏng vấn), không phải công bố chính thức của quỹ — coi là minh họa định tính, không phải bằng chứng học thuật. AQR và Man Group là nguồn sơ cấp có tên tác giả (độ tin cậy cao nhất).
- **Thư viện metric** định nghĩa công thức khác nhau (annualization, ddof, xử lý r_f); luôn kiểm chứng trước khi tin số. Tầng professional (DSR/PBO) hầu như phải tự code hoặc dùng mlfinlab.
- Nội dung Lopez de Prado (purged CV, CPCV, PBO, DSR, MinBTL) và Ernest Chan (half-Kelly, survivorship bias, transaction cost) đối chiếu được trực tiếp với các file trong project knowledge của bạn (AFML, Quantitative Trading, Algorithmic Trading) — nên dùng chúng làm nguồn công thức chi tiết khi implement.