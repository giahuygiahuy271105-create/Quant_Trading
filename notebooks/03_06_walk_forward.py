"""
notebooks/03_06_walk_forward.py
==============================
Sprint 3.6 — Walk-Forward Analysis. SỔ TAY THÍ NGHIỆM (đọc / vẽ / nghĩ).

File này KHÔNG tính lại gì cả. Nó đọc artifact do
`scripts/experiment_sprint_3_6.py` xuất ra, kiểm hash, rồi vẽ.

Contract kế thừa từ Module 1: "raw là single source of truth — cache không
được sống lâu hơn nguồn gốc." Lệch hash = artifact ôi thiu = DỪNG.

Chạy trong VS Code Interactive (# %% cell). Xuất .ipynb làm sản phẩm học tập.

⚠️ ĐỌC TRƯỚC KHI NHÌN SỐ
   Walk-forward đo QUY TRÌNH chọn tham số, không đo chiến lược. Không có "bộ
   tham số thắng cuộc" ở cuối notebook này. Nếu thấy mình đang muốn ghi lại một
   theta* để đem đi dùng — dừng lại, đó là hiểu sai công cụ.

   Thiết kế CHÍNH đã khoá TRƯỚC khi thấy số: ROLLING. Anchored chỉ tham chiếu.
   Không đảo ngược dù anchored đẹp hơn.
"""
# %%
import hashlib
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT))

OUT_DIR = ROOT / "results" / "backtest"
PRIMARY, REFERENCE = "rolling", "anchored"
DEGRADATION_THRESHOLD = 0.5      # Q6, khoá trước

plt.rcParams.update({"figure.dpi": 110, "axes.grid": True, "grid.alpha": 0.25,
                     "axes.spines.top": False, "axes.spines.right": False})

# %% [markdown]
# ## 0. Kiểm hash — artifact có còn tươi không

# %%
meta = json.loads((OUT_DIR / "sprint_3_6_meta.json").read_text(encoding="utf-8"))

stale = []
for name, recorded in meta["source_sha256"].items():
    candidates = list(ROOT.rglob(name))
    if not candidates:
        stale.append(f"{name}: KHÔNG TÌM THẤY")
        continue
    actual = hashlib.sha256(candidates[0].read_bytes()).hexdigest()
    if actual != recorded:
        stale.append(f"{name}: LỆCH HASH")

if stale:
    raise RuntimeError(
        "Artifact ôi thiu — mã nguồn đã đổi sau khi chạy script:\n  "
        + "\n  ".join(stale)
        + "\nChạy lại: python -m scripts.experiment_sprint_3_6"
    )
print("Hash khớp. Artifact sinh lúc", meta["generated_at"])
print("Số phép thử bàn giao 3.6b:", meta["trials"]["grid_size"], "(grid_size, cho DSR)")
print("\nGIỚI HẠN ĐÃ BIẾT:")
for lim in meta["known_limitations"]:
    print("  -", lim)

# %%
folds = pd.read_csv(OUT_DIR / "sprint_3_6_folds.csv", index_col=["mode", "fold_id"])
result = pd.read_csv(OUT_DIR / "sprint_3_6_walkforward.csv", index_col=["mode", "fold_id"])
equity = pd.read_parquet(OUT_DIR / "sprint_3_6_equity.parquet")
grid_scores = pd.read_parquet(OUT_DIR / "sprint_3_6_grid_scores.parquet")

prim = result.loc[PRIMARY]
ref = result.loc[REFERENCE]

# %% [markdown]
# ## Hình 1 — Cấu trúc fold
# Câu hỏi: thiết kế chạy ra có ĐÚNG như đã khai báo không? Khe purge có ở đó không?
# Đây là hình phải nhìn TRƯỚC mọi hình khác — nếu fold sai thì mọi số sau đều vô nghĩa.

# %%
fig, axes = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
for ax, mode in zip(axes, [PRIMARY, REFERENCE]):
    f = folds.loc[mode]
    for fid, row in f.iterrows():
        ax.barh(fid, row["train_end"] - row["train_start"], left=row["train_start"],
                height=0.6, color="#378ADD", label="Train" if fid == 1 else None)
        ax.barh(fid, row["test_end"] - row["test_start"], left=row["test_start"],
                height=0.6, color="#EF9F27", label="Test" if fid == 1 else None)
    ax.set_ylabel("Fold"); ax.invert_yaxis()
    ax.set_title(f"{mode}" + ("  (CHÍNH)" if mode == PRIMARY else "  (tham chiếu)"),
                 loc="left", fontsize=11)
    ax.legend(loc="upper left", frameon=False)
axes[-1].set_xlabel("Vị trí bar")
fig.suptitle(f"Hình 1 — Cấu trúc fold, purge = {meta['specs']['purge']} bar", y=0.98)
fig.tight_layout(); plt.show()

print(folds.loc[PRIMARY, ["train_start_date", "train_end_date",
                          "test_start_date", "test_end_date", "n_test", "is_partial"]])

# %% [markdown]
# ## Hình 2 — IS vs OOS Sharpe theo từng fold
# Câu hỏi: quy trình giữ lại được bao nhiêu khi ra "phòng thi"?
# Bố cục tách rời, KHÔNG chồng đè: hai thanh cạnh nhau cho mỗi fold.

# %%
fig, ax = plt.subplots(figsize=(11, 4.5))
x = np.arange(len(prim)); w = 0.38
ax.bar(x - w / 2, prim["sharpe_is"], w, color="#378ADD", label="IS (train)")
ax.bar(x + w / 2, prim["sharpe_oos"], w, color="#EF9F27", label="OOS (test)")
ax.axhline(0, color="#5F5E5A", lw=0.8)
ax.set_xticks(x, prim.index)
ax.set_xlabel("Fold"); ax.set_ylabel("Sharpe số học")
ax.set_title(f"Hình 2 — IS vs OOS, thiết kế {PRIMARY}", loc="left")
ax.legend(frameon=False); fig.tight_layout(); plt.show()

# %% [markdown]
# ## Hình 3 — Phân phối Degradation
# Câu hỏi Q6: hệ thống ỔN ĐỊNH hay chỉ là PHƯƠNG SAI?
# {0.6 x 14} và {1.8, 0.1, 1.4, ...} cùng cho một trung vị nhưng là hai thứ khác hẳn.
#
# ⚠️ Ngưỡng 0.5 đang được so với mốc 1.0. Monte Carlo tiền kiểm cho thấy mốc thật
#    có thể chỉ ~0.81 do sai số ước lượng của argmax. Hiệu chuẩn -> Sprint 3.6c.

# %%
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4), width_ratios=[2, 1])
d = prim["degradation"]
ax1.stem(prim.index, d, basefmt=" ", linefmt="#5F5E5A", markerfmt="o")
ax1.axhline(d.median(), color="#1D9E75", lw=1.4, label=f"Trung vị = {d.median():.3f}")
ax1.axhline(DEGRADATION_THRESHOLD, color="#E24B4A", ls="--", lw=1.2,
            label=f"Ngưỡng overfit nặng = {DEGRADATION_THRESHOLD}")
ax1.axhline(1.0, color="#B4B2A9", ls=":", lw=1.0, label="Không suy giảm = 1.0")
ax1.set_xlabel("Fold"); ax1.set_ylabel("Degradation = OOS / IS")
ax1.set_title("Hình 3a — theo từng fold", loc="left"); ax1.legend(frameon=False, fontsize=9)

ax2.boxplot(d.dropna(), widths=0.5)
ax2.axhline(DEGRADATION_THRESHOLD, color="#E24B4A", ls="--", lw=1.2)
ax2.set_xticks([]); ax2.set_title("Hình 3b — phân tán", loc="left")
fig.tight_layout(); plt.show()

# ⚠️ SỬA VÒNG 1: nhãn cũ ghi "NaN = Sharpe_IS <= 0" là SAI — vòng 1 có IS dương
# ở cả 14 fold, toàn bộ NaN đến từ Sharpe_OOS. Hai nguyên nhân PHẢI in tách nhau:
# "θ* thua" và "θ* không giao dịch" là hai kết luận hoàn toàn khác.
n_is_bad = int((prim["sharpe_is"] <= 0).sum())
n_oos_nan = int(prim["sharpe_oos"].isna().sum())
print(f"n hợp lệ = {int(d.notna().sum())}/{len(d)}")
print(f"  NaN do Sharpe_IS <= 0 (tỉ số vô nghĩa)      : {n_is_bad}")
print(f"  NaN do Sharpe_OOS = NaN (KHÔNG GIAO DỊCH)   : {n_oos_nan}")
print(f"trung vị {d.median():.3f} | IQR {d.quantile(.75) - d.quantile(.25):.3f} | "
      f"min {d.min():.3f} | max {d.max():.3f}")
print(f"fold fallback (cả lưới NaN): {int(prim['fallback'].sum())} | "
      f"fold có hoà: {int((prim['n_tied'] > 1).sum())}")

# CHẨN ĐOÁN VÒNG 2 — chốt chặn phơi nhiễm có thực sự đổi hành vi của argmax không
print(f"\nChốt chặn TIM >= {meta['specs']['selection_exposure_floor']:.0%} "
      f"({meta['specs']['exposure_floor_applied_to']})")
print(prim[["n_eligible", "tim_train", "tim_test", "n_tied"]].to_string(
    formatters={"tim_train": "{:.1%}".format, "tim_test": "{:.1%}".format}))

# %% [markdown]
# ## Hình 4 — Đường equity walk-forward liền mạch vs baseline
# Câu hỏi có QUYỀN PHỦ QUYẾT (D33): tiêu chí thống kê và tiêu chí kinh tế có thể
# ngược hướng một cách có hệ thống. Dù Degradation đẹp đến đâu, nếu đường này
# nằm dưới baseline thì quy trình tối ưu tham số KHÔNG tạo ra giá trị.
#
# Baseline canonical được cắt về cùng khoảng thời gian OOS để so sánh công bằng.

# %%
oos_start = equity[f"wf_{PRIMARY}"].first_valid_index()
eq = equity.loc[oos_start:].copy()
eq = eq / eq.iloc[0] * meta["specs"].get("initial_capital", 10_000.0)

fig, ax = plt.subplots(figsize=(11, 4.5))
styles = {
    f"wf_{PRIMARY}": ("#1D9E75", 1.8, "-", f"Walk-forward ({PRIMARY}, CHÍNH)"),
    f"wf_{REFERENCE}": ("#9FE1CB", 1.2, "-", f"Walk-forward ({REFERENCE}, tham chiếu)"),
    "baseline_canonical": ("#D85A30", 1.4, "--", "Baseline: RSI canonical cố định"),
    "baseline_buyhold": ("#888780", 1.2, ":", "Baseline: buy-and-hold"),
}
for col, (c, lw, ls, lab) in styles.items():
    ax.plot(eq.index, eq[col], color=c, lw=lw, ls=ls, label=lab)
ax.set_ylabel("Equity"); ax.set_title("Hình 4 — Equity trên vùng OOS", loc="left")
ax.legend(frameon=False, fontsize=9); fig.tight_layout(); plt.show()

print((eq.iloc[-1] / eq.iloc[0] - 1).mul(100).round(2).to_string())

# %% [markdown]
# ## Hình 5 — Bản đồ nhiệt theta* theo fold
# Câu hỏi CHẨN ĐOÁN, nhìn thấy được TRƯỚC cả khi tính WFE:
# nếu theta* nhảy lung tung qua các fold, argmax đang bắt NHIỄU chứ không bắt
# CẤU TRÚC — và khi đó mọi con số Degradation phía trên đều là kể chuyện về nhiễu.

# %%
theta = prim["theta_star"].map(eval)                       # "(14, 20, 10)" -> tuple
axes_names = ["window", "d_entry", "d_exit"]
levels = {"window": meta["specs"]["windows"],
          "d_entry": meta["specs"]["d_entry"],
          "d_exit": meta["specs"]["d_exit"]}

fig, axs = plt.subplots(3, 1, figsize=(11, 6), sharex=True)
for k, (ax, name) in enumerate(zip(axs, axes_names)):
    vals, ticks = levels[name], np.arange(len(levels[name]))
    grid = np.zeros((len(vals), len(theta)))
    for j, t in enumerate(theta):
        grid[vals.index(t[k]), j] = 1
    ax.imshow(grid, aspect="auto", cmap="Greens", vmin=0, vmax=1.4)
    ax.set_yticks(ticks, vals); ax.set_ylabel(name)
    canon = meta["specs"]["canonical"][k]
    ax.axhline(vals.index(canon), color="#D85A30", lw=1.2, ls="--")
axs[-1].set_xticks(np.arange(len(theta)), prim.index)
axs[-1].set_xlabel("Fold   (đường cam đứt = giá trị canonical)")
fig.suptitle("Hình 5 — theta* được chọn ở mỗi fold", y=0.98)
fig.tight_layout(); plt.show()

n_unique = theta.nunique()
print(f"Số theta* KHÁC NHAU qua {len(theta)} fold: {n_unique}")
print(f"Số lần theta* ĐỔI giữa hai fold liên tiếp: "
      f"{sum(a != b for a, b in zip(theta, theta[1:]))}")
print(f"Số fold chọn đúng canonical: {(theta == tuple(meta['specs']['canonical'])).sum()}")

# %% [markdown]
# ## Hình 6 — Phơi nhiễm của theta* (chẩn đoán vòng 2)
# Hình này KHÔNG có ở vòng 1, và chính vì thiếu nó mà vòng 1 mất một lượt để
# nhận ra "θ* thua" thực ra là "θ* không chơi". Đường đỏ = chốt chặn.
# TIM(test) chạm 0 = fold đó θ* đứng ngoài thị trường suốt cả năm.

# %%
floor = meta["specs"]["selection_exposure_floor"]
fig, ax = plt.subplots(figsize=(11, 4))
x = np.arange(len(prim)); w = 0.38
ax.bar(x - w / 2, prim["tim_train"], w, color="#378ADD", label="TIM trên train")
ax.bar(x + w / 2, prim["tim_test"], w, color="#EF9F27", label="TIM trên test")
ax.axhline(floor, color="#E24B4A", ls="--", lw=1.2, label=f"Chốt chặn = {floor:.0%}")
ax.set_xticks(x, prim.index); ax.set_xlabel("Fold")
ax.set_ylabel("Thời gian trong thị trường")
ax.set_title("Hình 6 — Phơi nhiễm của theta*", loc="left")
ax.legend(frameon=False); fig.tight_layout(); plt.show()

print(f"fold có TIM(test) = 0 (không giao dịch): "
      f"{int((prim['tim_test'] == 0).sum())}/{len(prim)}")

# %% [markdown]
# ## Đọc kết quả — checklist trước khi viết ADR
#
# 1. Hình 1 đúng thiết kế đã khai báo? (14 fold, purge 21 bar, fold 14 = 245 bar)
# 2. Hình 5 trước Hình 3: theta* có ổn định không? Nếu nhảy loạn, Degradation
#    chỉ đang kể chuyện về nhiễu.
# 3. Hình 3: trung vị VÀ phân tán, không chỉ trung vị.
# 4. Hình 4 có quyền phủ quyết (D33).
# 5. Mọi kết luận phải kèm: "chưa hiệu chuẩn mốc null" và "chỉ đúng trong lớp
#    chiến lược đối xứng" (D34).
# 6. Hình 6: phân biệt 'θ* THUA' với 'θ* KHÔNG CHƠI' — hai kết luận khác nhau.
# 7. ĐÂY LÀ VÒNG 2. Kết quả vòng 1 phải được báo cáo SONG SONG, không thay thế.
# 8. Báo cáo TOÀN BỘ kết quả, cả rolling lẫn anchored, tốt lẫn xấu.
#    Kết luận âm là kết quả hợp lệ — hai sprint gần nhất đều âm.
