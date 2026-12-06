from datetime import datetime, timezone

from core.metrics import FEATURES, CodeMetrics, ProcessMetrics, code_metrics_from_source
from core.mining.git_miner import GitMiner
from core.ml.features import compute_features

SRC = "def f(x):\n    if x:\n        return 1\n    return 0\n\nclass A:\n    def m(self):\n        pass\n"


def test_code_metrics_known_file():
    m = code_metrics_from_source(SRC)
    assert m["loc"] == 8
    assert m["n_functions"] == 2          # f and A.m
    assert m["cc_max"] == 2               # f has one branch
    assert 0 < m["mi"] <= 100


def test_code_metrics_matches_radon_directly():
    from radon.complexity import cc_visit
    assert code_metrics_from_source(SRC)["cc_max"] == max(b.complexity for b in cc_visit(SRC))


def test_code_metrics_syntax_error_does_not_crash():
    m = code_metrics_from_source("print 'py2'\n  def (\n")
    assert m["cc_max"] == 0 and m["loc"] >= 1


def test_code_metrics_template_method():
    out = CodeMetrics(lambda p: SRC).compute_all(["a.py", "b.py"])
    assert set(out) == {"a.py", "b.py"} and out["a.py"]["loc"] == 8


def test_process_metrics_cutoff_and_rename(tiny_repo):
    cs = GitMiner(tiny_repo).get_commits()
    cut = datetime(2026, 3, 15, tzinfo=timezone.utc)
    pm = ProcessMetrics(cs, cut, {"a.py": 7}).compute_all(["a.py"])["a.py"]
    assert pm["n_commits"] == 3 and pm["n_fixes"] == 1 and pm["n_authors"] == 1
    assert pm["age_days"] == 72                       # Jan 1 10:00 -> Mar 15 00:00
    assert pm["churn_rel"] == round(pm["churn"] / 7, 3)
    # after the rename, c.py inherits b.py's history
    full = ProcessMetrics(cs, datetime(2026, 5, 1, tzinfo=timezone.utc), {"c.py": 1}).compute_all(["c.py"])["c.py"]
    assert full["n_commits"] == 2


def test_no_leakage_future_commits_ignored(tiny_repo):
    cs = GitMiner(tiny_repo).get_commits()
    early = ProcessMetrics(cs, datetime(2026, 1, 15, tzinfo=timezone.utc)).compute_all(["a.py"])["a.py"]
    assert early["n_commits"] == 1 and early["n_fixes"] == 0


def test_compute_features_has_every_feature(tiny_repo):
    m = GitMiner(tiny_repo)
    cs = m.get_commits()
    feats = compute_features(m, cs, m.head_hash(), cs[-1].date)
    assert set(feats) == {"a.py", "c.py"}
    assert all(set(FEATURES) <= set(v) for v in feats.values())
