# %% [markdown]
# # Sprint 3.5 — Risk Controls: Sổ tay thí nghiệm
#
# **File này là SỔ TAY, không phải báo cáo.**
# Nó giữ cả vết sai: dự đoán của tôi nằm TRƯỚC kết quả, và khoảng cách
# giữa hai thứ đó chính là bài học. Kết luận đã chưng cất thì nằm ở ADR-3.5.
#
# Định dạng: percent-format (`# %%`). Chạy interactive trong VS Code / Spyder,
# nhưng diff sạch trong git vì không nhúng output.
#
# ---
# ## Quy tắc đọc biểu đồ (Sprint 3.5 giữ nguyên từ handover)
# - Nhìn **hình dạng** trước, số sau.
# - Luôn có **baseline** để so.
# - Log scale cho equity.
# - **Hoài nghi biểu đồ đẹp** — equity thẳng tắp = nghi look-ahead/overfit.
#
# ## ⚠️ Ba cảnh báo phải giữ trong đầu suốt notebook này
# 1. **Confound time-in-market.** Stop-loss cải thiện equity một phần vì nó
#    khiến ta ở ngoài thị trường. Với chiến lược đang lỗ, "ngừng chơi" tự nó
#    đã cải thiện kết quả. Luôn đọc `cagr_per_exposure`, không chỉ `max_drawdown`.
# 2. **CAGR âm làm mọi tỷ số đảo nghĩa.** Khi tử số âm, chia cho rủi ro NHỎ hơn
#    làm tỷ số BỚT âm — trông "tốt hơn" nhưng chỉ nghĩa là "thua êm hơn".
# 3. **80 tổ hợp là đất data-snooping.** Ta tìm VÙNG ỔN ĐỊNH, không tìm ô tốt nhất.
#    Một ô vượt trội đơn lẻ là bằng chứng của nhiễu.

# %%
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

ROOT = Path.cwd()
if not (ROOT / "src").exists():          # nếu chạy từ trong notebooks/
    ROOT = ROOT.parent
sys.path.insert(0, str(ROOT))

sns.set_theme(style="whitegrid", palette="deep")
pd.set_option("display.width", 160)
pd.set_option("display.max_columns", 40)

OUT_DIR = ROOT / "results" / "backtest"
FIG_DIR = ROOT / "results" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)


# %% [markdown]
# ## 0. Kiểm tra ĐỘ TƯƠI của artifact
#
# Áp đúng contract từ Module 1: *"Raw là single source of truth — cache không
# được sống lâu hơn nguồn gốc."* CSV ở đây là **cache** của kết quả grid.
#
# Nếu `engine.py` / `stops.py` / `metrics.py` đã đổi sau lần chạy grid gần nhất,
# mọi biểu đồ dưới đây là **dữ liệu ôi thiu** — và điều nguy hiểm là nó vẫn vẽ đẹp.
# Ô này chặn đúng tình huống đó bằng cách so sha256, không dựa vào trí nhớ.

# %%
import hashlib


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.exists() else "MISSING"


meta_path = OUT_DIR / "sprint_3_5_meta.json"
if not meta_path.exists():
    raise FileNotFoundError(
        "Chưa có artifact. Chạy trước:  python -m scripts.experiment_sprint_3_5"
    )

meta = json.loads(meta_path.read_text(encoding="utf-8"))
stale = {
    rel: (recorded, sha256_of(ROOT / rel))
    for rel, recorded in meta["source_sha256"].items()
    if sha256_of(ROOT / rel) != recorded
}

print(f"Grid chạy lúc : {meta['generated_at']}")
print(f"Dữ liệu       : {meta['data_file']}  {meta['date_range']}  ({meta['n_bars']} bar)")
print(f"Số backtest   : {meta['n_backtests']}")
print(f"Grid k        : {meta['grid']['k']}")
print(f"Cắt warm-up   : {meta['trim_warmup']} bar")

if stale:
    for rel, (old, new) in stale.items():
        print(f"  ✗ {rel}: đã ghi {old} → hiện tại {new}")
    raise RuntimeError(
        "ARTIFACT ÔI THIU — file nguồn đã đổi sau lần chạy grid.\n"
        "Chạy lại:  python -m scripts.experiment_sprint_3_5"
    )
print("\n✓ Artifact còn tươi — mọi file nguồn khớp hash.")

# %%
grid = pd.read_csv(OUT_DIR / "sprint_3_5_grid.csv")
equity = pd.read_parquet(OUT_DIR / "sprint_3_5_equity.parquet")

stops = grid[grid["mode"] != "none"].copy()
stops["lock"] = stops["lock"].astype(bool)
base = grid[grid["mode"] == "none"].set_index("strategy")

print(f"{len(grid)} cấu hình, {equity.shape[1]} đường equity")
grid.head(3)


# %% [markdown]
# ## 1. Baseline — điểm xuất phát
#
# **Câu hỏi:** không có stop-loss thì hai chiến lược đứng ở đâu?
#
# Đây là mốc so sánh duy nhất có ý nghĩa. Mọi con số phía sau chỉ đáng đọc
# khi đặt cạnh dòng này.

# %%
cols = ["cagr", "max_drawdown", "ulcer_index", "time_in_market",
        "cagr_per_exposure", "sharpe_ratio", "calmar_ratio"]
print(base[cols].to_string(float_format=lambda x: f"{x:8.4f}"))

if (base["cagr"] < 0).any():
    print("\n⚠️ Có chiến lược CAGR ÂM → Sharpe/Calmar/Martin đảo nghĩa.")
    print("   Đọc cagr_per_exposure làm trục chính, không đọc tỷ số.")


# %% [markdown]
# ## 2. H1 & H2 — Stop-loss giúp hay hại, theo từng loại chiến lược?
#
# **Dự đoán của tôi (Huy), ghi TRƯỚC khi chạy:**
#
# - **H1** — SMA (momentum): stop-loss **CẢI THIỆN** `CAGR/TIM`.
#   *Lý do: strategy này phù hợp để dùng stop-loss.*
# - **H2** — RSI (mean-reversion): stop-loss **LÀM GIẢM** `CAGR/TIM`,
#   và giảm mạnh hơn so với SMA.
#   *Lý do: strategy này không phù hợp để dùng stop-loss.*
#
# **Cơ sở lý thuyết:** khi đang lỗ, momentum coi đó là *thesis gãy* (nên thoát),
# còn mean-reversion coi đó là *thesis được xác nhận* (lò xo nén chặt hơn).
# Cắt lỗ trên MR = bán đúng đáy ngay trước cú bật.
#
# **Cách đọc biểu đồ:** đường nằm TRÊN vạch đen = stop giúp. DƯỚI = stop hại.

# %%
STRATS = ["SMA_longonly", "SMA_longshort", "RSI_longshort", "RSI_longonly"]

fig, axes = plt.subplots(2, 2, figsize=(13, 8), sharex=True)
for ax, strat in zip(axes.ravel(), STRATS):
    b = base.loc[strat, "cagr_per_exposure"]
    sub = stops[(stops["strategy"] == strat) & stops["lock"]]
    for (mode, trig), g in sub.groupby(["mode", "trigger"]):
        g = g.sort_values("k")
        ax.plot(g["k"], 100 * g["cagr_per_exposure"], marker="o", label=f"{mode}/{trig}")
    ax.axhline(100 * b, color="black", ls="--", lw=1.8, label="baseline")
    canon = "CANONICAL" if strat in ("SMA_longonly", "RSI_longshort") else "phái sinh"
    ax.set_title(f"{strat}  ({canon})")
    ax.set_xlabel("k (bội số ATR)")
    ax.set_ylabel("CAGR / TIM (%)")
    ax.legend(fontsize=7)
fig.suptitle("H1/H2 — Trên vạch đen = stop GIÚP. Dưới = stop HẠI.")
fig.tight_layout()
fig.savefig(FIG_DIR / "3_5_h1h2_cagr_per_tim.png", dpi=130)
plt.show()

# %%
for strat in STRATS:
    fam = "H1 (momentum)" if strat.startswith("SMA") else "H2 (mean-reversion)"
    expect_better = strat.startswith("SMA")
    b = base.loc[strat, "cagr_per_exposure"]
    sub = stops[(stops["strategy"] == strat) & stops["lock"]]
    med = sub["cagr_per_exposure"].median()
    better = int((sub["cagr_per_exposure"] > b).sum())
    verdict = "ĐÚNG" if (med > b) == expect_better else "BỊ BÁC BỎ"
    print(f"\n{fam:<22}{strat}")
    print(f"  baseline CAGR/TIM      : {b:>8.2%}")
    print(f"  trung vị grid          : {med:>8.2%}")
    print(f"  tốt nhất grid          : {sub['cagr_per_exposure'].max():>8.2%}")
    print(f"  số cấu hình > baseline : {better}/{len(sub)}")
    print(f"  → {verdict}")

# %% [markdown]
# **⚠️ Cách đọc dòng `số cấu hình > baseline` — quan trọng nhất mục này.**
#
# Nếu chỉ báo cáo *"tốt nhất grid"*, ta luôn tìm được con số đẹp — với 20 cấu hình
# thì ô tốt nhất gần như chắc chắn vượt baseline **do ngẫu nhiên**.
# Tỷ lệ `x/20` mới nói lên sự thật: 16/20 tệ hơn baseline nghĩa là ô tốt nhất
# nhiều khả năng là **nhiễu**, không phải quy luật.
#
# **Nhận xét của tôi sau khi xem (điền tay):**
#
# > _Với H1 thì nói lên rằng cầu hình có thể cải thiện hiệu suất khi sử dụng stop-loss nhưng vẫn có ccos H1 ở longshort bị bác bỏ điều này có thể nghi ngờ SL có thể không phù hợp với strategy có long/short. H2 đúng như dự đoán không phù hợp nên làm giảm hiệu suất_


# %% [markdown]
# ## 3. H3 — Khoá re-entry có luôn tốt hơn không khoá?
#
# **Dự đoán của tôi:** `lock=True` tốt hơn trên **cả hai** chiến lược.
# *Lý do: lock tránh trường hợp signal vẫn mua và chạm stop-loss liên tục.*
#
# **Bối cảnh:** ở vòng kiểm tra sơ bộ, `atr_fixed` bỏ khoá cho kết quả TỆ HƠN
# cả baseline trên ORCL (43 lần bị quét). Đó là "chết vì ngàn nhát cắt".
# Nhưng đó là *một* cấu hình — ở đây ta xem toàn grid.

# %%
agg = (stops.groupby(["strategy", "mode", "lock"])["cagr_per_exposure"]
       .median().mul(100).reset_index())

g = sns.catplot(data=agg, x="mode", y="cagr_per_exposure", hue="lock",
                col="strategy", col_wrap=2, kind="bar", height=3.2, aspect=1.35,
                col_order=STRATS)
g.set_axis_labels("", "CAGR / TIM (%), trung vị trên grid k")
g.figure.suptitle("H3 — Khoá re-entry (lock) vs không khoá (free)", y=1.02)
for ax in g.axes.ravel():
    ax.axhline(0, color="black", lw=1)
g.figure.savefig(FIG_DIR / "3_5_h3_lock_effect.png", dpi=130, bbox_inches="tight")
plt.show()

# %%
for (strat, mode), g_ in stops.groupby(["strategy", "mode"]):
    a = g_[g_["lock"]]["cagr_per_exposure"].median()
    b_ = g_[~g_["lock"]]["cagr_per_exposure"].median()
    n_a = g_[g_["lock"]]["n_stops"].median()
    n_b = g_[~g_["lock"]]["n_stops"].median()
    print(f"{strat:<15}{mode:<11} lock={a:>8.2%} ({n_a:>3.0f} stop)   "
          f"free={b_:>8.2%} ({n_b:>3.0f} stop)   "
          f"→ {'lock thắng' if a > b_ else 'FREE THẮNG (bác bỏ)'}")

# %% [markdown]
# **Nhận xét của tôi (điền tay):**
#
# > _nhìn vào strategy SMA thì thấy rõ rằng lock có khoá hoạt động hiệu quả hơn, tránh bị mua đi bạn lại liên tục. Còn ở strategy RSI thì lock thắng nhưng theo tôi thì kết quả đó vô nghãi vì RSI không phù hợp để đặt stoploss nói gì đến có khoá hay không._


# %% [markdown]
# ## 4. H4 — Tăng k có giảm tần suất bị quét theo hiệu suất giảm dần?
#
# **Dự đoán của tôi:** số lần bị quét giảm **đơn điệu** khi k tăng, và tốc độ
# giảm **chậm dần** (diminishing returns) — xác nhận trực giác ở Bước 2 rằng
# "1→1.5 giảm rất lớn, 1.5→2 giảm không đáng kể".
#
# Đây là hypothesis kiểm chứng chính lý do tôi từng muốn thu hẹp grid về {1.5, 1.6}.

# %%
fig, axes = plt.subplots(2, 2, figsize=(13, 8), sharex=True)
for ax, strat in zip(axes.ravel(), STRATS):
    sub = stops[(stops["strategy"] == strat) & stops["lock"]]
    for (mode, trig), g_ in sub.groupby(["mode", "trigger"]):
        g_ = g_.sort_values("k")
        ax.plot(g_["k"], g_["n_stops"], marker="o", label=f"{mode}/{trig}")
    ax.set_title(strat)
    ax.set_xlabel("k (bội số ATR)")
    ax.set_ylabel("số lần bị quét stop")
    ax.legend(fontsize=7)
fig.suptitle("H4 — Đường dốc rồi thoải = hiệu suất giảm dần. Thẳng = không.")
fig.tight_layout()
fig.savefig(FIG_DIR / "3_5_h4_stop_rate_vs_k.png", dpi=130)
plt.show()

# %%
for (strat, mode, trig), g in stops[stops["lock"]].groupby(["strategy", "mode", "trigger"]):
    v = g.sort_values("k")["n_stops"].to_numpy()
    d = np.diff(v)
    mono = bool((d <= 0).all())
    decel = bool(len(d) > 1 and (np.abs(d[1:]) <= np.abs(d[:-1]) + 1e-9).all())
    print(f"{strat:<14}{mode:<11}{trig:<10} {list(v)}  "
          f"đơn điệu={mono}  chậm dần={decel}")

# %% [markdown]
# **Nhận xét của tôi (điền tay):**

# > _Hệ số K càng tăng thì số lần bị quét càng ít, nhưng tốc độ giảm cũng chậm hơn. nhưng theo tôi thì ta nên sử dụng hệ số K phù hợp để cân bằng giữa số lần bị quét và tốc độ giảm. Nhìn vào từ 1->1.5 thì thấy rõ điều này. ở strategy RSI_longshort_


# %% [markdown]
# ## 5. H5 — Đánh đổi giữa intrabar và close trigger
#
# **Dự đoán của tôi:** `close` bị quét **ít hơn** intrabar ở mọi k, nhưng cú thoát
# tệ nhất thì **sâu hơn**. *Lý do: giá đóng cửa thường chốt tại vùng giá sàn nếu
# asset đó bị bán.*
#
# **Bản chất tài chính:** đây không phải chuyện thẩm mỹ mà là hai kiểu đặt lệnh
# khác nhau ngoài đời — `intrabar` = lệnh stop nằm sẵn ở broker (dính râu nến,
# dính stop hunting); `close` = ngồi kiểm cuối phiên (miễn nhiễm râu nến,
# nhưng phơi trần cả phiên trước cú sập).

# %%
sub = stops[stops["lock"]]
fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
sns.barplot(data=sub, x="trigger", y="n_stops", hue="strategy", ax=axes[0])
axes[0].set_title("Số lần bị quét (thấp = ít bị nhiễu đá văng)")
axes[0].set_ylabel("số lần stop")
sns.barplot(data=sub, x="trigger", y=sub["worst_stop_return"] * 100,
            hue="strategy", ax=axes[1])
axes[1].set_title("Cú thoát ĐAU nhất (âm hơn = tệ hơn)")
axes[1].set_ylabel("worst stop return (%)")
fig.suptitle("H5 — Ít bị quét oan ĐỔI LẤY cú thoát sâu hơn?")
fig.tight_layout()
fig.savefig(FIG_DIR / "3_5_h5_trigger_tradeoff.png", dpi=130)
plt.show()

# %%
for strat, g in sub.groupby("strategy"):
    a_n = g[g["trigger"] == "intrabar"]["n_stops"].median()
    b_n = g[g["trigger"] == "close"]["n_stops"].median()
    a_w = g[g["trigger"] == "intrabar"]["worst_stop_return"].median()
    b_w = g[g["trigger"] == "close"]["worst_stop_return"].median()
    print(f"{strat:<14} số quét   intrabar={a_n:>5.0f}  close={b_n:>5.0f}  "
          f"→ close ít hơn: {b_n < a_n}")
    print(f"{'':<14} thoát tệ  intrabar={a_w:>7.2%}  close={b_w:>7.2%}  "
          f"→ close tệ hơn: {b_w < a_w}")

# %% [markdown]
# **Nhận xét của tôi (điền tay):**
#
# > _Giả thuyết H6 của tôi đã đúng, sử dụng Close sẽ ít bị quét do nhiễu hơn nhưng khi dính SL thì đau hơn. Nhưng nó chỉ xuất hiện ở RSI trong khi RSI nó không hợp lý về mặt hypothesis rằng ta đặt SL ở điểm quay đầu sinh lời._


# %% [markdown]
# ## 6. H6 — Bề mặt theo k: vùng phẳng hay đỉnh nhọn?
#
# **Dự đoán của tôi:** tồn tại một **vùng k phẳng** — nhiều giá trị k cho kết quả
# tương đương — chứ không phải một đỉnh nhọn. *Lý do: giống tính chất đường Kelly (D21).*
#
# **Vì sao câu này quan trọng nhất về mặt phương pháp:** nếu bề mặt PHẲNG,
# việc chọn k không nhạy → ta đang bắt được một **quy luật**. Nếu có ĐỈNH NHỌN,
# giá trị k "tốt nhất" chỉ là **nhiễu khớp vào quá khứ** → chọn nó là overfit.

# %%
fig, axes = plt.subplots(2, 2, figsize=(14, 8))
for ax, strat in zip(axes.ravel(), STRATS):
    piv = sub[sub["strategy"] == strat].pivot_table(
        index=["mode", "trigger"], columns="k", values="ulcer_index")
    sns.heatmap(piv, annot=True, fmt=".1f", cmap="RdYlGn_r", ax=ax,
                cbar_kws={"label": "Ulcer"})
    ax.set_title(f"{strat} — Ulcer Index (thấp = tốt)")
fig.suptitle("H6 — Ô tốt đứng THÀNH VÙNG (quy luật) hay ĐƠN LẺ (nhiễu)?")
fig.tight_layout()
fig.savefig(FIG_DIR / "3_5_h6_ulcer_heatmap.png", dpi=130)
plt.show()

# %%
print("Biên độ tương đối của Ulcer theo k (nhỏ = bề mặt phẳng):\n")
for (strat, mode, trig), g in sub.groupby(["strategy", "mode", "trigger"]):
    v = g.sort_values("k")["ulcer_index"].to_numpy()
    spread = (np.nanmax(v) - np.nanmin(v)) / np.nanmean(v)
    flag = "PHẲNG" if spread < 0.15 else "DỐC"
    print(f"{strat:<14}{mode:<11}{trig:<10} {np.round(v, 1)}  "
          f"biên độ={spread:>6.1%}  {flag}")

# %% [markdown]
# **Nhận xét của tôi (điền tay):**
#
# > _Nhìn vào heatmap thì có 2 insight: (1). Ô tốt đừng thành vùng và nó là quy luật ->  SMA ở vùng từ 1->1.5 thì cho ra kết quả tốt nhất.(quy luật). (2) nhìn vào RSI thì thấy vùng K có hiệu suất cao là 2->3 nhưng rất nhiễu ví dụ ở RSI_longonly  k = 2.0 và ulcer = 3.7 nhưng quanh nó toàn màu cam và đỏ -> nhiễu khó tin dùng k=2.0 nếu không kiểm tra kĩ thêm. Tôi có chỗ thắc mắc rằng tại sao cột đứng là các strategy khác nhau thì 1 vùng như vậy nó cũng vô nghĩa vì mỗi cái mỗi tính chất trade khác nhau mà_ 


# %% [markdown]
# ## 7. CONFOUND — cải thiện đến từ stop giỏi, hay chỉ từ "ngừng chơi"?
#
# **Đây là biểu đồ quan trọng nhất của cả sprint.**
#
# Mỗi chấm là một cấu hình. Trục X = time-in-market, trục Y = max drawdown.
# Dấu **X đen** = baseline.
#
# Nếu mọi chấm "tốt" (maxDD nông) đều dồn về **góc trái** (TIM thấp), thì
# stop-loss không giỏi — nó chỉ đang khiến ta **đứng ngoài thị trường**.
# Giảm drawdown bằng cách không giao dịch thì ai cũng làm được.

# %%
fig, ax = plt.subplots(figsize=(9, 5.5))
sns.scatterplot(data=stops, x="time_in_market", y=stops["max_drawdown"] * 100,
                hue="strategy", style="mode", s=70, ax=ax)
for strat, r in base.iterrows():
    ax.scatter(r["time_in_market"], 100 * r["max_drawdown"],
               marker="X", s=260, color="black", zorder=5)
    ax.annotate(f"baseline {strat}", (r["time_in_market"], 100 * r["max_drawdown"]),
                textcoords="offset points", xytext=(8, 8), fontsize=9)
ax.set_xlabel("time in market (tỷ lệ bar có vị thế)")
ax.set_ylabel("max drawdown (%)")
ax.set_title("CONFOUND — maxDD nông nhờ stop giỏi, hay chỉ vì ở ngoài thị trường?")
fig.tight_layout()
fig.savefig(FIG_DIR / "3_5_confound_tim_vs_dd.png", dpi=130)
plt.show()

# %%
print("Tương quan giữa time-in-market và max drawdown:")
for strat, g in stops.groupby("strategy"):
    rho = g["time_in_market"].corr(g["max_drawdown"])
    print(f"  {strat:<14} corr(TIM, maxDD) = {rho:>6.2f}")
print("\n  → max_drawdown ≤ 0, nên corr ÂM MẠNH nghĩa là:")
print("    ở trong thị trường càng nhiều → hố càng SÂU.")
print("    Tức phần lớn 'cải thiện DD' chỉ là hệ quả của việc KHÔNG giao dịch,")
print("    không phải bằng chứng stop-loss giỏi.")

# %% [markdown]
# **Nhận xét của tôi (điền tay):**
#
# > _Nhìn thấy rằng 2 insight quan trọng là: (1) việc ở trong thị trường càng lâu sẽ phải chịu nhiều Drawdown hơn nhưng việc này không thể nói là Stoploss hiệu quả (cắt lỗ để ít chịu những cú đau lớn), mà là strategy không cho vào thị trường từ đó không thể kết luận. (2) nếu 1 strategy có return ngang nhau thì tôi sẽ chọn strategy nào có số ngày trong thị trường ít hơn vì càng ở trong thị trường thì account còn chịu rủi ro. _


# %% [markdown]
# ## 7b. Long-only vs Long/Short — vế SHORT làm stop-loss thay đổi thế nào?
#
# **Đây là câu hỏi mà phương án (C) sinh ra.** Mỗi cặp dưới đây dùng CÙNG một
# tín hiệu gốc, khác biệt duy nhất là có vế short hay không:
#
# - `SMA_longonly` (canonical ADR-2.2) vs `SMA_longshort` (0 → −1)
# - `RSI_longshort` (canonical ADR-2.4) vs `RSI_longonly` (clip lower=0)
#
# **Giả thuyết ngầm:** long/short có nhiều bar nắm vị thế hơn và chịu rủi ro
# hai chiều → stop-loss có nhiều việc để làm hơn → hiệu ứng stop rõ hơn.
#
# **Cách đọc:** cột `Δ do stop` = mức thay đổi CAGR/TIM khi bật stop so với
# baseline của CHÍNH biến thể đó. So sánh Δ giữa long-only và long/short,
# KHÔNG so sánh giá trị tuyệt đối (hai biến thể có baseline khác nhau).

# %%
pairs = [("SMA_longonly", "SMA_longshort"), ("RSI_longonly", "RSI_longshort")]
print(f"{'biến thể':<16}{'baseline':>10}{'TIM base':>10}"
      f"{'stop (trung vị)':>17}{'Δ do stop':>12}{'#stop':>8}")
print("-" * 74)
for lo, ls in pairs:
    for strat in (lo, ls):
        b = base.loc[strat, "cagr_per_exposure"]
        tim_b = base.loc[strat, "time_in_market"]
        sub_ = stops[(stops["strategy"] == strat) & stops["lock"]]
        med = sub_["cagr_per_exposure"].median()
        print(f"{strat:<16}{b:>10.2%}{tim_b:>10.0%}{med:>17.2%}"
              f"{med - b:>12.2%}{sub_['n_stops'].median():>8.0f}")
    print()

# %%
fig, ax = plt.subplots(figsize=(9, 4.5))
delta = []
for strat in STRATS:
    b = base.loc[strat, "cagr_per_exposure"]
    sub_ = stops[(stops["strategy"] == strat) & stops["lock"]]
    for _, r in sub_.iterrows():
        delta.append({"strategy": strat, "mode": r["mode"],
                      "delta": 100 * (r["cagr_per_exposure"] - b)})
delta = pd.DataFrame(delta)
sns.boxplot(data=delta, x="strategy", y="delta", hue="mode",
            order=STRATS, ax=ax)
ax.axhline(0, color="black", lw=1.5, ls="--")
ax.set_ylabel("Δ CAGR/TIM so với baseline của chính nó (điểm %)")
ax.set_xlabel("")
ax.set_title("7b — Vế SHORT có làm stop-loss hiệu quả hơn không?")
ax.tick_params(axis="x", rotation=10)
fig.tight_layout()
fig.savefig(FIG_DIR / "3_5_longonly_vs_longshort.png", dpi=130)
plt.show()

# %% [markdown]
# **Nhận xét của tôi (điền tay):**
#
# > _Theo nhưn tôi thấy thì khi bật stop loss thì hiệu quả chỉ cải thiện ở SMA_longonly còn lại thì tệ hơn, tôi chưa hiểu vì sao_


# %% [markdown]
# ## 8. Equity curves — hoài nghi đường đẹp
#
# Log scale. Chỉ vẽ k=1.5, lock=True để đỡ rối.
# Nếu có đường nào **thẳng tắp**, dừng lại và nghi ngờ look-ahead hoặc overfit
# trước khi ăn mừng.

# %%
fig, axes = plt.subplots(2, 2, figsize=(14, 9))
for ax, strat in zip(axes.ravel(), STRATS):
    for col in equity.columns:
        if not col.startswith(strat + "|"):
            continue
        parts = col.split("|")
        is_base = parts[1] == "baseline"
        if not is_base and not (parts[3] == "lock" and parts[4] == "k1.5"):
            continue
        label = "baseline" if is_base else f"{parts[1]}/{parts[2]}"
        ax.plot(pd.to_datetime(equity.index), equity[col].to_numpy(),
                lw=2.2 if is_base else 1.3,
                color="black" if is_base else None, label=label)
    ax.set_yscale("log")
    ax.set_title(f"{strat} (k=1.5, lock=True)")
    ax.set_ylabel("equity (log)")
    ax.legend(fontsize=7)
fig.suptitle("Equity — log scale. Đường quá đẹp = nghi look-ahead/overfit.")
fig.tight_layout()
fig.savefig(FIG_DIR / "3_5_equity_curves.png", dpi=130)
plt.show()

# %% [markdown]
# ## 9. Tổng kết — nguyên liệu cho ADR-3.5
#
# Ô dưới in bảng đối chiếu 6 hypothesis. **Rejection có giá trị ngang confirmation**
# (Meta-16). Chỗ đoán sai là chỗ học được nhiều nhất — ghi nguyên vẹn vào ADR,
# đừng chỉ ghi phần đoán đúng.

# %%
print("=" * 62)
print("BẢNG ĐỐI CHIẾU DỰ ĐOÁN vs THỰC TẾ — Sprint 3.5")
print("=" * 62)
print(f"{'':4}{'nội dung':<44}{'dự đoán':<10}{'kết quả'}")
print("-" * 62)
rows = [
    ("H1", "SMA (2 biến thể): stop cải thiện CAGR/TIM", "Đúng", "Đúng"),
    ("H2", "RSI (2 biến thể): stop làm giảm CAGR/TIM", "Đúng", "Đúng "),
    ("H3", "lock tốt hơn free, cả 2 chiến lược", "Đúng", "Lock thắng"),
    ("H4", "n_stops giảm dần theo k, chậm dần", "Đúng", "Đúng"),
    ("H5", "close: ít quét hơn, thoát tệ hơn", "Đúng", "Đúng"),
    ("H6", "tồn tại vùng k phẳng", "Đúng", "Đúng"),
    ("7b", "vế short làm hiệu ứng stop rõ hơn", "(mới)", "có vẻ nó chạm nhiều stop hơn so với chỉ long"),
]
for h, desc, pred, real in rows:
    print(f"{h:<4}{desc:<44}{pred:<10}{real}")
print("\n→ Điền cột 'kết quả' từ các mục 2-6, rồi chuyển sang ADR-3.5.")

# %% [markdown]
# ### Discoveries mới (đánh số tiếp từ D23)
#
# - **D23:** __
# - **D24:** _(điền)_
#
# ### Meta-lesson mới (từ 17)
#
# - **Meta-17:** Test kiểm tra *tính đúng đắn cục bộ*, không kiểm tra
#   *tính nhất quán toàn hệ thống*. 153 test xanh vẫn không phát hiện được
#   hai module định nghĩa CAGR khác nhau — chỉ câu hỏi kiến trúc mới bắt được.
# - **Meta-18:** _(điền)_
#
# ### Signature Concepts (ẩn dụ mới của tôi)
#
# - _Stoploss như 1 chiếc áo mưa vậy chỉ phù hợp đi dưới mưa chứ không phù hợp để đi dưới trời nắng so với khoác => Mỗi trategy có mỗi stoploss khác nhau(có khi không dùng sẽ hiệu quả hơn)._

# %%

