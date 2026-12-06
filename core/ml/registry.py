"""ModelRegistry - Singleton: load the trained model once per process."""
from __future__ import annotations

import os
import threading
from pathlib import Path

import joblib

DEFAULT_MODEL = Path(__file__).resolve().parents[2] / "ml_models" / "best_model.joblib"


class ModelRegistry:
    _instance: "ModelRegistry | None" = None
    _lock = threading.Lock()

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.artefact = joblib.load(self.path)

    @classmethod
    def get(cls, path: str | Path | None = None) -> "ModelRegistry":
        path = Path(path or os.environ.get("BUG_PREDICTOR_MODEL", DEFAULT_MODEL))
        with cls._lock:
            if cls._instance is None or cls._instance.path != path:
                cls._instance = cls(path)
            return cls._instance

    @classmethod
    def reset(cls) -> None:
        with cls._lock:
            cls._instance = None
