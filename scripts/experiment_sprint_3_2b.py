"""
scripts/experiment_sprint_3_2b.py
=================================
Sprint 3.2b — PHÒNG THÍ NGHIỆM (chỉ TÍNH). Bước 5.

Câu hỏi: trong ~10 metric đang dùng, thực sự có bao nhiêu CHIỀU độc lập?

Cách làm: đọc 164 equity curve từ artifact Sprint 3.5 (KHÔNG chạy lại backtest),
tái tạo strategy_return từ mỗi equity, tính đủ metric cũ + 6 metric mới cho từng
cấu hình, rồi dựng ma trận tương quan giữa các metric trên 164 điểm dữ liệu.

⚠️ KHÔNG chạy lại grid. Tái dùng sprint_3_5_equity.parquet (Q6 Architect).
   Đây đúng tinh thần "scripts sống lâu, tái sử dụng ở sprint sau".

ARTIFACT XUẤT RA
    results/backtest/sprint_3_2b_metrics.csv      — 1 dòng/cấu hình, mọi metric
    results/backtest/sprint_3_2b_corr.csv         — ma trận tương quan |ρ|
    results/backtest/sprint_3_2b_flags.csv        — cờ vàng/đỏ
    results/backtest/sprint_3_2b_meta.json        — sha256 nguồn + tham số

Chạy:  python -m scripts.experiment_sprint_3_2b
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

from src.backtest.metrics import (
    compute_distribution_metrics,
    compute_drawdown_shape_metrics,
    compute_metric_correlation_matrix,
    compute_metrics,
    compute_tail_metrics,
)

OUT_DIR = ROOT / "results" / "backtest"
EQUITY_IN = OUT_DIR / "sprint_3_5_equity.parquet"
GRID_IN = OUT_DIR / "sprint_3_5_grid.csv"

METRICS_CSV = OUT_DIR / "sprint_3_2b_metrics.csv"
CORR_CSV = OUT_DIR / "sprint_3_2b_corr.csv"
FLAGS_CSV = OUT_DIR / "sprint_3_2b_flags.csv"
META_JSON = OUT_DIR / "sprint_3_2b_meta.json"

INITIAL_CAPITAL = 10_000.0

# Các metric đưa vào ma trận tương quan (KHÓA TRƯỚC — chống cherry-pick).
# Đây là các trục ta muốn kiểm tính trực giao.
CORR_COLUMNS = [
    "sharpe_ratio", "sortino_ratio", "calmar_ratio", "martin_ratio",  # khối ratio
    "annual_volatility", "max_drawdown", "ulcer_index",               # rủi ro
    "cvar_historical", "var_historical",                              # đuôi
    "skewness", "excess_kurtosis",                                    # hình dạng
]

SOURCE_FILES = [
    Path(__file__).resolve(),
    ROOT / "src" / "backtest" / "metrics" / "_core.py",
    ROOT / "src" / "backtest" / "metrics" / "ratios.py",
    ROOT / "src" / "backtest" / "metrics" / "drawdown.py",
    ROOT / "src" / "backtest" / "metrics" / "distribution.py",
    ROOT / "src" / "backtest" / "metrics" / "tail.py",
    ROOT / "src" / "backtest" / "metrics" / "orthogonality.py",
]


def sha256_of(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16] if p.exists() else "MISSING"


def reconstruct_result(equity: pd.Series) -> pd.DataFrame:
    """
    Tái tạo backtest_result tối thiểu từ MỘT equity curve.

    strategy_return = pct_change(equity). position: suy ra 'có giao dịch' = ngày
    equity đổi. Đây là XẤP XỈ đủ cho distribution/tail/drawdown metrics — những
    metric chỉ cần strategy_return + equity + drawdown, KHÔNG cần signal gốc.

    ⚠️ time_in_market ở đây là xấp xỉ (đếm ngày return != 0). Với mục đích ma trận
    tương quan giữa các metric thì đủ; con số TIM tuyệt đối vẫn lấy từ grid CSV.
    """
    r = equity.pct_change(fill_method=None)
    eq = equity.copy()
    peak = eq.cummax()
    dd = (eq - peak) / peak
    # position xấp xỉ: 1.0 nếu có biến động trong ngày, else 0 (chỉ để TIM không NaN)
    pos = (r.fillna(0.0) != 0).astype(float)
    return pd.DataFrame({
        "strategy_return": r,
        "equity_curve": eq,
        "drawdown": dd,
        "position": pos,
    })


def evaluate_all(result: pd.DataFrame) -> dict:
    row = {}
    row.update(compute_metrics(result).to_dict())            # 7 ratio/risk
    row.update(compute_distribution_metrics(result).to_dict())  # skew, kurt, n_obs
    row.update(compute_tail_metrics(result).to_dict())          # VaR/CVaR/mVaR
    # drawdown-shape: chỉ lấy ulcer/martin (TIM xấp xỉ nên bỏ cagr_per_exposure)
    dd = compute_drawdown_shape_metrics(result)
    row["ulcer_index"] = dd["ulcer_index"]
    row["martin_ratio"] = dd["martin_ratio"]
    return row


def main() -> None:
    if not EQUITY_IN.exists():
        raise FileNotFoundError(
            f"Thiếu {EQUITY_IN}. Chạy trước: python -m scripts.experiment_sprint_3_5"
        )
    equity = pd.read_parquet(EQUITY_IN)
    grid = pd.read_csv(GRID_IN)
    print(f"Đọc {equity.shape[1]} equity curves từ {EQUITY_IN.name}")

    rows = []
    for cid in equity.columns:
        result = reconstruct_result(equity[cid].dropna())
        row = {"config_id": cid}
        # gắn lại metadata cấu hình từ grid (strategy, mode, trigger, lock, k)
        meta_row = grid[grid["config_id"] == cid]
        if len(meta_row):
            for c in ("strategy", "mode", "trigger", "lock", "k"):
                row[c] = meta_row.iloc[0][c]
        row.update(evaluate_all(result))
        rows.append(row)

    metrics_df = pd.DataFrame(rows).set_index("config_id")
    metrics_df.to_csv(METRICS_CSV)
    print(f"✓ {METRICS_CSV.name}  ({len(metrics_df)} cấu hình × {metrics_df.shape[1]} cột)")

    # ── Ma trận tương quan giữa các METRIC (không phải giữa cấu hình) ──
    present = [c for c in CORR_COLUMNS if c in metrics_df.columns]
    corr, flags = compute_metric_correlation_matrix(metrics_df, columns=present)
    corr.to_csv(CORR_CSV)
    flags.to_csv(FLAGS_CSV)
    print(f"✓ {CORR_CSV.name}, {FLAGS_CSV.name}  ({len(present)} metric)")

    # ── mVaR guard: đếm bao nhiêu cấu hình bị NaN do phi-monotonic (H5) ──
    n_mvar_nan = int(metrics_df["var_modified_cf"].isna().sum())
    n_cf_nonmono = int((~metrics_df["cf_monotonic"]).sum())

    meta = {
        "sprint": "3.2b",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "n_configs": int(len(metrics_df)),
        "corr_columns": present,
        "corr_method": "spearman",
        "flag_yellow": 0.80, "flag_red": 0.90,
        "mvar_nan_count": n_mvar_nan,
        "cf_nonmonotonic_count": n_cf_nonmono,
        "source_sha256": {p.relative_to(ROOT).as_posix(): sha256_of(p) for p in SOURCE_FILES},
    }
    META_JSON.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"✓ {META_JSON.name}")
    print(f"\n  H5 check: mVaR NaN = {n_mvar_nan}/{len(metrics_df)}  "
          f"(CF phi-monotonic = {n_cf_nonmono})")
    print("\nTiếp theo: mở notebooks/3_2b_orthogonal_metrics.py để đọc ma trận.")


if __name__ == "__main__":
    main()
