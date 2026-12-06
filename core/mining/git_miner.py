"""GitMiner - clone/open a repository, read commits, flag fix commits.

Backend note: PyDriller was benchmarked at ~108 s for 3,416 commits (click),
because it builds a diff per file. A single ``git log --numstat`` call gives the
same information (author, date, files, added/deleted lines) in ~1-2 s, which is
required to meet BNF-01 (5,000 commits in < 5 min). See docs/WORK_LOG.md.
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from git import Repo

FIX_KEYWORDS = re.compile(
    r"\b(fix(es|ed|ing)?|bug(s|fix)?|error(s)?|issue(s)?|corrige[rsz]?|correction)\b",
    re.IGNORECASE,
)
# Ticket references: "closes #123" or a JIRA-style key "ABC-123". A bare "(#123)" is
# NOT used: GitHub squash-merges append it to every commit, which would label
# far too many commits as fixes (measured on click: 50 % flagged vs ~25 % by keywords).
TICKET_REF = re.compile(
    r"((?i:close[sd]?|resolve[sd]?|refs?)\s*:?\s*#\d+|\b[A-Z][A-Z0-9]+-\d+\b)"
)

_SEP_COMMIT, _SEP_FIELD, _SEP_MSG = "\x01", "\x02", "\x03"
_RENAME_BRACE = re.compile(r"^(.*)\{(.*) => (.*)\}(.*)$")


def is_fix_message(message: str) -> bool:
    """A commit is a fix if its message has a fix keyword or a ticket reference."""
    return bool(FIX_KEYWORDS.search(message) or TICKET_REF.search(message))


@dataclass
class FileChange:
    path: str                    # path after the commit
    added: int
    deleted: int
    old_path: str | None = None  # set when the file was renamed


@dataclass
class CommitInfo:
    hash: str
    author: str                  # author e-mail
    date: datetime               # tz-aware (UTC)
    message: str
    is_fix: bool
    is_merge: bool
    files: list[FileChange] = field(default_factory=list)


def _parse_path(raw: str) -> tuple[str, str | None]:
    """Parse a numstat path: 'a/b.py', 'old => new' or 'dir/{old => new}/x.py'."""
    m = _RENAME_BRACE.match(raw)
    if m:
        pre, old, new, post = m.groups()
        join = lambda mid: re.sub(r"/+", "/", f"{pre}{mid}{post}")  # noqa: E731
        return join(new), join(old)
    if " => " in raw:
        old, new = raw.split(" => ", 1)
        return new, old
    return raw, None


class GitMiner:
    """Facade over a local git repository."""

    def __init__(self, repo_path: str | Path):
        self.path = Path(repo_path)
        self.repo = Repo(self.path)

    # ---- repository access -------------------------------------------------
    @staticmethod
    def clone(url: str, dest: str | Path) -> "GitMiner":
        """Clone ``url`` into ``dest`` (or reuse it if it already exists)."""
        dest = Path(dest)
        if (dest / ".git").exists():
            return GitMiner(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        Repo.clone_from(url, dest)
        return GitMiner(dest)

    @staticmethod
    def open_or_clone(url_or_path: str, workdir: str | Path = "data/repos") -> "GitMiner":
        """Accept a local path or a git URL (BF-01)."""
        p = Path(url_or_path)
        if p.exists():
            return GitMiner(p)
        if not re.match(r"^(https?://|git@|ssh://|git://)", url_or_path):
            raise ValueError(f"Not an existing path nor a valid git URL: {url_or_path!r}")
        name = url_or_path.rstrip("/").removesuffix(".git").split("/")[-1]
        return GitMiner.clone(url_or_path, Path(workdir) / name)

    def head_hash(self) -> str:
        return self.repo.head.commit.hexsha

    def list_files(self, rev: str = "HEAD", suffixes: tuple[str, ...] = (".py",)) -> list[str]:
        out = self.repo.git.ls_tree("-r", "--name-only", rev)
        return [f for f in out.splitlines() if f.endswith(suffixes)]

    def read_file(self, rev: str, path: str) -> str:
        return self.repo.git.show(f"{rev}:{path}", stdout_as_string=True)

    def commit_before(self, date: datetime) -> str | None:
        """Hash of the last commit authored before ``date``."""
        out = self.repo.git.rev_list(
            "-1", f"--before={date.isoformat()}", "HEAD"
        ).strip()
        return out or None

    # ---- history -----------------------------------------------------------
    def get_commits(self) -> list[CommitInfo]:
        """All commits (merges included, so the count equals ``git log | wc -l``),
        oldest first, with per-file added/deleted lines (renames followed)."""
        fmt = _SEP_COMMIT + _SEP_FIELD.join(["%H", "%ae", "%at", "%P", "%B"]) + _SEP_MSG
        raw = subprocess.run(
            ["git", "-C", str(self.path), "log", "--numstat", "-M", "--no-color",
             "--encoding=UTF-8", f"--format={fmt}"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
        ).stdout
        commits: list[CommitInfo] = []
        for block in raw.split(_SEP_COMMIT)[1:]:
            head, _, stat = block.partition(_SEP_MSG)
            h, email, ts, parents, msg = head.split(_SEP_FIELD, 4)
            c = CommitInfo(
                hash=h, author=email.strip().lower(),
                date=datetime.fromtimestamp(int(ts), tz=timezone.utc),
                message=msg.strip(), is_fix=is_fix_message(msg),
                is_merge=len(parents.split()) > 1,
            )
            for line in stat.strip().splitlines():
                parts = line.split("\t")
                if len(parts) != 3:
                    continue
                a, d, p = parts
                path, old = _parse_path(p)
                c.files.append(FileChange(
                    path=path, old_path=old,
                    added=int(a) if a.isdigit() else 0,
                    deleted=int(d) if d.isdigit() else 0,
                ))
            commits.append(c)
        commits.reverse()  # git log is newest first
        return commits

    @staticmethod
    def get_fix_commits(commits: list[CommitInfo]) -> list[CommitInfo]:
        return [c for c in commits if c.is_fix]

    # ---- fast bulk file reading -------------------------------------------
    def read_files(self, rev: str, paths: list[str]) -> dict[str, str]:
        """Read many blobs with a single ``git cat-file --batch`` process."""
        out: dict[str, str] = {}
        proc = subprocess.Popen(
            ["git", "-C", str(self.path), "cat-file", "--batch"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
        try:
            for p in paths:
                proc.stdin.write(f"{rev}:{p}\n".encode("utf-8"))
                proc.stdin.flush()
                header = proc.stdout.readline().decode("utf-8", "replace").split()
                if len(header) != 3 or header[1] != "blob":
                    continue  # missing / not a blob
                data = proc.stdout.read(int(header[2]))
                proc.stdout.read(1)  # trailing newline
                out[p] = data.decode("utf-8", errors="replace")
        finally:
            proc.stdin.close()
            proc.wait()
        return out
