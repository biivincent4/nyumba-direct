from django.core.management.base import BaseCommand
from django.db import transaction

from rbac.models import Permission, Role

PERMISSIONS = {
    "permissions.view": "View permissions",
    "permissions.manage": "Create, edit and delete permissions",
    "roles.view": "View roles",
    "roles.manage": "Create, edit and delete roles",
    "users.view": "View users and their roles",
    "users.assign_roles": "Assign and revoke user roles",
    "properties.create": "List and manage your own properties",
    "properties.moderate": "Approve or reject property listings",
    "visits.request": "Request site visits",
    "visits.manage": "Respond to visit requests for your properties",
    "analytics.view": "View business dashboard and AI insights",
}

ROLES = {
    "admin": list(PERMISSIONS),
    "manager": ["permissions.view", "roles.view", "users.view", "users.assign_roles"],
    "viewer": ["permissions.view", "roles.view", "users.view"],
    "landlord": ["properties.create", "visits.manage"],
    "tenant": ["visits.request"],
}


class Command(BaseCommand):
    help = "Create the default RBAC permissions and system roles (idempotent)."

    @transaction.atomic
    def handle(self, *args, **options):
        for codename, name in PERMISSIONS.items():
            Permission.objects.update_or_create(codename=codename, defaults={"name": name})
        for role_name, codenames in ROLES.items():
            role, _ = Role.objects.update_or_create(name=role_name, defaults={"is_system": True})
            role.permissions.set(Permission.objects.filter(codename__in=codenames))
        if options.get("verbosity", 1) > 0:
            self.stdout.write(self.style.SUCCESS(
                f"Seeded {len(PERMISSIONS)} permissions and {len(ROLES)} roles."
            ))
