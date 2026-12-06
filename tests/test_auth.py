from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .helpers import PASSWORD, make_user


class RegistrationTests(TestCase):
    def test_register_creates_user_and_logs_in(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "newbie",
                "email": "newbie@example.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )
        self.assertRedirects(response, reverse("dashboard"))
        user = User.objects.get(username="newbie")
        self.assertEqual(user.email, "newbie@example.com")
        self.assertIn("_auth_user_id", self.client.session)

    def test_weak_password_is_rejected(self):
        response = self.client.post(
            reverse("register"),
            {"username": "weak", "email": "weak@example.com", "password1": "123", "password2": "123"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="weak").exists())
        self.assertTrue(response.context["form"].errors.get("password2"))

    def test_email_is_required(self):
        response = self.client.post(
            reverse("register"),
            {"username": "noemail", "email": "", "password1": PASSWORD, "password2": PASSWORD},
        )
        self.assertIn("email", response.context["form"].errors)

    def test_authenticated_user_is_redirected_away_from_register(self):
        self.client.force_login(make_user())
        response = self.client.get(reverse("register"))
        self.assertRedirects(response, reverse("dashboard"))


class LoginLogoutTests(TestCase):
    def test_login_with_valid_credentials(self):
        make_user("alice")
        response = self.client.post(reverse("login"), {"username": "alice", "password": PASSWORD})
        self.assertRedirects(response, reverse("dashboard"))

    def test_login_with_wrong_password_fails(self):
        make_user("alice")
        response = self.client.post(reverse("login"), {"username": "alice", "password": "wrong-guess"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_requires_post(self):
        self.client.force_login(make_user())
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertIn("_auth_user_id", self.client.session)

    def test_logout_ends_the_session(self):
        self.client.force_login(make_user())
        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("landing"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_protected_pages_redirect_anonymous_users_to_login(self):
        for name in ("dashboard", "project_list", "project_create", "analysis_list", "profile"):
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertRedirects(response, f"{reverse('login')}?next={reverse(name)}")


class ProfileTests(TestCase):
    def test_profile_update_changes_name_and_email(self):
        user = make_user()
        self.client.force_login(user)
        response = self.client.post(
            reverse("profile"), {"first_name": "Ada", "last_name": "L", "email": "ada@example.com"}
        )
        self.assertRedirects(response, reverse("profile"))
        user.refresh_from_db()
        self.assertEqual((user.first_name, user.email), ("Ada", "ada@example.com"))

    def test_profile_shows_project_count(self):
        user = make_user()
        self.client.force_login(user)
        response = self.client.get(reverse("profile"))
        self.assertEqual(response.context["project_count"], 0)

    def test_password_change(self):
        user = make_user()
        self.client.force_login(user)
        response = self.client.post(
            reverse("password_change"),
            {
                "old_password": PASSWORD,
                "new_password1": "Another-pass-456",
                "new_password2": "Another-pass-456",
            },
        )
        self.assertRedirects(response, reverse("profile"))
        user.refresh_from_db()
        self.assertTrue(user.check_password("Another-pass-456"))
