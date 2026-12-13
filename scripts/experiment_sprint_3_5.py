"""
scripts/experiment_sprint_3_5.py
================================
Sprint 3.5 — PHÒNG THÍ NGHIỆM (chỉ TÍNH, không diễn giải)

VAI TRÒ TRONG KIẾN TRÚC (quy ước chốt ở Sprint 3.5)
---------------------------------------------------
    scripts/   = phòng thí nghiệm   -> CÁCH TÍNH       -> sống lâu, tái sử dụng
    notebooks/ = sổ tay thí nghiệm  -> QUÁ TRÌNH NGHĨ  -> gắn 1 sprint, giữ cả vết sai
    docs/ADR   = báo cáo chính thức -> KẾT LUẬN        -> chưng cất

File này KHÔNG vẽ biểu đồ và KHÔNG diễn giải. Nó chỉ xuất artifact.
Việc đọc / vẽ / kết luận nằm ở notebooks/3_5_risk_controls.py.

⚠️ KỶ LUẬT CHỐNG DATA-SNOOPING
   Grid dưới đây được định nghĩa TRƯỚC khi nhìn thấy kết quả.
   KHÔNG sửa K_GRID sau khi đã xem output. Nếu buộc phải chạy vòng 2,
   ghi rõ vào ADR rằng đó là vòng 2 và kết quả kém tin cậy hơn vòng 1.

GRID
----
    k(5) × mode(2) × trigger(2) × lock(2) × strategy(4) = 160 tổ hợp
    + 4 baseline (không stop)                           = 164 backtest

TRỤC STRATEGY — 4 biến thể, 2 canonical + 2 phái sinh (Architect chọn phương án C)
---------------------------------------------------------------------------------
    SMA_longonly   src.features.momentum.sma_crossover_signal   {1, 0, NaN}   CANONICAL
    SMA_longshort  biến thể: 0 -> -1 (cùng crossover)           {+1, -1}      phái sinh
    RSI_longshort  src.features.rsi.rsi_signal                  {+1, 0, -1}   CANONICAL
    RSI_longonly   biến thể: clip(lower=0)                      {1, 0}        phái sinh

Vì sao 4 chứ không 2:
  - Bản CANONICAL giữ tính nhất quán với ADR-2.2 / ADR-2.4 -> kết quả 3.5 nối
    liền mạch với Module 2, mọi ADR cùng nói một ngôn ngữ.
  - Bản phái sinh cho phép tách ảnh hưởng của vế SHORT: stop-loss có tác dụng
    khác nhau giữa long-only và long/short không?
  - Cặp longonly/longshort của CÙNG một tín hiệu -> so sánh có kiểm soát,
    khác biệt duy nhất là sự hiện diện của vế short.

ARTIFACT XUẤT RA
----------------
    results/backtest/sprint_3_5_grid.csv       — 1 dòng / cấu hình, đủ metrics
    results/backtest/sprint_3_5_equity.parquet — equity curve của CẢ 82 lần chạy
    results/backtest/sprint_3_5_meta.json      — tham số + sha256 file nguồn

CONTRACT VỚI NOTEBOOK (kế thừa quy tắc cache Module 1)
------------------------------------------------------
    "Raw là single source of truth — cache không được sống lâu hơn nguồn gốc."
    meta.json ghi sha256 của engine.py / stops.py / metrics.py / script này.
    Notebook PHẢI kiểm hash trước khi đọc CSV. Lệch hash = artifact ôi thiu.

Chạy:  python -m scripts.experiment_sprint_3_5
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.backtest.engine import BacktestEngine
from src.backtest.metrics import compute_drawdown_shape_metrics, compute_metrics
from src.features.momentum import sma_crossover_signal   # Module 2 — KHÔNG viết lại
from src.features.rsi import rsi_signal                  # Module 2 — KHÔNG viết lại
from src.risk import StopConfig, summarize_stops

# ── Đường dẫn ──
DATA = ROOT / "data" / "processed" / "ORCL_processed.parquet"
OUT_DIR = ROOT / "results" / "backtest"
GRID_CSV = OUT_DIR / "sprint_3_5_grid.csv"
EQUITY_PARQUET = OUT_DIR / "sprint_3_5_equity.parquet"
META_JSON = OUT_DIR / "sprint_3_5_meta.json"

# ── Tham số thí nghiệm (KHÓA TRƯỚC KHI CHẠY) ──
# Giữ ĐÚNG mặc định Module 2 để kết quả so sánh được với ADR-2.2 / ADR-2.4
SMA_FAST, SMA_SLOW = 20, 50                    # ADR-2.2
RSI_N = 14                                      # ADR-2.4
RSI_LONG_ENTRY, RSI_LONG_EXIT = 30.0, 40.0     # ADR-2.4 asymmetric exit
RSI_SHORT_ENTRY, RSI_SHORT_EXIT = 70.0, 60.0
ATR_N = 14
K_GRID = [1.0, 1.5, 2.0, 2.5, 3.0]
MODES = ["atr_fixed", "trailing"]
TRIGGERS = ["intrabar", "close"]
LOCKS = [True, False]
INITIAL_CAPITAL = 10_000.0
COST = dict(commission=0.001, slippage=0.0005, borrow_rate=0.03)

# Cắt warm-up ở CẢ baseline lẫn stop -> so sánh apples-to-apples (Huy duyệt)
TRIM = max(SMA_SLOW, RSI_N, ATR_N) + 10

# File nguồn được hash để notebook kiểm độ tươi
SOURCE_FILES = [
    Path(__file__).resolve(),
    ROOT / "src" / "backtest" / "engine.py",
    ROOT / "src" / "backtest" / "metrics.py",
    ROOT / "src" / "risk" / "stops.py",
    ROOT / "src" / "risk" / "atr.py",
    ROOT / "src" / "features" / "momentum.py",
    ROOT / "src" / "features" / "rsi.py",
]


# ════════════════════════════════════════════════════════════════════
# SIGNALS — TÁI SỬ DỤNG Module 2, KHÔNG định nghĩa lại
# ════════════════════════════════════════════════════════════════════
# Bài học Meta-17: định nghĩa lại một thứ đã có ở module khác tạo ra hai
# "sự thật" khác nhau trong cùng codebase mà test không bắt được.
# (Sprint 3.5 đã dính 2 lần: CAGR, và signal.)

def build_signals(df: pd.DataFrame) -> dict[str, pd.Series]:
    """
    4 biến thể trên trục strategy.

    CANONICAL (import thẳng từ Module 2):
        SMA_longonly  : fast > slow -> +1, ngược lại 0        (ADR-2.2)
        RSI_longshort : state machine 30/40/70/60             (ADR-2.4)

    PHÁI SINH (biến đổi tối thiểu từ canonical, để tách ảnh hưởng vế SHORT):
        SMA_longshort : thay FLAT bằng SHORT  (0 -> -1), giữ nguyên NaN burn-in
        RSI_longonly  : bỏ vế short           (clip lower=0), giữ nguyên NaN
    """
    sma_lo = sma_crossover_signal(
        df, short_window=SMA_FAST, long_window=SMA_SLOW
    )["signal"]

    rsi_ls = rsi_signal(
        df, window=RSI_N,
        long_entry=RSI_LONG_ENTRY, long_exit=RSI_LONG_EXIT,
        short_entry=RSI_SHORT_ENTRY, short_exit=RSI_SHORT_EXIT,
    )["signal"]

    # SMA long/short: 1 -> +1, 0 -> -1, NaN giữ nguyên
    sma_ls = sma_lo.where(sma_lo.isna(), sma_lo.replace({0.0: -1.0}))

    # RSI long-only: -1 -> 0, NaN giữ nguyên
    rsi_lo = rsi_ls.where(rsi_ls.isna(), rsi_ls.clip(lower=0.0))

    return {
        "SMA_longonly": sma_lo,
        "SMA_longshort": sma_ls,
        "RSI_longshort": rsi_ls,
        "RSI_longonly": rsi_lo,
    }


# ════════════════════════════════════════════════════════════════════
# HELPERS
# ════════════════════════════════════════════════════════════════════

def trim_and_rebase(result: pd.DataFrame, trim: int) -> pd.DataFrame:
    """
    Cắt warm-up rồi DỰNG LẠI equity/drawdown từ strategy_return.

    Bắt buộc vì require_atr=True chặn lệnh trong ATR warm-up -> nếu không cắt
    đều hai bên, baseline có thêm N bar giao dịch mà cấu hình stop không có.
    """
    out = result.iloc[trim:].copy()
    eq = INITIAL_CAPITAL * (1.0 + out["strategy_return"].fillna(0.0)).cumprod()
    out["equity_curve"] = eq
    peak = eq.cummax()
    out["drawdown"] = (eq - peak) / peak
    return out


def evaluate(result: pd.DataFrame) -> dict:
    """Gộp 7 metrics Sprint 3.2 + 4 metrics Sprint 3.5 + thống kê stop."""
    row = pd.concat([
        compute_metrics(result),
        compute_drawdown_shape_metrics(result),
    ]).to_dict()

    if "stopped" in result.columns:
        st = summarize_stops(result)
        row["n_stops"] = st["n_stop_events"]
        row["worst_stop_return"] = st["worst_stop_return"]
        row["n_locked"] = st["n_bars_locked_out"]
    else:
        row["n_stops"] = 0
        row["worst_stop_return"] = np.nan
        row["n_locked"] = 0
    return row


def config_id(strategy: str, mode: str, trigger: str, lock, k) -> str:
    if mode == "none":
        return f"{strategy}|baseline"
    return f"{strategy}|{mode}|{trigger}|{'lock' if lock else 'free'}|k{k}"


def sha256_of(path: Path) -> str:
    if not path.exists():
        return "MISSING"
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


# ════════════════════════════════════════════════════════════════════
# GRID
# ════════════════════════════════════════════════════════════════════

def run_grid(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    strategies = build_signals(df)
    rows: list[dict] = []
    equity: dict[str, pd.Series] = {}

    for strat_name, sig in strategies.items():
        # Baseline — KHÔNG stop
        base = trim_and_rebase(BacktestEngine(**COST).run(df, sig), TRIM)
        cid = config_id(strat_name, "none", "none", None, np.nan)
        equity[cid] = base["equity_curve"]
        rows.append(dict(config_id=cid, strategy=strat_name, mode="none",
                         trigger="none", lock=None, k=np.nan, **evaluate(base)))

        for mode in MODES:
            for trigger in TRIGGERS:
                for lock in LOCKS:
                    for k in K_GRID:
                        cfg = StopConfig(k=k, n=ATR_N, mode=mode,
                                         trigger=trigger, lock_after_stop=lock)
                        res = trim_and_rebase(
                            BacktestEngine(**COST, stop_config=cfg).run(df, sig),
                            TRIM,
                        )
                        cid = config_id(strat_name, mode, trigger, lock, k)
                        equity[cid] = res["equity_curve"]
                        rows.append(dict(config_id=cid, strategy=strat_name,
                                         mode=mode, trigger=trigger, lock=lock,
                                         k=k, **evaluate(res)))

    return pd.DataFrame(rows), pd.DataFrame(equity)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    if not DATA.exists():
        raise FileNotFoundError(f"Không thấy {DATA}")
    df = pd.read_parquet(DATA)
    df.columns = [c.lower() for c in df.columns]

    n_strat = 4
    n_combo = len(MODES) * len(TRIGGERS) * len(LOCKS) * len(K_GRID)
    n_expected = n_strat * (1 + n_combo)
    print(f"Dữ liệu : {len(df)} bar  {df.index[0].date()} → {df.index[-1].date()}")
    print(f"Grid    : {n_expected} backtest "
          f"({n_strat * n_combo} tổ hợp + {n_strat} baseline)")
    print(f"Warm-up : cắt {TRIM} bar đầu ở CẢ baseline lẫn mọi cấu hình stop\n")

    grid, equity = run_grid(df)
    assert len(grid) == n_expected, f"Kỳ vọng {n_expected} dòng, có {len(grid)}"

    grid.to_csv(GRID_CSV, index=False)
    equity.to_parquet(EQUITY_PARQUET)

    meta = {
        "sprint": "3.5",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "data_file": DATA.name,
        "n_bars": int(len(df)),
        "date_range": [str(df.index[0].date()), str(df.index[-1].date())],
        "trim_warmup": TRIM,
        "initial_capital": INITIAL_CAPITAL,
        "cost": COST,
        "grid": {"k": K_GRID, "mode": MODES, "trigger": TRIGGERS,
                 "lock": LOCKS, "atr_n": ATR_N},
        "strategies": {
            "SMA_longonly": {"source": "src.features.momentum.sma_crossover_signal",
                             "params": [SMA_FAST, SMA_SLOW], "canonical": True},
            "SMA_longshort": {"source": "derived: 0 -> -1",
                              "params": [SMA_FAST, SMA_SLOW], "canonical": False},
            "RSI_longshort": {"source": "src.features.rsi.rsi_signal",
                              "params": [RSI_N, RSI_LONG_ENTRY, RSI_LONG_EXIT,
                                         RSI_SHORT_EXIT, RSI_SHORT_ENTRY],
                              "canonical": True},
            "RSI_longonly": {"source": "derived: clip(lower=0)",
                             "params": [RSI_N, RSI_LONG_ENTRY, RSI_LONG_EXIT],
                             "canonical": False},
        },
        "n_backtests": int(len(grid)),
        "source_sha256": {
            p.relative_to(ROOT).as_posix(): sha256_of(p) for p in SOURCE_FILES
        },
    }
    META_JSON.write_text(json.dumps(meta, indent=2, ensure_ascii=False),
                         encoding="utf-8")

    print(f"✓ {GRID_CSV.relative_to(ROOT)}        ({len(grid)} dòng)")
    print(f"✓ {EQUITY_PARQUET.relative_to(ROOT)}  ({equity.shape[1]} đường equity)")
    print(f"✓ {META_JSON.relative_to(ROOT)}")
    print("\nTiếp theo: mở notebooks/3_5_risk_controls.py để đọc và diễn giải.")


if __name__ == "__main__":
    main()
