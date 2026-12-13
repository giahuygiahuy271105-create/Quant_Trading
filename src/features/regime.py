"""
src/features/regime.py
======================
Sprint 3.5b — Regime Detection (rule-based, 2 trục trực giao)

VÌ SAO TỒN TẠI
--------------
5 sprint trước chạy mọi backtest như thể thị trường là MỘT KHỐI đồng nhất.
Ta tính một Sharpe, một CVaR cho cả giai đoạn — trộn chung crash, hồi phục
và sideway. Giống lấy nhiệt độ trung bình của bệnh nhân lúc sốt 40°C và lúc
hạ thân nhiệt 34°C rồi kết luận "37°C, khoẻ mạnh".

D23 ("con cua 2 càng") và D24 ("chiếc áo mưa") đã cho thấy: KHÔNG có chiến lược
tốt mọi lúc, chỉ có chiến lược tốt cho từng LOẠI THỜI TIẾT. Module này là cỗ máy
NHẬN RA thời tiết đó.

HAI TRỤC TRỰC GIAO (tinh thần Sprint 3.2b)
-------------------------------------------
    Trục HƯỚNG (trend) : lên / ngang / xuống      <- SMA 50 vs 200
    Trục BIẾN ĐỘNG(vol): êm / bão                 <- ATR percentile

Hai trục độc lập -> ma trận 3x2 = 6 ô. Ẩn dụ đi biển: hướng gió và sức gió là
hai chuyện khác nhau; gió xuôi mà bão thì vẫn phải hạ buồm.

⚠️ THAM SỐ KHOÁ TRƯỚC KHI NHÌN KẾT QUẢ (chống data-snooping)
    SMA_SHORT=50, SMA_LONG=200      — chuẩn ngành, đã dùng ở Module 2
    SIDEWAY_ATR_MULT=1.0            — baseline; 0.5/1.5 chỉ để kiểm ĐỘ NHẠY
    VOL_PERCENTILE=0.70             — Architect chốt
    VOL_WINDOW=252                  — 1 năm; 20 quá ngắn để định nghĩa "chế độ"
    ATR_N=14                        — kế thừa Sprint 3.5

ANTI-LOOK-AHEAD
    Mọi ngưỡng đều ROLLING (chỉ từ quá khứ). Không dùng percentile toàn cục —
    ngày 1/2007 không thể biết vol trung vị của cả 2007-2024.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.risk.atr import compute_atr

# ── Tham số khoá ──
SMA_SHORT = 50
SMA_LONG = 200
SIDEWAY_ATR_MULT = 1.0      # |SMA50-SMA200| / ATR < mult  -> sideway
VOL_PERCENTILE = 0.70       # ATR rank >= 70th -> vol cao
VOL_WINDOW = 252            # cửa sổ so sánh percentile (1 năm giao dịch)
ATR_N = 14
MIN_REGIME_BARS = 250       # dưới ngưỡng này -> gắn cờ low_regime_sample

# ── Nhãn ──
TREND_UP, TREND_SIDE, TREND_DOWN = 1.0, 0.0, -1.0
VOL_LOW, VOL_HIGH = 0.0, 1.0

REGIME_NAMES = {
    (TREND_UP, VOL_LOW): "bull_calm",
    (TREND_UP, VOL_HIGH): "bull_storm",
    (TREND_SIDE, VOL_LOW): "sideway_calm",
    (TREND_SIDE, VOL_HIGH): "sideway_storm",
    (TREND_DOWN, VOL_LOW): "bear_calm",
    (TREND_DOWN, VOL_HIGH): "bear_storm",
}


def detect_trend_regime(
    df: pd.DataFrame,
    sma_short: int = SMA_SHORT,
    sma_long: int = SMA_LONG,
    sideway_atr_mult: float = SIDEWAY_ATR_MULT,
    atr_n: int = ATR_N,
) -> pd.Series:
    """
    Trục HƯỚNG: +1 uptrend / 0 sideway / -1 downtrend.

    MAPPING công thức <-> code:
        gap        = |SMA_50 - SMA_200|            -> (sma_s - sma_l).abs()
        gap_in_atr = gap / ATR_14                  -> gap / atr
        sideway    khi gap_in_atr < mult           -> mask_side

    VÌ SAO CHIA CHO ATR (Architect đề xuất, thay cho ngưỡng %/giá):
        Ngưỡng "%giá" gắn với ĐỘ ĐẮT của cổ phiếu, không gắn với NHỊP THỞ của nó.
        Cổ phiếu ATR 1%/ngày: chênh 2% = 2 ngày biến động -> thật sự sát.
        Cổ phiếu ATR 4%/ngày: chênh 2% = nửa ngày biến động -> đang dính chặt,
        nhưng ngưỡng %/giá lại bảo "không sideway".
        Chia cho ATR -> không thứ nguyên, TỰ CO GIÃN theo từng mã.
        Cùng nguyên lý stop-loss k*ATR ở Sprint 3.5.

    Trả NaN trong warm-up (chưa đủ SMA_LONG hoặc ATR bar).
    """
    close, high, low = df["close"], df["high"], df["low"]

    sma_s = close.rolling(sma_short, min_periods=sma_short).mean()
    sma_l = close.rolling(sma_long, min_periods=sma_long).mean()
    atr = compute_atr(high, low, close, n=atr_n)

    gap = (sma_s - sma_l).abs()
    # NaN over zero: ATR=0 (giá đứng im) -> không kết luận được
    gap_in_atr = gap / atr.replace(0.0, np.nan)

    regime = pd.Series(np.nan, index=close.index, name="trend_regime")
    valid = sma_s.notna() & sma_l.notna() & gap_in_atr.notna()

    mask_side = valid & (gap_in_atr < sideway_atr_mult)
    mask_up = valid & ~mask_side & (sma_s > sma_l)
    mask_down = valid & ~mask_side & (sma_s < sma_l)

    regime[mask_side] = TREND_SIDE
    regime[mask_up] = TREND_UP
    regime[mask_down] = TREND_DOWN
    return regime


def detect_vol_regime(
    df: pd.DataFrame,
    percentile: float = VOL_PERCENTILE,
    window: int = VOL_WINDOW,
    atr_n: int = ATR_N,
) -> pd.Series:
    """
    Trục BIẾN ĐỘNG: 1.0 vol cao / 0.0 vol thấp.

    MAPPING:
        atr_pct   = ATR / close                    -> chuẩn hoá theo giá
        rank_t    = phân vị của atr_pct_t trong    -> rolling(window).rank(pct=True)
                    `window` bar GẦN NHẤT
        vol cao   khi rank_t >= percentile

    VÌ SAO WINDOW = 252 CHỨ KHÔNG PHẢI 20:
        "Chế độ" biến động là khái niệm DÀI HẠN. Nếu chỉ so với 20 ngày qua thì
        giữa tháng bão, mọi ngày đều vol cao -> rank ~50th -> hệ thống báo
        "bình thường" NGAY GIỮA KHỦNG HOẢNG. Giống hỏi "hôm nay nóng bất thường
        không?" mà chỉ so với 20 ngày qua giữa tháng 6.

    ANTI-LOOK-AHEAD: rolling rank chỉ nhìn `window` bar TRƯỚC ĐÓ + bar hiện tại.

    ⚠️ HẠN CHẾ ĐÃ BIẾT — "QUEN DẦN VỚI BÃO" (verified bằng test):
        Khi cơn bão KÉO DÀI gần bằng `window`, chính nó trở thành "bình thường
        mới" -> rank tụt xuống dưới percentile -> hệ thống báo VOL THẤP ngay
        GIỮA cơn bão. Đo trên dữ liệu giả (bão 200 bar, window 252):
            đầu bão  (bar 600-680): 100% nhãn HIGH
            cuối bão (bar 720-800):  ~64% nhãn HIGH
        Đây là bản chất của MỌI thước đo TƯƠNG ĐỐI, không phải bug. Muốn tránh
        thì phải dùng ngưỡng TUYỆT ĐỐI (vd ATR% > 2%), nhưng ngưỡng tuyệt đối
        lại không co giãn giữa các tài sản — đánh đổi ngược lại.
        Thực tế: 2008 (bão ~1 năm) sẽ bị ảnh hưởng đúng kiểu này trên SPY.
    """
    close, high, low = df["close"], df["high"], df["low"]
    atr = compute_atr(high, low, close, n=atr_n)
    atr_pct = atr / close.replace(0.0, np.nan)

    # rank(pct=True) của phần tử CUỐI trong mỗi cửa sổ -> vị trí tương đối
    rank = atr_pct.rolling(window, min_periods=window).apply(
        lambda w: pd.Series(w).rank(pct=True).iloc[-1], raw=True
    )

    regime = pd.Series(np.nan, index=close.index, name="vol_regime")
    regime[rank.notna() & (rank >= percentile)] = VOL_HIGH
    regime[rank.notna() & (rank < percentile)] = VOL_LOW
    return regime


def detect_regime_2d(
    df: pd.DataFrame,
    sma_short: int = SMA_SHORT,
    sma_long: int = SMA_LONG,
    sideway_atr_mult: float = SIDEWAY_ATR_MULT,
    percentile: float = VOL_PERCENTILE,
    window: int = VOL_WINDOW,
    atr_n: int = ATR_N,
) -> pd.DataFrame:
    """
    Kết hợp 2 trục -> ma trận 3x2 = 6 ô.

    Trả DataFrame: trend_regime, vol_regime, regime_name.
    regime_name = NaN nếu một trong hai trục còn warm-up.
    """
    trend = detect_trend_regime(df, sma_short, sma_long, sideway_atr_mult, atr_n)
    vol = detect_vol_regime(df, percentile, window, atr_n)

    names = pd.Series(np.nan, index=df.index, dtype=object, name="regime_name")
    both = trend.notna() & vol.notna()
    for (t, v), label in REGIME_NAMES.items():
        names[both & (trend == t) & (vol == v)] = label

    return pd.DataFrame({
        "trend_regime": trend,
        "vol_regime": vol,
        "regime_name": names,
    })


def summarize_regimes(regime_df: pd.DataFrame) -> pd.DataFrame:
    """
    Phân bố số bar mỗi regime + cờ low_regime_sample.

    Ô nào < MIN_REGIME_BARS (~1 năm giao dịch) -> cờ True: mọi metric tính trong
    ô đó CỰC NHIỄU, đọc phải kèm hoài nghi. Cùng tinh thần low_sample (3.2b) và
    Meta-19: metric mới phải được kiểm ở vùng biên.

    ⚠️ Ô "sideway_storm" bản chất hiếm (sideway thường đi với vol thấp) -> đây là
    ô nhiều khả năng bị gắn cờ nhất.
    """
    counts = regime_df["regime_name"].value_counts()
    total = int(regime_df["regime_name"].notna().sum())

    rows = []
    for label in REGIME_NAMES.values():
        n = int(counts.get(label, 0))
        rows.append({
            "regime": label,
            "n_bars": n,
            "pct": n / total if total else np.nan,
            "n_years": n / 252,
            "low_regime_sample": n < MIN_REGIME_BARS,
        })
    out = pd.DataFrame(rows).set_index("regime")
    out.attrs["n_labeled"] = total
    out.attrs["n_warmup"] = int(regime_df["regime_name"].isna().sum())
    return out


def count_regime_episodes(regime_df: pd.DataFrame) -> pd.Series:
    """
    Đếm số ĐOẠN liên tục của mỗi regime (không phải số bar).

    VÌ SAO CẦN: 300 bar nằm trong 1 đoạn liền mạch khác hẳn 300 bar rải thành
    60 đoạn 5-bar. Cái sau nghĩa là detector đang NHẤP NHÁY (whipsaw), nhãn
    regime không ổn định -> mọi kết luận per-regime đều đáng ngờ.

    Đây là thước đo CHẤT LƯỢNG của regime detector, không phải của chiến lược.
    """
    names = regime_df["regime_name"]
    changed = names != names.shift(1)
    episode_id = changed.cumsum()
    first_of_episode = names.groupby(episode_id).first().dropna()
    return first_of_episode.value_counts()
