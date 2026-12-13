# ADR-001: Data Engineering Module

> Status: Accepted | Date: 2026-06-14 | Module: 1/4

---

## 1. Mục tiêu module

**Câu hỏi gợi ý cho bạn:**
- Module này tồn tại để giải quyết "nỗi đau" gì trong workflow Quant?
- Nếu KHÔNG có module này, hệ thống của tôi sẽ gặp vấn đề gì?
- Output cuối cùng của module là gì? (Hãy mô tả dạng dữ liệu)

**Câu trả lời của bạn:**
- Module này đảm bảo (1) dữ liệu thô được bảo tồn bất khả xâm phạm, (2) dữ liệu đã xử lý sẵn sàng cho mọi module downstream, (3) tham số hệ thống có thể thay đổi mà không động vào source code.
---

## 2. Thiết kế đã chọn

**Câu hỏi gợi ý:**
- Mô tả luồng dữ liệu: từ đâu → qua đâu → ra đâu
- Các thành phần chính: file/class/folder nào, làm gì
- Vẽ sơ đồ ASCII đơn giản nếu cần

**Câu trả lời của bạn:**
(viết ở đây)
- Mô tả luồng dữ liệu: Từ Internet -> raw(lưu file CSV) -> cache(chuyển sang DataFrame) -> process(tính toán thêm các chỉ số như Return,.. và sẵn sàng sử dụng ngay)
- Các thành chính chính: file setting.yaml, ..
- sơ đồ ASCII đơn giản
```text
[Internet]
    ↓ download_to_raw()
[data/raw/*.csv]  ← bất khả xâm phạm
    ↓ load_with_cache()
[data/cache/*.pkl]  ← tăng tốc
    ↓ process_and_save()
[data/processed/*.parquet]  ← sẵn sàng cho Alpha
```
---

## 3. Lý do lựa chọn

**3a. Vì sao chia data thành 3 tầng raw / cache / processed?**
- vì ta cần lưu dữ liệu gốc, làm sạch và chuẩn hoá dữ liệu, tính toán và cho ra dữ liệu sẵn sàng dùng.

**3b. Vì sao tách config ra file YAML riêng, không hardcode trong code?**
- THứ nhất là để khi thay đổi mã, thời gian, chiến lược không phải vào hardcode tìm và sửa. Người đọc không thuần code cũng có thể hiểu được hệ thống đang chạy mã gì, chiến lược gì,..

**3c. Vì sao dùng Parquet cho processed/, không phải CSV?**
 - Vì Parquet "kiểu dữ liệu cho máy đọc" cho một kích thước file nhỏ hơn, tốc độ đọc dữ liệu nhanh hơn so với dạng CSV,

**3d. Vì sao đóng gói thành class DataHandler, không phải function rời?**
- Tạo 1 class như DataHandler vì viết 1 lần rồi gọi lên dùng khi nào cần, nhanh tiện hơn function.

---

## 4. Trade-off & những gì bị loại bỏ

**Câu hỏi gợi ý:**
- Có phương án nào KHÁC mà bạn biết nhưng KHÔNG chọn? Vì sao?
  (ví dụ: dùng database SQLite? Dùng API realtime? Cache bằng Redis?)
- Quyết định hiện tại có điểm yếu gì? Khi nào cần nâng cấp?
- Module này CHƯA xử lý vấn đề gì? (để biết sau cần bổ sung)

**Câu trả lời của bạn:**
Với mục tiêu hiện tại là học và xây dựng hệ thống backtest cho một mã cổ phiếu, kiến trúc `Raw CSV → Cache Pickle → Processed Parquet` là lựa chọn hợp lý.

### 1. Các phương án khác không được chọn

#### Database SQLite

Có thể lưu Raw và Processed trong các bảng SQLite.

**Không chọn vì:**

- Dữ liệu hiện tại nhỏ, chỉ gồm một vài mã cổ phiếu.
- Làm tăng độ phức tạp khi đọc, ghi và quản lý schema.
- File CSV và Parquet đã đáp ứng đủ nhu cầu.
- Khó trực tiếp kiểm tra Raw hơn CSV.

**Nên dùng khi:** quản lý nhiều mã, nhiều nguồn dữ liệu hoặc cần truy vấn dữ liệu thường xuyên.

#### API realtime hoặc WebSocket

Có thể liên tục nhận giá mới thay vì tải dữ liệu lịch sử bằng `yfinance`.

**Không chọn vì:**

- Hệ thống hiện phục vụ backtest, không phải giao dịch trực tiếp.
- Realtime yêu cầu xử lý kết nối, mất kết nối, độ trễ và dữ liệu thiếu.
- Thường cần API trả phí để có dữ liệu đáng tin cậy.

**Nên dùng khi:** chuyển sang paper trading hoặc live trading.

#### Redis Cache

Có thể dùng Redis thay cho file Pickle.

**Không chọn vì:**

- Redis cần chạy thêm một dịch vụ riêng.
- Cache hiện tại nhỏ và chỉ dùng trên một máy.
- Redis không giải quyết thêm giá trị đáng kể cho backtest hiện tại.

**Nên dùng khi:** nhiều tiến trình hoặc nhiều máy cần dùng chung cache.

#### Chỉ sử dụng Parquet, bỏ Raw và Cache

Đơn giản hơn vì chỉ quản lý một loại file.

**Không chọn vì:** mất sự phân biệt giữa dữ liệu gốc và dữ liệu đã biến đổi, khiến việc kiểm tra và tái tạo kết quả khó hơn.

---

### 2. Điểm yếu và thời điểm cần nâng cấp

#### Chỉ xử lý một ticker tại mỗi lần chạy

Cấu hình hiện dùng một giá trị:

```yaml
ticker: "NVDA"
```

Nâng cấp khi cần backtest danh mục nhiều cổ phiếu.

#### Processed filename không chứa khoảng ngày hoặc phiên bản xử lý

```python
f"{self.ticker}_processed.parquet"
```

Các lần chạy khác khoảng ngày sẽ ghi đè nhau. Nâng cấp khi cần giữ nhiều dataset hoặc so sánh nhiều thí nghiệm.

#### Cache chỉ kiểm tra thời gian chỉnh sửa file

`mtime` không phát hiện được mọi trường hợp file Raw bị hỏng hoặc nội dung bị chỉnh sửa nhưng timestamp không thay đổi. Nâng cấp bằng checksum hoặc metadata khi cần độ tin cậy cao.

#### Pickle phụ thuộc Python

Pickle khó chia sẻ với ngôn ngữ khác và không an toàn khi đọc từ nguồn không đáng tin cậy. Có thể thay bằng Parquet nếu hệ thống phát triển lớn hơn.

#### Toàn bộ dữ liệu được đọc vào RAM

Phù hợp dữ liệu daily nhỏ, nhưng không phù hợp với hàng nghìn ticker hoặc dữ liệu intraday. Khi đó cần database, partitioned Parquet hoặc xử lý theo từng phần.

---

### 3. Module chưa xử lý

#### Chất lượng dữ liệu

- Chưa phát hiện ngày giao dịch bị thiếu.
- Chưa xử lý giá trị bất thường và outlier.
- Chưa kiểm tra giá âm, volume âm hoặc OHLC không hợp lệ.
- Chưa xác thực các cột bắt buộc.

#### Dữ liệu thị trường

- Chưa hỗ trợ nhiều ticker.
- Chưa hỗ trợ nhiều timeframe như tuần, giờ hoặc phút.
- Chưa lưu metadata về nguồn và thời điểm tải.
- Chưa xử lý thay đổi ticker, cổ phiếu bị hủy niêm yết và survivorship bias.
- Chưa kiểm soát đầy đủ dividend, stock split và adjusted prices.

#### Độ tin cậy hệ thống

- Chưa xử lý file Cache hoặc Raw bị hỏng.
- Chưa retry khi Yahoo Finance tạm thời lỗi.
- Chưa có logging chính thức, hiện chỉ dùng `print`.
- Chưa có test tự động cho pipeline.
- Chưa validate nội dung `settings.yaml`.

#### Tránh sai lệch trong backtest

- Chưa ngăn look-ahead bias.
- Chưa chia train/test.
- Chưa kiểm soát việc dùng dữ liệu chưa tồn tại tại thời điểm giao dịch.
- Chưa lưu phiên bản dataset và logic xử lý để tái tạo kết quả.

Trong giai đoạn đầu, ưu tiên tiếp theo nên là **data validation, xử lý missing data/outlier và automated tests**. Database, Redis và realtime chưa cần thiết.

---

## 5. Bài học (Lessons Learned)

**Câu hỏi gợi ý:**
- Lỗi nào tôi đã gặp khi xây module này? (ví dụ: configs lồng nhau, MultiIndex columns)
- Nếu làm lại từ đầu, tôi sẽ thay đổi gì?

**Câu trả lời của bạn:**
- Ở cache hiện tại lấy từ Raw và chuyển thành -> lưu theo Ticker nhưng nếu tôi đổi thời gian lấy dữ liệu thì hệ thống vẫn hiểu và lấy ticker thời gian cũ.
=> đã nâng cấp.