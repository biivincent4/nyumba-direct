from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from . import views

router = DefaultRouter()
router.register("permissions", views.PermissionViewSet)
router.register("roles", views.RoleViewSet)
router.register("users", views.UserViewSet)

urlpatterns = [
    path("auth/token/", TokenObtainPairView.as_view(), name="token_obtain"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("auth/me/", views.MeView.as_view(), name="me"),
    path("auth/check/", views.CheckPermissionView.as_view(), name="check_permission"),
    path("", include(router.urls)),
]
