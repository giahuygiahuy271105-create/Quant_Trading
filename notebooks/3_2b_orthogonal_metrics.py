# %% [markdown]
# # Sprint 3.2b — Orthogonal Metrics: Sổ tay thí nghiệm
#
# **Câu hỏi cốt lõi:** trong ~11 metric đang dùng, thực sự có bao nhiêu CHIỀU
# thông tin độc lập? Cái nào là bản sao của cái nào?
#
# Đây là sprint đầu tiên ta **đo chính bộ thước đo**, không đo chiến lược.
#
# ---
# ## Quy tắc đọc heatmap tương quan (Meta-lesson 20 — của chính tôi)
# - Ma trận này ĐỐI XỨNG và mọi ô cùng đơn vị (|ρ|) → đọc được **mọi hướng**,
#   KHÁC heatmap Ulcer ở Sprint 3.5 (chỉ đọc theo hàng ngang).
# - Ô ĐỎ (|ρ|≥0.90) = hai metric đo cùng một thứ → giữ 1, bỏ phần còn lại.
# - Ô XANH LẠNH = hai metric TRỰC GIAO → đáng giữ cả hai (thông tin mới).
# - Đường chéo = 1.0, bỏ qua.

# %%
from __future__ import annotations
import json, sys, hashlib
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

ROOT = Path.cwd()
if not (ROOT / "src").exists():
    ROOT = ROOT.parent
sys.path.insert(0, str(ROOT))
sns.set_theme(style="whitegrid")

OUT = ROOT / "results" / "backtest"
FIG = ROOT / "results" / "figures"
FIG.mkdir(parents=True, exist_ok=True)

# %% [markdown]
# ## 0. Kiểm độ tươi artifact (contract Module 1)

# %%
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()[:16] if p.exists() else "MISSING"

meta = json.loads((OUT / "sprint_3_2b_meta.json").read_text(encoding="utf-8"))
stale = {r: (o, sha(ROOT/r)) for r, o in meta["source_sha256"].items() if sha(ROOT/r) != o}
print(f"Chạy lúc: {meta['generated_at']}  |  {meta['n_configs']} cấu hình")
if stale:
    for r,(o,nw) in stale.items(): print(f"  ✗ {r}: {o} → {nw}")
    raise RuntimeError("ARTIFACT ÔI THIU — chạy lại experiment_sprint_3_2b")
print("✓ Artifact còn tươi.")

# %%
metrics_df = pd.read_csv(OUT / "sprint_3_2b_metrics.csv", index_col="config_id")
corr = pd.read_csv(OUT / "sprint_3_2b_corr.csv", index_col=0)
flags = pd.read_csv(OUT / "sprint_3_2b_flags.csv", index_col=0)
print(f"{len(metrics_df)} cấu hình × {metrics_df.shape[1]} metric")

# %% [markdown]
# ## 1. Ma trận tương quan — bức tranh trung tâm của cả sprint
#
# **Dự đoán tổng của tôi (ghi trước):** sẽ thấy một KHỐI ĐỎ ở góc các ratio
# (Sharpe/Sortino/Calmar/Martin), và các metric đuôi/hình dạng tách rời khỏi khối đó.

# %%
fig, ax = plt.subplots(figsize=(11, 9))
mask = np.triu(np.ones_like(corr, dtype=bool), k=1)   # chỉ hiện tam giác dưới
sns.heatmap(corr, mask=mask, annot=True, fmt=".2f", cmap="RdYlGn_r",
            vmin=0, vmax=1, square=True, linewidths=0.5,
            cbar_kws={"label": "|ρ| (Spearman)"}, ax=ax)
ax.set_title("Ma trận |tương quan| giữa các metric — 164 cấu hình\n"
             "Đỏ = trùng lặp (bỏ bớt) | Xanh = trực giao (giữ cả hai)")
fig.tight_layout()
fig.savefig(FIG / "3_2b_corr_heatmap.png", dpi=130)
plt.show()

# %% [markdown]
# **Nhận xét của tôi (điền tay):**
#
# > _Theo tôi thấy thì rất nhiều metrics tưởng rằng nó trực giao nhưng khi chạy tương quan thì cho thấy nó nhiều Lens nhưng chỉ cùng nhìn 1 chiều._


# %% [markdown]
# ## 2. H1 — Khối ratio có dính chặt (|ρ|≥0.90) không?

# %%
ratio_block = ["sharpe_ratio", "sortino_ratio", "calmar_ratio", "martin_ratio"]
present = [m for m in ratio_block if m in corr.columns]
sub = corr.loc[present, present]
print("Tương quan trong khối ratio:\n")
print(sub.round(3).to_string())
pairs = [(a, b, sub.loc[a, b]) for i, a in enumerate(present) for b in present[i+1:]]
n_red = sum(1 for _,_,v in pairs if v >= 0.90)
print(f"\nSố cặp |ρ|≥0.90 (đỏ): {n_red}/{len(pairs)}")
print(f"→ H1 {'ĐÚNG' if n_red == len(pairs) else 'BÁC BỎ một phần' if n_red else 'BÁC BỎ'}")

# %% [markdown]
# **Nhận xét của tôi (điền tay):**
#
# > _Khối Ratio có nhiều tương quan cao với nhau. Vì cùng tử số là lợi nhuận, mẫu số là rủi ro._


# %% [markdown]
# ## 3. H2 — CVaR có trực giao với khối ratio không? (|ρ(CVaR,Sharpe)|<0.80)

# %%
for m in ["sharpe_ratio", "sortino_ratio", "calmar_ratio", "martin_ratio"]:
    if m in corr.columns and "cvar_historical" in corr.columns:
        v = corr.loc["cvar_historical", m]
        print(f"  |ρ(CVaR, {m:15})| = {v:.3f}  {'trực giao' if v < 0.80 else 'DÍNH'}")

# %% [markdown]
# **Nhận xét của tôi (điền tay):**
#
# > _Toàn bộ các khối ratio đều trực giao với CVaR vì cơ bản CVaR kể một câu chuyện khác_

# %% [markdown]
# ## 4. H3 — Skewness có phải metric CÔ ĐƠN nhất không?
#
# Dự đoán: skewness tương quan thấp với MỌI metric khác. Tôi bổ sung ở H3:
# "nó dính CVaR nhiều nhất" — kiểm luôn điều đó.

# %%
if "skewness" in corr.columns:
    s = corr["skewness"].drop("skewness").sort_values(ascending=False)
    print("Tương quan của Skewness với các metric khác (cao → thấp):\n")
    print(s.round(3).to_string())
    print(f"\n  Cao nhất: {s.index[0]} ({s.iloc[0]:.3f})")
    print(f"  Trung bình |ρ|: {s.mean():.3f}")
    print(f"  → 'cô đơn' nếu trung bình |ρ| thấp; 'dính CVaR nhất' nếu đỉnh là cvar")

# %% [markdown]
# **Nhận xét của tôi (điền tay):**
#
# > _Trung bình |ρ| thấp, chứng tỏ skewness là metric cô đơn nhất, nhưng CVaR không phải tương quan với skewness mà là ulcer index._


# %% [markdown]
# ## 5. H4 — Kurtosis và CVaR có tương quan trung bình–cao (0.5–0.8)?
#
# Lưu ý bổ sung của tôi: CVaR historical chứa CẢ skew lẫn kurtosis (toàn bộ hình
# dạng đuôi trái), không chỉ kurtosis. Nên kiểm cả ρ(CVaR, skew) để so.

# %%
for pair in [("excess_kurtosis", "cvar_historical"),
             ("skewness", "cvar_historical"),
             ("excess_kurtosis", "var_historical")]:
    a, b = pair
    if a in corr.columns and b in corr.columns:
        print(f"  |ρ({a}, {b})| = {corr.loc[a, b]:.3f}")

# %% [markdown]
# **Nhận xét của tôi (điền tay):**
#
# > _Có sự tương quan giữa CVaR và skewness, nhưng không mạnh bằng tương quan giữa CVaR và kurtosis._


# %% [markdown]
# ## 6. H5 — mVaR Cornish-Fisher trả NaN ở phần lớn cấu hình?
#
# ORCL kurtosis 15.2 → guard phi-monotonic được kỳ vọng kích hoạt thường xuyên.

# %%
n = len(metrics_df)
n_nan = int(metrics_df["var_modified_cf"].isna().sum())
n_nonmono = int((~metrics_df["cf_monotonic"]).sum())
print(f"  mVaR = NaN         : {n_nan}/{n}  ({n_nan/n:.0%})")
print(f"  CF phi-monotonic   : {n_nonmono}/{n}  ({n_nonmono/n:.0%})")
print(f"  → H5 {'ĐÚNG' if n_nan > n/2 else 'BÁC BỎ'}: "
      f"{'phần lớn' if n_nan > n/2 else 'thiểu số'} cấu hình mVaR không tin được")
print("\n  Đây KHÔNG phải bug — là guard hoạt động. Kurtosis quá cao → CF gấp ngược.")
print("  Bằng chứng thực nghiệm cho cảnh báo lý thuyết ở Bước 3.")

# %% [markdown]
# **Nhận xét của tôi (điền tay):**
#
# > _mVaR Cornish-Fisher trả NaN ở phần lớn cấu hình do kurtosis quá cao, khiến guard phi-monotonic hoạt động. Nhưng tôi đang suy nghĩ rằng nếu dữ liệu cứu vậy thì có cách nào để xử lý tốt hơn không._


# %% [markdown]
# ## 7. H6 — Dashboard tối thiểu trực giao gồm mấy metric?
#
# Gộp các metric thành CỤM bằng correlation clustering: metric trong cùng cụm
# (|ρ|≥0.90) coi như một chiều. Số cụm = số chiều thật.

# %%
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import squareform

dist = 1.0 - corr.values
np.fill_diagonal(dist, 0.0)
dist = (dist + dist.T) / 2                     # ép đối xứng tuyệt đối
Z = linkage(squareform(dist, checks=False), method="average")
cluster_labels = fcluster(Z, t=0.10, criterion="distance")  # 1-0.90 = 0.10

clusters = {}
for metric, lab in zip(corr.columns, cluster_labels):
    clusters.setdefault(lab, []).append(metric)

print(f"Số CHIỀU độc lập (cụm |ρ|≥0.90): {len(clusters)}\n")
for lab, members in sorted(clusters.items()):
    rep = members[0]
    print(f"  Cụm {lab}: {members}" + (f"   → đại diện: {rep}" if len(members) > 1 else ""))
print(f"\n  → Dashboard tối thiểu = {len(clusters)} metric (mỗi cụm 1 đại diện)")
print(f"  → H6 {'ĐÚNG' if 3 <= len(clusters) <= 4 else 'BÁC BỎ'} (dự đoán 3-4 chiều)")

# %% [markdown]
# **Nhận xét của tôi (điền tay):**
#
# > _Dashboard tối thiểu trực giao gồm 3-4 metric. Như thế cho thấy ta chỉ thấy được 3-4 chiều chứ không nhiều chiều như dự đoán._


# %% [markdown]
# ## 8. Tổng kết — nguyên liệu ADR-3.2b

# %%
print("=" * 60)
print("BẢNG ĐỐI CHIẾU DỰ ĐOÁN vs THỰC TẾ — Sprint 3.2b")
print("=" * 60)
rows = [
    ("H1", "khối ratio dính đỏ (|ρ|≥0.90)", "Đúng"),
    ("H2", "CVaR trực giao với ratio", "Đúng"),
    ("H3", "Skewness cô đơn nhất", "Đúng"),
    ("H4", "Kurtosis–CVaR ρ 0.5-0.8", "Đúng"),
    ("H5", "mVaR NaN phần lớn cấu hình", "Đúng"),
    ("H6", "dashboard 3-4 chiều", "Đúng"),
]
for h, d, pred in rows:
    print(f"  {h}  {d:<38} dự đoán={pred}  thực tế=[điền từ mục trên]")

# %% [markdown]
# ### Discoveries mới (từ D27) + Meta-lesson (từ 21) — điền tay
#
# - **D27:** _(điền)_
# - **Meta-21:** _(điền)_

# %%
