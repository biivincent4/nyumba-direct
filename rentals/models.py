from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    phone = models.CharField(max_length=30, blank=True)

    def __str__(self):
        return f"Profile({self.user})"


class Property(models.Model):
    class Type(models.TextChoices):
        APARTMENT = "apartment", "Apartment"
        HOUSE = "house", "House"
        BEDSITTER = "bedsitter", "Bedsitter"
        STUDIO = "studio", "Studio"
        TOWNHOUSE = "townhouse", "Townhouse"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING_REVIEW = "pending_review", "Pending review"
        CHANGES_REQUESTED = "changes_requested", "Changes requested"
        PUBLISHED = "published", "Published"
        REJECTED = "rejected", "Rejected"
        RENTED = "rented", "Rented"

    landlord = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="properties")
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    property_type = models.CharField(max_length=20, choices=Type.choices, default=Type.APARTMENT)
    bedrooms = models.PositiveSmallIntegerField(default=1)
    bathrooms = models.PositiveSmallIntegerField(default=1)
    size_sqm = models.PositiveIntegerField(null=True, blank=True)
    rent = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    deposit = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    city = models.CharField(max_length=80)
    neighborhood = models.CharField(max_length=120, blank=True)
    address = models.CharField(max_length=255, blank=True, help_text="Shown to tenants only after a visit is approved.")
    amenities = models.JSONField(default=list, blank=True)
    furnished = models.BooleanField(default=False)
    pets_allowed = models.BooleanField(default=False)
    available_from = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)

    # AI moderation results
    ai_score = models.PositiveSmallIntegerField(null=True, blank=True)
    ai_verdict = models.CharField(max_length=20, blank=True)
    ai_feedback = models.JSONField(default=dict, blank=True)
    ai_reviewed_at = models.DateTimeField(null=True, blank=True)
    moderator_note = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "properties"

    def __str__(self):
        return self.title


class PropertyImage(models.Model):
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="properties/%Y/%m/")
    caption = models.CharField(max_length=150, blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "id"]


class VisitRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        DECLINED = "declined", "Declined"
        CANCELLED = "cancelled", "Cancelled"
        COMPLETED = "completed", "Completed"

    ACTIVE = [Status.PENDING, Status.APPROVED]

    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="visit_requests")
    tenant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="visit_requests")
    preferred_date = models.DateTimeField()
    alternative_date = models.DateTimeField(null=True, blank=True)
    message = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    scheduled_for = models.DateTimeField(null=True, blank=True)
    landlord_response = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["property", "tenant"],
                condition=models.Q(status__in=["pending", "approved"]),
                name="one_active_visit_per_tenant_property",
            )
        ]


class SearchLog(models.Model):
    """What tenants search for: demand data for AI insights."""

    query = models.CharField(max_length=300)
    filters = models.JSONField(default=dict)
    results_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
