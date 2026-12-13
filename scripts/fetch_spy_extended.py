"""
scripts/fetch_spy_extended.py
=============================
Sprint 3.5b — Chuẩn bị dữ liệu: SPY 2007-2024

VÌ SAO ĐỔI DỮ LIỆU (quyết định Architect, Q7 Sprint 3.5b)
----------------------------------------------------------
ORCL 2020-2024 (~1257 bar) có hai điểm yếu cho Regime Detection:
  1. THIẾU BEAR MARKET DÀI. Có COVID crash (ngắn) và 2022 (nhẹ), nhưng không có
     một chu kỳ gấu kéo dài. Dạy máy nhận diện 4 mùa mà chỉ cho xem ảnh mùa hè.
  2. KURTOSIS 15.2 — cực đoan cho một tài sản đơn lẻ. Đã khiến mVaR NaN 164/164
     ở Sprint 3.2b (Meta-21).

SPY 2007-2024 (~4500 bar) chứa ĐỦ regime để phân biệt:
     2007-2009  bear + crisis  (GFC, drawdown ~-55%)
     2009-2015  bull kéo dài
     2015-2016  sideway
     2018 Q4    bear ngắn
     2020 Q1    crisis (COVID)
     2020-2021  bull mạnh
     2022       bear kéo dài
     2023-2024  hồi phục

CHI PHÍ ĐÃ CHẤP NHẬN (Architect duyệt)
    - Kết quả 3.5b KHÔNG so trực tiếp được với ADR 3.1-3.2b (khác dữ liệu).
    - Grid 164 cấu hình Sprint 3.5 phải chạy lại trên SPY nếu muốn tái dùng.

CÁCH LÀM: dùng config injection — DataHandler(config=...) — nên KHÔNG đụng vào
configs/settings.yaml. Cấu hình dự án giữ nguyên tuyệt đối.

  (Bản đầu của script phải dùng workaround "ghi đè settings.yaml rồi khôi phục"
   vì DataHandler.__init__() chưa nhận tham số. Nợ kỹ thuật đó đã được trả ở
   cuối Sprint 3.5b — xem ADR-3.5b.)

Chạy:  python -m scripts.fetch_spy_extended
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data.data_handler import DataHandler

TICKER = "SPY"
START = "2007-01-01"
END = "2024-12-31"


def main() -> None:
    # Đọc settings.yaml chỉ để LẤY paths (raw/cache/processed) — không ghi lại.
    base = yaml.safe_load(
        (ROOT / "configs" / "settings.yaml").read_text(encoding="utf-8")
    )
    cfg = {
        "data": {"ticker": TICKER, "start_date": START, "end_date": END},
        "paths": base["paths"],
    }

    print(f"Fetch {TICKER}  {START} → {END}")
    print("(dùng lại DataHandler của Module 1: raw → cache → processed)\n")

    df = DataHandler(config=cfg).run_pipeline()

    out = ROOT / "data" / "processed" / f"{TICKER}_processed.parquet"
    print(f"\n✓ {out.relative_to(ROOT)}")
    print(f"  {len(df)} bar  |  {df.index[0].date()} → {df.index[-1].date()}")

    # ── Kiểm nhanh: dữ liệu có ĐỦ REGIME không? ──
    close = df["close"] if "close" in df.columns else df["Close"]
    ret = close.pct_change(fill_method=None).dropna()
    eq = (1 + ret).cumprod()
    dd = (eq - eq.cummax()) / eq.cummax()

    print("\n── Kiểm tra độ phong phú regime ──")
    print(f"  Max drawdown toàn kỳ : {dd.min():.1%}")
    print(f"  Excess kurtosis      : {ret.kurt():.2f}   (ORCL: 15.20)")
    print(f"  Skewness             : {ret.skew():.2f}")
    print(f"  Số năm               : {len(df) / 252:.1f}")

    # ── Hai góc nhìn drawdown, KHÁC NHAU và đều cần thiết ──
    #
    # Cột A "tới đỉnh lịch sử": dd tính từ đỉnh MỌI THỜI ĐẠI -> cho thấy hố cũ
    #   mất bao lâu mới lấp xong. Năm 2010 hiện -30% KHÔNG nghĩa là 2010 sụt 30%,
    #   mà là trong 2010 equity vẫn còn thấp hơn đỉnh 2007 tới 30%.
    #
    # Cột B "trong nội bộ năm": reset đỉnh mỗi đầu năm -> đo cú sụt THỰC SỰ
    #   xảy ra trong chính năm đó.
    #
    # (Bản đầu của script chỉ có cột A nhưng dán nhãn "drawdown từng năm" ->
    #  gây hiểu nhầm. Giữ cả hai để không đọc lệch.)
    print("\n  A = khoảng cách tới ĐỈNH LỊCH SỬ, sâu nhất trong năm")
    print("  B = drawdown TRONG NỘI BỘ năm (reset đỉnh mỗi đầu năm)\n")
    print(f"    {'năm':<6}{'A':>9}{'B':>9}   (thanh = B)")
    for year, grp in ret.groupby(ret.index.year):
        a = dd.loc[grp.index].min()
        eq_y = (1 + grp).cumprod()
        b = ((eq_y - eq_y.cummax()) / eq_y.cummax()).min()
        bar = "█" * int(abs(b) * 40)
        print(f"    {year:<6}{a:>9.1%}{b:>9.1%}   {bar}")

    if dd.min() > -0.30:
        print("\n  ⚠️ Không thấy bear market sâu — kiểm lại khoảng thời gian.")
    else:
        print("\n  ✓ Có bear market sâu → đủ regime để phân biệt.")

    if ret.kurt() > 10:
        print(f"  ⚠️ Excess kurtosis {ret.kurt():.1f} vẫn RẤT CAO — index không hề")
        print("     'hiền' hơn cổ phiếu đơn lẻ về đuôi. mVaR Cornish-Fisher nhiều")
        print("     khả năng vẫn NaN (Meta-21 mạnh hơn ta tưởng).")


if __name__ == "__main__":
    main()
