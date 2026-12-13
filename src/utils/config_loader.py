# src/utils/config_loader.py
# LOẠI: Infrastructure — AI viết, bạn chỉ cần hiểu mục đích
# MỤC ĐÍCH: Đọc settings.yaml, trả về dict để các module khác dùng

import yaml
from pathlib import Path

# Tự động tìm thư mục gốc project dù chạy lệnh từ đâu
# __file__ = vị trí file này (src/utils/config_loader.py)
# .parent x3: utils → src → Quant_Trading (gốc)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def load_config(path: str = "configs/settings.yaml") -> dict:
    """
    Đọc file YAML và trả về dictionary cấu hình.
    Đường dẫn luôn tính từ gốc project.
    """
    full_path = PROJECT_ROOT / path

    if not full_path.exists():
        raise FileNotFoundError(
            f"Không tìm thấy file config tại: {full_path}\n"
            f"Hãy kiểm tra file configs/settings.yaml đã tồn tại chưa."
        )

    with open(full_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    return config


# Test nhanh khi chạy file này trực tiếp
if __name__ == "__main__":
    config = load_config()
    print("✅ Config loaded thành công!")
    print(f"   Ticker    : {config['data']['ticker']}")
    print(f"   Từ ngày   : {config['data']['start_date']}")
    print(f"   Đến ngày  : {config['data']['end_date']}")
    print(f"   Vốn đầu   : {config['risk']['initial_capital']:,} USD")