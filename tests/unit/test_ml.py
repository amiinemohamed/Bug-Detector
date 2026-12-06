import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from core.metrics import FEATURES
from core.ml.model_factory import MODEL_NAMES, ModelFactory
from core.ml.predictor import RiskPredictor
from core.ml.registry import ModelRegistry
from core.ml.trainer import ModelTrainer, best_f1_threshold


def synthetic(n=600, seed=0):
    rng = np.random.RandomState(seed)
    X = np.abs(rng.normal(size=(n, len(FEATURES)))) * 10
    y = (X[:, FEATURES.index("n_fixes")] + rng.normal(size=n) * 4 > 12).astype(int)
    df = pd.DataFrame(X, columns=FEATURES)
    df["label"] = y
    df["repo"] = rng.choice(list("ABCDE"), n)
    df["snapshot"] = rng.choice([1, 2, 3], n)
    df["path"] = [f"f{i}.py" for i in range(n)]
    return df


@pytest.mark.parametrize("name", MODEL_NAMES)
def test_factory_builds_fittable_models(name):
    df = synthetic(200)
    m = ModelFactory.create(name).fit(df[FEATURES].values, df.label.values)
    p = m.predict_proba(df[FEATURES].values)[:, 1]
    assert p.shape == (200,) and ((0 <= p) & (p <= 1)).all()


def test_factory_unknown():
    with pytest.raises(ValueError):
        ModelFactory.create("svm")


def test_threshold_is_in_unit_interval():
    y = np.array([0, 0, 1, 1, 1, 0]); p = np.array([.1, .2, .7, .8, .4, .5])
    assert 0 <= best_f1_threshold(y, p) <= 1


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    out = tmp_path_factory.mktemp("models")
    tr = ModelTrainer(synthetic(), out_dir=out)
    res = tr.evaluate_all(["logistic_regression", "random_forest"])
    report = tr.train_best(res)
    return out, report


def test_trainer_saves_artefacts(trained):
    out, report = trained
    assert (out / "best_model.joblib").exists()
    data = json.loads((out / "metrics.json").read_text())
    assert data["best_model"] == report["best_model"]
    assert {"precision", "recall", "f1", "roc_auc", "confusion_matrix"} <= set(data["models"]["random_forest"]["test"])


def test_trainer_is_temporal_split(trained):
    tr = ModelTrainer(synthetic())
    assert (tr.train_df.snapshot >= 2).all() and (tr.test_df.snapshot == 1).all()


def test_registry_is_singleton(trained):
    out, _ = trained
    ModelRegistry.reset()
    a = ModelRegistry.get(out / "best_model.joblib")
    assert ModelRegistry.get(out / "best_model.joblib") is a
    ModelRegistry.reset()


def test_predictor_output_shape(trained):
    out, _ = trained
    ModelRegistry.reset()
    pred = RiskPredictor(ModelRegistry.get(out / "best_model.joblib"))
    df = synthetic(5, seed=3)
    res = pred.predict(df[FEATURES].to_dict("records"))
    assert len(res) == 5
    for r in res:
        assert 0 <= r["score"] <= 1 and r["level"] in ("FAIBLE", "MOYEN", "ELEVE")
        assert len(r["explanation"]) == 3 and r["explanation"][0][0] in FEATURES
    assert pred.predict([]) == []
    ModelRegistry.reset()


def test_levels_are_monotonic(trained):
    out, _ = trained
    pred = RiskPredictor(ModelRegistry.get(out / "best_model.joblib"))
    order = ["FAIBLE", "MOYEN", "ELEVE"]
    lv = [order.index(pred.level(s)) for s in np.linspace(0, 1, 21)]
    assert lv == sorted(lv)
    ModelRegistry.reset()
