"""ModelTrainer - train, compare, calibrate and save models."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import (confusion_matrix, f1_score, precision_recall_curve,
                             precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import GroupKFold

from core.metrics import FEATURES

from .model_factory import MODEL_NAMES, TREE_MODELS, ModelFactory


def _calibrated(model):
    return CalibratedClassifierCV(model, method="sigmoid", cv=3)


def best_f1_threshold(y, p) -> float:
    prec, rec, thr = precision_recall_curve(y, p)
    f1 = 2 * prec * rec / np.clip(prec + rec, 1e-9, None)
    return float(thr[int(np.nanargmax(f1[:-1]))]) if len(thr) else 0.5


def _scores(y, p, thr) -> dict:
    pred = (p >= thr).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {
        "precision": round(float(precision_score(y, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y, pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y, pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y, p)), 4),
        "threshold": round(thr, 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }


class ModelTrainer:
    """Temporal split: snapshots >= 2 (older) train, snapshot 1 (newest) tests.
    Model selection uses GroupKFold CV grouped by repository on the train part."""

    def __init__(self, df: pd.DataFrame, out_dir: str | Path = "ml_models", seed: int = 42):
        self.df, self.out_dir, self.seed = df, Path(out_dir), seed
        self.train_df = df[df.snapshot >= 2].reset_index(drop=True)
        self.test_df = df[df.snapshot == 1].reset_index(drop=True)

    def _xy(self, d):
        return d[FEATURES].values.astype(float), d["label"].values

    def _make(self, name, y):
        pos_w = float((y == 0).sum() / max((y == 1).sum(), 1))
        return ModelFactory.create(name, pos_weight=pos_w, seed=self.seed)

    def evaluate_all(self, names=MODEL_NAMES) -> dict:
        Xtr, ytr = self._xy(self.train_df)
        Xte, yte = self._xy(self.test_df)
        groups = self.train_df["repo"].values
        gkf = GroupKFold(n_splits=min(5, len(set(groups))))
        results = {}
        for name in names:
            oof = np.zeros(len(ytr))
            for tr, va in gkf.split(Xtr, ytr, groups):
                m = _calibrated(self._make(name, ytr[tr])).fit(Xtr[tr], ytr[tr])
                oof[va] = m.predict_proba(Xtr[va])[:, 1]
            thr = best_f1_threshold(ytr, oof)
            cv = _scores(ytr, oof, thr)
            final = _calibrated(self._make(name, ytr)).fit(Xtr, ytr)
            test = _scores(yte, final.predict_proba(Xte)[:, 1], thr)  # thr from train only
            results[name] = {"cv_grouped": cv, "test": test}
        return results

    def train_best(self, results: dict, metric: str = "roc_auc") -> dict:
        """Pick the model with the best grouped-CV ``metric`` (never the test set),
        refit it on ALL data, and save artefacts."""
        best = max(results, key=lambda n: results[n]["cv_grouped"][metric])
        X, y = self._xy(self.df)
        base = self._make(best, y).fit(X, y)                       # for SHAP
        model = _calibrated(self._make(best, y)).fit(X, y)         # for scores
        thr = results[best]["cv_grouped"]["threshold"]
        rng = np.random.RandomState(self.seed)
        background = X[rng.choice(len(X), size=min(100, len(X)), replace=False)]
        artefact = {
            "name": best, "model": model, "explainer_model": base,
            "features": FEATURES, "threshold": thr,
            "is_tree": best in TREE_MODELS, "background": background,
            "trained_at": datetime.now(timezone.utc).isoformat(),
        }
        self.out_dir.mkdir(parents=True, exist_ok=True)
        joblib.dump(artefact, self.out_dir / "best_model.joblib")
        report = {
            "best_model": best, "selection_metric": f"cv_grouped.{metric}",
            "dataset": {
                "n_rows": len(self.df), "n_train": len(self.train_df), "n_test": len(self.test_df),
                "positive_rate_train": round(float(self.train_df.label.mean()), 4),
                "positive_rate_test": round(float(self.test_df.label.mean()), 4),
                "repos": sorted(self.df.repo.unique().tolist()),
                "rows_per_repo": self.df.repo.value_counts().to_dict(),
            },
            "models": results, "trained_at": artefact["trained_at"],
        }
        (self.out_dir / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report
