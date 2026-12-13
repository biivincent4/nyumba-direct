from rest_framework.permissions import BasePermission

from .services import has_permission


class HasRBACPermission(BasePermission):
    """
    Checks the RBAC permission a view declares for the current action.

    On a ViewSet, set ``rbac_permissions`` to a dict keyed by action name
    (``"list"``, ``"create"``, a custom ``@action`` name, or ``"*"`` as fallback).
    On an APIView, key it by HTTP method in lowercase (``"get"``, ``"post"``...).
    An action with no entry and no ``"*"`` fallback is denied.
    """

    message = "You do not have the required role permission."

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        mapping = getattr(view, "rbac_permissions", {})
        key = getattr(view, "action", None) or request.method.lower()
        required = mapping.get(key, mapping.get("*"))
        if required is None:
            return False
        if isinstance(required, str):
            required = [required]
        return all(has_permission(request.user, codename) for codename in required)


def require_permission(codename: str):
    """Build a permission class for a single codename, e.g. on a function view."""

    class _Required(BasePermission):
        message = f"Missing permission: {codename}"

        def has_permission(self, request, view):
            return has_permission(request.user, codename)

    _Required.__name__ = f"Require_{codename.replace('.', '_')}"
    return _Required
