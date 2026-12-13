from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("properties", views.PropertyViewSet, basename="property")
router.register("visits", views.VisitRequestViewSet, basename="visit")

urlpatterns = [
    path("auth/register/", views.RegisterView.as_view(), name="register"),
    path("insights/", views.InsightsView.as_view(), name="insights"),
    path("", include(router.urls)),
]
