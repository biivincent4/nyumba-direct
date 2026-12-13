from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from rbac.models import Role, UserRole

from .models import Profile, Property, PropertyImage, VisitRequest

User = get_user_model()
MAX_IMAGE_BYTES = 5 * 1024 * 1024


class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=30, required=False, allow_blank=True)
    account_type = serializers.ChoiceField(choices=["tenant", "landlord"])

    def validate_username(self, v):
        if User.objects.filter(username__iexact=v).exists():
            raise serializers.ValidationError("This username is taken.")
        return v

    def validate_email(self, v):
        if User.objects.filter(email__iexact=v).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return v

    def validate(self, attrs):
        validate_password(attrs["password"], User(username=attrs["username"], email=attrs["email"]))
        return attrs

    @transaction.atomic
    def create(self, data):
        user = User.objects.create_user(
            username=data["username"], email=data["email"], password=data["password"],
            first_name=data.get("first_name", ""), last_name=data.get("last_name", ""),
        )
        Profile.objects.create(user=user, phone=data.get("phone", ""))
        role, _ = Role.objects.get_or_create(name=data["account_type"], defaults={"is_system": True})
        UserRole.objects.create(user=user, role=role)
        return user


class LandlordSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "name"]

    def get_name(self, obj):
        return obj.get_full_name() or obj.username


class PropertyImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = PropertyImage
        fields = ["id", "image", "caption", "order"]

    def validate_image(self, f):
        if f.size > MAX_IMAGE_BYTES:
            raise serializers.ValidationError("Images must be 5 MB or smaller.")
        return f


class PropertySerializer(serializers.ModelSerializer):
    images = PropertyImageSerializer(many=True, read_only=True)
    landlord = LandlordSerializer(read_only=True)
    is_owner = serializers.SerializerMethodField()

    class Meta:
        model = Property
        fields = [
            "id", "title", "description", "property_type", "bedrooms", "bathrooms", "size_sqm",
            "rent", "deposit", "city", "neighborhood", "address", "amenities", "furnished",
            "pets_allowed", "available_from", "status", "images", "landlord", "is_owner",
            "ai_score", "ai_verdict", "ai_feedback", "ai_reviewed_at", "moderator_note",
            "created_at", "updated_at",
        ]
        read_only_fields = ["status", "ai_score", "ai_verdict", "ai_feedback", "ai_reviewed_at",
                            "moderator_note", "created_at", "updated_at"]

    def get_is_owner(self, obj):
        user = self.context.get("request").user if self.context.get("request") else None
        return bool(user and user.is_authenticated and obj.landlord_id == user.id)

    def validate_amenities(self, v):
        if not isinstance(v, list) or not all(isinstance(a, str) for a in v):
            raise serializers.ValidationError("Amenities must be a list of strings.")
        return [a.strip().lower() for a in v if a.strip()][:30]

    def to_representation(self, obj):
        data = super().to_representation(obj)
        request = self.context.get("request")
        user = request.user if request else None
        is_owner = data["is_owner"]
        is_staff_view = self.context.get("moderator", False)
        if not (is_owner or is_staff_view):
            # Moderation internals are for the landlord and moderators only.
            for f in ["ai_score", "ai_verdict", "ai_feedback", "ai_reviewed_at", "moderator_note"]:
                data.pop(f, None)
            # The exact address is revealed only after an approved visit.
            has_visit = bool(user and user.is_authenticated and obj.visit_requests.filter(
                tenant=user, status=VisitRequest.Status.APPROVED).exists())
            if not has_visit:
                data["address"] = None
        return data


class PropertyCardSerializer(serializers.ModelSerializer):
    """Compact form for search result lists."""

    cover_image = serializers.SerializerMethodField()
    photo_count = serializers.IntegerField(source="images.count", read_only=True)

    class Meta:
        model = Property
        fields = ["id", "title", "property_type", "bedrooms", "bathrooms", "rent", "city",
                  "neighborhood", "furnished", "amenities", "status", "cover_image", "photo_count",
                  "available_from"]

    def get_cover_image(self, obj):
        first = obj.images.all()[:1]
        if not first:
            return None
        request = self.context.get("request")
        url = first[0].image.url
        return request.build_absolute_uri(url) if request else url


class VisitRequestSerializer(serializers.ModelSerializer):
    property_title = serializers.CharField(source="property.title", read_only=True)
    property_city = serializers.CharField(source="property.city", read_only=True)
    tenant_name = serializers.SerializerMethodField()
    contact = serializers.SerializerMethodField()

    class Meta:
        model = VisitRequest
        fields = ["id", "property", "property_title", "property_city", "tenant_name", "preferred_date",
                  "alternative_date", "message", "status", "scheduled_for", "landlord_response",
                  "contact", "created_at"]
        read_only_fields = ["status", "scheduled_for", "landlord_response", "created_at"]

    def get_tenant_name(self, obj):
        return obj.tenant.get_full_name() or obj.tenant.username

    def get_contact(self, obj):
        """Once approved, each side sees the other's contact details and the address."""
        if obj.status != VisitRequest.Status.APPROVED:
            return None
        user = self.context["request"].user
        other = obj.property.landlord if user.id == obj.tenant_id else obj.tenant
        phone = getattr(getattr(other, "profile", None), "phone", "")
        return {"name": other.get_full_name() or other.username, "phone": phone, "email": other.email,
                "address": obj.property.address}

    def validate_property(self, prop):
        if prop.status != Property.Status.PUBLISHED:
            raise serializers.ValidationError("This property is not available for visits.")
        return prop

    def validate(self, attrs):
        now = timezone.now()
        if attrs["preferred_date"] <= now:
            raise serializers.ValidationError({"preferred_date": "Pick a date in the future."})
        alt = attrs.get("alternative_date")
        if alt and alt <= now:
            raise serializers.ValidationError({"alternative_date": "Pick a date in the future."})
        user = self.context["request"].user
        if attrs["property"].landlord_id == user.id:
            raise serializers.ValidationError("You cannot request a visit to your own property.")
        if VisitRequest.objects.filter(property=attrs["property"], tenant=user,
                                       status__in=VisitRequest.ACTIVE).exists():
            raise serializers.ValidationError("You already have an active visit request for this property.")
        return attrs


class VisitResponseSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["approve", "decline"])
    scheduled_for = serializers.DateTimeField(required=False)
    response = serializers.CharField(required=False, allow_blank=True, max_length=1000)


class ModerationSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["approve", "reject", "request_changes"])
    note = serializers.CharField(required=False, allow_blank=True, max_length=1000)
