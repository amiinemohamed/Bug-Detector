"""CodeMetrics - size and complexity per Python file, computed with Radon."""
from __future__ import annotations

from typing import Callable

from radon.complexity import cc_visit
from radon.metrics import mi_visit
from radon.raw import analyze
from radon.visitors import Function

from .base import MetricsCalculator

ZERO = {"loc": 0, "cc_mean": 0.0, "cc_max": 0, "n_functions": 0, "mi": 0.0}


def code_metrics_from_source(source: str) -> dict:
    """LOC, mean/max cyclomatic complexity, nb functions, maintainability index."""
    try:
        loc = analyze(source).loc
    except Exception:  # un-tokenizable source: count non-blank lines
        return {**ZERO, "loc": sum(1 for ln in source.splitlines() if ln.strip())}
    try:
        blocks = cc_visit(source)
        mi = float(mi_visit(source, multi=True))
    except Exception:  # SyntaxError (py2 file, template...) -> size only
        return {**ZERO, "loc": loc}
    # Radon lists methods as Function blocks already; Class blocks (sum of their
    # methods) are skipped so complexity is not double counted.
    funcs = [b for b in blocks if isinstance(b, Function)]
    cc = [b.complexity for b in funcs] or [0]
    return {
        "loc": loc,
        "cc_mean": round(sum(cc) / len(cc), 3),
        "cc_max": max(cc),
        "n_functions": len(funcs),
        "mi": round(mi, 3),
    }


class CodeMetrics(MetricsCalculator):
    """``reader(path) -> source`` decouples metrics from where the code lives
    (a git revision, the working tree, a string in a unit test)."""

    def __init__(self, reader: Callable[[str], str]):
        self.reader = reader

    def compute(self, path: str) -> dict:
        try:
            return code_metrics_from_source(self.reader(path))
        except Exception:
            return dict(ZERO)
