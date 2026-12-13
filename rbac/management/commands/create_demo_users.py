from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand

from rbac.models import Role, UserRole

# Local demo accounts only; the password matches postman/RBAC-Local.postman_environment.json.
DEMO_PASSWORD = "DemoPass123!"
DEMO_USERS = {"alice": "admin", "mark": "manager", "vera": "viewer", "nobody": None}


class Command(BaseCommand):
    help = "Create demo users (alice=admin, mark=manager, vera=viewer, nobody=no role) for local testing."

    def handle(self, *args, **options):
        call_command("seed_rbac", verbosity=0)
        User = get_user_model()
        for username, role_name in DEMO_USERS.items():
            user, _ = User.objects.get_or_create(username=username)
            user.set_password(DEMO_PASSWORD)
            user.save()
            if role_name:
                UserRole.objects.get_or_create(user=user, role=Role.objects.get(name=role_name))
        self.stdout.write(self.style.SUCCESS(f"Demo users ready: {', '.join(DEMO_USERS)}"))
