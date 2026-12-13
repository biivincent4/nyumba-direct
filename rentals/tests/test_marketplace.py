import io
import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APITestCase

from rentals import ai
from rentals.models import Property, VisitRequest

MEDIA = tempfile.mkdtemp()


def jpeg(name="room.jpg"):
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), (200, 100, 50)).save(buf, "JPEG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


@override_settings(MEDIA_ROOT=MEDIA, RENTALS_AI_DISABLED=True, RENTALS_AI_AUTO_PUBLISH=True,
                   REST_FRAMEWORK={
                       "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
                       "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
                       "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
                       "PAGE_SIZE": 24, "DEFAULT_THROTTLE_RATES": {"anon": None, "ai": None, "ai_anon": None}})
class MarketplaceTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        call_command("seed_rbac", verbosity=0)
        self.landlord = self.register("lucy", "landlord")
        self.tenant = self.register("tom", "tenant")

    def register(self, username, account_type):
        r = self.client.post("/api/auth/register/", {
            "username": username, "email": f"{username}@ex.com", "password": "Sup3r-secret!",
            "account_type": account_type, "phone": "+254700111222"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        return r.data["access"]

    def auth(self, token):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    def create_listing(self, **extra):
        self.auth(self.landlord)
        body = {"title": "Sunny 2 bedroom apartment", "property_type": "apartment", "bedrooms": 2,
                "bathrooms": 1, "rent": "45000", "deposit": "45000", "city": "Nairobi",
                "neighborhood": "Kilimani", "address": "12 Secret Lane", "amenities": ["Parking", "wifi"],
                "description": " ".join(["Clean quiet apartment with reliable water and power."] * 5)} | extra
        r = self.client.post("/api/properties/", body, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        return r.data["id"]

    def upload(self, pid, n=3):
        r = self.client.post(f"/api/properties/{pid}/images/", {"images": [jpeg(f"r{i}.jpg") for i in range(n)]},
                             format="multipart")
        self.assertEqual(r.status_code, 201, r.data)

    def publish(self, **extra):
        pid = self.create_listing(**extra)
        self.upload(pid)
        r = self.client.post(f"/api/properties/{pid}/submit/")
        self.assertEqual(r.data["status"], "published", r.data["ai_feedback"])
        return pid

    # -- registration & roles
    def test_register_assigns_role_permissions(self):
        self.auth(self.landlord)
        me = self.client.get("/api/auth/me/").data
        self.assertIn("properties.create", me["permissions"])
        self.assertNotIn("visits.request", me["permissions"])

    def test_tenant_cannot_create_listing(self):
        self.auth(self.tenant)
        r = self.client.post("/api/properties/", {"title": "x", "rent": 1, "city": "y"}, format="json")
        self.assertEqual(r.status_code, 403)

    # -- listing lifecycle
    def test_draft_is_hidden_until_ai_approves(self):
        pid = self.create_listing()
        self.client.credentials()
        self.assertEqual(self.client.get("/api/properties/").data["count"], 0)
        self.assertEqual(self.client.get(f"/api/properties/{pid}/").status_code, 404)
        self.auth(self.landlord)
        self.upload(pid)
        r = self.client.post(f"/api/properties/{pid}/submit/")
        self.assertEqual(r.data["status"], "published")
        self.assertEqual(r.data["ai_feedback"]["engine"], "rules")
        self.client.credentials()
        listing = self.client.get("/api/properties/").data["results"][0]
        self.assertTrue(listing["cover_image"].startswith("http"))

    def test_ai_requests_changes_for_thin_listing(self):
        pid = self.create_listing(description="Nice house")
        r = self.client.post(f"/api/properties/{pid}/submit/")
        self.assertEqual(r.data["status"], "changes_requested")
        self.assertTrue(r.data["ai_feedback"]["suggestions"])

    def test_contact_details_in_description_are_flagged(self):
        pid = self.create_listing(description="Great place, call 0712 345 678 and pay deposit via mpesa " * 3)
        self.upload(pid)
        r = self.client.post(f"/api/properties/{pid}/submit/")
        self.assertNotEqual(r.data["status"], "published")
        self.assertTrue(any("contact" in f.lower() for f in r.data["ai_feedback"]["red_flags"]))

    def test_other_landlord_cannot_edit(self):
        pid = self.create_listing()
        self.auth(self.register("eve", "landlord"))
        r = self.client.patch(f"/api/properties/{pid}/", {"rent": "1"}, format="json")
        self.assertEqual(r.status_code, 404)

    def test_public_filters_and_hidden_address(self):
        self.publish()
        self.client.credentials()
        self.assertEqual(self.client.get("/api/properties/", {"max_rent": 40000}).data["count"], 0)
        self.assertEqual(self.client.get("/api/properties/", {"max_rent": 50000, "amenities": "parking"}).data["count"], 1)
        pid = self.client.get("/api/properties/").data["results"][0]["id"]
        detail = self.client.get(f"/api/properties/{pid}/").data
        self.assertIsNone(detail["address"])
        self.assertNotIn("ai_score", detail)

    def test_natural_language_search_rules(self):
        self.publish()
        self.client.credentials()
        r = self.client.post("/api/properties/search/", {"query": "2 bedroom in Kilimani under 50k with parking"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["filters"]["max_rent"], 50000)
        self.assertEqual(r.data["filters"]["min_bedrooms"], 2)
        self.assertEqual(r.data["filters"]["neighborhood"], "Kilimani")
        self.assertEqual(len(r.data["results"]), 1)

    def test_describe(self):
        self.auth(self.landlord)
        r = self.client.post("/api/properties/describe/", {"bedrooms": 3, "property_type": "house",
                                                           "city": "Nakuru", "amenities": ["garden"]}, format="json")
        self.assertIn("Nakuru", r.data["title"])

    # -- visits
    def test_visit_flow_reveals_contact_after_approval(self):
        pid = self.publish()
        self.auth(self.tenant)
        when = (timezone.now() + timedelta(days=2)).isoformat()
        r = self.client.post("/api/visits/", {"property": pid, "preferred_date": when, "message": "Hi"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        vid = r.data["id"]
        self.assertIsNone(r.data["contact"])
        dup = self.client.post("/api/visits/", {"property": pid, "preferred_date": when}, format="json")
        self.assertEqual(dup.status_code, 400)
        self.assertEqual(self.client.post(f"/api/visits/{vid}/respond/", {"action": "approve"}, format="json").status_code, 403)

        self.auth(self.landlord)
        inbox = self.client.get("/api/visits/", {"as": "landlord"}).data["results"]
        self.assertEqual(len(inbox), 1)
        r = self.client.post(f"/api/visits/{vid}/respond/", {"action": "approve", "response": "See you"}, format="json")
        self.assertEqual(r.data["status"], "approved")

        self.auth(self.tenant)
        v = self.client.get(f"/api/visits/{vid}/").data
        self.assertEqual(v["contact"]["address"], "12 Secret Lane")
        self.assertEqual(self.client.get(f"/api/properties/{pid}/").data["address"], "12 Secret Lane")

    def test_landlord_cannot_request_visit(self):
        pid = self.publish()
        when = (timezone.now() + timedelta(days=2)).isoformat()
        r = self.client.post("/api/visits/", {"property": pid, "preferred_date": when}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_past_visit_date_rejected(self):
        pid = self.publish()
        self.auth(self.tenant)
        r = self.client.post("/api/visits/", {"property": pid, "preferred_date": "2020-01-01T10:00:00Z"}, format="json")
        self.assertEqual(r.status_code, 400)

    # -- moderation & insights
    def test_operator_moderation_and_insights(self):
        pid = self.create_listing()
        Property.objects.filter(pk=pid).update(status="pending_review")
        from django.contrib.auth.models import User
        from rbac.models import Role, UserRole
        op = User.objects.create_user("op", password="pw")
        UserRole.objects.create(user=op, role=Role.objects.get(name="admin"))
        self.client.force_authenticate(op)
        self.assertEqual(len(self.client.get("/api/properties/review_queue/").data), 1)
        r = self.client.post(f"/api/properties/{pid}/moderate/", {"action": "approve"}, format="json")
        self.assertEqual(r.data["status"], "published")
        r = self.client.get("/api/insights/", {"ai": "1"})
        self.assertEqual(r.data["metrics"]["listings"]["published"], 1)
        self.assertEqual(r.data["engine"], "rules")
        self.client.force_authenticate(None)
        self.auth(self.landlord)
        self.assertEqual(self.client.get("/api/insights/").status_code, 403)


class AIClaudePathTests(APITestCase):
    """The Claude path parses structured output and falls back cleanly on failure."""

    def test_ask_returns_none_on_connection_error(self):
        import anthropic

        class Boom:
            class beta:
                class messages:
                    @staticmethod
                    def create(**kw):
                        raise anthropic.APIConnectionError(request=__import__("httpx2").Request("POST", "https://x"))
        ai._client = Boom()
        try:
            self.assertIsNone(ai._ask(ai.Description, "s", "c"))
        finally:
            ai._client = None

    def test_ask_parses_json(self):
        class Block:
            type, text = "text", '{"title": "T", "description": "D"}'

        class Resp:
            stop_reason, content = "end_turn", [Block()]

        class Fake:
            class beta:
                class messages:
                    @staticmethod
                    def create(**kw):
                        assert kw["output_config"]["format"]["type"] == "json_schema"
                        assert kw["fallbacks"] == "default"
                        return Resp()
        ai._client = Fake()
        try:
            self.assertEqual(ai._ask(ai.Description, "s", "c").title, "T")
        finally:
            ai._client = None
