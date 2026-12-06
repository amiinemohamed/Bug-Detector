"""Shared fixtures for the test suite. No test depends on the real analysis engine."""

import copy
import json
import os
import subprocess
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User

from apps.predictions.models import Analysis
from apps.predictions.services import save_result
from apps.projects.models import Project

PASSWORD = "S3cure-pass-123"


def load_fake_result() -> dict:
    with settings.FAKE_RESULT_PATH.open(encoding="utf-8") as fh:
        return json.load(fh)


def valid_result() -> dict:
    """A fresh, mutable copy of the fake engine output."""
    return copy.deepcopy(load_fake_result())


def make_user(username: str = "alice", password: str = PASSWORD) -> User:
    return User.objects.create_user(username=username, email=f"{username}@example.com", password=password)


def make_project(owner: User, name: str = "demo", url: str = "https://github.com/org/demo") -> Project:
    return Project.objects.create(owner=owner, name=name, repository_url=url)


def make_git_repo(path) -> Path:
    """A 4-commit repository (add, feature, fix, rename) for running the real engine on."""
    repo = Path(path)
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_COMMITTER_NAME": "t",
           "GIT_AUTHOR_EMAIL": "a@x.org", "GIT_COMMITTER_EMAIL": "a@x.org"}

    def git(*args: str, date: str | None = None) -> None:
        run_env = {**env, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date} if date else env
        subprocess.run(["git", "-C", str(repo), *args], check=True, env=run_env, capture_output=True)

    repo.mkdir(parents=True, exist_ok=True)
    git("init", "-q", "-b", "main")
    (repo / "a.py").write_text("def f(x):\n    if x:\n        return 1\n    return 0\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-q", "-m", "Initial commit", date="2026-01-01T10:00:00Z")
    (repo / "a.py").write_text("def f(x):\n    if x:\n        return 1\n    return 0\n\ndef g():\n    pass\n",
                               encoding="utf-8")
    (repo / "b.py").write_text("X = 1\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-q", "-m", "Add feature g", date="2026-02-01T10:00:00Z")
    (repo / "a.py").write_text("def f(x):\n    if x and x > 0:\n        return 1\n    return 0\n\ndef g():\n"
                               "    pass\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-q", "-m", "Fix bug in f for negative x", date="2026-03-01T10:00:00Z")
    git("mv", "b.py", "c.py")
    git("commit", "-q", "-m", "Rename b to c", date="2026-04-01T10:00:00Z")
    return repo


def make_done_analysis(project: Project, result: dict | None = None) -> Analysis:
    analysis = Analysis.objects.create(project=project)
    save_result(analysis, result if result is not None else valid_result())
    analysis.status = Analysis.Status.DONE
    analysis.save(update_fields=["status"])
    return analysis
