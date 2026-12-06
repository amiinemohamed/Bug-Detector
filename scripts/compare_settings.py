"""Train/evaluate on prebuilt parts for each horizon. Output -> docs/WORK_LOG.md"""
import sys, glob
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
from core.ml.trainer import ModelTrainer
for h in (180, 365):
    df = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"data/parts/*_h{h}_s4.csv"))], ignore_index=True)
    df.to_csv(f"data/dataset_h{h}.csv", index=False)
    tr = ModelTrainer(df, out_dir=f"data/models_h{h}")
    res = tr.evaluate_all(); tr.train_best(res)
    print(f"\n=== horizon={h} rows={len(df)} repos={df.repo.nunique()} pos_train={tr.train_df.label.mean():.2f} pos_test={tr.test_df.label.mean():.2f}")
    for n, r in res.items():
        c, t = r["cv_grouped"], r["test"]
        print(f"{n:20s} cv_auc={c['roc_auc']:.3f} cv_f1={c['f1']:.3f} | test f1={t['f1']:.3f} auc={t['roc_auc']:.3f} P={t['precision']:.2f} R={t['recall']:.2f}")
