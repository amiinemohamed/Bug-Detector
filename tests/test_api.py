from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from apps.predictions.models import Analysis

from .helpers import make_done_analysis, make_project, make_user


class ApiTestCase(TestCase):
    def setUp(self):
        self.user = make_user("api-user")
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.project = make_project(self.user, name="api-project")


class AuthenticationTests(TestCase):
    def test_anonymous_requests_are_rejected(self):
        client = APIClient()
        for name in ("api-projects", "api-analyses"):
            with self.subTest(endpoint=name):
                response = client.get(reverse(name))
                self.assertEqual(response.status_code, 401)
                self.assertIn("Token", response["WWW-Authenticate"])

    def test_token_authentication_works(self):
        user = make_user("token-user")
        token = Token.objects.create(user=user)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        response = client.get(reverse("api-projects"))
        self.assertEqual(response.status_code, 200)

    def test_invalid_token_is_rejected(self):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Token not-a-real-token")
        self.assertEqual(client.get(reverse("api-projects")).status_code, 401)


class ProjectsApiTests(ApiTestCase):
    def test_lists_only_the_users_projects(self):
        make_project(make_user("someone-else"), name="hidden")
        response = self.client.get(reverse("api-projects"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual([p["name"] for p in response.json()], ["api-project"])


class CreateAnalysisApiTests(ApiTestCase):
    def test_post_creates_an_analysis_and_returns_202(self):
        response = self.client.post(reverse("api-analyses"), {"project": self.project.pk}, format="json")
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["project"], self.project.pk)
        self.assertEqual(Analysis.objects.filter(project=self.project).count(), 1)

    def test_post_for_active_project_returns_409_without_duplicating(self):
        self.client.post(reverse("api-analyses"), {"project": self.project.pk}, format="json")
        response = self.client.post(reverse("api-analyses"), {"project": self.project.pk}, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertIn("already pending or running", response.json()["detail"])
        self.assertEqual(Analysis.objects.count(), 1)

    def test_other_users_project_is_rejected_as_invalid(self):
        foreign = make_project(make_user("bob"), name="bobs")
        response = self.client.post(reverse("api-analyses"), {"project": foreign.pk}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("project", response.json())
        self.assertFalse(Analysis.objects.filter(project=foreign).exists())

    def test_missing_project_is_a_validation_error(self):
        response = self.client.post(reverse("api-analyses"), {}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_non_numeric_project_is_a_validation_error(self):
        response = self.client.post(reverse("api-analyses"), {"project": "abc"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_list_returns_only_own_analyses(self):
        make_done_analysis(self.project)
        make_done_analysis(make_project(make_user("eve"), name="eve"))
        response = self.client.get(reverse("api-analyses"))
        self.assertEqual(len(response.json()), 1)


class AnalysisDetailApiTests(ApiTestCase):
    def test_returns_analysis_status_and_counts(self):
        analysis = make_done_analysis(self.project)
        response = self.client.get(reverse("api-analysis-detail", args=[analysis.pk]))
        body = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["status"], "done")
        self.assertEqual((body["n_commits"], body["n_files"]), (1234, 2))

    def test_other_users_analysis_is_not_found(self):
        analysis = make_done_analysis(make_project(make_user("eve"), name="eve"))
        response = self.client.get(reverse("api-analysis-detail", args=[analysis.pk]))
        self.assertEqual(response.status_code, 404)

    def test_unknown_analysis_is_not_found(self):
        response = self.client.get(reverse("api-analysis-detail", args=[424242]))
        self.assertEqual(response.status_code, 404)


class AnalysisPredictionsApiTests(ApiTestCase):
    def test_returns_predictions_with_metrics_most_dangerous_first(self):
        analysis = make_done_analysis(self.project)
        response = self.client.get(reverse("api-analysis-predictions", args=[analysis.pk]))
        body = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["path"] for row in body], ["flask/app.py", "src/utils/parser.py"])
        self.assertEqual(body[0]["level"], "ELEVE")
        self.assertEqual(body[0]["metrics"]["loc"], 1500)
        self.assertEqual(body[0]["explanation"][0], ["n_commits", 0.21])

    def test_other_users_predictions_are_not_found(self):
        analysis = make_done_analysis(make_project(make_user("eve"), name="eve"))
        other = APIClient()
        other.force_authenticate(User.objects.get(username="api-user"))
        response = other.get(reverse("api-analysis-predictions", args=[analysis.pk]))
        self.assertEqual(response.status_code, 404)
