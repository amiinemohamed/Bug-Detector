"""Simplified SZZ labelling.

A file is *buggy* in a window (start, end] if at least one fix commit dated
inside that window modifies it (spec 3.3). Features are computed only from
commits <= ``start``, so labels never leak into features (spec 3.5).

Renames: a file renamed during the window is also matched through its
``old_path``, so it keeps the identity it had at the snapshot.
"""
from __future__ import annotations

from datetime import datetime

from .git_miner import CommitInfo


def label_files(commits: list[CommitInfo], start: datetime, end: datetime) -> set[str]:
    """Paths (as named at ``start``) touched by a fix commit with start < date <= end."""
    buggy: set[str] = set()
    for c in commits:
        if c.is_fix and not c.is_merge and start < c.date <= end:
            for f in c.files:
                buggy.add(f.path)
                if f.old_path:
                    buggy.add(f.old_path)
    return buggy
