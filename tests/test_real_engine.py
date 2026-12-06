"""Tests for the real analysis engine integration.

The engine tests run the actual ``core`` pipeline (Git mining, Radon metrics, trained model,
SHAP) on a small repository created during the test. Nothing here calls the network: DNS is
stubbed where a public host name is needed.
"""

import os
import shutil
import socket
import stat
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

from django.test import TestCase, override_settings

from apps.predictions.models import Analysis, Prediction, SourceFile
from apps.predictions.services import (
    RealAnalysisService,
    RepositoryNotAllowed,
    _remove_tree,
    check_repo_url,
    execute_analysis,
    validate_result,
)
from core.metrics import FEATURES
from core.ml.predictor import RiskPredictor
from core.ml.registry import ModelRegistry

from .helpers import load_fake_result, make_git_repo, make_project, make_user

PUBLIC_IP = "140.82.121.4"


class LocalRealService(RealAnalysisService):
    """Test double: skips the URL check so the real engine can read a local repository."""

    def run(self, source: str) -> dict:
        workdir = Path(tempfile.mkdtemp())
        try:
            return self.analyse(source, workdir)
        finally:
            shutil.rmtree(workdir, ignore_errors=True)


def resolve_to(ip: str):
    def fake(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]

    return fake


class RepositoryUrlTests(TestCase):
    def test_public_https_repository_is_accepted(self):
        with mock.patch("socket.getaddrinfo", side_effect=resolve_to(PUBLIC_IP)):
            check_repo_url("https://github.com/pallets/flask")

    def test_unsafe_urls_are_rejected(self):
        cases = {
            "local absolute path": "/etc/passwd",
            "windows path": "C:\\repos\\secret",
            "file scheme": "file:///etc/passwd",
            "ssh remote": "git@github.com:org/repo.git",
            "credentials in url": "https://user:secret@github.com/org/repo",
            "traversal segment": "https://github.com/org/../../etc",
            "shell metacharacters": "https://github.com/org/repo;rm -rf /",
            "no path": "https://github.com",
            # IP literals need no DNS, so these run against the real resolver.
            "loopback literal": "http://127.0.0.1:8000/org/repo",
            "private literal": "http://10.0.0.5/org/repo",
        }
        for label, url in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(RepositoryNotAllowed):
                    check_repo_url(url)

    def test_host_resolving_to_a_private_address_is_rejected(self):
        with mock.patch("socket.getaddrinfo", side_effect=resolve_to("10.1.2.3")):
            with self.assertRaisesMessage(RepositoryNotAllowed, "non-public"):
                check_repo_url("https://git.internal.example/org/repo")

    def test_unresolvable_host_is_rejected(self):
        with mock.patch("socket.getaddrinfo", side_effect=socket.gaierror("no such host")):
            with self.assertRaisesMessage(RepositoryNotAllowed, "Cannot resolve"):
                check_repo_url("https://no-such-host.invalid/org/repo")


class RealAdapterTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "repos"
        override = override_settings(ANALYSIS_WORKDIR=self.root)
        override.enable()
        self.addCleanup(override.disable)

    def test_local_paths_never_reach_the_engine(self):
        with mock.patch.object(RealAnalysisService, "analyse") as analyse:
            with self.assertRaises(RepositoryNotAllowed):
                RealAnalysisService().run("/etc")
        analyse.assert_not_called()

    def test_each_run_uses_a_fresh_directory_that_is_removed_afterwards(self):
        seen = []

        def fake_analyse(source, workdir):
            seen.append(workdir)
            self.assertTrue(workdir.is_dir())
            return {"n_commits": 0, "n_files": 0, "files": []}

        with mock.patch("socket.getaddrinfo", side_effect=resolve_to(PUBLIC_IP)), mock.patch.object(
            RealAnalysisService, "analyse", side_effect=fake_analyse
        ):
            RealAnalysisService().run("https://github.com/org/repo")
            RealAnalysisService().run("https://github.com/org/repo")

        self.assertEqual(len(seen), 2)
        self.assertNotEqual(seen[0], seen[1])
        self.assertTrue(all(path.parent == self.root and not path.exists() for path in seen))

    def test_read_only_git_objects_are_removed(self):
        clone = self.root / "clone"
        pack = clone / "objects" / "pack.idx"
        pack.parent.mkdir(parents=True)
        pack.write_text("binary-ish", encoding="utf-8")
        os.chmod(pack, stat.S_IREAD)  # what git writes for object files
        _remove_tree(clone)
        self.assertFalse(clone.exists())

    def test_directory_is_removed_when_the_engine_fails(self):
        with mock.patch("socket.getaddrinfo", side_effect=resolve_to(PUBLIC_IP)), mock.patch.object(
            RealAnalysisService, "analyse", side_effect=RuntimeError("clone failed")
        ):
            with self.assertRaisesMessage(RuntimeError, "clone failed"):
                RealAnalysisService().run("https://github.com/org/repo")
        self.assertEqual(list(self.root.iterdir()), [])


class RiskThresholdTests(TestCase):
    """The level rule lives in the engine (core/ml/predictor.py); these pin it and its artefact."""

    def setUp(self):
        self.predictor = RiskPredictor()
        self.thr = self.predictor.threshold

    def test_threshold_comes_from_the_trained_artefact(self):
        # Mohamed Amine's retrain: F1-optimal threshold of the selected model (grouped CV, train only).
        self.assertEqual(ModelRegistry.get().artefact["threshold"], 0.3063)
        self.assertEqual(self.thr, 0.3063)

    def test_level_boundaries(self):
        p = self.predictor
        self.assertEqual(p.level(self.thr), "ELEVE")
        self.assertEqual(p.level(self.thr - 1e-9), "MOYEN")
        self.assertEqual(p.level(self.thr / 2), "MOYEN")
        self.assertEqual(p.level(self.thr / 2 - 1e-9), "FAIBLE")

    def test_demo_fixture_levels_follow_the_engine_rule(self):
        for item in load_fake_result()["files"]:
            with self.subTest(path=item["path"]):
                self.assertEqual(item["level"], self.predictor.level(item["score"]))


class RealEngineIntegrationTests(TestCase):
    """Runs the real engine entry point on a controlled Git repository."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.repo = make_git_repo(self.tmp / "repo")

    def test_engine_output_satisfies_the_contract(self):
        workdir = self.tmp / "work"
        workdir.mkdir()
        raw = RealAnalysisService.analyse(str(self.repo), workdir)

        cleaned = validate_result(raw)  # raises if the contract is broken
        self.assertEqual(cleaned["n_commits"], 4)
        self.assertEqual(sorted(f["path"] for f in cleaned["files"]), ["a.py", "c.py"])
        for item in cleaned["files"]:
            self.assertTrue(0.0 <= item["score"] <= 1.0)
            self.assertIn(item["level"], Prediction.Level.values)
            self.assertEqual(set(item["metrics"]), set(FEATURES))
            self.assertLessEqual(len(item["explanation"]), 3)
            self.assertTrue(all(name in FEATURES for name, _ in item["explanation"]))
            self.assertEqual(item["level"], RiskPredictor().level(item["score"]))

    def test_full_pipeline_persists_engine_predictions(self):
        # Stands in for the URL check (tested above) so the engine can read the local repository.
        user = make_user()
        project = make_project(user, url=str(self.repo))  # create() skips URL validators on purpose
        analysis = Analysis.objects.create(project=project)

        with override_settings(ANALYSIS_SERVICE_CLASS="tests.test_real_engine.LocalRealService"):
            result = execute_analysis(analysis.pk)

        self.assertEqual(result.status, Analysis.Status.DONE, result.error_message)
        self.assertEqual(result.n_commits, 4)
        source = SourceFile.objects.get(analysis=analysis, path="a.py")
        self.assertEqual(source.metrics.n_commits, 3)  # a.py changed in 3 commits
        self.assertGreater(source.metrics.loc, 0)
        self.assertTrue(0.0 <= source.prediction.score <= 1.0)
        self.assertIn(source.prediction.level, Prediction.Level.values)
        self.assertEqual(len(source.prediction.explanation), 3)

    def test_empty_repository_fails_with_a_message(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        subprocess.run(["git", "init", "-q", str(empty)], check=True, capture_output=True)

        analysis = Analysis.objects.create(project=make_project(make_user(), url=str(empty)))
        with override_settings(ANALYSIS_SERVICE_CLASS="tests.test_real_engine.LocalRealService"):
            result = execute_analysis(analysis.pk)
        self.assertEqual(result.status, Analysis.Status.FAILED)
        self.assertTrue(result.error_message)
        self.assertFalse(SourceFile.objects.filter(analysis=analysis).exists())

    def test_unsafe_repository_fails_before_any_clone(self):
        analysis = Analysis.objects.create(project=make_project(make_user(), url="/etc/passwd"))
        with override_settings(ANALYSIS_SERVICE_CLASS="apps.predictions.services.RealAnalysisService"), \
                mock.patch.object(RealAnalysisService, "analyse") as analyse:
            result = execute_analysis(analysis.pk)
        analyse.assert_not_called()
        self.assertEqual(result.status, Analysis.Status.FAILED)
        self.assertIn("http(s)", result.error_message)
