"""ProcessMetrics - change-history features per file, as of a cut-off date."""
from __future__ import annotations

from datetime import datetime

from core.mining.git_miner import CommitInfo

from .base import MetricsCalculator


class ProcessMetrics(MetricsCalculator):
    """Aggregates commits dated <= ``cutoff`` (never later: no leakage).

    ``locs`` gives the file size at the cut-off, used for relative churn.
    Rename chains are followed so history survives file moves.
    """

    def __init__(self, commits: list[CommitInfo], cutoff: datetime,
                 locs: dict[str, int] | None = None):
        self.commits, self.cutoff, self.locs = commits, cutoff, locs or {}
        self._stats: dict[str, dict] = {}

    def prepare(self) -> None:
        stats: dict[str, dict] = {}
        for c in self.commits:  # oldest first
            if c.date > self.cutoff:
                break
            for f in c.files:
                if f.old_path and f.old_path in stats and f.old_path != f.path:
                    stats[f.path] = stats.pop(f.old_path)  # follow the rename
                s = stats.setdefault(f.path, {
                    "n_commits": 0, "churn": 0, "authors": set(),
                    "first": c.date, "n_fixes": 0,
                })
                s["n_commits"] += 1
                s["churn"] += f.added + f.deleted
                s["authors"].add(c.author)
                s["n_fixes"] += int(c.is_fix and not c.is_merge)
        self._stats = stats

    def compute(self, path: str) -> dict:
        s = self._stats.get(path)
        if s is None:
            return {"n_commits": 0, "churn": 0, "churn_rel": 0.0,
                    "n_authors": 0, "age_days": 0, "n_fixes": 0}
        loc = max(self.locs.get(path, 0), 1)
        return {
            "n_commits": s["n_commits"],
            "churn": s["churn"],
            "churn_rel": round(s["churn"] / loc, 3),
            "n_authors": len(s["authors"]),
            "age_days": (self.cutoff - s["first"]).days,
            "n_fixes": s["n_fixes"],
        }
