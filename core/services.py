"""AnalysisService - Facade over the whole pipeline.

    AnalysisService().run("https://github.com/pallets/flask") -> dict (the contract)

Pipeline (Chain of Responsibility, each stage replaceable):
open -> mine commits -> metrics -> predict -> assemble.
Observers (Observer pattern) get ``(stage, percent)`` updates, used by the Celery
task to report progress to the web UI.
"""
from __future__ import annotations

from typing import Callable

from core.metrics import FEATURES
from core.ml.features import compute_features
from core.ml.predictor import RiskPredictor
from core.mining.git_miner import GitMiner


class AnalysisService:
    def __init__(self, workdir: str = "data/repos", predictor: RiskPredictor | None = None):
        self.workdir = workdir
        self._predictor = predictor
        self.observers: list[Callable[[str, int], None]] = []

    def add_observer(self, fn: Callable[[str, int], None]) -> None:
        self.observers.append(fn)

    def _notify(self, stage: str, pct: int) -> None:
        for fn in self.observers:
            fn(stage, pct)

    @property
    def predictor(self) -> RiskPredictor:
        if self._predictor is None:
            self._predictor = RiskPredictor()
        return self._predictor

    def run(self, repo_url_or_path: str) -> dict:
        self._notify("open", 5)
        miner = GitMiner.open_or_clone(repo_url_or_path, self.workdir)
        self._notify("commits", 20)
        commits = miner.get_commits()
        if not commits:
            raise ValueError("Repository has no commits")
        self._notify("metrics", 45)
        feats = compute_features(miner, commits, miner.head_hash(), commits[-1].date)
        paths = list(feats)
        self._notify("predict", 75)
        preds = self.predictor.predict([feats[p] for p in paths])
        files = [{"path": p, "metrics": {k: feats[p][k] for k in FEATURES}, **pr}
                 for p, pr in zip(paths, preds)]
        files.sort(key=lambda f: f["score"], reverse=True)
        self._notify("done", 100)
        return {"n_commits": len(commits), "n_files": len(files), "files": files}
