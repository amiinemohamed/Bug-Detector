from django.test import TestCase
from django.urls import reverse

from apps.predictions.models import Analysis
from apps.projects.models import Project

from .helpers import make_done_analysis, make_project, make_user

PROJECT_DATA = {"name": "web-app", "repository_url": "https://github.com/org/web-app", "description": "Shop"}


class ProjectCrudTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)

    def test_create_project_assigns_owner_and_queues_analysis(self):
        response = self.client.post(reverse("project_create"), PROJECT_DATA)
        project = Project.objects.get(name="web-app")
        self.assertRedirects(response, project.get_absolute_url())
        self.assertEqual(project.owner, self.user)
        self.assertEqual(project.analyses.count(), 1)

    def test_create_rejects_a_non_http_url(self):
        response = self.client.post(
            reverse("project_create"), {**PROJECT_DATA, "repository_url": "file:///etc"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Project.objects.exists())

    def test_duplicate_name_for_same_owner_is_rejected(self):
        make_project(self.user, name="web-app")
        response = self.client.post(reverse("project_create"), PROJECT_DATA)
        self.assertEqual(response.status_code, 200)
        self.assertIn("name", response.context["form"].errors)
        self.assertEqual(Project.objects.filter(name="web-app").count(), 1)

    def test_same_name_is_fine_for_another_user(self):
        make_project(make_user("bob"), name="web-app")
        self.client.post(reverse("project_create"), PROJECT_DATA)
        self.assertEqual(Project.objects.filter(name="web-app").count(), 2)

    def test_project_list_shows_only_own_projects(self):
        make_project(self.user, name="mine")
        make_project(make_user("bob"), name="theirs")
        response = self.client.get(reverse("project_list"))
        names = [p.name for p in response.context["projects"]]
        self.assertEqual(names, ["mine"])

    def test_update_changes_the_project(self):
        project = make_project(self.user)
        response = self.client.post(
            reverse("project_update", args=[project.pk]),
            {**PROJECT_DATA, "name": "renamed"},
        )
        self.assertRedirects(response, project.get_absolute_url())
        project.refresh_from_db()
        self.assertEqual(project.name, "renamed")

    def test_delete_requires_confirmation_post(self):
        project = make_project(self.user)
        self.assertEqual(self.client.get(reverse("project_delete", args=[project.pk])).status_code, 200)
        self.assertTrue(Project.objects.filter(pk=project.pk).exists())
        self.client.post(reverse("project_delete", args=[project.pk]))
        self.assertFalse(Project.objects.filter(pk=project.pk).exists())

    def test_deleting_a_project_removes_its_analyses(self):
        project = make_project(self.user)
        make_done_analysis(project)
        self.client.post(reverse("project_delete", args=[project.pk]))
        self.assertFalse(Analysis.objects.exists())

    def test_project_detail_lists_analyses(self):
        project = make_project(self.user)
        make_done_analysis(project)
        response = self.client.get(project.get_absolute_url())
        self.assertEqual(len(response.context["analyses"]), 1)


class AnalyzeProjectTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)
        self.project = make_project(self.user)

    def test_run_analysis_creates_one_analysis(self):
        self.client.post(reverse("project_analyze", args=[self.project.pk]))
        self.assertEqual(self.project.analyses.count(), 1)

    def test_run_analysis_does_not_duplicate_an_active_one(self):
        self.client.post(reverse("project_analyze", args=[self.project.pk]))
        response = self.client.post(reverse("project_analyze", args=[self.project.pk]), follow=True)
        self.assertEqual(self.project.analyses.count(), 1)
        self.assertContains(response, "already in progress")

    def test_analyze_requires_post(self):
        response = self.client.get(reverse("project_analyze", args=[self.project.pk]))
        self.assertEqual(response.status_code, 405)
