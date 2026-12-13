# src/data/data_handler.py
# LOẠI: Infrastructure — AI viết
# MỤC ĐÍCH: Quản lý toàn bộ luồng dữ liệu raw → cache → processed

import pickle
import pandas as pd
import yfinance as yf
from pathlib import Path
from src.utils.config_loader import load_config


class DataHandler:
    OHLCV_COLUMNS = ["open", "high", "low", "close", "volume"]

    """
    Quản lý 3 tầng dữ liệu:
      raw/       ← tải về từ internet, không bao giờ sửa
      cache/     ← đọc nhanh, tiết kiệm thời gian
      processed/ ← OHLCV đã làm sạch, sẵn sàng cho Module 2
    """

    @staticmethod
    def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
        """Chuẩn hóa tên cột về chữ thường cho toàn bộ pipeline."""
        out = df.copy()
        out.columns = [str(col).strip().lower() for col in out.columns]
        return out

    def __init__(self, config: dict | None = None):
        """
        config : dict | None
            None  -> đọc configs/settings.yaml như cũ (HÀNH VI MẶC ĐỊNH, không đổi).
            dict  -> dùng thẳng config truyền vào, KHÔNG đọc file.

        VÌ SAO THÊM THAM SỐ NÀY (Sprint 3.5b — trả nợ kỹ thuật):
            Trước đây __init__ luôn tự gọi load_config() -> không thể xử lý
            nhiều ticker trong CÙNG một phiên nếu không sửa file settings.yaml.
            scripts/fetch_spy_extended.py phải dùng workaround "ghi đè rồi khôi
            phục" — rủi ro làm hỏng cấu hình dự án nếu tiến trình bị ngắt.

        TƯƠNG THÍCH NGƯỢC: mọi lời gọi DataHandler() hiện có chạy Y HỆT,
        vì config=None kích hoạt đúng nhánh load_config() cũ.
        """
        if config is None:
            config = load_config()

        # Thông tin cổ phiếu từ config
        self.ticker     = config["data"]["ticker"]
        self.start_date = config["data"]["start_date"]
        self.end_date   = config["data"]["end_date"]

        # Đường dẫn 3 tầng
        root = Path(__file__).resolve().parent.parent.parent
        self.raw_dir   = root / config["paths"]["raw"]
        self.cache_dir = root / config["paths"]["cache"]
        self.proc_dir  = root / config["paths"]["processed"]

        # Tạo thư mục nếu chưa có
        for d in [self.raw_dir, self.cache_dir, self.proc_dir]:
            d.mkdir(parents=True, exist_ok=True)

    # ─────────────────────────────────────────
    # TẦNG 1: RAW — Tải về và lưu dữ liệu gốc
    # ─────────────────────────────────────────
    def download_to_raw(self, overwrite: bool = False) -> Path:
        """
        Tải dữ liệu từ Yahoo Finance → lưu vào raw/.
        Mặc định KHÔNG ghi đè nếu file đã tồn tại (bảo vệ dữ liệu gốc).

        Args:
            overwrite: True = tải lại dù đã có file
        """
        filename = f"{self.ticker}_{self.start_date}_{self.end_date}.csv"
        filepath = self.raw_dir / filename

        if filepath.exists() and not overwrite:
            print(f"[raw] ✅ Đã có file: {filename} — bỏ qua tải lại")
            print(f"      Dùng overwrite=True nếu muốn tải lại dữ liệu mới")
            return filepath

        print(f"[raw] ⬇️  Đang tải {self.ticker} từ Yahoo Finance...")
        df = yf.download(
            self.ticker,
            start=self.start_date,
            end=self.end_date,
            auto_adjust=True,
            progress=False
        )

        # yfinance >= 1.0 trả về MultiIndex columns: ('Close', 'AAPL')
        # Cần làm phẳng và chuẩn hóa về schema chữ thường: 'close'
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = self._normalize_columns(df)

        if df.empty:
            raise ValueError(f"Không tải được dữ liệu cho {self.ticker}. "
                             f"Kiểm tra lại ticker hoặc kết nối mạng.")

        df.to_csv(filepath)
        print(f"[raw] 💾 Đã lưu {len(df)} ngày → {filepath.name}")
        return filepath

    # ─────────────────────────────────────────
    # TẦNG 2: CACHE — Đọc nhanh từ bộ nhớ đệm
    # ─────────────────────────────────────────
    def load_with_cache(self) -> pd.DataFrame:
        """
        Kiểm tra cache trước. Nếu có VÀ còn hợp lệ → đọc cache (nhanh ~10x).
        Nếu không → đọc raw → tạo cache cho lần sau.

        Cache hợp lệ khi CẢ 3 điều kiện thỏa mãn:
          (1) File cache tồn tại.
          (2) File raw tồn tại (raw = source of truth, cache không được
              tồn tại độc lập khi raw mất).
          (3) Cache KHÔNG cũ hơn raw file (phòng trường hợp raw được tải lại
              bằng overwrite=True → raw mới hơn → cache phải được tạo lại).
        """
        # Cache key chứa đầy đủ ticker + date range
        # Tránh bug: đổi ngày trong config mà vẫn đọc cache của ngày cũ
        cache_path = self.cache_dir / (
            f"{self.ticker}_{self.start_date}_{self.end_date}.pkl"
        )

        raw_file = self.raw_dir / (
            f"{self.ticker}_{self.start_date}_{self.end_date}.csv"
        )

        # Kiểm tra cache có hợp lệ không
        # Cache chỉ hợp lệ khi: cache tồn tại VÀ raw tồn tại VÀ cache >= raw
        # Nếu raw bị xóa → cache vô hiệu → tải lại raw → rebuild cache
        # (Nguyên tắc: Raw là source of truth, cache là derivative)
        cache_is_valid = (
            cache_path.exists()
            and raw_file.exists()
            and cache_path.stat().st_mtime >= raw_file.stat().st_mtime
        )

        cache_read_failed = False
        if cache_is_valid:
            print(f"[cache] ⚡ Cache hit — đọc từ {cache_path.name}")
            try:
                with open(cache_path, "rb") as f:
                    cached_df = pickle.load(f)
                df = self._normalize_columns(cached_df)

                # Chỉ ghi lại cache cũ nếu schema vẫn dùng tên cột chữ hoa.
                if list(df.columns) != list(cached_df.columns):
                    with open(cache_path, "wb") as f:
                        pickle.dump(df, f)
                return df
            except Exception as exc:
                cache_read_failed = True
                print(
                    f"[cache] ⚠️  Cache không đọc được ({type(exc).__name__}) "
                    "— rebuild từ raw"
                )

        # Cache miss, stale, hoặc raw bị mất → cần rebuild
        if cache_read_failed:
            pass
        elif cache_path.exists() and not raw_file.exists():
            print(f"[cache] ⚠️  Raw bị mất — cache không đáng tin, tải lại raw")
        elif cache_path.exists():
            print(f"[cache] 🔄 Cache stale — raw mới hơn, tạo lại cache")
        else:
            print(f"[cache] 🔄 Cache miss — đọc từ raw/")

        if not raw_file.exists():
            print(f"[cache] ⚠️  Chưa có raw data — tự động tải về...")
            self.download_to_raw()

        df = pd.read_csv(raw_file, index_col=0, parse_dates=True, header=[0])
        df = self._normalize_columns(df)
        # Ép các cột giá về dạng số (phòng trường hợp CSV lưu sai format)
        for col in self.OHLCV_COLUMNS:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")

        # Lưu cache mới
        with open(cache_path, "wb") as f:
            pickle.dump(df, f)
        print(f"[cache] 💾 Đã lưu cache → {cache_path.name}")

        return df

    # ─────────────────────────────────────────
    # TẦNG 3: PROCESSED — Làm sạch OHLCV
    # ─────────────────────────────────────────
    def process_and_save(self) -> pd.DataFrame:
        """
        Làm sạch và lưu đúng 5 cột OHLCV dưới dạng Parquet.
        Các feature tài chính được tính riêng bởi Module 2.
        """
        df = self.load_with_cache()

        missing_columns = [
            col for col in self.OHLCV_COLUMNS if col not in df.columns
        ]
        if missing_columns:
            raise ValueError(
                f"Thiếu cột OHLCV bắt buộc: {missing_columns}. "
                f"Có sẵn: {list(df.columns)}"
            )

        # Chỉ phát hành schema OHLCV; mọi feature thuộc trách nhiệm Module 2.
        df = df.loc[:, self.OHLCV_COLUMNS].dropna()

        # Lưu Parquet (nhỏ hơn CSV 5x, đọc nhanh hơn 10x)
        out_path = self.proc_dir / f"{self.ticker}_processed.parquet"
        df.to_parquet(out_path)
        print(f"[processed] ✅ Đã lưu {len(df)} ngày → {out_path.name}")

        return df

    # ─────────────────────────────────────────
    # HÀM TIỆN ÍCH — Chạy toàn bộ pipeline 1 lệnh
    # ─────────────────────────────────────────
    def run_pipeline(self) -> pd.DataFrame:
        """
        Chạy toàn bộ: download → cache → process.
        Đây là hàm bạn sẽ gọi mỗi khi cần dữ liệu mới.
        """
        print(f"\n{'='*50}")
        print(f"  DATA PIPELINE: {self.ticker}")
        print(f"  {self.start_date} → {self.end_date}")
        print(f"{'='*50}")
        self.download_to_raw()
        df = self.process_and_save()
        print(f"\n✅ Pipeline hoàn thành! Shape: {df.shape}")
        print(df.tail(3))
        return df


# Test khi chạy trực tiếp
if __name__ == "__main__":
    handler = DataHandler()
    df = handler.run_pipeline()
