from django.test import TestCase
from django.contrib.auth import get_user_model

User = get_user_model()

class AuthenticationAndBootstrapTests(TestCase):
    def test_first_user_is_granted_admin(self):
        """
        Verify First-User Admin Rule:
        The first user to register receives is_staff=True, is_superuser=True, and role='ADMIN'.
        """
        first_user = User.objects.create_user(
            username='admin_first',
            email='admin@example.com',
            password='Password123!'
        )

        self.assertTrue(first_user.is_staff)
        self.assertTrue(first_user.is_superuser)
        self.assertEqual(first_user.role, User.ROLE_ADMIN)
        self.assertTrue(first_user.is_admin())

        # Second user should NOT be superuser/admin automatically
        second_user = User.objects.create_user(
            username='regular_member',
            email='member@example.com',
            password='Password123!'
        )

        self.assertFalse(second_user.is_superuser)
        self.assertFalse(second_user.is_staff)
        self.assertEqual(second_user.role, User.ROLE_MEMBER)
        self.assertFalse(second_user.is_admin())

    def test_admin_console_access_control(self):
        """
        Verify that admin console is only accessible to users with Admin role / superuser.
        """
        admin_user = User.objects.create_user(
            username='admin_boss',
            email='boss@example.com',
            password='Password123!'
        )

        member_user = User.objects.create_user(
            username='viewer_user',
            email='viewer@example.com',
            password='Password123!',
            role=User.ROLE_VIEWER
        )

        # Login as member -> should be redirected away from admin console
        self.client.force_login(member_user)
        response = self.client.get('/admin-console/')
        self.assertEqual(response.status_code, 302)

        # Login as admin -> should access admin console
        self.client.force_login(admin_user)
        response = self.client.get('/admin-console/')
        self.assertEqual(response.status_code, 200)

    def test_signup_and_login_page_renders_successfully(self):
        """
        Verify that GET /auth/signup/ and /auth/login/ render without template syntax errors.
        """
        response = self.client.get('/auth/signup/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Create your account')

        response = self.client.get('/auth/login/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Sign In')
