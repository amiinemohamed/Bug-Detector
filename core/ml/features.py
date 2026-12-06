"""Shared feature extraction, used for both training snapshots and live analysis."""
from __future__ import annotations

from datetime import datetime

from core.metrics import FEATURES, CodeMetrics, ProcessMetrics
from core.mining.git_miner import CommitInfo, GitMiner


def compute_features(miner: GitMiner, commits: list[CommitInfo], rev: str,
                     cutoff: datetime, suffixes=(".py",)) -> dict[str, dict]:
    """Feature dict (all FEATURES) for every source file existing at ``rev``,
    using only history up to ``cutoff``."""
    paths = miner.list_files(rev, suffixes)
    sources = miner.read_files(rev, paths)
    paths = [p for p in paths if p in sources]
    code = CodeMetrics(lambda p: sources[p]).compute_all(paths)
    proc = ProcessMetrics(commits, cutoff, {p: code[p]["loc"] for p in paths}).compute_all(paths)
    return {p: {**code[p], **proc[p]} for p in paths if all(k in {**code[p], **proc[p]} for k in FEATURES)}
