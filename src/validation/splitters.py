"""
src/validation/splitters.py
===========================
Sprint 3.6 — Sinh fold cho Walk-Forward Analysis.

VAI TRÒ
-------
Module này KHÔNG chạy backtest và KHÔNG biết gì về chiến lược. Nó chỉ trả lời
đúng một câu: "chia 4529 bar thành các cặp (train, test) như thế nào?"

Tách riêng khỏi walk_forward.py vì Sprint 3.6c (Combinatorial Purged CV,
AFML Ch. 12) sẽ tái sử dụng ĐÚNG module này với một hàm sinh fold khác,
trong khi walk_forward.py thì không dùng lại được.

SPECS ĐÃ KHOÁ (Architect quyết, Sprint 3.6)
-------------------------------------------
    Q1  mode          = "rolling" (CHÍNH) | "anchored" (tham chiếu)
    Q2  train_size    = 1008 bar (~4 năm), test_size = 252, step = 252
    Q8  purge         = 21 bar (~1 tháng)
        embargo       = 0 — INERT trong thiết kế tuần tự, xem ghi chú bên dưới
    C6  n_folds       = 14, fold cuối 245 bar (is_partial=True)

MATH SPEC — fold thứ i (i = 0, 1, ..., n-1)
--------------------------------------------
    test_start_i = train_size + i · step
    test_end_i   = min(test_start_i + test_size, n_bars)          [exclusive]

    train_end_i   = test_start_i - purge          <- purge cắt từ ĐUÔI train
    train_start_i = 0                             nếu mode = "anchored"
                  = test_start_i - train_size     nếu mode = "rolling"

    => Số bar train THỰC DÙNG = train_size - purge = 1008 - 21 = 987 (rolling)

    Quy ước: [start, end) — start bao gồm, end loại trừ (giống slice Python).

VÌ SAO PURGE CẮT TỪ ĐUÔI TRAIN, KHÔNG PHẢI ĐẦU TEST
----------------------------------------------------
Rò rỉ ta muốn chặn là: một lệnh MỞ ở cuối train và ĐÓNG trong test — quyết định
vào lệnh nằm in-sample, kết quả nằm out-of-sample. Cắt đuôi train làm lệnh đó
không còn được tính điểm khi chọn tham số. Cắt đầu test thì ngược lại: ta vẫn
chấm điểm nó in-sample, chỉ là không đo nó out-of-sample — sai hướng.

Hệ quả: test_start_i của fold i và fold i+1 vẫn cách nhau đúng `step` bar, nên
các lát test GHÉP LIỀN MẠCH, không có lỗ hổng. Đây là điều kiện bắt buộc để
dựng đường equity walk-forward liên tục (Q15).

GHI CHÚ VỀ EMBARGO (C4)
------------------------
Embargo của Lopez de Prado chặn rìa PHẢI của test set, vì trong k-fold CV dữ
liệu train nằm ở CẢ HAI phía. Trong walk-forward tuần tự, train LUÔN nằm trước
test — rìa phải của test không giáp train nào. Embargo ở đây là no-op.

Tham số vẫn có mặt trong chữ ký hàm để Sprint 3.6c (CPCV) tái dùng mà không phải
đổi API, nhưng truyền khác 0 sẽ RAISE thay vì im lặng bỏ qua (kỷ luật "NaN over
zero": thà gãy to còn hơn sai âm thầm).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import pandas as pd

# Sàn cứng kế thừa từ metrics/_core.py — dưới ngưỡng này metric không đáng tin.
MIN_DATA_POINTS = 30

WalkForwardMode = Literal["rolling", "anchored"]


@dataclass(frozen=True)
class Fold:
    """
    Một fold = một cặp (train, test) = một câu hỏi hoàn chỉnh:
    "đứng ở test_start, chỉ biết [train_start, train_end), tôi chọn tham số nào,
     và tham số đó sống thế nào trong [test_start, test_end)?"

    Mọi chỉ số là VỊ TRÍ SỐ NGUYÊN (positional), không phải nhãn thời gian.
    Dùng .iloc để cắt. Quy ước [start, end).
    """

    fold_id: int          # 1-based, để khớp với nhãn "F1".."F14" trên biểu đồ
    train_start: int
    train_end: int        # exclusive, ĐÃ trừ purge
    test_start: int
    test_end: int         # exclusive
    is_partial: bool      # True nếu test ngắn hơn test_size danh nghĩa

    @property
    def n_train(self) -> int:
        return self.train_end - self.train_start

    @property
    def n_test(self) -> int:
        return self.test_end - self.test_start

    def train_slice(self, obj: pd.Series | pd.DataFrame):
        """Cắt lát train. MAPPING: [train_start, train_end)"""
        return obj.iloc[self.train_start : self.train_end]

    def test_slice(self, obj: pd.Series | pd.DataFrame):
        """Cắt lát test. MAPPING: [test_start, test_end)"""
        return obj.iloc[self.test_start : self.test_end]


def generate_folds(
    n_bars: int,
    train_size: int,
    test_size: int,
    step: int,
    purge: int = 0,
    embargo: int = 0,
    mode: WalkForwardMode = "rolling",
    min_test_size: int = MIN_DATA_POINTS,
) -> list[Fold]:
    """
    Sinh danh sách fold theo Specs Sprint 3.6.

    Parameters
    ----------
    n_bars : int
        Tổng số bar của chuỗi (SPY 2007-2024 = 4529).
    train_size : int
        Độ dài cửa sổ train TRƯỚC KHI trừ purge. Với rolling, đây là độ dài
        cửa sổ trượt. Với anchored, đây chỉ dùng để định vị fold đầu tiên.
    test_size : int
        Độ dài danh nghĩa của mỗi lát test.
    step : int
        Bước nhảy giữa hai test_start liên tiếp. step == test_size => các lát
        test ghép liền mạch, không chồng lấn, không hở (điều kiện cho Q15).
    purge : int
        Số bar cắt khỏi ĐUÔI train. Specs 3.6: 21.
    embargo : int
        Phải = 0. Xem ghi chú ở docstring module.
    mode : {"rolling", "anchored"}
    min_test_size : int
        Fold cuối ngắn hơn ngưỡng này sẽ bị loại bỏ hoàn toàn (không phải cắt
        ngắn). Khai báo TRƯỚC ở script để tránh thành tham số ẩn.

    Returns
    -------
    list[Fold]
    """
    # ── GUARD CLAUSES ────────────────────────────────────────────────
    if mode not in ("rolling", "anchored"):
        raise ValueError(f"mode phải là 'rolling' hoặc 'anchored', nhận: {mode!r}")
    for name, val in (
        ("n_bars", n_bars),
        ("train_size", train_size),
        ("test_size", test_size),
        ("step", step),
    ):
        if val <= 0:
            raise ValueError(f"{name} phải > 0, nhận: {val}")
    if purge < 0:
        raise ValueError(f"purge phải >= 0, nhận: {purge}")
    if embargo != 0:
        raise ValueError(
            "embargo chưa được hỗ trợ. Trong walk-forward TUẦN TỰ, train luôn "
            "nằm trước test nên rìa phải của test không giáp train nào — "
            "embargo là no-op. Tham số này dành cho Sprint 3.6c (Combinatorial "
            f"Purged CV). Nhận embargo={embargo}."
        )
    if purge >= train_size:
        raise ValueError(
            f"purge ({purge}) >= train_size ({train_size}) — không còn bar train nào."
        )
    if min_test_size < MIN_DATA_POINTS:
        raise ValueError(
            f"min_test_size ({min_test_size}) < MIN_DATA_POINTS ({MIN_DATA_POINTS}). "
            "Fold ngắn hơn 30 bar cho metric không đáng tin."
        )

    folds: list[Fold] = []
    fold_id = 1
    test_start = train_size          # fold đầu tiên bắt đầu ngay sau train đầy đủ

    while test_start < n_bars:
        # ── LÁT TEST ──
        # MAPPING: test_end = min(test_start + test_size, n_bars)
        test_end = min(test_start + test_size, n_bars)
        n_test = test_end - test_start

        if n_test < min_test_size:
            break                    # đuôi cụt: loại bỏ, không cắt ngắn

        # ── LÁT TRAIN ──
        # MAPPING: train_end = test_start - purge   (purge cắt từ ĐUÔI train)
        train_end = test_start - purge
        # MAPPING: train_start = 0 | test_start - train_size
        train_start = 0 if mode == "anchored" else test_start - train_size

        if train_start < 0:
            raise ValueError(
                f"Fold {fold_id}: train_start = {train_start} < 0. "
                f"train_size ({train_size}) lớn hơn dữ liệu sẵn có tại test_start."
            )
        if train_end - train_start < MIN_DATA_POINTS:
            raise ValueError(
                f"Fold {fold_id}: train chỉ còn {train_end - train_start} bar "
                f"sau purge, dưới sàn MIN_DATA_POINTS = {MIN_DATA_POINTS}."
            )

        folds.append(
            Fold(
                fold_id=fold_id,
                train_start=train_start,
                train_end=train_end,
                test_start=test_start,
                test_end=test_end,
                is_partial=(n_test < test_size),
            )
        )
        fold_id += 1
        test_start += step

    if not folds:
        raise ValueError(
            f"Không sinh được fold nào với n_bars={n_bars}, train_size={train_size}, "
            f"test_size={test_size}. Dữ liệu quá ngắn."
        )
    return folds


def assert_no_leakage(folds: list[Fold], purge: int) -> None:
    """
    Kiểm tra bất biến chống rò rỉ. Gọi ngay sau generate_folds, TRƯỚC khi chạy
    bất cứ backtest nào.

    Ba bất biến:
        (L1) train_end + purge <= test_start   — khe purge đủ rộng
        (L2) train_start < train_end           — train không rỗng/đảo ngược
        (L3) test_end(i) <= test_start(i+1)    — các lát test không chồng lấn
    """
    for f in folds:
        if f.train_end + purge > f.test_start:
            raise AssertionError(
                f"L1 RÒ RỈ ở fold {f.fold_id}: train_end={f.train_end} + "
                f"purge={purge} > test_start={f.test_start}."
            )
        if f.train_start >= f.train_end:
            raise AssertionError(
                f"L2 fold {f.fold_id}: train rỗng "
                f"[{f.train_start}, {f.train_end})."
            )
    for a, b in zip(folds, folds[1:]):
        if a.test_end > b.test_start:
            raise AssertionError(
                f"L3 lát test chồng lấn: fold {a.fold_id} kết thúc {a.test_end} > "
                f"fold {b.fold_id} bắt đầu {b.test_start}."
            )


def folds_to_frame(folds: list[Fold], index: pd.Index | None = None) -> pd.DataFrame:
    """
    Bảng mô tả fold để ghi vào artifact và vẽ sơ đồ.
    Nếu truyền `index` (DatetimeIndex của dữ liệu), thêm 4 cột ngày tháng.
    """
    rows = []
    for f in folds:
        row = {
            "fold_id": f.fold_id,
            "train_start": f.train_start,
            "train_end": f.train_end,
            "test_start": f.test_start,
            "test_end": f.test_end,
            "n_train": f.n_train,
            "n_test": f.n_test,
            "is_partial": f.is_partial,
        }
        if index is not None:
            row |= {
                "train_start_date": index[f.train_start],
                "train_end_date": index[f.train_end - 1],
                "test_start_date": index[f.test_start],
                "test_end_date": index[f.test_end - 1],
            }
        rows.append(row)
    return pd.DataFrame(rows).set_index("fold_id")
