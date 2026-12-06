"""MetricsCalculator - Template Method.

``compute_all`` fixes the common steps (prepare -> loop -> compute -> collect);
subclasses redefine ``compute`` (and optionally ``prepare``).
"""
from __future__ import annotations

from abc import ABC, abstractmethod


class MetricsCalculator(ABC):
    def compute_all(self, paths: list[str]) -> dict[str, dict]:
        self.prepare()
        return {p: self.compute(p) for p in paths}

    def prepare(self) -> None:  # hook
        pass

    @abstractmethod
    def compute(self, path: str) -> dict:
        ...
