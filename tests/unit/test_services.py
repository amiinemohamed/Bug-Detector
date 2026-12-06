import json
from pathlib import Path

from core.metrics import FEATURES
from core.ml.predictor import RiskPredictor
from core.services import AnalysisService


class FakePredictor(RiskPredictor):
    def __init__(self): pass
    def predict(self, metrics, explain=True):
        return [{"score": round(m["n_commits"] / 10, 4), "level": "MOYEN",
                 "explanation": [["n_commits", 0.1]]} for m in metrics]


def test_run_matches_contract(tiny_repo):
    events = []
    svc = AnalysisService(predictor=FakePredictor())
    svc.add_observer(lambda s, p: events.append((s, p)))
    res = svc.run(str(tiny_repo))
    assert res["n_commits"] == 4 and res["n_files"] == 2
    f = res["files"][0]
    assert set(f) == {"path", "metrics", "score", "level", "explanation"}
    assert list(f["metrics"]) == FEATURES
    assert [x["score"] for x in res["files"]] == sorted((x["score"] for x in res["files"]), reverse=True)
    assert events[0][0] == "open" and events[-1] == ("done", 100)


def test_fake_result_json_has_same_shape_as_engine(tiny_repo):
    fake = json.loads((Path(__file__).resolve().parents[2] / "fake_result.json").read_text())
    real = AnalysisService(predictor=FakePredictor()).run(str(tiny_repo))
    assert set(fake) == set(real)
    assert set(fake["files"][0]) == set(real["files"][0])
    assert set(fake["files"][0]["metrics"]) == set(real["files"][0]["metrics"])
