"""
scripts/experiment_sprint_3_6.py
================================
Sprint 3.6 — Walk-Forward Analysis. PHÒNG THÍ NGHIỆM (chỉ TÍNH, không diễn giải).

    scripts/   = phòng thí nghiệm  -> CÁCH TÍNH      -> sống lâu, tái dùng
    notebooks/ = sổ tay thí nghiệm -> QUÁ TRÌNH NGHĨ -> giữ cả vết sai
    docs/adr/  = báo cáo chính thức-> KẾT LUẬN       -> chưng cất

File này KHÔNG vẽ và KHÔNG kết luận. Việc đó ở notebooks/03_06_walk_forward.py.

════════════════════════════════════════════════════════════════════
VÒNG 2 — VÌ SAO CÓ, VÀ CÁI GIÁ PHẢI GHI VÀO ADR
════════════════════════════════════════════════════════════════════
Vòng 1 cho WFE = 0.019 và Degradation trung vị = -0.071. Chẩn đoán qua Hình 2
và Hình 5 cho thấy nguyên nhân KHÔNG phải "thị trường đổi", mà là một LỖ HỔNG
TRONG THƯỚC ĐO:

    Sharpe = mean(r)/std(r) đếm BAR, không đếm LỆNH. Bộ tham số đứng ngoài
    95% thời gian có 987 quan sát nhưng ~940 là số 0. Tỷ số giữa hai số nhỏ
    có thể rất lớn, dựng lên từ vài chục quan sát thật.

    => argmax dồn về d_entry = 30 (ngưỡng RSI 20/80) kèm window 28. RSI cửa sổ
       dài nén về 50 nên gần như không chạm biên. Kết quả: 5/14 fold, θ* KHÔNG
       vào một lệnh nào trong cả năm test.

Chế độ hỏng này KHÔNG mới. Sprint 3.2b đã gặp đúng nó ở cagr_per_exposure
(Meta-19) và dựng MIN_TIM_FLOOR = 0.10. Vòng 1 hỏng vì chốt chặn đó không được
mang theo sang Sharpe — Meta-17 lặp lại.

CÁI GIÁ, PHẢI GHI VÀO ADR KHÔNG ĐƯỢC GIẤU:
  Thiết kế này được sửa SAU khi đã thấy kết quả vòng 1. Về mặt phương pháp nó
  kém tin cậy hơn vòng 1. Điều duy nhất giữ lại được tính tin cậy: EXPOSURE_FLOOR
  = 0.10 KHÔNG do vòng 2 bịa ra sau khi thấy số — nó là hằng số đã tồn tại trong
  src/backtest/metrics/_core.py từ Sprint 3.2b, và CHỈ MỘT giá trị được thử.
  Nếu ai đó thử nhiều floor rồi chọn cái đẹp nhất, toàn bộ sprint mất giá trị.

  Kết quả vòng 1 PHẢI được báo cáo song song, không được thay thế.

⚠️ KỶ LUẬT CHỐNG DATA-SNOOPING
   Toàn bộ thiết kế dưới đây được khoá TRƯỚC khi nhìn thấy bất kỳ con số nào,
   và được mã hoá bằng `assert` để không ai sửa sau khi thấy kết quả.
   Nếu buộc phải chạy vòng 2, GHI RÕ vào ADR rằng đó là vòng 2 và kém tin cậy hơn.

⚠️ WALK-FORWARD KHÔNG LOẠI BỎ OVERFITTING — NÓ CHỈ ĐO OVERFITTING.
   Chạy nhiều thiết kế rồi chọn cái đẹp nhất là overfit chính walk-forward.
   Vì vậy Q1 đã khoá: ROLLING là thiết kế CHÍNH (chọn bằng lý thuyết, trước khi
   thấy số: RSI là mean-reversion holding ngắn, edge đến từ vi cấu trúc thị
   trường HIỆN TẠI, nên dữ liệu 2008 không nói gì về cách SPY hồi giá 2023).
   Anchored chỉ là THAM CHIẾU. Kết luận sprint đọc từ rolling, không đảo ngược
   dù anchored có đẹp hơn.

⚠️ KHÔNG CÓ "BỘ THAM SỐ THẮNG CUỘC" Ở CUỐI SPRINT NÀY.
   Walk-forward đo QUY TRÌNH chọn tham số, không đo tham số. Rút một theta* ra
   để đem đi dùng là hiểu sai công cụ.

SPECS ĐÃ KHOÁ — Architect quyết, Sprint 3.6
--------------------------------------------
Q1  mode          rolling (CHÍNH) + anchored (tham chiếu)
Q2  train/test/step  1008 / 252 / 252  -> 14 fold, ưu tiên độ tin cậy mỗi fold
Q3  lưới          phương án A đối xứng, 3 trục, 119 điểm
Q4  chiến lược    RSI canonical (long/short)
Q5  metric        Sharpe SỐ HỌC (compute_sharpe_arithmetic)
Q6  tiêu chí      trung vị + phân tán của Degradation; < 0.5 -> overfit nặng
Q7  baseline      RSI canonical cố định + buy-and-hold, đo TRÊN CÙNG lát test
Q8  purge         21 bar; embargo 0 (inert, dành cho 3.6c)
Q11 biên fold     THỪA KẾ vị thế
Q12 cost          ADR-3.3: commission 0.1%, slippage 0.05%, borrow 3% (realistic)
Q13 stop/sizing   TẮT
Q14 argmax        bỏ NaN -> max -> phá hoà bằng gần-canonical -> toàn NaN: fallback

GIỚI HẠN ĐÃ BIẾT TRƯỚC — ghi vào ADR, KHÔNG sửa ở sprint này
-------------------------------------------------------------
(1) 14 fold là mẫu nhỏ: trung vị và độ phân tán ước lượng từ 14 điểm đều nhiễu.
    Đây là cái giá đã chấp nhận khi Q2 ưu tiên độ tin cậy mỗi fold.
(2) MỐC SO SÁNH CHƯA CÓ. Monte Carlo tiền kiểm (DGP dừng, không có gì để
    overfit) cho Degradation trung vị ~0.81 ở fold ngắn, KHÔNG phải 1.0 —
    do sai số ước lượng của argmax, không phải overfitting. Nghĩa là ngưỡng
    0.5 đang được so với mốc 1.0 trong khi mốc thật thấp hơn.
    Hiệu chuẩn null tử tế cần bootstrap khối -> ĐẨY SANG SPRINT 3.6c.
    Mọi kết luận 3.6 phải kèm mệnh đề "chưa hiệu chuẩn mốc null".
(3) Kết luận chỉ đúng trong LỚP CHIẾN LƯỢC ĐỐI XỨNG (lưới A giả định
    ngưỡng đối xứng quanh 50) — "cái lưới 10m trong hồ 100m", D34.

FUTURE WORK
-----------
- borrow 10% (stress, ADR-3.3 scenario 2)  -> Module P "tự tấn công hệ thống"
- hiệu chuẩn mốc null bằng bootstrap khối  -> Sprint 3.6c
- embargo + Combinatorial Purged CV        -> Sprint 3.6c

Chạy:  python -m scripts.experiment_sprint_3_6
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.backtest.engine import BacktestEngine
from src.backtest.metrics import compute_sharpe_arithmetic   # PATCH Sprint 3.6
from src.features.rsi import rsi_signal                      # Module 2 — KHÔNG viết lại
from src.validation.splitters import assert_no_leakage, folds_to_frame, generate_folds
from src.validation.walk_forward import (
    build_param_panel,
    make_exposure_floored_metric,
    returns_to_result_frame,
    run_walk_forward,
    stitch_oos_returns,
    walk_forward_efficiency,
)

# ── Đường dẫn ──
DATA = ROOT / "data" / "processed" / "SPY_processed.parquet"
OUT_DIR = ROOT / "results" / "backtest"
FOLDS_CSV = OUT_DIR / "sprint_3_6_folds.csv"
RESULT_CSV = OUT_DIR / "sprint_3_6_walkforward.csv"
EQUITY_PARQUET = OUT_DIR / "sprint_3_6_equity.parquet"
GRID_PARQUET = OUT_DIR / "sprint_3_6_grid_scores.parquet"
META_JSON = OUT_DIR / "sprint_3_6_meta.json"

# ════════════════════════════════════════════════════════════════════
# TIỀN ĐĂNG KÝ — KHOÁ TRƯỚC KHI NHÌN THẤY BẤT KỲ CON SỐ NÀO
# ════════════════════════════════════════════════════════════════════

TRAIN_SIZE, TEST_SIZE, STEP = 1008, 252, 252
PURGE, EMBARGO = 21, 0
MIN_TEST_SIZE = 126
N_FOLDS_EXPECTED = 14

ROUND = 2                         # ⚠️ VÒNG 2 — xem khối VÒNG 2 ở docstring
EXPOSURE_FLOOR = 0.10             # = MIN_TIM_FLOOR (Sprint 3.2b), KHOÁ CỨNG

PRIMARY_MODE = "rolling"          # Q1 — CHỌN TRƯỚC BẰNG LÝ THUYẾT
REFERENCE_MODE = "anchored"

# Q12 — ADR-3.3, kịch bản realistic
COMMISSION, SLIPPAGE, BORROW_RATE = 0.001, 0.0005, 0.03
SWITCH_COST_RATE = COMMISSION + SLIPPAGE      # dùng cho chi phí đổi tham số (Q15)
INITIAL_CAPITAL = 10_000.0

# ── Q3: LƯỚI PHƯƠNG ÁN A — ĐỐI XỨNG, 3 TRỤC ──
# RSI canonical 30/40/60/70 vốn ĐỐI XỨNG quanh 50, nên rút 4 ngưỡng -> 2 tham số:
#     d_e = 50 - long_entry = short_entry - 50      (khoảng cách VÀO lệnh)
#     d_x = 50 - long_exit  = short_exit  - 50      (khoảng cách RA lệnh)
# Ràng buộc của rsi_signal (long_entry < long_exit < short_exit < short_entry)
# rút gọn thành đúng một điều kiện sạch:  0 < d_x < d_e
WINDOWS = (5, 7, 10, 14, 21, 28, 35)
D_ENTRY = (10, 15, 20, 25, 30)
D_EXIT = (2, 5, 10, 15)

CANONICAL = (14, 20, 10)          # = window 14, 30/40/60/70 (ADR-2.4)
N_GRID_EXPECTED = 119


def build_grid() -> dict[tuple[int, int, int], dict[str, float]]:
    """
    Sinh lưới tham số. key = (window, d_e, d_x); value = kwargs cho rsi_signal.

    MAPPING d -> 4 ngưỡng:
        long_entry  = 50 - d_e        long_exit  = 50 - d_x
        short_exit  = 50 + d_x        short_entry = 50 + d_e
    """
    grid = {}
    for w, de, dx in product(WINDOWS, D_ENTRY, D_EXIT):
        if dx >= de:                      # ràng buộc 0 < d_x < d_e
            continue
        grid[(w, de, dx)] = {
            "window": w,
            "long_entry": 50.0 - de,
            "long_exit": 50.0 - dx,
            "short_exit": 50.0 + dx,
            "short_entry": 50.0 + de,
        }
    return grid


def build_tie_break_distance(grid) -> dict[tuple[int, int, int], float]:
    """
    Q14 tầng 3 — phá hoà bằng khoảng cách L1 tới CANONICAL trên KHÔNG GIAN CHỈ SỐ
    lưới (không phải giá trị thô: window đi 5->7 và 28->35 là những bước rất khác
    nhau về giá trị nhưng cùng là "một nấc" về mặt lưới).

        dist(theta) = |i_w - i_w*| + |i_de - i_de*| + |i_dx - i_dx*|

    Thiên vị NGUYÊN TRẠNG: nếu tối ưu hoá thật sự tạo giá trị, nó phải thắng
    được cả một quy tắc đang chống lại nó.
    """
    iw = {v: i for i, v in enumerate(WINDOWS)}
    ide = {v: i for i, v in enumerate(D_ENTRY)}
    idx = {v: i for i, v in enumerate(D_EXIT)}
    w0, de0, dx0 = CANONICAL
    return {
        (w, de, dx): abs(iw[w] - iw[w0]) + abs(ide[de] - ide[de0]) + abs(idx[dx] - idx[dx0])
        for (w, de, dx) in grid
    }


# ── CHỐT TIỀN ĐĂNG KÝ: các assert này phải chạy TRƯỚC khi đọc dữ liệu ──
GRID = build_grid()
TIE_BREAK = build_tie_break_distance(GRID)

assert len(GRID) == N_GRID_EXPECTED, (
    f"Lưới có {len(GRID)} điểm, tiền đăng ký {N_GRID_EXPECTED}. "
    "Ai đó đã sửa lưới. Nếu cố ý, phải ghi vào ADR là VÒNG 2."
)
assert CANONICAL in GRID, "Canonical phải nằm TRONG lưới để làm baseline và fallback."
assert TIE_BREAK[CANONICAL] == 0
assert PRIMARY_MODE == "rolling", "Q1 đã khoá rolling là thiết kế chính."


# ════════════════════════════════════════════════════════════════════
# ĐẾM PHÉP THỬ — bàn giao sang Sprint 3.6b (C7)
# ════════════════════════════════════════════════════════════════════

def trial_counts(n_folds: int) -> dict:
    """
    Ba con số, ba ý nghĩa khác nhau. Ghi CẢ BA có nhãn rõ, để 3.6b không đếm sai.
    """
    return {
        "grid_size": len(GRID),
        "grid_size_note": (
            "|Theta| — số lần thử trong MỘT lần chọn tham số. "
            "ĐÂY là con số Deflated Sharpe Ratio cần (Bailey & Lopez de Prado 2014)."
        ),
        "argmax_calls_per_design": len(GRID) * n_folds,
        "argmax_calls_note": "|Theta| x n_folds — chỉ để truy vết, KHÔNG dùng cho DSR.",
        "wfa_designs": 2,
        "wfa_designs_note": (
            "Số thiết kế walk-forward (rolling + anchored) — con số cho Bonferroni "
            "ở cấp KẾT LUẬN SPRINT. LƯU Ý: hai thiết kế dùng CÁC LÁT TEST GIỐNG HỆT "
            "NHAU, chỉ khác train, nên chúng tương quan rất mạnh — KHÔNG phải 2 phép "
            "thử độc lập. Nhân đôi ngưỡng Bonferroni cho chúng là quá bảo thủ."
        ),
        "cumulative_with_prior_sprints": False,
        "cumulative_note": (
            "KHÔNG cộng dồn với 3.5b/3.5c. Nguyên tắc Architect: chỉ cộng dồn khi "
            "CÙNG một giả thuyết gốc. Giả thuyết 3.6 ('việc tối ưu tham số có tạo "
            "giá trị không') khác giả thuyết 3.5b/c ('regime detection có tạo giá "
            "trị không')."
        ),
    }


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ════════════════════════════════════════════════════════════════════
# CHẠY
# ════════════════════════════════════════════════════════════════════

def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"[1/6] Đọc {DATA.name}")
    price = pd.read_parquet(DATA)
    n_bars = len(price)
    print(f"      {n_bars} bar, {price.index[0].date()} -> {price.index[-1].date()}")

    # ── Fold ──
    print("[2/6] Sinh fold")
    folds = {}
    for mode in (PRIMARY_MODE, REFERENCE_MODE):
        f = generate_folds(
            n_bars, TRAIN_SIZE, TEST_SIZE, STEP,
            purge=PURGE, embargo=EMBARGO, mode=mode, min_test_size=MIN_TEST_SIZE,
        )
        assert_no_leakage(f, PURGE)
        assert len(f) == N_FOLDS_EXPECTED, (
            f"{mode}: {len(f)} fold, tiền đăng ký {N_FOLDS_EXPECTED}."
        )
        folds[mode] = f
        print(f"      {mode}: {len(f)} fold, fold cuối {f[-1].n_test} bar")

    folds_frame = pd.concat(
        {m: folds_to_frame(f, price.index) for m, f in folds.items()}, names=["mode"]
    )
    folds_frame.to_csv(FOLDS_CSV)

    # ── Panel: engine chạy MỘT LẦN / tham số trên toàn chuỗi ──
    print(f"[3/6] Dựng panel — {len(GRID)} lần chạy engine (Q13: stop/sizing TẮT)")
    engine = BacktestEngine(
        initial_capital=INITIAL_CAPITAL,
        commission=COMMISSION,
        slippage=SLIPPAGE,
        borrow_rate=BORROW_RATE,
        stop_config=None,
    )
    panel = build_param_panel(price, GRID, rsi_signal, engine)

    # Baseline 2 — buy-and-hold, MỘT vị thế LONG suốt, cùng cost model
    bh_signal = pd.Series(1.0, index=price.index)
    bh_result = engine.run(price_data=price, signal=bh_signal)

    # ── Walk-forward ──
    # VÒNG 2 — chốt chặn phơi nhiễm, CHỈ áp lên lát train (bộ lọc CHỌN).
    # Lát test vẫn đo bằng metric gốc: nếu θ* qua được chốt chặn mà vẫn không
    # giao dịch OOS, đó là KẾT QUẢ THẬT phải báo cáo, không phải giá trị cần che.
    selection_metric = make_exposure_floored_metric(
        compute_sharpe_arithmetic, floor=EXPOSURE_FLOOR
    )

    print(f"[4/6] Chạy walk-forward (VÒNG {ROUND}, chốt chặn TIM >= {EXPOSURE_FLOOR:.0%})")
    results, stitched = {}, {}
    for mode, f in folds.items():
        res = run_walk_forward(
            panel, f, selection_metric, TIE_BREAK, canonical_key=CANONICAL
        )
        # Baseline 1 đã có trong res (sharpe_oos_canonical);
        # Baseline 2 — buy-and-hold trên ĐÚNG các lát test
        res["sharpe_oos_buyhold"] = [
            compute_sharpe_arithmetic(fold.test_slice(bh_result)) for fold in f
        ]
        results[mode] = res

        chosen = dict(zip(res.index, res["theta_star"]))
        stitched[mode] = stitch_oos_returns(panel, f, chosen, SWITCH_COST_RATE)

        wfe = walk_forward_efficiency(res)
        med = res["degradation"].median()
        n_oos_nan = int(res["sharpe_oos"].isna().sum())
        print(f"      {mode}: WFE={wfe:.3f}  Degradation trung vị={med:.3f}")
        print(f"          bộ qua chốt chặn: {res['n_eligible'].min()}-"
              f"{res['n_eligible'].max()}/{len(GRID)}  |  "
              f"TIM(train) θ*: {res['tim_train'].min():.0%}-{res['tim_train'].max():.0%}")
        print(f"          fold không giao dịch OOS: {n_oos_nan}  |  "
              f"fallback: {int(res['fallback'].sum())}  |  "
              f"có hoà: {int((res['n_tied'] > 1).sum())}")

    # ── Artifact ──
    print("[5/6] Xuất artifact")
    result_frame = pd.concat(results, names=["mode"])
    result_frame["theta_star"] = result_frame["theta_star"].astype(str)
    result_frame.to_csv(RESULT_CSV)

    # Điểm số toàn lưới ở fold cuối cùng của thiết kế CHÍNH — để vẽ bản đồ nhiệt
    grid_scores = pd.DataFrame(
        {
            f"fold_{f.fold_id}": {
                k: compute_sharpe_arithmetic(f.train_slice(df)) for k, df in panel.items()
            }
            for f in folds[PRIMARY_MODE]
        }
    )
    grid_scores.index = pd.MultiIndex.from_tuples(
        grid_scores.index, names=["window", "d_entry", "d_exit"]
    )
    grid_scores.to_parquet(GRID_PARQUET)

    equity = pd.DataFrame(
        {
            f"wf_{PRIMARY_MODE}": returns_to_result_frame(
                stitched[PRIMARY_MODE], INITIAL_CAPITAL)["equity_curve"],
            f"wf_{REFERENCE_MODE}": returns_to_result_frame(
                stitched[REFERENCE_MODE], INITIAL_CAPITAL)["equity_curve"],
            "baseline_canonical": returns_to_result_frame(
                panel[CANONICAL]["strategy_return"], INITIAL_CAPITAL)["equity_curve"],
            "baseline_buyhold": returns_to_result_frame(
                bh_result["strategy_return"], INITIAL_CAPITAL)["equity_curve"],
        }
    )
    equity.to_parquet(EQUITY_PARQUET)

    # ── meta.json — contract "cache không được sống lâu hơn nguồn gốc" ──
    print("[6/6] Ghi meta.json")
    meta = {
        "sprint": "3.6",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "data": {"file": DATA.name, "n_bars": n_bars,
                 "start": str(price.index[0].date()), "end": str(price.index[-1].date())},
        "specs": {
            "primary_mode": PRIMARY_MODE, "reference_mode": REFERENCE_MODE,
            "train_size": TRAIN_SIZE, "test_size": TEST_SIZE, "step": STEP,
            "purge": PURGE, "embargo": EMBARGO, "min_test_size": MIN_TEST_SIZE,
            "n_folds": N_FOLDS_EXPECTED,
            "round": ROUND,
            "metric": "compute_sharpe_arithmetic",
            "selection_exposure_floor": EXPOSURE_FLOOR,
            "exposure_floor_applied_to": "train only (bộ lọc CHỌN, không lọc OOS)",
            "strategy": "rsi_signal (canonical, long/short)",
            "canonical": list(CANONICAL),
            "windows": list(WINDOWS), "d_entry": list(D_ENTRY), "d_exit": list(D_EXIT),
            "cost": {"commission": COMMISSION, "slippage": SLIPPAGE,
                     "borrow_rate": BORROW_RATE, "scenario": "ADR-3.3 realistic"},
            "stop_config": None, "sizing": None,
            "position_at_fold_boundary": "inherit",
        },
        "trials": trial_counts(N_FOLDS_EXPECTED),
        "known_limitations": [
            "14 fold: trung vị và phân tán ước lượng từ mẫu nhỏ.",
            "CHƯA hiệu chuẩn mốc null — Monte Carlo tiền kiểm cho Degradation ~0.81 "
            "trên DGP dừng, nên ngưỡng 0.5 đang so với mốc 1.0 là chưa đúng. "
            "Hiệu chuẩn bằng bootstrap khối -> Sprint 3.6c.",
            "Lưới A giả định ngưỡng ĐỐI XỨNG quanh 50 — kết luận chỉ đúng trong "
            "lớp chiến lược đối xứng (D34).",
            "VÒNG 2: thiết kế được sửa SAU khi đã thấy kết quả vòng 1, nên kém "
            "tin cậy hơn vòng 1 về mặt phương pháp. Điều duy nhất giữ được tính "
            "tin cậy: EXPOSURE_FLOOR = 0.10 KHÔNG do vòng 2 bịa ra — nó là "
            "MIN_TIM_FLOOR đã có sẵn trong _core.py từ Sprint 3.2b, và chỉ có "
            "ĐÚNG MỘT giá trị được thử.",
        ],
        "source_sha256": {
            p.name: sha256_of(p)
            for p in [
                ROOT / "src" / "backtest" / "engine.py",
                ROOT / "src" / "features" / "rsi.py",
                ROOT / "src" / "validation" / "splitters.py",
                ROOT / "src" / "validation" / "walk_forward.py",
                ROOT / "src" / "backtest" / "metrics" / "ratios.py",
                Path(__file__).resolve(),
            ]
        },
    }
    META_JSON.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nXong. Artifact -> {OUT_DIR}")
    print("Đọc / vẽ / kết luận: notebooks/03_06_walk_forward.py")


if __name__ == "__main__":
    main()
