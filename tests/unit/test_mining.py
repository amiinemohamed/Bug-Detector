from datetime import datetime, timezone

from core.mining.git_miner import GitMiner, is_fix_message, _parse_path
from core.mining.szz import label_files


def test_fix_keywords():
    assert is_fix_message("Fix crash on empty input")
    assert is_fix_message("bugfix: handle None")
    assert is_fix_message("Corrige le chargement")
    assert is_fix_message("closes #42")
    assert is_fix_message("PROJ-123 handle timeout")


def test_not_fix():
    assert not is_fix_message("Add feature (#123)")   # squash-merge suffix only
    assert not is_fix_message("Update README")
    assert not is_fix_message("Prefix handling")       # 'fix' inside a word


def test_parse_rename_paths():
    assert _parse_path("a/b.py") == ("a/b.py", None)
    assert _parse_path("old.py => new.py") == ("new.py", "old.py")
    assert _parse_path("src/{old => new}/x.py") == ("src/new/x.py", "src/old/x.py")
    assert _parse_path("src/{ => sub}/x.py") == ("src/sub/x.py", "src/x.py")


def test_commits_count_and_order(tiny_repo):
    cs = GitMiner(tiny_repo).get_commits()
    assert len(cs) == 4
    assert [c.date for c in cs] == sorted(c.date for c in cs)
    assert [c.is_fix for c in cs] == [False, False, True, False]


def test_numstat_and_rename(tiny_repo):
    cs = GitMiner(tiny_repo).get_commits()
    assert {f.path for f in cs[1].files} == {"a.py", "b.py"}
    ren = cs[3].files[0]
    assert (ren.path, ren.old_path) == ("c.py", "b.py")


def test_list_and_read_files(tiny_repo):
    m = GitMiner(tiny_repo)
    assert m.list_files() == ["a.py", "c.py"]
    out = m.read_files("HEAD", ["a.py", "nope.py"])
    assert "def g" in out["a.py"] and "nope.py" not in out


def test_open_or_clone_rejects_garbage():
    import pytest
    with pytest.raises(ValueError):
        GitMiner.open_or_clone("not a path or url")


def test_szz_window(tiny_repo):
    cs = GitMiner(tiny_repo).get_commits()
    utc = timezone.utc
    # fix commit of 2026-03-01 is inside (Feb 15, Mar 15]
    assert label_files(cs, datetime(2026, 2, 15, tzinfo=utc), datetime(2026, 3, 15, tzinfo=utc)) == {"a.py"}
    # but not inside (Mar 15, Apr 15]
    assert label_files(cs, datetime(2026, 3, 15, tzinfo=utc), datetime(2026, 4, 15, tzinfo=utc)) == set()
