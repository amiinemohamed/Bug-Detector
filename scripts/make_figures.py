"""Figures for the report -> docs/figures/*.png (matplotlib)."""
import glob, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np, pandas as pd
from sklearn.metrics import roc_curve, roc_auc_score
from core.metrics import FEATURES
from core.ml.trainer import ModelTrainer, _calibrated
from core.ml.model_factory import MODEL_NAMES

out = Path("docs/figures"); out.mkdir(parents=True, exist_ok=True)
m = json.load(open("ml_models/metrics.json"))
NICE = {"logistic_regression": "Logistic regression", "random_forest": "Random forest", "xgboost": "XGBoost", "naive_bayes": "Naive Bayes"}
C = ["#2f6f9f", "#e08a2c", "#4c9a6a", "#8a6fb3"]

# 1. model comparison
fig, ax = plt.subplots(figsize=(8, 4.2)); x = np.arange(4); w = .38
f1 = [m["models"][n]["test"]["f1"] for n in MODEL_NAMES]; auc = [m["models"][n]["test"]["roc_auc"] for n in MODEL_NAMES]
b1 = ax.bar(x - w/2, f1, w, label="F1-score", color=C[0]); b2 = ax.bar(x + w/2, auc, w, label="ROC-AUC", color=C[1])
ax.axhline(.70, color=C[0], ls="--", lw=1, label="F1 target 0.70"); ax.axhline(.75, color=C[1], ls="--", lw=1, label="AUC target 0.75")
for b in list(b1) + list(b2): ax.text(b.get_x() + b.get_width()/2, b.get_height() + .01, f"{b.get_height():.3f}", ha="center", fontsize=8)
ax.set_xticks(x, [NICE[n] for n in MODEL_NAMES]); ax.set_ylim(0, 1.0); ax.set_title("Model comparison on the test set (newest snapshot)"); ax.legend(loc="upper center", bbox_to_anchor=(.5, -.12), ncol=4, frameon=False, fontsize=8); ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout(); fig.savefig(out / "fig1_model_comparison.png", dpi=200, bbox_inches="tight"); plt.close(fig)

# 2. confusion matrices (all models)
fig, axs = plt.subplots(1, 4, figsize=(12, 3.2))
for ax, n in zip(axs, MODEL_NAMES):
    c = m["models"][n]["test"]["confusion_matrix"]; M = np.array([[c["tn"], c["fp"]], [c["fn"], c["tp"]]])
    ax.imshow(M, cmap="Blues")
    for i in range(2):
        for j in range(2): ax.text(j, i, M[i, j], ha="center", va="center", color="white" if M[i, j] > M.max()/2 else "black", fontsize=12)
    ax.set_xticks([0, 1], ["safe", "buggy"]); ax.set_yticks([0, 1], ["safe", "buggy"]); ax.set_xlabel("predicted"); ax.set_ylabel("actual"); ax.set_title(NICE[n], fontsize=10)
fig.suptitle("Confusion matrices on the test set", y=1.02); fig.tight_layout(); fig.savefig(out / "fig2_confusion_matrices.png", dpi=200, bbox_inches="tight"); plt.close(fig)

# 3. ROC curves + 4. coefficients (refit with the same protocol)
df = pd.concat([pd.read_csv(f) for f in sorted(glob.glob("data/parts/*_h365_s4.csv"))], ignore_index=True)
tr = ModelTrainer(df); Xtr, ytr = tr._xy(tr.train_df); Xte, yte = tr._xy(tr.test_df)
fig, ax = plt.subplots(figsize=(5.2, 5))
for n, col in zip(MODEL_NAMES, C):
    p = _calibrated(tr._make(n, ytr)).fit(Xtr, ytr).predict_proba(Xte)[:, 1]
    fpr, tpr, _ = roc_curve(yte, p); ax.plot(fpr, tpr, color=col, label=f"{NICE[n]} (AUC {roc_auc_score(yte, p):.3f})")
ax.plot([0, 1], [0, 1], color="grey", ls=":"); ax.set_xlabel("False positive rate"); ax.set_ylabel("True positive rate"); ax.set_title("ROC curves, test set"); ax.legend(loc="lower right", fontsize=8); ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout(); fig.savefig(out / "fig3_roc_curves.png", dpi=200); plt.close(fig)

lr = tr._make("logistic_regression", ytr).fit(Xtr, ytr); coef = lr.named_steps["clf"].coef_[0]
order = np.argsort(coef); fig, ax = plt.subplots(figsize=(7, 4.2))
ax.barh([FEATURES[i] for i in order], coef[order], color=["#c0504d" if coef[i] > 0 else "#2f6f9f" for i in order])
ax.axvline(0, color="black", lw=.8); ax.set_title("Logistic regression coefficients (standardised log features)\nred = raises risk, blue = lowers risk"); ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout(); fig.savefig(out / "fig4_feature_coefficients.png", dpi=200); plt.close(fig)

# 5. timing
labels = ["requests\n6.5k commits\n37 files", "werkzeug\n6.2k commits\n142 files", "scrapy\n11.8k commits\n557 files", "synthetic\n5k commits\n1,000 files"]; t = [10, 16, 37, 39]
fig, ax = plt.subplots(figsize=(7.5, 4)); bars = ax.bar(labels, t, color=C[2]); ax.axhline(300, color="#c0504d", ls="--"); ax.text(3.4, 305, "limit BNF-01: 5 min", ha="right", fontsize=8, color="#c0504d")
for b in bars: ax.text(b.get_x() + b.get_width()/2, b.get_height() + 4, f"{b.get_height():.0f} s", ha="center")
ax.set_ylim(0, 340); ax.set_ylabel("seconds"); ax.set_title("Full analysis time (AnalysisService.run)"); ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout(); fig.savefig(out / "fig5_analysis_time.png", dpi=200); plt.close(fig)

# 6. example output: top-8 risky files of requests (table image)
from core.services import AnalysisService
res = AnalysisService().run("data/repos/requests"); rows = []
for f in res["files"][:8]:
    rows.append([f["path"], f"{f['score']:.2f}", f["level"], ", ".join(f"{k} {v:+.2f}" for k, v in f["explanation"])])
fig, ax = plt.subplots(figsize=(11, 3.4)); ax.axis("off")
tb = ax.table(cellText=rows, colLabels=["File", "Score", "Level", "Top-3 SHAP contributions"], loc="center", cellLoc="left", colWidths=[.3, .07, .08, .5]); tb.auto_set_font_size(False); tb.set_fontsize(8.5); tb.scale(1, 1.5)
for j in range(4): tb[0, j].set_facecolor("#2f6f9f"); tb[0, j].set_text_props(color="white", weight="bold")
ax.set_title("Example engine output: 8 riskiest files of 'requests'", fontsize=10)
fig.tight_layout(); fig.savefig(out / "fig6_example_output_requests.png", dpi=200, bbox_inches="tight"); plt.close(fig)
print("ok")
