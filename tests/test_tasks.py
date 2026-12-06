from unittest import mock

from django.test import TestCase
from django.urls import reverse

from apps.predictions.models import Analysis, SourceFile
from apps.predictions.tasks import enqueue_analysis, run_analysis

from .helpers import make_project, make_user


class RunAnalysisTaskTests(TestCase):
    def test_task_runs_the_analysis_and_returns_its_status(self):
        analysis = Analysis.objects.create(project=make_project(make_user()))
        status = run_analysis.apply(args=[analysis.pk]).get()
        self.assertEqual(status, Analysis.Status.DONE)
        self.assertEqual(SourceFile.objects.filter(analysis=analysis).count(), 2)

    def test_task_with_unknown_analysis_fails_visibly(self):
        result = run_analysis.apply(args=[99999])
        self.assertTrue(result.failed())


class EnqueueTests(TestCase):
    def test_enqueue_waits_for_the_transaction_to_commit(self):
        analysis = Analysis.objects.create(project=make_project(make_user()))
        with mock.patch("apps.predictions.tasks.run_analysis.delay") as delay:
            enqueue_analysis(analysis)
            delay.assert_not_called()
        # The patch must still be active when the captured callbacks run on exit.
        with (
            mock.patch("apps.predictions.tasks.run_analysis.delay") as delay,
            self.captureOnCommitCallbacks(execute=True),
        ):
            enqueue_analysis(analysis)
        delay.assert_called_once_with(analysis.pk)

    def test_broker_failure_marks_the_analysis_failed(self):
        analysis = Analysis.objects.create(project=make_project(make_user()))
        broker_error = ConnectionError("redis down")
        with (
            mock.patch("apps.predictions.tasks.run_analysis.delay", side_effect=broker_error),
            self.captureOnCommitCallbacks(execute=True),
        ):
            enqueue_analysis(analysis)
        analysis.refresh_from_db()
        self.assertEqual(analysis.status, Analysis.Status.FAILED)
        self.assertIn("redis down", analysis.error_message)

    def test_creating_a_project_through_the_view_runs_the_first_analysis(self):
        user = make_user()
        self.client.force_login(user)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(
                reverse("project_create"),
                {"name": "eager", "repository_url": "https://github.com/org/eager", "description": ""},
            )
        analysis = Analysis.objects.get(project__name="eager")
        self.assertEqual(analysis.status, Analysis.Status.DONE)
