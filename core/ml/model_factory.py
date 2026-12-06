"""ModelFactory - Factory Method + Strategy: build a classifier by name."""
from __future__ import annotations

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import GaussianNB
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler
from xgboost import XGBClassifier

MODEL_NAMES = ["logistic_regression", "random_forest", "xgboost", "naive_bayes"]
TREE_MODELS = {"random_forest", "xgboost"}


def _log1p_scaler() -> list:
    # features are non-negative and heavily skewed (churn, loc...) -> log1p + scale
    return [("log", FunctionTransformer(np.log1p, validate=False)), ("scale", StandardScaler())]


class ModelFactory:
    @staticmethod
    def create(name: str, pos_weight: float = 1.0, seed: int = 42):
        """Return an unfitted sklearn-compatible classifier.
        Class imbalance is handled by class weights (spec 3.5)."""
        if name == "logistic_regression":
            return Pipeline(_log1p_scaler() + [("clf", LogisticRegression(
                class_weight="balanced", max_iter=2000, random_state=seed))])
        if name == "random_forest":
            return RandomForestClassifier(
                n_estimators=300, min_samples_leaf=3, class_weight="balanced_subsample",
                n_jobs=-1, random_state=seed)
        if name == "xgboost":
            return XGBClassifier(
                n_estimators=250, max_depth=3, learning_rate=0.05, subsample=0.8,
                colsample_bytree=0.8, scale_pos_weight=pos_weight, eval_metric="logloss",
                random_state=seed, n_jobs=-1)
        if name == "naive_bayes":
            return Pipeline(_log1p_scaler() + [("clf", GaussianNB())])
        raise ValueError(f"Unknown model {name!r}; choose from {MODEL_NAMES}")
