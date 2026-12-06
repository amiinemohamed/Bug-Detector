"""Build the dataset from local clones, compare the 4 models, save the best.

    python scripts/train.py data/repos/flask data/repos/requests ...
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.ml.dataset import build_dataset  # noqa: E402
from core.ml.trainer import ModelTrainer  # noqa: E402

if __name__ == "__main__":
    repos = sys.argv[1:] or [str(p) for p in sorted(Path("data/repos").iterdir()) if p.is_dir()]
    t = time.time()
    cache = Path("data/dataset.csv")
    import pandas as pd
    if cache.exists() and "--rebuild" not in sys.argv:
        df = pd.read_csv(cache)
    else:
        df = build_dataset([r for r in repos if not r.startswith("--")])
        cache.parent.mkdir(exist_ok=True)
        df.to_csv(cache, index=False)
    print(f"dataset {df.shape} built in {time.time()-t:.0f}s")
    tr = ModelTrainer(df)
    res = tr.evaluate_all()
    report = tr.train_best(res)
    print(json.dumps({k: {"cv": v["cv_grouped"], "test": v["test"]} for k, v in res.items()}, indent=1))
    print("BEST:", report["best_model"])
