"""
src/risk/stops.py — Stop-loss cấp VỊ THẾ (Sprint 3.5)

Hai chế độ (đã chốt ở Bước 2/3):
    mode='atr_fixed'  — sàn cố định tại entry - k*ATR_entry. Vai trò: chặn thảm hoạ.
    mode='trailing'   — sàn trượt theo đỉnh đã đạt, KHÔNG BAO GIỜ lùi. Vai trò: khoá lời.

CÔNG THỨC (Specs Sprint 3.5):

    (F1) ATR freeze tại entry:      atr_e = ATR_{t_entry - 1}
    (F2) Entry price:               P_entry = Close_{t_entry - 1}
    (F3) Stop cố định (long):       S = P_entry - k * atr_e
         Stop cố định (short):      S = P_entry + k * atr_e
    (F4) Trailing (long):           S_t = max( S_{t-1},  max(High_entry..t) - k*atr_e )
         Trailing (short):          S_t = min( S_{t-1},  min(Low_entry..t)  + k*atr_e )
    (F5) Trigger (long):            Low_t  <= S_t
         Trigger (short):           High_t >= S_t
    (F6) Fill giá (long):           P_fill = min(S_t, Open_t)     # gap-aware
         Fill giá (short):          P_fill = max(S_t, Open_t)
    (F7) Return của bar bị stop:    r_t = P_fill / Close_{t-1} - 1
    (F8) Re-entry lock (signal-reset): sau stop-out theo hướng d, KHOÁ mọi lệnh
         cùng hướng d cho tới khi signal đổi sang 0 hoặc -d (tín hiệu MỚI).

══════════════════════════════════════════════════════════════════════
CHỐNG LOOK-AHEAD — 3 lá chắn (đây là rủi ro số 1 của Sprint 3.5)
══════════════════════════════════════════════════════════════════════
  L1. ATR và entry price đều lấy tại t-1  (F1, F2) -> không dùng data tương lai.
  L2. Trong MỖI bar: KIỂM TRA trigger TRƯỚC, CẬP NHẬT trailing SAU.
      Lý do: nếu nâng stop bằng High_t rồi mới so Low_t trong cùng bar, ta ngầm
      giả định đỉnh xảy ra TRƯỚC đáy — mà daily OHLC không cho biết thứ tự đó.
  L3. Không bao giờ giả định fill tốt hơn Open (F6) -> gap luôn làm ta thiệt.

INPUT CONTRACT (quan trọng):
    `position` truyền vào PHẢI là vị thế NẮM GIỮ TRONG bar t, tức là đã được
    engine .shift(1). Module này KHÔNG tự shift (giữ contract "Engine owns shift(1)").
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

VALID_MODES = ("atr_fixed", "trailing")
VALID_TRIGGERS = ("intrabar", "close")


@dataclass
class StopConfig:
    """Tham số stop-loss. k và n do Architect chốt ở Bước 2 (k grid, n=14)."""
    k: float = 1.5                 # bội số ATR — "khoảng thở" cho vị thế
    n: int = 14                    # lookback ATR
    mode: str = "atr_fixed"        # 'atr_fixed' | 'trailing'
    atr_method: str = "sma"        # 'sma' (Specs) | 'wilder' (đối chiếu TA-Lib)
    trigger: str = "intrabar"      # 'intrabar' (lệnh stop đặt sẵn) | 'close' (MOC)
    lock_after_stop: bool = True   # F8: khoá re-entry cùng hướng tới khi signal reset
    exit_slippage: float = 0.0     # ⚠ mặc định 0.0 — xem cảnh báo DOUBLE-COUNT bên dưới
    require_atr: bool = True       # True: không vào lệnh khi ATR còn NaN (warm-up)

    def validate(self) -> None:
        if self.k <= 0:
            raise ValueError(f"k phải > 0, nhận k={self.k}")
        if self.n <= 0:
            raise ValueError(f"n phải > 0, nhận n={self.n}")
        if self.mode not in VALID_MODES:
            raise ValueError(f"mode phải thuộc {VALID_MODES}, nhận '{self.mode}'")
        if self.trigger not in VALID_TRIGGERS:
            raise ValueError(
                f"trigger phải thuộc {VALID_TRIGGERS}, nhận '{self.trigger}'"
            )
        if self.exit_slippage < 0:
            raise ValueError("exit_slippage không được âm")


@dataclass
class _PositionState:
    """State của MỘT vị thế đang mở. Sống trong vòng lặp, chết khi thoát."""
    direction: int          # +1 long / -1 short
    entry_price: float      # F2
    atr_entry: float        # F1 (freeze)
    stop_level: float       # F3 / F4
    extreme: float          # đỉnh cao nhất (long) / đáy thấp nhất (short) đã đạt


def _check_trigger(
    direction: int,
    stop_level: float,
    open_t: float,
    high_t: float,
    low_t: float,
    close_t: float,
    config: StopConfig,
) -> tuple[bool, float]:
    """
    F5 + F6 — phát hiện chạm stop và xác định giá khớp.

    trigger='intrabar'  (lệnh stop ĐẶT SẴN ở broker)
        long : Low_t  <= S  ->  P_fill = min(S, Open_t)     # gap-aware
        short: High_t >= S  ->  P_fill = max(S, Open_t)
        Đặc tính: bắt được cú sập trong phiên, NHƯNG dính râu nến & stop hunting.

    trigger='close'     (market-on-close: chỉ kiểm tra cuối phiên)
        long : Close_t <= S ->  P_fill = Close_t
        short: Close_t >= S ->  P_fill = Close_t
        Đặc tính: miễn nhiễm râu nến, NHƯNG phơi trần cả phiên trước cú sập.
        Không look-ahead: quyết định VÀ khớp lệnh đều tại Close_t.
    """
    if direction > 0:
        if config.trigger == "intrabar":
            triggered = low_t <= stop_level
            fill = min(stop_level, open_t)
        else:
            triggered = close_t <= stop_level
            fill = close_t
        fill *= (1.0 - config.exit_slippage)
    else:
        if config.trigger == "intrabar":
            triggered = high_t >= stop_level
            fill = max(stop_level, open_t)
        else:
            triggered = close_t >= stop_level
            fill = close_t
        fill *= (1.0 + config.exit_slippage)
    return bool(triggered), float(fill)


def apply_stops(
    ohlc: pd.DataFrame,
    position: pd.Series,
    config: StopConfig | None = None,
    atr: pd.Series | None = None,
) -> pd.DataFrame:
    """
    Chạy state machine stop-loss trên toàn chuỗi.

    Parameters
    ----------
    ohlc : DataFrame có cột 'open', 'high', 'low', 'close' (snake_case).
    position : Series vị thế NẮM GIỮ trong bar t (ĐÃ shift(1) bởi engine).
               Giá trị liên tục [-1, +1] từ sizing layer. NaN được coi là flat.
    config : StopConfig.
    atr : ATR tính sẵn (tuỳ chọn). Nếu None sẽ tự tính từ ohlc.

    Returns
    -------
    DataFrame, cùng index, các cột:
        position_out          : vị thế SAU khi áp stop (thứ engine phải dùng)
        stop_level            : mức stop có hiệu lực trong bar t (NaN nếu flat)
        stopped               : True nếu stop kích hoạt tại bar t
        exit_price            : giá fill (NaN nếu không stop)
        override_asset_return : F7 — engine PHẢI dùng thay cho close-to-close
                                return ở bar bị stop (NaN ở các bar khác)
        exit_reason           : '' | 'signal' | 'stop_atr' | 'stop_trailing'
                                | 'locked' | 'no_atr' | 'no_entry_price'
        locked_dir            : hướng đang bị khoá re-entry (0 nếu tự do)
    """
    config = config or StopConfig()
    config.validate()

    required = {"open", "high", "low", "close"}
    missing = required - set(ohlc.columns)
    if missing:
        raise ValueError(f"ohlc thiếu cột: {sorted(missing)}")
    if not ohlc.index.equals(position.index):
        raise ValueError("ohlc và position phải cùng index")

    if atr is None:
        try:
            from .atr import compute_atr
        except ImportError:  # chạy như script rời (test cục bộ)
            from atr import compute_atr
        atr = compute_atr(
            ohlc["high"], ohlc["low"], ohlc["close"],
            n=config.n, method=config.atr_method,
        )

    op = ohlc["open"].to_numpy(dtype=float)
    hi = ohlc["high"].to_numpy(dtype=float)
    lo = ohlc["low"].to_numpy(dtype=float)
    cl = ohlc["close"].to_numpy(dtype=float)
    atr_v = atr.to_numpy(dtype=float)
    pos_in = position.to_numpy(dtype=float)
    n_bars = len(ohlc)

    # ── Output buffers: NaN/'' là mặc định theo convention ──
    position_out = np.full(n_bars, np.nan)
    stop_level_out = np.full(n_bars, np.nan)
    stopped_out = np.zeros(n_bars, dtype=bool)
    exit_price_out = np.full(n_bars, np.nan)
    override_ret_out = np.full(n_bars, np.nan)
    exit_reason_out = np.array([""] * n_bars, dtype=object)
    locked_dir_out = np.zeros(n_bars, dtype=int)

    state: _PositionState | None = None
    locked_dir: int = 0          # F8 — hướng đang bị khoá (0 = tự do)
    stop_tag = "stop_trailing" if config.mode == "trailing" else "stop_atr"

    for t in range(n_bars):
        desired = pos_in[t]

        # ── NaN trong signal (warm-up) -> flat, đóng state, giữ NaN ở output ──
        if np.isnan(desired):
            state = None
            position_out[t] = np.nan
            locked_dir_out[t] = locked_dir
            continue

        dir_desired = int(np.sign(desired))

        # ── (1) Signal đổi hướng/về 0 -> vị thế cũ đã đóng ở Close_{t-1} ──
        if state is not None and dir_desired != state.direction:
            state = None
            if dir_desired == 0:
                exit_reason_out[t] = "signal"

        # ── (2) Signal reset -> MỞ KHOÁ (F8) ──
        if locked_dir != 0 and dir_desired != locked_dir:
            locked_dir = 0

        # ── (3) Đang giữ vị thế cùng hướng -> kiểm tra stop ──
        if state is not None:
            s = state.stop_level
            stop_level_out[t] = s

            triggered, fill = _check_trigger(
                state.direction, s, op[t], hi[t], lo[t], cl[t], config
            )                                              # F5 + F6

            if triggered:
                # Vẫn NẮM vị thế trong bar t (từ Close_{t-1} tới lúc fill),
                # nhưng return của bar này bị thay bằng F7.
                position_out[t] = desired
                stopped_out[t] = True
                exit_price_out[t] = fill
                override_ret_out[t] = fill / cl[t - 1] - 1.0   # F7
                exit_reason_out[t] = stop_tag

                if config.lock_after_stop:                     # F8 (tuỳ chọn)
                    locked_dir = state.direction
                state = None
                locked_dir_out[t] = locked_dir
                continue

            # ── L2: cập nhật trailing SAU khi đã kiểm tra trigger ──
            if config.mode == "trailing":
                if state.direction > 0:
                    state.extreme = max(state.extreme, hi[t])
                    state.stop_level = max(
                        state.stop_level,
                        state.extreme - config.k * state.atr_entry,   # F4 long
                    )
                else:
                    state.extreme = min(state.extreme, lo[t])
                    state.stop_level = min(
                        state.stop_level,
                        state.extreme + config.k * state.atr_entry,   # F4 short
                    )

            position_out[t] = desired
            locked_dir_out[t] = locked_dir
            continue

        # ── (4) Đang flat: có muốn vào lệnh không? ──
        if dir_desired == 0:
            position_out[t] = 0.0
            locked_dir_out[t] = locked_dir
            continue

        if locked_dir != 0 and dir_desired == locked_dir:
            position_out[t] = 0.0                          # F8: bị khoá, đứng ngoài
            exit_reason_out[t] = "locked"
            locked_dir_out[t] = locked_dir
            continue

        if t == 0:                                         # không có Close_{t-1}
            position_out[t] = 0.0
            exit_reason_out[t] = "no_entry_price"
            continue

        entry_price = cl[t - 1]                            # F2
        atr_entry = atr_v[t - 1]                           # F1 (freeze)

        if np.isnan(atr_entry) or np.isnan(entry_price):
            if config.require_atr:
                position_out[t] = 0.0                      # không giữ vị thế "trần"
                exit_reason_out[t] = "no_atr"
                locked_dir_out[t] = locked_dir
                continue
            position_out[t] = desired                      # vào lệnh KHÔNG stop
            locked_dir_out[t] = locked_dir
            continue

        # ── Mở vị thế mới ──
        if dir_desired > 0:
            init_stop = entry_price - config.k * atr_entry   # F3 long
        else:
            init_stop = entry_price + config.k * atr_entry   # F3 short

        state = _PositionState(
            direction=dir_desired,
            entry_price=entry_price,
            atr_entry=atr_entry,
            stop_level=init_stop,
            extreme=entry_price,
        )
        stop_level_out[t] = init_stop

        # Vị thế CÓ THỂ bị stop ngay bar đầu (gap qua đêm) — kiểm tra luôn.
        triggered, fill = _check_trigger(
            dir_desired, init_stop, op[t], hi[t], lo[t], cl[t], config
        )

        if triggered:
            position_out[t] = desired
            stopped_out[t] = True
            exit_price_out[t] = fill
            override_ret_out[t] = fill / cl[t - 1] - 1.0
            exit_reason_out[t] = stop_tag
            if config.lock_after_stop:
                locked_dir = dir_desired
            state = None
        else:
            if config.mode == "trailing":
                if dir_desired > 0:
                    state.extreme = max(state.extreme, hi[t])
                    state.stop_level = max(
                        state.stop_level, state.extreme - config.k * state.atr_entry
                    )
                else:
                    state.extreme = min(state.extreme, lo[t])
                    state.stop_level = min(
                        state.stop_level, state.extreme + config.k * state.atr_entry
                    )
            position_out[t] = desired

        locked_dir_out[t] = locked_dir

    return pd.DataFrame(
        {
            "position_out": position_out,
            "stop_level": stop_level_out,
            "stopped": stopped_out,
            "exit_price": exit_price_out,
            "override_asset_return": override_ret_out,
            "exit_reason": exit_reason_out,
            "locked_dir": locked_dir_out,
        },
        index=ohlc.index,
    )


def summarize_stops(result: pd.DataFrame) -> dict:
    """
    Thống kê nhanh cho biểu đồ Bước 5.

    Chấp nhận CẢ HAI schema (sửa design smell Sprint 3.5):
      - output thô của apply_stops()  -> cột 'position_out'
      - output của BacktestEngine.run() -> cột 'position'
    Cả hai đều có 'stopped' và 'override_asset_return'.
    """
    if "position_out" in result.columns:
        position = result["position_out"]
    elif "position" in result.columns:
        position = result["position"]
    else:
        raise KeyError(
            "Cần cột 'position_out' (apply_stops) hoặc 'position' (engine). "
            f"Nhận: {list(result.columns)}"
        )
    for col in ("stopped", "override_asset_return"):
        if col not in result.columns:
            raise KeyError(
                f"Thiếu cột '{col}'. Nếu dùng engine, phải bật stop_config."
            )

    n_stops = int(result["stopped"].sum())
    n_bars_in_pos = int((position.fillna(0) != 0).sum())
    n_locked = (
        int((result["exit_reason"] == "locked").sum())
        if "exit_reason" in result.columns else 0
    )
    return {
        "n_stop_events": n_stops,
        "n_bars_in_position": n_bars_in_pos,
        "stop_rate_per_bar_in_pos": (
            n_stops / n_bars_in_pos if n_bars_in_pos > 0 else np.nan
        ),
        "n_bars_locked_out": n_locked,
        "worst_stop_return": (
            float(np.nanmin(result["override_asset_return"])) if n_stops > 0 else np.nan
        ),
    }
