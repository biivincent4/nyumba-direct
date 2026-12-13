from collections import Counter
from decimal import Decimal, InvalidOperation
from statistics import median

from django.conf import settings
from datetime import timedelta

from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from rbac.models import UserRole
from rbac.permissions import HasRBACPermission
from rbac.serializers import MeSerializer
from rbac.services import has_permission

from . import ai
from .models import Property, PropertyImage, SearchLog, VisitRequest
from .serializers import (
    ModerationSerializer,
    PropertyCardSerializer,
    PropertyImageSerializer,
    PropertySerializer,
    RegisterSerializer,
    VisitRequestSerializer,
    VisitResponseSerializer,
)

MAX_IMAGES_PER_PROPERTY = 12
TRUE = {"1", "true", "yes"}


class AIThrottle(UserRateThrottle):
    scope = "ai"


class AnonAIThrottle(AnonRateThrottle):
    scope = "ai_anon"


# ---------------------------------------------------------------- auth
class RegisterView(APIView):
    """POST /api/auth/register/ -> creates a tenant or landlord and returns JWTs."""

    permission_classes = [AllowAny]
    throttle_classes = [AnonRateThrottle]

    def post(self, request):
        s = RegisterSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = s.save()
        refresh = RefreshToken.for_user(user)
        return Response(
            {"user": MeSerializer(user).data, "access": str(refresh.access_token), "refresh": str(refresh)},
            status=status.HTTP_201_CREATED,
        )


# ---------------------------------------------------------------- helpers
def _dec(value, field):
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValidationError({field: "Must be a number."})


def apply_filters(qs, f: dict):
    if f.get("city"):
        qs = qs.filter(city__iexact=f["city"].strip())
    if f.get("neighborhood"):
        qs = qs.filter(neighborhood__icontains=f["neighborhood"].strip())
    if f.get("property_type"):
        qs = qs.filter(property_type=f["property_type"])
    if f.get("min_bedrooms") not in (None, ""):
        qs = qs.filter(bedrooms__gte=int(f["min_bedrooms"]))
    if f.get("min_rent") not in (None, ""):
        qs = qs.filter(rent__gte=_dec(f["min_rent"], "min_rent"))
    if f.get("max_rent") not in (None, ""):
        qs = qs.filter(rent__lte=_dec(f["max_rent"], "max_rent"))
    if f.get("furnished") is not None and f.get("furnished") != "":
        qs = qs.filter(furnished=str(f["furnished"]).lower() in TRUE)
    if f.get("pets_allowed") is not None and f.get("pets_allowed") != "":
        qs = qs.filter(pets_allowed=str(f["pets_allowed"]).lower() in TRUE)
    for amenity in f.get("amenities") or []:
        qs = qs.filter(Q(amenities__icontains=f'"{amenity.lower()}"') | Q(description__icontains=amenity))
    for word in f.get("keywords") or []:
        qs = qs.filter(Q(title__icontains=word) | Q(description__icontains=word) | Q(neighborhood__icontains=word))
    return qs


def area_median_rent(prop):
    rents = list(
        Property.objects.filter(status=Property.Status.PUBLISHED, city__iexact=prop.city, bedrooms=prop.bedrooms)
        .exclude(pk=prop.pk).values_list("rent", flat=True)
    )
    return Decimal(median(rents)) if len(rents) >= 3 else None


def run_review(prop):
    """AI screens the listing and decides where it goes next."""
    review, engine = ai.review_listing(prop, area_median_rent(prop))
    prop.ai_score = review.score
    prop.ai_verdict = review.verdict
    prop.ai_feedback = {**review.model_dump(), "engine": engine}
    prop.ai_reviewed_at = timezone.now()
    if review.verdict == "approve":
        prop.status = Property.Status.PUBLISHED if settings.RENTALS_AI_AUTO_PUBLISH else Property.Status.PENDING_REVIEW
    elif review.verdict == "needs_changes":
        prop.status = Property.Status.CHANGES_REQUESTED
    else:
        # Possible scam: a human moderator makes the final call.
        prop.status = Property.Status.PENDING_REVIEW
    prop.save()
    return prop


# ---------------------------------------------------------------- properties
class PropertyViewSet(viewsets.ModelViewSet):
    serializer_class = PropertySerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    rbac_permissions = {
        "create": "properties.create",
        "update": "properties.create",
        "partial_update": "properties.create",
        "destroy": "properties.create",
        "mine": "properties.create",
        "images": "properties.create",
        "delete_image": "properties.create",
        "submit": "properties.create",
        "mark_rented": "properties.create",
        "describe": "properties.create",
        "review_queue": "properties.moderate",
        "moderate": "properties.moderate",
    }
    PUBLIC_ACTIONS = {"list", "retrieve", "search", "places"}
    OWNER_ACTIONS = {"update", "partial_update", "destroy", "images", "delete_image", "submit", "mark_rented"}

    def get_permissions(self):
        if self.action in self.PUBLIC_ACTIONS:
            return [AllowAny()]
        return [HasRBACPermission()]

    def get_throttles(self):
        if self.action in {"search", "describe"}:
            return [AIThrottle(), AnonAIThrottle()]
        return super().get_throttles()

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["moderator"] = has_permission(self.request.user, "properties.moderate")
        return ctx

    def get_queryset(self):
        qs = Property.objects.select_related("landlord").prefetch_related("images")
        user = self.request.user
        if self.action == "list":
            return apply_filters(qs.filter(status=Property.Status.PUBLISHED), self.request.query_params.dict() | {
                "amenities": [a for a in self.request.query_params.get("amenities", "").split(",") if a],
                "keywords": [w for w in self.request.query_params.get("q", "").split() if w],
            })
        if self.action in ("retrieve",) and not has_permission(user, "properties.moderate"):
            visible = Q(status__in=[Property.Status.PUBLISHED, Property.Status.RENTED])
            if user.is_authenticated:
                visible |= Q(landlord=user)
            return qs.filter(visible)
        if self.action in self.OWNER_ACTIONS:
            return qs.filter(landlord=user) if not user.is_superuser else qs
        return qs

    def get_serializer_class(self):
        return PropertyCardSerializer if self.action in ("list", "mine", "review_queue") else PropertySerializer

    def perform_create(self, serializer):
        serializer.save(landlord=self.request.user, status=Property.Status.DRAFT)

    def perform_update(self, serializer):
        prop = serializer.save()
        if prop.status == Property.Status.PUBLISHED:
            run_review(prop)  # edits to a live listing are re-screened

    @action(detail=False, methods=["get"])
    def mine(self, request):
        qs = Property.objects.filter(landlord=request.user).prefetch_related("images").annotate(
            pending_visits=Count("visit_requests", filter=Q(visit_requests__status="pending")))
        data = PropertyCardSerializer(qs, many=True, context={"request": request}).data
        for row, prop in zip(data, qs):
            row["pending_visits"] = prop.pending_visits
            row["ai_score"] = prop.ai_score
            row["ai_verdict"] = prop.ai_verdict
        return Response(data)

    @action(detail=True, methods=["post"])
    def images(self, request, pk=None):
        """Multipart upload; field name `images` (repeatable), optional `caption`."""
        prop = self.get_object()
        files = request.FILES.getlist("images") or request.FILES.getlist("image")
        if not files:
            raise ValidationError({"images": "Attach at least one image."})
        if prop.images.count() + len(files) > MAX_IMAGES_PER_PROPERTY:
            raise ValidationError({"images": f"A property can have at most {MAX_IMAGES_PER_PROPERTY} photos."})
        start = prop.images.count()
        created = []
        for i, f in enumerate(files):
            s = PropertyImageSerializer(data={"image": f, "caption": request.data.get("caption", ""), "order": start + i})
            s.is_valid(raise_exception=True)
            created.append(s.save(property=prop))
        return Response(PropertyImageSerializer(created, many=True, context={"request": request}).data,
                        status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], url_path=r"images/(?P<image_id>\d+)")
    def delete_image(self, request, pk=None, image_id=None):
        prop = self.get_object()
        img = get_object_or_404(PropertyImage, pk=image_id, property=prop)
        img.image.delete(save=False)
        img.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        """Send the listing for AI screening; it is published, sent back with fixes, or held for a moderator."""
        prop = self.get_object()
        if prop.status == Property.Status.RENTED:
            raise ValidationError("Mark the property as available before resubmitting.")
        run_review(prop)
        return Response(PropertySerializer(prop, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def mark_rented(self, request, pk=None):
        prop = self.get_object()
        rented = request.data.get("rented", True) in (True, "true", "1", 1)
        if rented:
            prop.status = Property.Status.RENTED
        elif prop.status == Property.Status.RENTED:
            prop.status = Property.Status.PUBLISHED
        prop.save(update_fields=["status", "updated_at"])
        return Response(PropertySerializer(prop, context=self.get_serializer_context()).data)

    @action(detail=False, methods=["post"])
    def describe(self, request):
        """AI drafts a title and description from the landlord's facts."""
        result, engine = ai.write_description(dict(request.data))
        return Response({**result.model_dump(), "engine": engine})

    @action(detail=False, methods=["post"])
    def search(self, request):
        """Natural-language search: {"query": "2 bedroom in Kilimani under 50k with parking"}"""
        query = str(request.data.get("query", "")).strip()[:300]
        if not query:
            raise ValidationError({"query": "Describe the house you are looking for."})
        places = sorted({p for row in Property.objects.filter(status=Property.Status.PUBLISHED)
                         .values_list("city", "neighborhood") for p in row if p})
        filters, engine = ai.parse_search(query, places)
        f = filters.model_dump()
        base = Property.objects.filter(status=Property.Status.PUBLISHED).prefetch_related("images")
        qs = apply_filters(base, f)
        relaxed = False
        if not qs.exists() and (f["amenities"] or f["keywords"]):
            qs = apply_filters(base, f | {"amenities": [], "keywords": []})  # loosen soft preferences
            relaxed = True
        results = list(qs[:50])
        SearchLog.objects.create(query=query, filters=f, results_count=len(results))
        return Response({
            "filters": f, "engine": engine, "relaxed": relaxed,
            "results": PropertyCardSerializer(results, many=True, context={"request": request}).data,
        })

    @action(detail=False, methods=["get"])
    def places(self, request):
        rows = (Property.objects.filter(status=Property.Status.PUBLISHED)
                .values("city", "neighborhood").annotate(n=Count("id")).order_by("city", "neighborhood"))
        return Response(list(rows))

    @action(detail=False, methods=["get"])
    def review_queue(self, request):
        qs = Property.objects.filter(status=Property.Status.PENDING_REVIEW).select_related("landlord").prefetch_related("images")
        return Response(PropertySerializer(qs, many=True, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def moderate(self, request, pk=None):
        prop = get_object_or_404(Property, pk=pk)
        s = ModerationSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        prop.status = {
            "approve": Property.Status.PUBLISHED,
            "reject": Property.Status.REJECTED,
            "request_changes": Property.Status.CHANGES_REQUESTED,
        }[s.validated_data["action"]]
        prop.moderator_note = s.validated_data.get("note", "")
        prop.save(update_fields=["status", "moderator_note", "updated_at"])
        return Response(PropertySerializer(prop, context=self.get_serializer_context()).data)


# ---------------------------------------------------------------- visits
class VisitRequestViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                          viewsets.GenericViewSet):
    """
    Tenants: list ?as=tenant (default), create, cancel.
    Landlords: list ?as=landlord, respond (approve/decline), complete.
    """

    serializer_class = VisitRequestSerializer
    permission_classes = [HasRBACPermission]
    rbac_permissions = {
        "list": [], "retrieve": [],
        "create": "visits.request", "cancel": "visits.request",
        "respond": "visits.manage", "complete": "visits.manage",
    }

    def get_queryset(self):
        user = self.request.user
        qs = VisitRequest.objects.select_related("property__landlord__profile", "tenant__profile")
        if self.action == "list":
            role = self.request.query_params.get("as", "tenant")
            qs = qs.filter(property__landlord=user) if role == "landlord" else qs.filter(tenant=user)
            if s := self.request.query_params.get("status"):
                qs = qs.filter(status=s)
            return qs
        return qs.filter(Q(tenant=user) | Q(property__landlord=user))

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.user)

    @action(detail=True, methods=["post"])
    def respond(self, request, pk=None):
        visit = self.get_object()
        if visit.property.landlord_id != request.user.id:
            raise PermissionDenied("Only the landlord can respond to this request.")
        if visit.status != VisitRequest.Status.PENDING:
            raise ValidationError("Only pending requests can be answered.")
        s = VisitResponseSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        if d["action"] == "approve":
            when = d.get("scheduled_for") or visit.preferred_date
            if when <= timezone.now():
                raise ValidationError({"scheduled_for": "The visit time must be in the future."})
            visit.status, visit.scheduled_for = VisitRequest.Status.APPROVED, when
        else:
            visit.status = VisitRequest.Status.DECLINED
        visit.landlord_response = d.get("response", "")
        visit.save()
        return Response(self.get_serializer(visit).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        visit = self.get_object()
        if visit.tenant_id != request.user.id:
            raise PermissionDenied("Only the tenant can cancel this request.")
        if visit.status not in VisitRequest.ACTIVE:
            raise ValidationError("This request can no longer be cancelled.")
        visit.status = VisitRequest.Status.CANCELLED
        visit.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(visit).data)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        visit = self.get_object()
        if visit.property.landlord_id != request.user.id or visit.status != VisitRequest.Status.APPROVED:
            raise ValidationError("Only approved visits to your property can be completed.")
        visit.status = VisitRequest.Status.COMPLETED
        visit.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(visit).data)


# ---------------------------------------------------------------- insights
def platform_metrics():
    by_status = dict(Property.objects.values_list("status").annotate(n=Count("id")))
    visits = dict(VisitRequest.objects.values_list("status").annotate(n=Count("id")))
    answered = visits.get("approved", 0) + visits.get("completed", 0) + visits.get("declined", 0)
    approved = visits.get("approved", 0) + visits.get("completed", 0)
    since = timezone.now() - timedelta(days=30)
    logs = SearchLog.objects.filter(created_at__gte=since)
    places = Counter(p for f in logs.values_list("filters", flat=True)
                     for p in [f.get("neighborhood"), f.get("city")] if p)
    zero = logs.filter(results_count=0)
    avg_rent = {r["city"]: round(float(r["avg"]), 0) for r in
                Property.objects.filter(status="published").values("city").annotate(avg=Avg("rent"))}
    return {
        "listings": {
            "total": sum(by_status.values()), "published": by_status.get("published", 0),
            "pending_review": by_status.get("pending_review", 0),
            "awaiting_landlord_fixes": by_status.get("changes_requested", 0),
            "rejected": by_status.get("rejected", 0), "rented": by_status.get("rented", 0),
            "drafts": by_status.get("draft", 0),
        },
        "visits": {
            "total": sum(visits.values()), "pending": visits.get("pending", 0), "by_status": visits,
            "approval_rate": round(100 * approved / answered) if answered else 0,
        },
        "users": {
            "landlords": UserRole.objects.filter(role__name="landlord").count(),
            "tenants": UserRole.objects.filter(role__name="tenant").count(),
        },
        "searches_last_30_days": logs.count(),
        "searches_with_no_results": zero.count(),
        "unmet_search_examples": list(zero.order_by("-created_at").values_list("query", flat=True)[:10]),
        "top_searched_places": [p for p, _ in places.most_common(5)],
        "average_rent_by_city": avg_rent,
    }


class InsightsView(APIView):
    permission_classes = [HasRBACPermission]
    rbac_permissions = {"get": "analytics.view"}

    def get(self, request):
        metrics = platform_metrics()
        if request.query_params.get("ai") in TRUE:
            insights, engine = ai.business_insights(metrics)
            return Response({"metrics": metrics, "insights": insights.model_dump(), "engine": engine})
        return Response({"metrics": metrics})
