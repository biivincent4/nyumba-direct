from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Permission, Role, UserRole
from .services import get_user_permissions

User = get_user_model()


class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permission
        fields = ["id", "codename", "name", "description"]


class RoleSerializer(serializers.ModelSerializer):
    permissions = serializers.SlugRelatedField(
        many=True, slug_field="codename", queryset=Permission.objects.all(), required=False
    )
    user_count = serializers.IntegerField(source="user_roles.count", read_only=True)

    class Meta:
        model = Role
        fields = ["id", "name", "description", "permissions", "is_system", "user_count", "created_at"]
        read_only_fields = ["is_system", "created_at"]


class RolePermissionsUpdateSerializer(serializers.Serializer):
    permissions = serializers.SlugRelatedField(
        many=True, slug_field="codename", queryset=Permission.objects.all()
    )


class RoleSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ["id", "name"]


class UserSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "email", "is_active", "is_superuser", "roles"]

    def get_roles(self, obj):
        roles = [ur.role for ur in obj.user_roles.all()]
        return RoleSummarySerializer(roles, many=True).data


class MeSerializer(UserSerializer):
    permissions = serializers.SerializerMethodField()

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ["permissions"]

    def get_permissions(self, obj):
        return sorted(get_user_permissions(obj))


class UserRoleAssignSerializer(serializers.Serializer):
    role = serializers.SlugRelatedField(slug_field="name", queryset=Role.objects.all())


class UserRoleSerializer(serializers.ModelSerializer):
    role = RoleSummarySerializer(read_only=True)
    assigned_by = serializers.SlugRelatedField(slug_field="username", read_only=True)

    class Meta:
        model = UserRole
        fields = ["id", "role", "assigned_by", "assigned_at"]
