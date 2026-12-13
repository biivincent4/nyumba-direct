from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.test import APITestCase

from rbac.models import Role, UserRole

User = get_user_model()


class RBACApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_rbac", verbosity=0)
        cls.admin = cls._user("alice", "admin")
        cls.manager = cls._user("mark", "manager")
        cls.viewer = cls._user("vera", "viewer")
        cls.nobody = User.objects.create_user("nobody", password="pw")

    @staticmethod
    def _user(username, role):
        u = User.objects.create_user(username, password="pw")
        UserRole.objects.create(user=u, role=Role.objects.get(name=role))
        return u

    def test_jwt_login_and_me(self):
        r = self.client.post("/api/auth/token/", {"username": "vera", "password": "pw"})
        self.assertEqual(r.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        me = self.client.get("/api/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual([r["name"] for r in me.data["roles"]], ["viewer"])
        self.assertIn("roles.view", me.data["permissions"])
        self.assertNotIn("roles.manage", me.data["permissions"])

    def test_unauthenticated_is_rejected(self):
        self.assertEqual(self.client.get("/api/roles/").status_code, 401)

    def test_check_endpoint(self):
        self.client.force_authenticate(self.viewer)
        r = self.client.get("/api/auth/check/", {"permission": "roles.manage"})
        self.assertFalse(r.data["allowed"])
        r = self.client.get("/api/auth/check/", {"permission": "roles.view"})
        self.assertTrue(r.data["allowed"])

    def test_viewer_can_list_but_not_create_roles(self):
        self.client.force_authenticate(self.viewer)
        self.assertEqual(self.client.get("/api/roles/").status_code, 200)
        r = self.client.post("/api/roles/", {"name": "x"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_user_without_roles_is_denied(self):
        self.client.force_authenticate(self.nobody)
        self.assertEqual(self.client.get("/api/roles/").status_code, 403)

    def test_admin_creates_role_and_edits_permissions(self):
        self.client.force_authenticate(self.admin)
        r = self.client.post(
            "/api/roles/", {"name": "auditor", "permissions": ["users.view"]}, format="json"
        )
        self.assertEqual(r.status_code, 201, r.data)
        rid = r.data["id"]
        r = self.client.post(f"/api/roles/{rid}/permissions/", {"permissions": ["roles.view"]}, format="json")
        self.assertEqual(sorted(r.data["permissions"]), ["roles.view", "users.view"])
        r = self.client.delete(f"/api/roles/{rid}/permissions/", {"permissions": ["users.view"]}, format="json")
        self.assertEqual(r.data["permissions"], ["roles.view"])
        self.assertEqual(self.client.delete(f"/api/roles/{rid}/").status_code, 204)

    def test_system_role_cannot_be_deleted(self):
        self.client.force_authenticate(self.admin)
        rid = Role.objects.get(name="viewer").id
        self.assertEqual(self.client.delete(f"/api/roles/{rid}/").status_code, 403)

    def test_manager_assigns_and_revokes_role(self):
        self.client.force_authenticate(self.manager)
        r = self.client.post(f"/api/users/{self.nobody.id}/roles/", {"role": "viewer"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["assigned_by"], "mark")
        r = self.client.post(f"/api/users/{self.nobody.id}/roles/", {"role": "viewer"}, format="json")
        self.assertEqual(r.status_code, 200)  # idempotent
        rid = Role.objects.get(name="viewer").id
        r = self.client.delete(f"/api/users/{self.nobody.id}/roles/{rid}/")
        self.assertEqual(r.status_code, 204)
        self.assertFalse(UserRole.objects.filter(user=self.nobody).exists())

    def test_manager_cannot_escalate_to_admin(self):
        self.client.force_authenticate(self.manager)
        r = self.client.post(f"/api/users/{self.nobody.id}/roles/", {"role": "admin"}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertIn("roles.manage", str(r.data))

    def test_viewer_cannot_assign_roles(self):
        self.client.force_authenticate(self.viewer)
        r = self.client.post(f"/api/users/{self.nobody.id}/roles/", {"role": "viewer"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_list_users_with_roles(self):
        self.client.force_authenticate(self.viewer)
        r = self.client.get("/api/users/")
        self.assertEqual(r.status_code, 200)
        by_name = {u["username"]: [x["name"] for x in u["roles"]] for u in r.data["results"]}
        self.assertEqual(by_name["alice"], ["admin"])
        self.assertEqual(by_name["nobody"], [])

    def test_superuser_bypasses_checks(self):
        su = User.objects.create_superuser("root", password="pw")
        self.client.force_authenticate(su)
        r = self.client.post("/api/permissions/", {"codename": "reports.export", "name": "Export"}, format="json")
        self.assertEqual(r.status_code, 201)
