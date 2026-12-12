import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import TestCase, override_settings

from apps.predictions.models import Analysis, FileMetrics, Prediction, SourceFile
from apps.predictions.services import (
    AnalysisServiceError,
    InvalidAnalysisResult,
    MockAnalysisService,
    create_analysis,
    dashboard_stats,
    execute_analysis,
    get_analysis_service,
    level_counts,
    ranked_predictions,
    save_result,
    validate_result,
)

from .helpers import make_done_analysis, make_project, make_user, valid_result


class StubEngine:
    """A replacement engine used to exercise the adapter without the real analysis code."""

    result: object = None

    def run(self, repo_url_or_path: str):
        return self.result


def _result_with_levels(levels):
    """A valid engine result whose files carry the given (score, level) pairs."""
    result = valid_result()
    template = result["files"][0]
    result["files"] = [dict(template, path=f"pkg/f{i}.py", score=s, level=lvl) for i, (s, lvl) in enumerate(levels)]
    result["n_files"] = len(result["files"])
    return result


class RiskCountTests(TestCase):
    """The summary, dashboard and file table must agree on how many files are ELEVE."""

    def setUp(self):
        self.user = make_user()
        self.project = make_project(self.user)

    def test_analysis_8_case_counts_both_eleve_files(self):
        # Analysis #8 showed High risk = 1 while serializer.py (0.36) and timed.py (0.32) were ELEVE.
        analysis = make_done_analysis(self.project, _result_with_levels(
            [(0.36, "ELEVE"), (0.32, "ELEVE"), (0.20, "MOYEN"), (0.05, "FAIBLE")]))
        counts = level_counts(ranked_predictions(analysis))
        self.assertEqual(counts, {"FAIBLE": 1, "MOYEN": 1, "ELEVE": 2})
        table = ranked_predictions(analysis).filter(level="ELEVE").count()
        self.assertEqual(counts["ELEVE"], table)

    def test_dashboard_and_detail_agree(self):
        analysis = make_done_analysis(self.project, _result_with_levels(
            [(0.9, "ELEVE"), (0.8, "ELEVE"), (0.7, "ELEVE"), (0.1, "FAIBLE")]))
        stats = dashboard_stats(self.user)
        self.assertEqual(stats["high_risk_files"], 3)
        self.assertEqual(stats["risk_counts"], level_counts(ranked_predictions(analysis)))

    def test_empty_analysis_counts_zero(self):
        analysis = make_done_analysis(self.project, _result_with_levels([]))
        self.assertEqual(level_counts(ranked_predictions(analysis)), {"FAIBLE": 0, "MOYEN": 0, "ELEVE": 0})


class MockServiceTests(TestCase):
    def test_test_runs_never_default_to_the_real_engine(self):
        # Guards test isolation: the real engine clones repositories.
        self.assertEqual(settings.ANALYSIS_SERVICE_CLASS, "apps.predictions.services.MockAnalysisService")

    def test_returns_fake_result(self):
        data = MockAnalysisService().run("https://example.com/repo")
        self.assertEqual(data["n_commits"], 1234)
        self.assertEqual(len(data["files"]), 2)

    def test_missing_file_raises_service_error(self):
        with self.assertRaises(AnalysisServiceError):
            MockAnalysisService(path=Path("no-such-file.json")).run("anything")

    def test_invalid_json_raises_service_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "broken.json"
            broken.write_text("{not json", encoding="utf-8")
            with self.assertRaises(AnalysisServiceError):
                MockAnalysisService(path=broken).run("anything")

    def test_default_engine_is_the_mock(self):
        self.assertIsInstance(get_analysis_service(), MockAnalysisService)

    @override_settings(ANALYSIS_SERVICE_CLASS="tests.test_services.StubEngine")
    def test_engine_class_is_configurable(self):
        self.assertIsInstance(get_analysis_service(), StubEngine)


class ValidationTests(TestCase):
    def assertInvalid(self, data, message: str) -> None:
        with self.assertRaisesMessage(InvalidAnalysisResult, message):
            validate_result(data)

    def test_valid_fake_result_is_accepted(self):
        cleaned = validate_result(valid_result())
        self.assertEqual(cleaned["n_commits"], 1234)
        self.assertEqual(len(cleaned["files"]), 2)
        self.assertEqual(cleaned["files"][0]["metrics"]["cc_max"], 31)

    def test_result_must_be_an_object(self):
        self.assertInvalid([], "must be a JSON object")

    def test_missing_commit_count_is_reported(self):
        data = valid_result()
        del data["n_commits"]
        self.assertInvalid(data, "n_commits")

    def test_files_must_be_a_list(self):
        data = valid_result()
        data["files"] = {}
        self.assertInvalid(data, "files: must be a list")

    def test_missing_metric_is_reported_with_its_location(self):
        data = valid_result()
        del data["files"][0]["metrics"]["mi"]
        self.assertInvalid(data, "files[0].metrics.mi")

    def test_booleans_are_not_numbers(self):
        data = valid_result()
        data["files"][1]["metrics"]["loc"] = True
        self.assertInvalid(data, "files[1].metrics.loc")

    def test_non_finite_numbers_are_rejected(self):
        data = valid_result()
        data["files"][0]["metrics"]["mi"] = float("nan")
        self.assertInvalid(data, "files[0].metrics.mi")

    def test_negative_and_fractional_counts_are_rejected(self):
        data = valid_result()
        data["files"][0]["metrics"]["loc"] = -1
        data["files"][0]["metrics"]["churn"] = 1.5
        self.assertInvalid(data, "files[0].metrics.loc")

    def test_score_must_be_between_zero_and_one(self):
        data = valid_result()
        data["files"][0]["score"] = 1.2
        self.assertInvalid(data, "files[0].score")

    def test_unknown_level_is_rejected(self):
        data = valid_result()
        data["files"][0]["level"] = "CRITICAL"
        self.assertInvalid(data, "files[0].level")

    def test_malformed_explanation_is_rejected(self):
        data = valid_result()
        data["files"][0]["explanation"] = [["n_commits"]]
        self.assertInvalid(data, "files[0].explanation[0]")

    def test_explanation_is_optional(self):
        data = valid_result()
        del data["files"][0]["explanation"]
        self.assertEqual(validate_result(data)["files"][0]["explanation"], [])

    def test_declared_file_count_must_match(self):
        data = valid_result()
        data["n_files"] = 5
        self.assertInvalid(data, "n_files: is 5 but files contains 2 entries")

    def test_duplicate_paths_are_rejected(self):
        data = valid_result()
        data["files"][1]["path"] = data["files"][0]["path"]
        self.assertInvalid(data, "duplicate path")

    def test_empty_path_is_rejected(self):
        data = valid_result()
        data["files"][0]["path"] = "   "
        self.assertInvalid(data, "files[0].path")

    def test_file_entry_must_be_an_object(self):
        data = valid_result()
        data["files"][0] = "flask/app.py"
        self.assertInvalid(data, "files[0]: must be an object")


class PersistenceTests(TestCase):
    def setUp(self):
        self.analysis = Analysis.objects.create(project=make_project(make_user()))

    def test_save_result_stores_files_metrics_and_predictions(self):
        save_result(self.analysis, valid_result())
        self.analysis.refresh_from_db()
        self.assertEqual((self.analysis.n_commits, self.analysis.n_files), (1234, 2))

        source = SourceFile.objects.get(analysis=self.analysis, path="flask/app.py")
        self.assertEqual(source.metrics.loc, 1500)
        self.assertEqual(source.prediction.level, "ELEVE")
        self.assertAlmostEqual(source.prediction.score, 0.83)
        self.assertEqual(source.prediction.explanation[0], ["n_commits", 0.21])

    def test_failure_while_writing_leaves_no_partial_rows(self):
        with mock.patch.object(Prediction.objects, "create", side_effect=RuntimeError("disk full")):
            with self.assertRaises(RuntimeError):
                save_result(self.analysis, valid_result())
        self.assertFalse(SourceFile.objects.filter(analysis=self.analysis).exists())
        self.assertFalse(FileMetrics.objects.exists())

    def test_invalid_result_stores_nothing(self):
        data = valid_result()
        del data["files"][1]["metrics"]
        with self.assertRaises(InvalidAnalysisResult):
            save_result(self.analysis, data)
        self.assertFalse(SourceFile.objects.exists())


class ExecuteAnalysisTests(TestCase):
    def setUp(self):
        self.project = make_project(make_user())
        self.analysis = Analysis.objects.create(project=self.project)

    def test_successful_run_marks_done_and_saves_results(self):
        result = execute_analysis(self.analysis.pk)
        self.assertEqual(result.status, Analysis.Status.DONE)
        self.assertIsNotNone(result.started_at)
        self.assertIsNotNone(result.completed_at)
        self.assertEqual(result.error_message, "")
        self.assertEqual(SourceFile.objects.filter(analysis=self.analysis).count(), 2)

    def test_engine_error_marks_failed_with_message(self):
        with mock.patch(
            "apps.predictions.services.get_analysis_service",
            return_value=mock.Mock(run=mock.Mock(side_effect=AnalysisServiceError("repo unreachable"))),
        ):
            result = execute_analysis(self.analysis.pk)
        self.assertEqual(result.status, Analysis.Status.FAILED)
        self.assertEqual(result.error_message, "repo unreachable")
        self.assertFalse(SourceFile.objects.exists())

    def test_invalid_engine_output_marks_failed(self):
        with override_settings(ANALYSIS_SERVICE_CLASS="tests.test_services.StubEngine"):
            StubEngine.result = {"files": []}
            result = execute_analysis(self.analysis.pk)
        self.assertEqual(result.status, Analysis.Status.FAILED)
        self.assertIn("n_commits", result.error_message)

    def test_exception_without_message_uses_its_class_name(self):
        with mock.patch(
            "apps.predictions.services.get_analysis_service",
            return_value=mock.Mock(run=mock.Mock(side_effect=ZeroDivisionError())),
        ):
            result = execute_analysis(self.analysis.pk)
        self.assertEqual(result.error_message, "ZeroDivisionError")

    def test_long_error_messages_are_truncated(self):
        with mock.patch(
            "apps.predictions.services.get_analysis_service",
            return_value=mock.Mock(run=mock.Mock(side_effect=RuntimeError("x" * 5000))),
        ):
            result = execute_analysis(self.analysis.pk)
        self.assertEqual(len(result.error_message), 2000)

    def test_finished_analysis_is_not_run_again(self):
        self.analysis.status = Analysis.Status.DONE
        self.analysis.save()
        with mock.patch("apps.predictions.services.get_analysis_service") as factory:
            execute_analysis(self.analysis.pk)
        factory.assert_not_called()

    def test_repeated_execution_does_not_duplicate_rows(self):
        execute_analysis(self.analysis.pk)
        execute_analysis(self.analysis.pk)
        self.assertEqual(SourceFile.objects.filter(analysis=self.analysis).count(), 2)


class CreateAnalysisTests(TestCase):
    def setUp(self):
        self.project = make_project(make_user())

    def test_creates_a_pending_analysis(self):
        analysis, created = create_analysis(self.project)
        self.assertTrue(created)
        self.assertEqual(analysis.status, Analysis.Status.PENDING)

    def test_returns_the_active_analysis_instead_of_a_duplicate(self):
        first, _ = create_analysis(self.project)
        second, created = create_analysis(self.project)
        self.assertFalse(created)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Analysis.objects.count(), 1)

    def test_finished_analysis_does_not_block_a_new_one(self):
        make_done_analysis(self.project)
        _, created = create_analysis(self.project)
        self.assertTrue(created)


class QueryTests(TestCase):
    def test_ranked_predictions_are_most_dangerous_first(self):
        analysis = make_done_analysis(make_project(make_user()))
        scores = [p.score for p in ranked_predictions(analysis)]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_dashboard_stats_count_only_the_users_data(self):
        owner = make_user("owner")
        make_done_analysis(make_project(owner, "one"))
        make_project(owner, "two")
        make_done_analysis(make_project(make_user("other"), "theirs"))

        stats = dashboard_stats(owner)
        self.assertEqual(stats["total_projects"], 2)
        self.assertEqual(stats["total_analyses"], 1)
        self.assertEqual(stats["total_files"], 2)
        self.assertEqual(stats["high_risk_files"], 1)
        self.assertEqual(stats["risk_counts"], {"FAIBLE": 0, "MOYEN": 1, "ELEVE": 1})
        self.assertEqual(stats["status_totals"]["done"], 1)
        self.assertEqual(stats["dangerous_files"][0].source_file.path, "flask/app.py")
