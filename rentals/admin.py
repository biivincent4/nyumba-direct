from django.contrib import admin

from .models import Profile, Property, PropertyImage, SearchLog, VisitRequest


class PropertyImageInline(admin.TabularInline):
    model = PropertyImage
    extra = 0


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ["title", "landlord", "city", "rent", "status", "ai_score", "ai_verdict"]
    list_filter = ["status", "city", "property_type"]
    search_fields = ["title", "neighborhood", "city"]
    inlines = [PropertyImageInline]


@admin.register(VisitRequest)
class VisitRequestAdmin(admin.ModelAdmin):
    list_display = ["property", "tenant", "preferred_date", "status"]
    list_filter = ["status"]


admin.site.register(Profile)
admin.site.register(SearchLog)
