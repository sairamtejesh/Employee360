from django.core.management.base import BaseCommand

from accounts.models import User


class Command(BaseCommand):
    help = "Create or update the platform super admin user."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--password", required=True)
        parser.add_argument("--name", default="MyHub Super Admin")

    def handle(self, *args, **options):
        user, created = User.objects.update_or_create(
            email=options["email"].lower(),
            defaults={
                "full_name": options["name"],
                "role": User.Role.SUPER_ADMIN,
                "is_staff": True,
                "is_superuser": True,
                "is_active": True,
                "organization": None,
                "must_reset_password": False,
            },
        )
        user.set_password(options["password"])
        user.save(update_fields=["password", "updated_at"])
        action = "Created" if created else "Updated"
        self.stdout.write(self.style.SUCCESS(f"{action} super admin {user.email}"))
