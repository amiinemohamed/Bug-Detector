import subprocess
from pathlib import Path

import pytest


def git(repo: Path, *args, date=None, env_extra=None):
    import os
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_COMMITTER_NAME": "t",
           "GIT_AUTHOR_EMAIL": "a@x.org", "GIT_COMMITTER_EMAIL": "a@x.org"}
    if date:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = date
    env.update(env_extra or {})
    subprocess.run(["git", "-C", str(repo), *args], check=True, env=env,
                   capture_output=True)


@pytest.fixture
def tiny_repo(tmp_path):
    """3 commits: add a.py, feature in a.py (+b.py), fix in a.py, rename b.py->c.py."""
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    (r / "a.py").write_text("def f(x):\n    if x:\n        return 1\n    return 0\n")
    git(r, "add", "."); git(r, "commit", "-q", "-m", "Initial commit", date="2026-01-01T10:00:00Z")
    (r / "a.py").write_text("def f(x):\n    if x:\n        return 1\n    return 0\n\ndef g():\n    pass\n")
    (r / "b.py").write_text("X = 1\n")
    git(r, "add", "."); git(r, "commit", "-q", "-m", "Add feature g", date="2026-02-01T10:00:00Z")
    (r / "a.py").write_text("def f(x):\n    if x and x > 0:\n        return 1\n    return 0\n\ndef g():\n    pass\n")
    git(r, "add", "."); git(r, "commit", "-q", "-m", "Fix bug in f for negative x", date="2026-03-01T10:00:00Z")
    git(r, "mv", "b.py", "c.py")
    git(r, "commit", "-q", "-m", "Rename b to c", date="2026-04-01T10:00:00Z")
    return r
