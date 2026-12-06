from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.predictions.models import Analysis, Prediction, SourceFile
from apps.projects.models import Project

from .helpers import make_done_analysis, make_project, make_user


class ProjectModelTests(TestCase):
    def setUp(self):
        self.owner = make_user()

    def test_project_names_are_unique_per_owner(self):
        make_project(self.owner, name="same")
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_project(self.owner, name="same")

    def test_different_owners_can_share_a_project_name(self):
        make_project(self.owner, name="same")
        make_project(make_user("bob"), name="same")
        self.assertEqual(Project.objects.filter(name="same").count(), 2)

    def test_repository_url_must_be_http_or_https(self):
        project = Project(owner=self.owner, name="ftp", repository_url="ftp://example.com/repo")
        with self.assertRaises(ValidationError):
            project.full_clean()

    def test_str_and_absolute_url(self):
        project = make_project(self.owner)
        self.assertEqual(str(project), "demo")
        self.assertEqual(project.get_absolute_url(), f"/projects/{project.pk}/")


class AnalysisModelTests(TestCase):
    def test_new_analysis_is_pending_and_active(self):
        analysis = Analysis.objects.create(project=make_project(make_user()))
        self.assertEqual(analysis.status, Analysis.Status.PENDING)
        self.assertTrue(analysis.is_active)
        self.assertEqual(analysis.status_badge_class, "secondary")

    def test_finished_analysis_is_not_active(self):
        analysis = Analysis.objects.create(project=make_project(make_user()), status=Analysis.Status.DONE)
        self.assertFalse(analysis.is_active)
        self.assertEqual(analysis.status_badge_class, "success")


class PredictionModelTests(TestCase):
    def setUp(self):
        analysis = make_done_analysis(make_project(make_user()))
        self.prediction = Prediction.objects.get(
            source_file__analysis=analysis, source_file__path="flask/app.py"
        )

    def test_top_factors_are_sorted_by_absolute_contribution(self):
        self.prediction.explanation = [["a", 0.1], ["b", -0.5], ["c", 0.3], ["d", 0.05]]
        self.assertEqual(self.prediction.top_factors, [("b", -0.5), ("c", 0.3), ("a", 0.1)])

    def test_badge_class_follows_level(self):
        self.assertEqual(self.prediction.badge_class, "danger")
        self.prediction.level = Prediction.Level.LOW
        self.assertEqual(self.prediction.badge_class, "success")

    def test_score_check_constraint_rejects_out_of_range_values(self):
        source = SourceFile.objects.first()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Prediction.objects.create(source_file=source, score=1.5, level="ELEVE")

    def test_one_prediction_per_source_file(self):
        source = self.prediction.source_file
        with self.assertRaises(IntegrityError), transaction.atomic():
            Prediction.objects.create(source_file=source, score=0.1, level="FAIBLE")


class SourceFileModelTests(TestCase):
    def test_path_is_unique_within_an_analysis(self):
        analysis = make_done_analysis(make_project(make_user()))
        with self.assertRaises(IntegrityError), transaction.atomic():
            SourceFile.objects.create(analysis=analysis, path="flask/app.py")

    def test_same_path_is_allowed_in_another_analysis(self):
        project = make_project(make_user())
        first = make_done_analysis(project)
        second = make_done_analysis(project)
        self.assertEqual(SourceFile.objects.filter(path="flask/app.py").count(), 2)
        self.assertNotEqual(first.pk, second.pk)
