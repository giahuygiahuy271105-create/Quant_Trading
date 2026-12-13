# KNOWLEDGE_MAP.md — Bản đồ tri thức NotebookLM

> **Version 1.0** | Updated: 2026-08-06
> **Project:** Quant Trading System (Roadmap v3)
> **Role:** Reference document cho System Architect
> **Vị trí đề xuất:** `docs/ai-workflow/KNOWLEDGE_MAP.md`

---

## 1. Mục đích của tài liệu này

Tài liệu này trả lời **duy nhất 1 câu hỏi**:

> "Khi tôi bắt đầu Sprint X, tôi cần mở notebook nào và đọc chương nào?"

Đây là **routing table** — không phải giáo trình. Nó tồn tại để giảm friction giữa "muốn học" và "biết mở đâu".

---

## 2. Cấu trúc 5 Notebooks

### NB1 — Market Microstructure & Execution

**Câu hỏi trung tâm:** "Thị trường vận hành thế nào? Ai tạo ra data? Lệnh khớp thế nào?"

| Sách | Chương trọng tâm | Vai trò |
|---|---|---|
| Trading and Exchanges (Harris) | Ch. 2-6, 14-15, 21, 25 | Kinh thánh microstructure |
| The Man Who Solved the Market (Zuckerman) | Toàn bộ | Bối cảnh, cảm hứng, tư duy Renaissance |

**Sprint dùng:** Module 1 (data pipeline), Sprint 3.3 (cost), 3.7 (leverage/margin), Module 4 (order sim, execution)

---

### NB2 — Alpha Generation & Signal Research

**Câu hỏi trung tâm:** "Ý tưởng giao dịch đến từ đâu? Làm sao biết có edge hay chỉ ngẫu nhiên?"

| Sách | Chương trọng tâm | Vai trò |
|---|---|---|
| Quantitative Trading (Chan) | Ch. 2-3 | Framework tìm và test alpha |
| Algorithmic Trading (Chan) | Ch. 2, 5 | Mean reversion, momentum, Hurst, variance ratio |
| 101 Formulaic Alphas (Kakushadze) | Toàn bộ | Kho alpha thực chiến |
| Evidence-Based Technical Analysis (Aronson) | Ch. 6-7 | Permutation test cho trading rules |

**Sprint dùng:** Module 2 (alpha generation), Sprint 3.5b (regime detection), 3.6c (bootstrap/permutation)

---

### NB3 — Backtest Rigor & Statistical Validation ⭐

**Câu hỏi trung tâm:** "Kết quả backtest có đáng tin không? Đây là skill hay là luck?"

| Sách | Chương trọng tâm | Vai trò |
|---|---|---|
| Advances in Financial ML (Lopez de Prado) | **Ch. 2, 7, 11, 12, 14-17** | Xương sống backtest science |
| Evidence-Based Technical Analysis (Aronson) | Ch. 6-7 | Cross-listed với NB2 — dùng cho statistical rigor |
| Fooled by Randomness (Taleb) | Toàn bộ | **Contrarian voice** — chống confirmation bias |

**Sprint dùng:** Sprint 3.2b (orthogonal metrics), 3.6 (walk-forward), 3.6b (DSR & PBO), 3.6c (bootstrap), 4.5 (stress test)

**Ghi chú:** Đây là notebook quan trọng nhất cho giai đoạn còn lại của Module 3. Ưu tiên setup trước.

---

### NB4 — Risk Management & Position Sizing

**Câu hỏi trung tâm:** "Vào lệnh bao nhiêu? Khi nào cắt? Làm sao đo rủi ro?"

| Sách | Chương trọng tâm | Vai trò |
|---|---|---|
| Quantitative Risk Management (McNeil, Frey, Embrechts) | Ch. 2-4, 6-7 | VaR, CVaR, Σ, copulas, risk of ruin |
| Quantitative Trading (Chan) | Ch. 6 | Kelly criterion (cross-listed với NB2) |

**Sprint dùng:** Sprint 3.2b (VaR/CVaR), 3.4 (Kelly — **đang làm**), 3.5 (risk controls), 3.7 (leverage & risk of ruin)

**Lưu ý:** Không có "The Kelly Capital Growth Investment Criterion" — dùng Chan Ch. 6 + McNeil Ch. 2 thay thế. Nếu cần đào sâu Kelly hơn, tìm bổ sung sau.

---

### NB5 — Portfolio Construction & Optimization

**Câu hỏi trung tâm:** "Kết hợp N assets/strategies thành 1 portfolio thế nào? Chia vốn thế nào là tối ưu?"

| Sách | Chương trọng tâm | Vai trò |
|---|---|---|
| Portfolio Optimization Book | Toàn bộ | Markowitz, efficient frontier |
| Active Portfolio Management (Grinold & Kahn) | Ch. 3-5 | Chuẩn ngành, kết nối Fundamental Law |
| Advances in Financial ML (Lopez de Prado) | **Ch. 16** | Hierarchical Risk Parity (HRP) |

**Sprint dùng:** Module P — P.1 (Covariance & Shrinkage), P.2 (Markowitz), P.3 (Risk Parity & HRP)

**Ghi chú:** AFML Ch. 16 xuất hiện ở cả NB3 và NB5. NotebookLM cho phép upload cùng 1 file vào nhiều notebook — không tốn quota gì.

---

## 3. Sprint Routing Cheat Sheet

Đây là bảng anh sẽ dùng nhiều nhất. Bookmark nó.

```
┌─────────────────────────────────────────────────────────────────────────┐
│  SPRINT                          │  PRIMARY NB      │  SECONDARY NB      │
├─────────────────────────────────────────────────────────────────────────┤
│  Module 1: Data Engineering ✅  │  NB1            │  —                 │
│  Module 2: Alpha Generation ✅  │  NB2            │  —                 │
│  ─────────────────────────────  │  ─────────      │  ─────────         │
│  3.1 Backtest Engine ✅         │  NB3            │  NB2               │
│  3.2 Performance Metrics ✅     │  NB3            │  NB4               │
│  3.2b Orthogonal Metrics ⬜    │  NB4 (McNeil)   │  NB3 (AFML Ch.14)  │
│  3.3 Transaction Costs ✅       │  NB1 (Harris)   │  NB2 (Chan Algo)   │
│  3.4 Position Sizing 🔄        │  NB4 (Chan Ch.6)│  NB2               │
│  3.5 Risk Controls ⬜          │  NB4            │  NB1 (Harris Ch.25)│
│  3.5b Regime Detection ⬜      │  NB2 (Chan Algo)│  NB3 (AFML Ch.17)  │
│  3.6 Walk-Forward ⬜           │  NB3 (Ch.7, 12) │  —                 │
│  3.6b DSR & PBO ⬜             │  NB3 (Ch.11,14) │  NB3 (Taleb)       │
│  3.6c Bootstrap ⬜             │  NB3 (Ch.12)    │  NB2 (Aronson)     │
│  3.7 Leverage & Risk of Ruin ⬜│  NB4 (McNeil)   │  NB1 (Harris Ch.25)│
│  ─────────────────────────────  │  ─────────      │  ─────────         │
│  P.1 Covariance & Shrinkage ⬜ │  NB5            │  NB4 (McNeil)      │
│  P.2 Markowitz ⬜              │  NB5 (Grinold)  │  —                 │
│  P.3 Risk Parity & HRP ⬜      │  NB5 (AFML)     │  —                 │
│  ─────────────────────────────  │  ─────────      │  ─────────         │
│  4.1 Order Simulator ⬜        │  NB1 (Harris)   │  —                 │
│  4.2 Event vs Vectorized ⬜    │  NB1            │  —                 │
│  4.3 Logging ⬜                │  —              │  —                 │
│  4.4 Full Integration ⬜       │  Tất cả         │  —                 │
│  4.5 Stress Test ⬜            │  NB3            │  NB4               │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 4. Cách sử dụng (Workflow trong 1 sprint)

Khi bắt đầu sprint mới, làm theo 4 bước:

### Bước 1 — Mở đúng notebook (30 giây)
Tra bảng Sprint Routing ở mục 3. Xác định Primary NB và Secondary NB. Mở cả 2 tab.

### Bước 2 — Deep reading (30-60 phút) — CHỈ ĐỌC SÁCH TRỰC TIẾP
Đọc chương được chỉ định trong sách gốc — **KHÔNG dùng NotebookLM ở bước này**.

**Vì sao?** Bước 1 (THEORY) trong 5-step sprint process yêu cầu hiểu bản chất. NotebookLM cho anh **retrieval** (định nghĩa nhanh), không cho **understanding** (intuition, vì sao, khi nào sai). Đọc sách trực tiếp mới có understanding.

Ghi chú tay các câu hỏi phát sinh: "Vì sao lại có công thức này?", "Điều gì xảy ra khi assumption vỡ?"

### Bước 3 — Query NotebookLM để verify + cross-reference (15-30 phút)
Sau khi đọc, dùng NotebookLM cho 3 mục đích:
1. **Cross-reference:** "Cuốn X và cuốn Y đều nói về khái niệm này — họ đồng ý hay khác nhau?"
2. **Fill gap:** "Chương này reference đến khái niệm Z ở Ch. khác — tóm tắt nhanh Z."
3. **Challenge:** "Có phản biện nào với luận điểm này trong sources không?" (đặc biệt với NB3 — dùng Taleb làm contrarian)

### Bước 4 — Trong lúc Implement + Review (Bước 4-5 của sprint)
NotebookLM giờ là **tra từ điển nhanh**:
- "Công thức chính xác của Deflated Sharpe là gì?"
- "Điều kiện áp dụng block bootstrap là gì?"
- Verify claim của Claude khi review code.

---

## 5. Nguyên tắc bảo trì (Maintenance Rules)

### Khi nào update KNOWLEDGE_MAP này?
- Khi thêm sách mới vào thư viện → update mục 2, thêm vào NB tương ứng.
- Khi hoàn thành 1 sprint → không cần update (routing table giữ nguyên).
- Khi tạo notebook mới (VD: sau này có NB6 cho ML) → thêm mục 2 + update mục 3.

### Khi nào tạo notebook mới?
Chỉ tạo khi có **domain kiến thức mới** không fit vào 5 NB hiện tại. Ví dụ:
- Thêm ML/Deep Learning cho alpha → NB6 riêng (không nhét vào NB2)
- Thêm Options/Derivatives → NB riêng (khác paradigm hoàn toàn)
- **KHÔNG** tạo NB mới chỉ vì "notebook cũ nhiều source quá" — split file thay vì split notebook.

### Cross-listing rules
Một cuốn sách có thể ở nhiều NB nếu:
- Nó phục vụ **2 chức năng khác nhau** ở 2 sprint khác nhau (Chan Quant: Ch. 2-3 cho Alpha ở NB2, Ch. 6 cho Kelly ở NB4).
- Nó là **reference cross-cutting** (AFML Ch. 16 ở cả NB3 và NB5).

Cross-listing **không tốn quota** — NotebookLM cho phép upload cùng file nhiều lần.

### Warning: Confirmation bias
Nếu NB nào chỉ có sách "believer" (Chan, Lopez de Prado — pro-quant), phải bổ sung **contrarian voice** (Taleb, Malkiel). NB3 đã có Taleb. Các NB khác chưa cần thiết vì bản chất chúng technical hơn.

---

## 6. Quick Reference (in ra dán bàn làm việc)

```
┌────────────────────────────────────────────────┐
│                                                │
│   ĐANG LÀM SPRINT NÀO?                         │
│                                                │
│   ► Kelly / Position Sizing (3.4)  → NB4      │
│   ► Regime Detection (3.5b)        → NB2+NB3  │
│   ► DSR / Bootstrap (3.6b, 3.6c)   → NB3      │
│   ► Leverage / Risk of Ruin (3.7)  → NB4      │
│   ► Portfolio (P.1-P.3)            → NB5      │
│                                                │
│   QUY TẮC VÀNG:                                │
│   Bước 1 THEORY  → Sách trực tiếp             │
│   Bước 2-5       → NotebookLM lookup nhanh    │
│                                                │
└────────────────────────────────────────────────┘
```

---

**Kết:** Bản đồ này là công cụ, không phải luật. Nếu trong quá trình học anh thấy cần điều chỉnh (VD: 1 sprint dùng NB khác với đề xuất), cứ làm — và ghi lại lý do vào ADR của sprint đó. Đó là cách System Architect làm việc: **map luôn thay đổi theo territory**.
