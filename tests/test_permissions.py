"""Cross-user access matrix: nobody can read or change another user's projects or analyses.

Foreign objects return 404 (not 403) so their existence is not revealed.
"""

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.predictions.models import Analysis, SourceFile

from .helpers import make_done_analysis, make_project, make_user


class CrossUserAccessTests(TestCase):
    def setUp(self):
        self.owner = make_user("owner")
        self.intruder = make_user("intruder")
        self.project = make_project(self.owner, name="private")
        self.analysis = make_done_analysis(self.project)
        self.source = SourceFile.objects.filter(analysis=self.analysis).first()
        self.client.force_login(self.intruder)

    def test_web_pages_of_another_users_data_are_not_found(self):
        urls = [
            reverse("project_detail", args=[self.project.pk]),
            reverse("project_update", args=[self.project.pk]),
            reverse("project_delete", args=[self.project.pk]),
            reverse("analysis_detail", args=[self.analysis.pk]),
            reverse("file_detail", args=[self.analysis.pk, self.source.pk]),
            reverse("analysis_export", args=[self.analysis.pk, "csv"]),
            reverse("analysis_export", args=[self.analysis.pk, "pdf"]),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_another_users_project_cannot_be_analysed_or_changed(self):
        before = Analysis.objects.count()
        self.assertEqual(
            self.client.post(reverse("project_analyze", args=[self.project.pk])).status_code, 404
        )
        self.assertEqual(
            self.client.post(
                reverse("project_update", args=[self.project.pk]),
                {"name": "hijacked", "repository_url": "https://github.com/x/y", "description": ""},
            ).status_code,
            404,
        )
        self.assertEqual(self.client.post(reverse("project_delete", args=[self.project.pk])).status_code, 404)
        self.project.refresh_from_db()
        self.assertEqual(self.project.name, "private")
        self.assertEqual(Analysis.objects.count(), before)

    def test_project_list_and_dashboard_do_not_leak_other_users_data(self):
        response = self.client.get(reverse("project_list"))
        self.assertNotContains(response, "private")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.context["total_projects"], 0)
        self.assertEqual(response.context["total_files"], 0)

    def test_api_hides_other_users_data(self):
        api = APIClient()
        api.force_authenticate(self.intruder)
        self.assertEqual(api.get(reverse("api-analysis-detail", args=[self.analysis.pk])).status_code, 404)
        self.assertEqual(
            api.get(reverse("api-analysis-predictions", args=[self.analysis.pk])).status_code, 404
        )
        self.assertEqual(api.get(reverse("api-projects")).json(), [])
        response = api.post(reverse("api-analyses"), {"project": self.project.pk}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_owner_still_has_access(self):
        self.client.force_login(self.owner)
        self.assertEqual(
            self.client.get(reverse("analysis_detail", args=[self.analysis.pk])).status_code, 200
        )
        self.assertEqual(
            self.client.get(reverse("file_detail", args=[self.analysis.pk, self.source.pk])).status_code, 200
        )
