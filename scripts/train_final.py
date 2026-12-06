"""Final training: horizon 365 days, all built repos -> ml_models/ (best_model.joblib, metrics.json)."""
import sys, glob, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
from core.ml.trainer import ModelTrainer
df = pd.concat([pd.read_csv(f) for f in sorted(glob.glob("data/parts/*_h365_s4.csv"))], ignore_index=True)
tr = ModelTrainer(df, out_dir="ml_models")
res = tr.evaluate_all(); rep = tr.train_best(res)
print("repos", rep["dataset"]); print("best", rep["best_model"])
lines = ["| Model | CV F1 | CV ROC-AUC | Test F1 | Test ROC-AUC | Precision | Recall | TN | FP | FN | TP |", "|---|---|---|---|---|---|---|---|---|---|---|"]
for n, r in res.items():
    c, t = r["cv_grouped"], r["test"]; m = t["confusion_matrix"]
    lines.append(f"| {n} | {c['f1']} | {c['roc_auc']} | {t['f1']} | {t['roc_auc']} | {t['precision']} | {t['recall']} | {m['tn']} | {m['fp']} | {m['fn']} | {m['tp']} |")
Path("ml_models/model_comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
