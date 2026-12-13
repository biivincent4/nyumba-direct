"""Permission lookup helpers. Results are cached on the user object per request."""

from .models import Permission, Role

_CACHE_ATTR = "_rbac_perm_cache"


def get_user_permissions(user) -> set[str]:
    if not user or not user.is_authenticated or not user.is_active:
        return set()
    cached = getattr(user, _CACHE_ATTR, None)
    if cached is not None:
        return cached
    if user.is_superuser:
        perms = set(Permission.objects.values_list("codename", flat=True))
    else:
        perms = set(
            Permission.objects.filter(roles__user_roles__user=user)
            .values_list("codename", flat=True)
            .distinct()
        )
    setattr(user, _CACHE_ATTR, perms)
    return perms


def get_user_roles(user):
    if not user or not user.is_authenticated:
        return Role.objects.none()
    return Role.objects.filter(user_roles__user=user)


def has_permission(user, codename: str) -> bool:
    if user and user.is_authenticated and user.is_active and user.is_superuser:
        return True
    return codename in get_user_permissions(user)


def clear_cache(user):
    if hasattr(user, _CACHE_ATTR):
        delattr(user, _CACHE_ATTR)
