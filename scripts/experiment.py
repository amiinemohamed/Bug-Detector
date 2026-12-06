"""Compare dataset settings (horizon, snapshots) - results go into docs/WORK_LOG.md."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
from core.ml.dataset import build_dataset
from core.ml.trainer import ModelTrainer

repos = [str(p) for p in sorted(Path("data/repos").iterdir()) if p.is_dir()]
for horizon, snaps in [(180, 4), (365, 3)]:
    t = time.time()
    df = build_dataset(repos, n_snapshots=snaps, horizon_days=horizon)
    df.to_csv(f"data/dataset_h{horizon}_s{snaps}.csv", index=False)
    tr = ModelTrainer(df, out_dir=f"data/tmp_models_h{horizon}")
    res = tr.evaluate_all()
    print(f"\n=== horizon={horizon} snaps={snaps} rows={len(df)} pos_train={tr.train_df.label.mean():.2f} pos_test={tr.test_df.label.mean():.2f} ({time.time()-t:.0f}s)")
    for n, r in res.items():
        print(f"{n:20s} cv_auc={r['cv_grouped']['roc_auc']:.3f} cv_f1={r['cv_grouped']['f1']:.3f} | test f1={r['test']['f1']:.3f} auc={r['test']['roc_auc']:.3f} P={r['test']['precision']:.2f} R={r['test']['recall']:.2f}")
