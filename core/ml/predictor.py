"""RiskPredictor - score (0-1), risk level and top-3 SHAP contributions."""
from __future__ import annotations

import numpy as np
import shap

from core.metrics import FEATURES

from .registry import ModelRegistry

LEVELS = ("FAIBLE", "MOYEN", "ELEVE")


class RiskPredictor:
    def __init__(self, registry: ModelRegistry | None = None):
        self.art = (registry or ModelRegistry.get()).artefact
        self.threshold = self.art["threshold"]
        self._explainer = None

    # ---- level -------------------------------------------------------------
    def level(self, score: float) -> str:
        """ELEVE above the F1-optimal threshold, MOYEN above half of it."""
        if score >= self.threshold:
            return LEVELS[2]
        return LEVELS[1] if score >= self.threshold / 2 else LEVELS[0]

    # ---- SHAP --------------------------------------------------------------
    def _get_explainer(self):
        if self._explainer is None:
            base = self.art["explainer_model"]
            if self.art["is_tree"]:
                self._explainer = shap.TreeExplainer(base)
            else:  # linear / naive bayes: model-agnostic
                self._explainer = shap.Explainer(
                    lambda X: base.predict_proba(X)[:, 1], self.art["background"])
        return self._explainer

    def _shap_values(self, X: np.ndarray) -> np.ndarray:
        sv = self._get_explainer()(X) if not self.art["is_tree"] else \
            self._get_explainer().shap_values(X)
        sv = getattr(sv, "values", sv)
        if isinstance(sv, list):          # old shap: one array per class
            sv = sv[1]
        sv = np.asarray(sv)
        if sv.ndim == 3:                  # (n, features, classes)
            sv = sv[:, :, 1]
        return sv

    # ---- public API ----------------------------------------------------------
    def explain(self, metrics: list[dict], top: int = 3) -> list[list[list]]:
        X = self._matrix(metrics)
        sv = self._shap_values(X)
        out = []
        for row in sv:
            idx = np.argsort(-np.abs(row))[:top]
            out.append([[FEATURES[i], round(float(row[i]), 4)] for i in idx])
        return out

    def _matrix(self, metrics: list[dict]) -> np.ndarray:
        return np.array([[float(m[f]) for f in FEATURES] for m in metrics])

    def predict(self, metrics: list[dict], explain: bool = True) -> list[dict]:
        """metrics: list of feature dicts -> list of {score, level, explanation}."""
        if not metrics:
            return []
        scores = self.art["model"].predict_proba(self._matrix(metrics))[:, 1]
        expl = self.explain(metrics) if explain else [[] for _ in metrics]
        return [{"score": round(float(s), 4), "level": self.level(float(s)), "explanation": e}
                for s, e in zip(scores, expl)]
