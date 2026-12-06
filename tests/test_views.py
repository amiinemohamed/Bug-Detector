from django.test import TestCase
from django.urls import reverse

from apps.predictions.models import Analysis, Prediction, SourceFile

from .helpers import make_done_analysis, make_project, make_user


class LandingAndHealthTests(TestCase):
    def test_landing_page_is_public(self):
        response = self.client.get(reverse("landing"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Find the Python files")

    def test_health_endpoint_reports_ok(self):
        response = self.client.get(reverse("health"))
        self.assertEqual(response.json(), {"status": "ok"})

    def test_demo_mode_banner_is_shown_with_the_mock_engine(self):
        self.client.force_login(make_user())
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "Demo mode")


class DashboardTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)

    def test_dashboard_shows_stored_results(self):
        make_done_analysis(make_project(self.user))
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_files"], 2)
        self.assertEqual(response.context["high_risk_files"], 1)
        self.assertContains(response, "flask/app.py")
        self.assertContains(response, 'id="risk-data"')

    def test_empty_dashboard_renders(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.context["total_analyses"], 0)
        self.assertContains(response, "No analyses yet")


class AnalysisDetailTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)
        self.analysis = make_done_analysis(make_project(self.user))

    def test_files_are_sorted_by_risk_score(self):
        response = self.client.get(reverse("analysis_detail", args=[self.analysis.pk]))
        scores = [p.score for p in response.context["page_obj"]]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_search_filters_by_path(self):
        response = self.client.get(reverse("analysis_detail", args=[self.analysis.pk]), {"q": "parser"})
        paths = [p.source_file.path for p in response.context["page_obj"]]
        self.assertEqual(paths, ["src/utils/parser.py"])

    def test_level_filter(self):
        response = self.client.get(reverse("analysis_detail", args=[self.analysis.pk]), {"level": "ELEVE"})
        levels = {p.level for p in response.context["page_obj"]}
        self.assertEqual(levels, {"ELEVE"})

    def test_unknown_level_filter_is_ignored(self):
        response = self.client.get(reverse("analysis_detail", args=[self.analysis.pk]), {"level": "BOGUS"})
        self.assertEqual(len(response.context["page_obj"]), 2)

    def test_out_of_range_page_is_clamped_to_the_last_page(self):
        response = self.client.get(reverse("analysis_detail", args=[self.analysis.pk]), {"page": 99})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page_obj"].number, 1)
        self.assertEqual(len(response.context["page_obj"]), 2)

    def test_failed_analysis_shows_the_error(self):
        self.analysis.status = Analysis.Status.FAILED
        self.analysis.error_message = "repo unreachable"
        self.analysis.save()
        response = self.client.get(reverse("analysis_detail", args=[self.analysis.pk]))
        self.assertContains(response, "repo unreachable")

    def test_active_analysis_auto_refreshes(self):
        self.analysis.status = Analysis.Status.RUNNING
        self.analysis.save()
        response = self.client.get(reverse("analysis_detail", args=[self.analysis.pk]))
        self.assertContains(response, 'http-equiv="refresh"')

    def test_analysis_list_shows_own_history(self):
        response = self.client.get(reverse("analysis_list"))
        self.assertEqual(len(response.context["page_obj"].object_list), 1)


class FileDetailTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)
        self.analysis = make_done_analysis(make_project(self.user))
        self.source = SourceFile.objects.get(analysis=self.analysis, path="flask/app.py")

    def url(self) -> str:
        return reverse("file_detail", args=[self.analysis.pk, self.source.pk])

    def test_shows_metrics_and_top_three_factors(self):
        response = self.client.get(self.url())
        self.assertEqual(response.context["metrics"].loc, 1500)
        self.assertEqual(
            [name for name, _ in response.context["top_factors"]],
            ["n_commits", "n_fixes", "cc_max"],
        )
        self.assertEqual(response.context["explanation_labels"], ["n_commits", "n_fixes", "cc_max"])
        self.assertContains(response, 'id="shap-values"')

    def test_file_without_explanation_shows_placeholder(self):
        Prediction.objects.filter(source_file=self.source).update(explanation=[])
        response = self.client.get(self.url())
        self.assertContains(response, "did not provide an explanation")

    def test_file_must_belong_to_the_analysis_in_the_url(self):
        other = make_done_analysis(make_project(self.user, name="other"))
        response = self.client.get(reverse("file_detail", args=[other.pk, self.source.pk]))
        self.assertEqual(response.status_code, 404)
