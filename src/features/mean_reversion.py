"""
src/features/mean_reversion.py
==============================
Sprint 2.3 — MEAN REVERSION: Z-Score Strategy

PURPOSE
-------
Tạo tín hiệu giao dịch dựa trên giả thuyết Mean Reversion:
"Khi giá lệch quá xa khỏi trung bình (Z-score lớn), nó có xu hướng quay về."

SPECS (đã chốt với Architect ở Sprint 2.3):
- Lookback: 20 ngày (Bollinger Bands convention)
- Entry: |Z| > 1.5  → vào lệnh
- Exit:  |Z| < 0.5  → thoát lệnh
- Long-Short: SHORT khi Z > 1.5, LONG khi Z < -1.5 (đối xứng)
- Stateful: giữ vị thế đến khi Z chạm exit threshold
- Z-score trên `close` (Option A — chấp nhận giả định local stationarity,
  sẽ thay bằng Z-score trên returns ở Sprint 2.5)
- Edge case STD < epsilon → Z = NaN → giữ vị thế cũ
- Soft volume mask: không sinh signal khi volume = 0

CÔNG THỨC TOÁN HỌC
------------------
SMA_N(t)  = Σ(P_{t-N+1}, ..., P_t) / N
STD_N(t)  = sqrt(Σ(P_i - SMA(t))² / (N-1))   ← sample std, ddof=1
Z(t)      = (P_t - SMA_N(t)) / STD_N(t)

Signal(t) =  -1  nếu Z(t) > +1.5             (SHORT, đối xứng)
             +1  nếu Z(t) < -1.5             (LONG)
             0   nếu |Z(t)| < 0.5 VÀ đang có vị thế  (EXIT)
             signal(t-1) nếu nằm giữa exit và entry (HOLD — Stateful)
             NaN nếu Z = NaN hoặc volume = 0 → giữ vị thế cũ

⚠️ CẢNH BÁO: Backtest Long-Short hiện KHÔNG mô phỏng:
   - Borrow cost (~2-5%/năm khi short)
   - Dividend liability (người short trả cổ tức)
   - Short squeeze risk
   → Net return trong backtest sẽ OPTIMISTIC so với thực tế.
   → Sprint 3.x sẽ thêm các chi phí này vào backtest engine.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


# ════════════════════════════════════════════════════════════════════
# CORE FUNCTIONS
# ════════════════════════════════════════════════════════════════════

def compute_zscore(
    prices: pd.Series,
    window: int = 20,
    epsilon: float = 1e-8,
) -> pd.DataFrame:
    """
    Tính rolling Z-score với edge case xử lý STD ≈ 0.

    Parameters
    ----------
    prices : pd.Series
        Chuỗi giá (mặc định close).
    window : int
        Lookback window (mặc định 20).
    epsilon : float
        Ngưỡng tối thiểu cho STD. Nếu STD < epsilon → coi như "không
        đủ thông tin" → Z = NaN. KHÔNG fill về 0 vì 0 có nghĩa khác
        (đã thảo luận ở BƯỚC 3 CHALLENGE).

    Returns
    -------
    pd.DataFrame có 3 cột:
        sma_20    : rolling mean
        std_20    : rolling std (sample, ddof=1)
        zscore    : (price - sma) / std_safe
                    NaN khi: chưa đủ data HOẶC STD < epsilon
    """
    if window <= 0:
        raise ValueError(f"Window phải > 0, nhận: {window}")

    # ──────────────────────────────────────────────────────────────
    # SMA — công thức: SMA_N(t) = Σ P / N
    # ──────────────────────────────────────────────────────────────
    sma = prices.rolling(window=window, min_periods=window).mean()

    # ──────────────────────────────────────────────────────────────
    # STD — công thức: STD = sqrt(Σ(P - SMA)² / (N-1))
    #
    # ddof=1 = "sample standard deviation" (chia N-1).
    # Đây là convention thống kê chuẩn khi dữ liệu là một MẪU
    # (chứ không phải toàn bộ population). Pandas mặc định cũng ddof=1.
    # ──────────────────────────────────────────────────────────────
    std = prices.rolling(window=window, min_periods=window).std(ddof=1)

    # ──────────────────────────────────────────────────────────────
    # EDGE CASE: STD < epsilon → NaN
    # ──────────────────────────────────────────────────────────────
    # Lý do KHÔNG fill về 0 (đã thảo luận BƯỚC 3):
    #   • STD ≈ 0 nghĩa là "thiếu thông tin về biến động"
    #   • KHÔNG nghĩa là "giá không bất thường"
    #   • Fill 0 → tạo ra Z = 0 giả → sai logic Mean Reversion
    # Cách đúng: trả NaN → signal logic sẽ "giữ vị thế cũ"
    # ──────────────────────────────────────────────────────────────
    std_safe = std.where(std > epsilon, np.nan)

    # ──────────────────────────────────────────────────────────────
    # Z-SCORE — công thức: Z = (P - SMA) / STD
    # ──────────────────────────────────────────────────────────────
    # Mapping công thức → code:
    #   • (P_t - SMA_N(t))    →   (prices - sma)
    #   • / STD_N(t)          →   / std_safe
    #   • Khi std_safe là NaN → kết quả NaN (pandas tự xử lý)
    zscore = (prices - sma) / std_safe

    return pd.DataFrame({
        "sma_20": sma,
        "std_20": std,
        "zscore": zscore,
    })


def zscore_signal(
    df: pd.DataFrame,
    window: int = 20,
    entry_threshold: float = 1.5,
    exit_threshold: float = 0.5,
    price_col: str = "close",
    volume_col: str = "volume",
    epsilon: float = 1e-8,
) -> pd.DataFrame:
    """
    Sinh tín hiệu Mean Reversion Long-Short Stateful.

    LOGIC STATEFUL (Cách A — đã chốt):
    ───────────────────────────────────
    State machine 3 trạng thái: FLAT (0), LONG (+1), SHORT (-1)

    Transition rules:
    ─────────────────────────────────────────────────────────
    │ Current │ Z-score             │ Next state          │
    ├─────────┼─────────────────────┼─────────────────────┤
    │ FLAT    │ Z < -entry          │ → LONG              │
    │ FLAT    │ Z > +entry          │ → SHORT             │
    │ FLAT    │ otherwise           │ FLAT                │
    ├─────────┼─────────────────────┼─────────────────────┤
    │ LONG    │ |Z| < exit          │ → FLAT (exit)       │
    │ LONG    │ otherwise           │ LONG (hold)         │
    ├─────────┼─────────────────────┼─────────────────────┤
    │ SHORT   │ |Z| < exit          │ → FLAT (exit)       │
    │ SHORT   │ otherwise           │ SHORT (hold)        │
    ├─────────┼─────────────────────┼─────────────────────┤
    │ ANY     │ Z = NaN OR vol = 0  │ giữ nguyên state    │
    └─────────────────────────────────────────────────────┘

    Parameters
    ----------
    df : pd.DataFrame
        Phải có price_col và volume_col.
    window, entry_threshold, exit_threshold : xem module docstring
    price_col, volume_col : str
        Tên cột — mặc định 'close', 'volume' (chuẩn của Module 1).

    Returns
    -------
    pd.DataFrame
        Bản sao của df, thêm 4 cột:
            sma_20, std_20, zscore, signal
    """

    # ──────────────────────────────────────────────────────────────
    # GUARD CLAUSES
    # ──────────────────────────────────────────────────────────────
    for col in [price_col, volume_col]:
        if col not in df.columns:
            raise KeyError(f"Thiếu cột '{col}'. Có sẵn: {list(df.columns)}")
    if entry_threshold <= exit_threshold:
        raise ValueError(
            f"entry ({entry_threshold}) phải > exit ({exit_threshold}). "
            "Nếu không, hysteresis (vùng giữ vị thế) không tồn tại."
        )
    if not df.index.is_monotonic_increasing:
        raise ValueError("Index phải sort tăng dần theo thời gian.")

    out = df.copy()

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 1: Tính Z-score
    # ──────────────────────────────────────────────────────────────
    z_data = compute_zscore(out[price_col], window=window, epsilon=epsilon)
    out["sma_20"] = z_data["sma_20"]
    out["std_20"] = z_data["std_20"]
    out["zscore"] = z_data["zscore"]

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 2: Soft volume mask
    # ──────────────────────────────────────────────────────────────
    # Ngày volume = 0 → close không phản ánh giao dịch thực → không tin Z
    # Đánh dấu bằng NaN trong "z_usable" — z_score gốc vẫn được lưu.
    volume_ok = out[volume_col] > 0
    z_usable = out["zscore"].where(volume_ok, np.nan)

    # ──────────────────────────────────────────────────────────────
    # BƯỚC 3: STATEFUL SIGNAL GENERATION
    # ──────────────────────────────────────────────────────────────
    # ⚠️ Không thể vectorize 100% vì có state dependency
    # (signal hôm nay phụ thuộc signal hôm qua + Z hôm nay).
    # Dùng for-loop — chấp nhận chậm hơn vectorized, nhưng đúng logic.
    #
    # Trade-off: với 1257 ngày ORCL, loop chạy < 0.1s — không phải bottleneck.
    # Nếu sau này backtest 10,000 ticker × 5 năm, cần optimize bằng numba/cython.
    # ──────────────────────────────────────────────────────────────

    signal_arr = np.zeros(len(out), dtype=float)
    prev_state = 0.0  # bắt đầu ở FLAT

    for i, z in enumerate(z_usable.values):

        # Edge case: Z = NaN (burn-in HOẶC STD ≈ 0 HOẶC volume = 0)
        # → Giữ nguyên vị thế cũ (Stateful rule)
        if np.isnan(z):
            signal_arr[i] = prev_state
            continue

        # State machine
        if prev_state == 0.0:                 # đang FLAT
            if z < -entry_threshold:
                new_state = +1.0              # vào LONG
            elif z > entry_threshold:
                new_state = -1.0              # vào SHORT
            else:
                new_state = 0.0               # vẫn FLAT
        elif prev_state == +1.0:              # đang LONG
            if abs(z) < exit_threshold:
                new_state = 0.0               # thoát LONG
            else:
                new_state = +1.0              # giữ LONG (hysteresis)
        else:                                 # đang SHORT (prev_state == -1.0)
            if abs(z) < exit_threshold:
                new_state = 0.0               # thoát SHORT
            else:
                new_state = -1.0              # giữ SHORT

        signal_arr[i] = new_state
        prev_state = new_state

    # Burn-in period: trước khi Z có giá trị hợp lệ đầu tiên → signal = NaN
    # (không phải 0 — vì 0 có nghĩa "đã quyết định FLAT", còn NaN là "chưa quyết định")
    burn_in_mask = out["zscore"].isna() & (out["zscore"].expanding().count() == 0)
    # Simpler: signal trước first_valid_index của zscore → NaN
    first_valid = out["zscore"].first_valid_index()
    signal_series = pd.Series(signal_arr, index=out.index, name="signal")
    if first_valid is not None:
        signal_series.loc[:first_valid] = signal_series.loc[:first_valid].where(
            signal_series.loc[:first_valid].index >= first_valid, np.nan
        )
        # Đơn giản hơn: mask tất cả các index < first_valid thành NaN
        signal_series[signal_series.index < first_valid] = np.nan

    out["signal"] = signal_series

    return out


def backtest_signal_ls(
    df: pd.DataFrame,
    return_col: str = "simple_return",
    signal_col: str = "signal",
) -> pd.DataFrame:
    """
    ⚠️ DEPRECATED (Sprint 3.1): Use src.backtest.BacktestEngine instead.
    ─────────────────────────────────────────────────────────────────
    Sprint 3.1 established unified engine as single source of truth for
    backtesting. This function kept for backward reference với notebooks
    Module 2 cũ, KHÔNG dùng cho code mới.

    Migration path:
        from src.backtest import BacktestEngine
        engine = BacktestEngine(initial_capital=10_000)
        result = engine.run(price_data=df, signal=df['signal'])

    Reason: Engine layer chịu trách nhiệm anti look-ahead (.shift(1)),
    tách bạch khỏi Strategy layer. Xem ADR-3.1 for design rationale.
    ─────────────────────────────────────────────────────────────────
    
    Backtest hỗ trợ Long-Short (mở rộng từ Sprint 2.2 backtest_signal).

    ANTI LOOK-AHEAD: Strategy return(t) = Signal(t-1) × Return(t)

    LONG-SHORT MECHANICS:
    ─────────────────────
    signal = +1 (LONG)  : strategy_return = +1 × daily_return
    signal = -1 (SHORT) : strategy_return = -1 × daily_return
                          → giá GIẢM thì strategy LÃI (đúng tinh thần SHORT)
    signal =  0 (FLAT)  : strategy_return = 0

    Parameters
    ----------
    df : pd.DataFrame
        Phải có return_col và signal_col.

    Returns
    -------
    pd.DataFrame có thêm 2 cột:
        strategy_return  : return của chiến lược mỗi ngày
        cum_strategy     : cộng dồn (compound)
    """
    if return_col not in df.columns:
        raise KeyError(f"Thiếu cột '{return_col}'.")
    if signal_col not in df.columns:
        raise KeyError(f"Thiếu cột '{signal_col}'.")

    out = df.copy()

    # ──────────────────────────────────────────────────────────────
    # CORE ANTI LOOK-AHEAD:
    # signal.shift(1) → dùng signal hôm qua, không phải hôm nay.
    # Pandas xử lý cho cả LONG (+1) và SHORT (-1) tự nhiên qua phép nhân.
    # ──────────────────────────────────────────────────────────────
    out["strategy_return"] = out[signal_col].shift(1) * out[return_col]

    # Cumulative compound return
    out["cum_strategy"] = (1 + out["strategy_return"].fillna(0)).cumprod() - 1

    return out


# ════════════════════════════════════════════════════════════════════
# DEMO BLOCK — chạy độc lập để verify logic
# ════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    """
    Demo trên giá giả lập có 2 regime:
      Phase 1: SIDEWAYS (Mean Reversion thắng)
      Phase 2: STRONG UPTREND (Mean Reversion thua)
    Mục đích: cho Architect thấy regime sensitivity rõ ràng.
    """
    from src.features.returns import compute_returns

    print("\n" + "█" * 60)
    print("  DEMO: Sprint 2.3 — Mean Reversion Z-Score (Long-Short)")
    print("█" * 60)

    # ── Sinh giá có 2 regime rõ rệt ──
    np.random.seed(42)
    n_days = 500
    dates = pd.date_range("2023-01-01", periods=n_days, freq="B")

    # Phase 1 (250 ngày): SIDEWAYS — mean-reverting around 100
    # Phase 2 (250 ngày): UPTREND — drift +0.001/ngày
    sideways = 100 + np.cumsum(np.random.normal(0, 0.5, 250))
    sideways = sideways - (sideways.mean() - 100)  # re-center quanh 100

    uptrend_returns = np.random.normal(0.001, 0.015, 250)
    uptrend = sideways[-1] * np.exp(np.cumsum(uptrend_returns))

    prices = np.concatenate([sideways, uptrend])
    volumes = np.random.randint(1_000_000, 5_000_000, size=n_days)

    df = pd.DataFrame({"close": prices, "volume": volumes}, index=dates)
    df.index.name = "date"

    # ── Pipeline: returns → signal → backtest ──
    df = compute_returns(df)
    df = zscore_signal(df, window=20, entry_threshold=1.5, exit_threshold=0.5)
    df = backtest_signal_ls(df)

    # ── Phân tích đếm trades ──
    state_changes = df["signal"].diff().abs()
    n_trades = int((state_changes > 0).sum())

    n_long = int((df["signal"] == 1).sum())
    n_short = int((df["signal"] == -1).sum())
    n_flat = int((df["signal"] == 0).sum())
    n_nan = int(df["signal"].isna().sum())

    # ── So sánh với Buy & Hold ──
    buy_hold_cum = (1 + df["simple_return"].fillna(0)).cumprod() - 1
    final_buy_hold = buy_hold_cum.iloc[-1]
    final_strategy = df["cum_strategy"].iloc[-1]

    # ── So sánh 2 regime tách biệt ──
    mid = n_days // 2
    phase1_strategy = (1 + df["strategy_return"].iloc[:mid].fillna(0)).cumprod().iloc[-1] - 1
    phase2_strategy = (1 + df["strategy_return"].iloc[mid:].fillna(0)).cumprod().iloc[-1] - 1
    phase1_bh = (1 + df["simple_return"].iloc[:mid].fillna(0)).cumprod().iloc[-1] - 1
    phase2_bh = (1 + df["simple_return"].iloc[mid:].fillna(0)).cumprod().iloc[-1] - 1

    print("\n--- Phân bố Signal ---")
    print(f"  LONG  (+1) : {n_long:>4} ngày ({n_long/n_days*100:.1f}%)")
    print(f"  SHORT (-1) : {n_short:>4} ngày ({n_short/n_days*100:.1f}%)")
    print(f"  FLAT  ( 0) : {n_flat:>4} ngày ({n_flat/n_days*100:.1f}%)")
    print(f"  NaN        : {n_nan:>4} ngày ({n_nan/n_days*100:.1f}%)")
    print(f"  Trades     : {n_trades}")

    print("\n" + "─" * 60)
    print("  KẾT QUẢ TỔNG (500 ngày toy data)")
    print("─" * 60)
    print(f"  Buy & Hold        : {final_buy_hold:+.2%}")
    print(f"  Mean Reversion LS : {final_strategy:+.2%}")

    print("\n" + "─" * 60)
    print("  PHÂN TÍCH THEO REGIME (bài học về regime sensitivity)")
    print("─" * 60)
    print(f"  Phase 1 (SIDEWAYS):")
    print(f"      Buy & Hold        : {phase1_bh:+.2%}")
    print(f"      Mean Reversion LS : {phase1_strategy:+.2%}  ← MR nên THẮNG ở đây")
    print(f"  Phase 2 (UPTREND):")
    print(f"      Buy & Hold        : {phase2_bh:+.2%}")
    print(f"      Mean Reversion LS : {phase2_strategy:+.2%}  ← MR có thể THUA ở đây")

    # ── Sample các giai đoạn ──
    print("\n--- Sample khi đang LONG (Z < -1.5) ---")
    long_samples = df[df["signal"] == 1].head(3)
    if len(long_samples) > 0:
        print(long_samples[["close", "sma_20", "std_20", "zscore", "signal"]].to_string())

    print("\n--- Sample khi đang SHORT (Z > +1.5) ---")
    short_samples = df[df["signal"] == -1].head(3)
    if len(short_samples) > 0:
        print(short_samples[["close", "sma_20", "std_20", "zscore", "signal"]].to_string())

    print("\n⚠️  CẢNH BÁO: Backtest CHƯA tính borrow cost & dividend liability.")
    print("    Kết quả Long-Short OPTIMISTIC so với thực tế.")
    print("    Sẽ refactor ở Module 3 với realistic transaction costs.\n")
    print("✅ Sprint 2.3 demo hoàn tất.\n")