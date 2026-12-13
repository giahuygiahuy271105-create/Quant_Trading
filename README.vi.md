# Quant Trading System: Khung nghiên cứu và backtest chiến lược giao dịch định lượng

**Kiểm định chiến lược kỹ thuật trên SPY dữ liệu ngày 2007–2024: chi phí giao dịch, position sizing, stop-loss, regime detection và walk-forward**

[![tests](https://github.com/giahuygiahuy271105-create/Quant_Trading/actions/workflows/tests.yml/badge.svg)](https://github.com/giahuygiahuy271105-create/Quant_Trading/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Dự án cá nhân (05/2026 – nay) của Bùi Gia Huy. English version: [README.md](README.md).

**Một lộ trình tự học Quant Trading do tôi tự thiết kế.** Mỗi sprint đi qua lý thuyết → đặc tả → phản biện → triển khai → review → ADR, bám theo tài liệu tham khảo (López de Prado, *Advances in Financial Machine Learning*; Chan, *Quantitative Trading* và *Algorithmic Trading*; McNeil, Frey & Embrechts, *Quantitative Risk Management*; Grinold & Kahn, *Active Portfolio Management*). Dự án dùng SPY có chủ đích: lịch sử dài, thanh khoản cao, trải qua nhiều trạng thái thị trường khác nhau (2008, COVID, 2022) và khớp với ví dụ trong sách, nên kiểm tra được từng phương pháp với hành vi đã biết. Dữ liệu thị trường Việt Nam là đối tượng của repo khóa luận [vnindex-regime-ml](https://github.com/giahuygiahuy271105-create/vnindex-regime-ml).

Hệ thống Python dùng để nghiên cứu và kiểm định chiến lược giao dịch hệ thống trên **SPY, dữ liệu ngày 2007–2024 (4.529 phiên)**. Hệ thống được xây theo từng module; mỗi sprint kết thúc bằng một Architecture Decision Record (ADR) ghi mục tiêu, thiết kế đã chọn, lý do và những gì phải đánh đổi.

Trọng tâm là **không tự đánh lừa mình**: chặn look-ahead, luôn tính chi phí, kiểm định ngoài mẫu, đăng ký giả thuyết trước khi xem kết quả, và ghi lại kết quả âm thay vì tinh chỉnh cho tới khi đẹp.

---

## Trạng thái

| Module | Phạm vi | Trạng thái |
|---|---|---|
| 1. Data pipeline | yfinance → raw / cache / processed, điều khiển bằng config | ✅ Xong |
| 2. Alpha & tín hiệu | SMA crossover, mean reversion z-score, RSI, kết hợp naive và regime-aware | ✅ Xong |
| 3. Backtest & quản trị rủi ro | Engine, metric, chi phí, sizing, stop, regime detection, walk-forward | 🔄 **9 / 12 sprint** |
| P. Danh mục | Ước lượng ma trận hiệp phương sai, Markowitz, risk parity | ⬜ Kế hoạch |

**Tiếp theo trong Module 3:** Deflated Sharpe Ratio và PBO (3.6b), bootstrap và permutation test (3.6c), đòn bẩy, chi phí vốn và risk of ruin (3.7). Kế hoạch đầy đủ: [`docs/ROADMAP-v3.1.md`](docs/ROADMAP-v3.1.md).

**Lịch sử commit:** dự án được phát triển cục bộ từ 05/2026 và công bố lên GitHub vào 12/2026, nên lịch sử Git ở đây ngắn. Tiến độ và quyết định của từng sprint được ghi trong [ADR](docs/adr/) và [roadmap](docs/ROADMAP-v3.1.md). Các mốc theo ngày ghi trong ADR: data pipeline (06/2026) → tín hiệu (06–07) → backtest engine, metric và chi phí (cuối 07) → metric trực giao (08) → walk-forward (09).

**Test:** 237 test pytest; CI chạy toàn bộ, trừ một test cần dữ liệu thị trường tải về (test này tự bỏ qua).

## Kết quả chính

| Câu hỏi | Trả lời | Bằng chứng chính |
|---|---|---|
| Bộ tham số RSI tốt nhất trong mẫu có giữ được hiệu quả ngoài mẫu không? (Sprint 3.6) | **Không, còn ngược dấu** | Degradation trung vị **−0,254** trên 8/14 fold đo được; WFE **−0,465**. Fold 7: Sharpe IS +0,50 → OOS −2,69 với mức phơi nhiễm 50,4%, nên không phải do mẫu mỏng. |
| `hmmlearn.predict_proba()` có dùng được để tạo tín hiệu không? (Sprint 3.5c) | **Không** | Hàm trả xác suất **smoothed** (forward–backward), tức là dùng dữ liệu tương lai. Bỏ look-ahead làm chênh lệch lợi suất 20 phiên đổi từ **+0,34%** sang **−1,22%**. |
| Regime detection có tạo được tín hiệu dùng được trên SPY dữ liệu ngày không? (Sprint 3.5b–3.5c) | **Không** | Rule-based: **0/6** biến thể đạt. HMM: t = −0,78. Sticky prior κ = 500 chỉ giữ được trạng thái 12/20 phiên. Kết luận âm có đăng ký trước. |

### 1. Tối ưu tham số làm kết quả ngoài mẫu tệ hơn, không chỉ yếu đi (Sprint 3.6)

Walk-forward cuốn chiếu trên SPY: 14 fold (huấn luyện khoảng 4 năm, kiểm tra 1 năm), lưới 119 bộ ngưỡng RSI, chọn tham số theo Sharpe số học.

- Bộ tham số tốt nhất trong 4 năm huấn luyện có xu hướng thành bộ thua ở năm kế tiếp. Degradation (Sharpe OOS / Sharpe IS) âm nghĩa là việc tối ưu **gây hại**, khác với Degradation quanh 0 (chỉ là mất edge).
- Vòng 1 lộ ra một **lỗ hổng metric**: `argmax` theo Sharpe liên tục chọn các bộ tham số gần như không giao dịch, có Sharpe trong mẫu bị thổi phồng; 5/14 fold không vào lệnh nào ngoài mẫu. Đã sửa bằng ngưỡng phơi nhiễm tối thiểu 10%, **chỉ áp lên bước chọn trên lát huấn luyện**. Kết quả cả hai vòng đều được giữ lại.

→ [`ADR-3.6`](docs/adr/sprint-3/ADR-3.6-Walk-Forward-polished.md) · [`src/validation/`](src/validation/)

### 2. Look-ahead ẩn trong `hmmlearn.predict_proba()`, và nó làm kết quả đổi dấu (Sprint 3.5c)

`predict_proba()` trả xác suất trạng thái **smoothed**, dùng cả quan sát tương lai. Điều này được kiểm chứng bằng thực nghiệm: xác suất của 200 phiên đầu thay đổi khi nối thêm dữ liệu phía sau. Lần thử đầu với hai trạng thái tách biệt rõ không phát hiện được; phải dựng hai trạng thái chồng lấn mới lộ chênh lệch 0,064.

- Module tự cài **forward algorithm** để lấy xác suất **filtered** `P(S_t | r_1..r_t)`.
- Một cặp test canh giữ: một test khẳng định xác suất filtered **không đổi** khi thêm dữ liệu tương lai; test kia khẳng định xác suất smoothed **có đổi**. Nếu ai đó lặng lẽ thay lại bằng `predict_proba`, test sẽ báo ngay.
- Look-ahead không chỉ thổi phồng kết quả mà có thể bóp méo theo hướng không đoán trước được.

→ [`ADR-3.5c`](docs/adr/sprint-3/ADR-3.5c-Markov-Regime-Switching-polished.md) · [`src/features/regime_hmm.py`](src/features/regime_hmm.py)

### 3. Regime detection trên SPY dữ liệu ngày: kết luận âm có đăng ký trước (Sprint 3.5b–3.5c)

Giả thuyết và ngưỡng được cố định trước khi xem kết quả.

- Detector rule-based (ma trận xu hướng × biến động): trễ khoảng 50–80 phiên ở điểm đảo chiều. Detector gắn nhãn đúng cú sập dài năm 2008 nhưng bỏ lỡ cú sập COVID kéo dài 24 phiên, đúng lúc cần nó nhất.
- Độ trễ đã bị loại khỏi danh sách nguyên nhân (Spearman(độ trễ, |t|) = −0,03). Gaussian HMM không khá hơn.
- Hướng nghiên cứu được đóng lại và ghi nhận, không tinh chỉnh tiếp.

→ [`ADR-3.5b`](docs/adr/sprint-3/ADR-3.5b-Regime-Detection-polished.md) · [`ADR-3.5c`](docs/adr/sprint-3/ADR-3.5c-Markov-Regime-Switching-polished.md)

## Kiến trúc

```mermaid
flowchart LR
    Y[(Yahoo Finance)] --> D["src/data<br/>DataHandler<br/>raw → cache → processed"]
    C[configs/settings.yaml] -.-> D
    D --> F["src/features<br/>tín hiệu trong [-1, +1]"]
    F --> S["src/sizing<br/>fixed-fractional · Kelly · vol target"]
    S --> E["src/backtest/engine<br/>vector hóa, chi phí, shift(1)"]
    R["src/risk<br/>ATR · stop cố định / trailing"] --> E
    E --> M["src/backtest/metrics<br/>ratio · drawdown · tail · trực giao"]
    E --> V["src/validation<br/>chia fold · walk-forward"]
    V --> M
```

| Package | Nhiệm vụ |
|---|---|
| `src/data` | Tải và làm sạch OHLCV; lưu ba tầng; inject config để thí nghiệm không sửa file cấu hình dùng chung |
| `src/features` | Lợi suất và kiểm định dừng (ADF); SMA crossover, mean reversion z-score, RSI (Wilder smoothing); tín hiệu kết hợp; regime detection rule-based và HMM |
| `src/sizing` | Position sizing: fixed-fractional, Kelly (volatility EWMA, ước lượng kỳ vọng có shrinkage), volatility targeting |
| `src/risk` | ATR và stop cấp vị thế (cố định, trailing, khóa vào lại) |
| `src/backtest` | Engine vector hóa cho một tài sản, tính phí môi giới, slippage và chi phí vay khi bán khống; wrapper nhiều tài sản |
| `src/backtest/metrics` | Sharpe, Sortino, Calmar, drawdown và Ulcer, CVaR và metric đuôi, moment bậc cao, phân tích tương quan giữa các metric |
| `src/validation` | Sinh fold cuốn chiếu / mở rộng kèm kiểm tra rò rỉ; chọn tham số walk-forward, WFE và Degradation |

**Quy tắc thiết kế được ép bằng code và test**

- **Engine giữ độ trễ.** Tín hiệu tại phiên *t* thành vị thế tại *t + 1* (`signal.shift(1)` nằm trong engine), nên code chiến lược không thể vô tình giao dịch ở giá đóng cửa vừa quan sát.
- **Luôn tính chi phí.** Phí môi giới và slippage tính trên khối lượng thay đổi vị thế; chi phí vay tính trên phần bán khống.
- **Tương thích ngược có test.** Khi tắt stop, engine hiện tại phải cho kết quả giống hệt engine Sprint 3.3 (bản đóng băng trong `tests/legacy/`).
- **Kiểm tra metric trùng lặp.** Sprint 3.2b cho thấy 11 metric chỉ còn khoảng 4 chiều độc lập (ví dụ tương quan Sharpe–Calmar ρ = 0,915), nên báo cáo dùng các metric trực giao.

## Kiểm soát rò rỉ dữ liệu

| Quy tắc | Test |
|---|---|
| Tín hiệu tại *t* chỉ giao dịch từ *t + 1* | `test_engine::TestGoldenPerfectForesight`, `test_engine::TestGoldenBuyAndHold` |
| Position sizing chỉ dùng lợi suất đến *t − 1* | `test_kelly::TestKellyAntiLookAhead`, `test_volatility_target::TestVolTargetAntiLookAhead`, `test_sizing::test_rolling_on_lagged_excludes_current_bar` |
| Thêm dữ liệu tương lai không được đổi quyết định trong quá khứ | `test_stops::test_future_data_does_not_change_past_decisions`, `test_regime::test_future_data_does_not_change_past_labels` |
| HMM chỉ dùng xác suất filtered; feature chuẩn hóa cuốn chiếu, không theo toàn mẫu | `test_regime_hmm::test_filtered_does_not_use_future`, `test_regime_hmm::test_smoothed_DOES_use_future`, `test_regime_hmm::test_features_rolling_not_global` |
| Lát huấn luyện và kiểm tra không chồng lấn, có khoảng purge | `test_walk_forward::test_no_leakage_catches_missing_purge`, `test_walk_forward::test_purge_gap_is_exact`, `test_walk_forward::test_slices_do_not_overlap_in_data` |
| Tiêu chí chọn tham số không bị chiến lược gần như không giao dịch lách | `test_walk_forward::test_sparse_strategy_gets_absurdly_high_sharpe_without_floor`, `test_walk_forward::test_exposure_floor_rejects_sparse_strategy` |

## Bắt đầu

```bash
git clone https://github.com/giahuygiahuy271105-create/Quant_Trading.git
cd Quant_Trading
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt

pytest -q                                   # chạy bộ test

python scripts/fetch_spy_extended.py        # tải SPY 2007–2024 vào data/processed/
python scripts/experiment_sprint_3_6.py     # tái lập nghiên cứu walk-forward
```

Dữ liệu thị trường **không** đưa lên repo vì điều khoản của Yahoo Finance không cho phép phân phối lại; `fetch_spy_extended.py` tải dữ liệu về máy.

## Cấu trúc thư mục

```
Quant_Trading/
├── src/                  mã thư viện (data, features, sizing, risk, backtest, validation)
├── tests/                bộ test pytest; tests/legacy/ chứa engine Sprint 3.3 đóng băng
├── scripts/              script thí nghiệm, mỗi sprint một script, tái lập được
├── notebooks/            notebook phân tích (.py và .ipynb)
├── results/              đầu ra thí nghiệm (tóm tắt CSV/JSON, hình); file parquet lớn không đưa lên git
├── configs/              settings.yaml
├── docs/adr/             Architecture Decision Record, mỗi sprint một bản
├── docs/ai-workflow/     tài liệu quy trình dùng để chạy các sprint có hỗ trợ AI
└── data/                 không đưa lên git: raw/, cache/, processed/
```

## Tài liệu

| Sprint | Hồ sơ quyết định |
|---|---|
| 1 | [Data engineering](docs/adr/sprint-1/ADR-001-data-engineering.md) |
| 2.1–2.5 | [Lợi suất](docs/adr/sprint-2/ADR-2.1-returns-foundations-refined.md) · [SMA crossover](docs/adr/sprint-2/ADR-2.2-SMA-Crossover-refined.md) · [Mean reversion](docs/adr/sprint-2/ADR-2.3-Mean-Reversion-refined.md) · [RSI](docs/adr/sprint-2/ADR-2.4-RSI-refined.md) · [Chiến lược kết hợp](docs/adr/sprint-2/ADR-2.5_Combination_Strategies.md) |
| 3.1–3.3 | [Backtest engine](docs/adr/sprint-3/ADR-3.1-Backtest-Engine-polished.md) · [Metric hiệu quả](docs/adr/sprint-3/ADR-3.2-Performance-Metrics-polished.md) · [Metric trực giao](docs/adr/sprint-3/ADR-3.2b-Orthogonal-Metrics-polished.md) · [Chi phí giao dịch](docs/adr/sprint-3/ADR-3.3-Transaction-Costs-polished.md) |
| 3.4–3.6 | [Position sizing](docs/adr/sprint-3/ADR-3.4-Position-Sizing-polished.md) · [Quản trị rủi ro](docs/adr/sprint-3/ADR-3.5a-Risk-Controls-polished.md) · [Regime detection](docs/adr/sprint-3/ADR-3.5b-Regime-Detection-polished.md) · [Markov regime-switching](docs/adr/sprint-3/ADR-3.5c-Markov-Regime-Switching-polished.md) · [Walk-forward](docs/adr/sprint-3/ADR-3.6-Walk-Forward-polished.md) |

## Hạn chế

- Một tài sản (SPY), dữ liệu ngày, giá điều chỉnh của Yahoo Finance.
- Mô hình chi phí dùng mức phí cố định; chưa có market impact hay khớp lệnh trong phiên.
- Nghiên cứu walk-forward có 14 fold và trung vị Degradation chỉ dựa trên 8 fold: **chiều** của kết luận vững, **độ lớn** thì không (xem ADR-3.6, phần Hạn chế).
- Chỉ là khung nghiên cứu: chưa giao dịch thật hay giao dịch giả lập.

## Khai báo sử dụng AI

Trong quá trình xây dựng dự án, tôi có sử dụng công cụ trí tuệ nhân tạo (AI) Claude để hỗ trợ các công việc sau:

- Viết và kiểm thử mã nguồn Python theo đặc tả, công thức và ràng buộc rủi ro do tôi đưa ra;
- Giải thích lý thuyết tài chính và phản biện đặc tả trước khi triển khai;
- Trình bày lại kết cấu các ADR từ bản nháp do tôi viết;
- Rà soát số liệu trong tài liệu so với kết quả chạy mã.

Mọi sprint đi theo quy trình cố định: **Lý thuyết → Đặc tả → Phản biện → Triển khai → Review → ADR**. Ở bước review, tôi đối chiếu từng công thức với dòng code tương ứng. Các quyết định về kiến trúc, logic tài chính, thiết kế thí nghiệm (kể cả giả thuyết đăng ký trước) và cách diễn giải kết quả do tôi đưa ra. Tài liệu quy trình nằm trong [`docs/ai-workflow/`](docs/ai-workflow/).

## Giấy phép

Mã nguồn phát hành theo [giấy phép MIT](LICENSE). Giấy phép không áp dụng cho dữ liệu của bên thứ ba (không có trong repo).
