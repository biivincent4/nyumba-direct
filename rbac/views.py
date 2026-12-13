from django.contrib.auth import get_user_model
from django.db.models import Prefetch
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Permission, Role, UserRole
from .permissions import HasRBACPermission
from .serializers import (
    MeSerializer,
    PermissionSerializer,
    RolePermissionsUpdateSerializer,
    RoleSerializer,
    UserRoleAssignSerializer,
    UserRoleSerializer,
    UserSerializer,
)
from .services import get_user_permissions, has_permission

User = get_user_model()


def _ensure_no_escalation(actor, codenames):
    """An actor may only grant permissions they hold themselves."""
    if actor.is_superuser:
        return
    missing = set(codenames) - get_user_permissions(actor)
    if missing:
        raise PermissionDenied(
            f"You cannot grant permissions you do not hold: {', '.join(sorted(missing))}"
        )


class MeView(APIView):
    """GET /api/auth/me/ - the current user with roles and effective permissions."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(MeSerializer(request.user).data)


class CheckPermissionView(APIView):
    """GET /api/auth/check/?permission=roles.manage -> {"permission": ..., "allowed": bool}"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        codename = request.query_params.get("permission")
        if not codename:
            raise ValidationError({"permission": "This query parameter is required."})
        return Response({"permission": codename, "allowed": has_permission(request.user, codename)})


class PermissionViewSet(viewsets.ModelViewSet):
    queryset = Permission.objects.all()
    serializer_class = PermissionSerializer
    permission_classes = [HasRBACPermission]
    rbac_permissions = {
        "list": "permissions.view",
        "retrieve": "permissions.view",
        "*": "permissions.manage",
    }


class RoleViewSet(viewsets.ModelViewSet):
    queryset = Role.objects.prefetch_related("permissions")
    serializer_class = RoleSerializer
    permission_classes = [HasRBACPermission]
    rbac_permissions = {
        "list": "roles.view",
        "retrieve": "roles.view",
        "*": "roles.manage",
    }

    def perform_create(self, serializer):
        _ensure_no_escalation(
            self.request.user, [p.codename for p in serializer.validated_data.get("permissions", [])]
        )
        serializer.save()

    def perform_update(self, serializer):
        if "permissions" in serializer.validated_data:
            _ensure_no_escalation(
                self.request.user, [p.codename for p in serializer.validated_data["permissions"]]
            )
        serializer.save()

    def perform_destroy(self, instance):
        if instance.is_system:
            raise PermissionDenied("System roles cannot be deleted.")
        instance.delete()

    @action(detail=True, methods=["post", "delete"], url_path="permissions")
    def permissions(self, request, pk=None):
        """POST adds, DELETE removes: {"permissions": ["roles.view", ...]}"""
        role = self.get_object()
        body = RolePermissionsUpdateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        perms = body.validated_data["permissions"]
        _ensure_no_escalation(request.user, [p.codename for p in perms])
        if request.method == "POST":
            role.permissions.add(*perms)
        else:
            role.permissions.remove(*perms)
        return Response(RoleSerializer(role).data)


class UserViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = User.objects.order_by("id").prefetch_related(
        Prefetch("user_roles", queryset=UserRole.objects.select_related("role"))
    )
    serializer_class = UserSerializer
    permission_classes = [HasRBACPermission]
    rbac_permissions = {
        "list": "users.view",
        "retrieve": "users.view",
        "roles": "users.view",
        "assign_role": "users.assign_roles",
        "revoke_role": "users.assign_roles",
    }

    @action(detail=True, methods=["get"])
    def roles(self, request, pk=None):
        user = self.get_object()
        qs = user.user_roles.select_related("role", "assigned_by")
        return Response(UserRoleSerializer(qs, many=True).data)

    @roles.mapping.post
    def assign_role(self, request, pk=None):
        """POST /api/users/{id}/roles/ {"role": "editor"}"""
        user = self.get_object()
        body = UserRoleAssignSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        role = body.validated_data["role"]
        _ensure_no_escalation(request.user, role.permissions.values_list("codename", flat=True))
        user_role, created = UserRole.objects.get_or_create(
            user=user, role=role, defaults={"assigned_by": request.user}
        )
        return Response(
            UserRoleSerializer(user_role).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @action(detail=True, methods=["delete"], url_path=r"roles/(?P<role_id>\d+)")
    def revoke_role(self, request, pk=None, role_id=None):
        """DELETE /api/users/{id}/roles/{role_id}/"""
        user = self.get_object()
        if user == request.user and not request.user.is_superuser:
            raise PermissionDenied("You cannot revoke your own roles.")
        deleted, _ = UserRole.objects.filter(user=user, role_id=role_id).delete()
        if not deleted:
            return Response({"detail": "User does not have this role."}, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)
