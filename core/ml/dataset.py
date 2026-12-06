"""Training dataset: several time snapshots per repository.

For snapshot k (k = 1 is the most recent) with horizon H days:
    cut_k      = last_commit_date - k * H
    features   = history <= cut_k and code as of cut_k
    label      = 1 if a fix commit touches the file in (cut_k, cut_k + H]
Snapshot 1 is the temporal TEST set; snapshots >= 2 (older) are for training.
"""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pandas as pd

from core.mining.git_miner import GitMiner
from core.mining.szz import label_files

from .features import compute_features


def build_repo_dataset(repo_path: str | Path, n_snapshots: int = 3,
                       horizon_days: int = 180, name: str | None = None) -> pd.DataFrame:
    miner = GitMiner(repo_path)
    commits = miner.get_commits()
    end = commits[-1].date
    rows = []
    for k in range(1, n_snapshots + 1):
        cut = end - timedelta(days=k * horizon_days)
        if cut <= commits[0].date:
            continue
        rev = miner.commit_before(cut)
        if rev is None:
            continue
        feats = compute_features(miner, commits, rev, cut)
        buggy = label_files(commits, cut, cut + timedelta(days=horizon_days))
        for path, f in feats.items():
            if f["n_commits"] == 0:
                continue
            rows.append({"repo": name or Path(repo_path).name, "snapshot": k,
                         "path": path, **f, "label": int(path in buggy)})
    return pd.DataFrame(rows)


def build_dataset(repo_paths: list[str | Path], **kw) -> pd.DataFrame:
    return pd.concat([build_repo_dataset(p, **kw) for p in repo_paths], ignore_index=True)
