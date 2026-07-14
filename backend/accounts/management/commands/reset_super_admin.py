from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = "Set an existing user as the active super admin and optionally reset the password."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--password", required=True)

    def handle(self, *args, **options):
        email = options["email"].strip().lower()
        try:
            user = User.objects.get(email__iexact=email)
        except User.DoesNotExist as exc:
            raise CommandError(f"User not found: {email}") from exc

        user.role = User.Role.SUPER_ADMIN
        user.is_active = True
        user.is_staff = True
        user.is_superuser = True
        user.organization = None
        user.permitted_screens = []
        user.set_password(options["password"])
        user.save()
        self.stdout.write(self.style.SUCCESS(f"{user.email} is now an active SUPER_ADMIN."))
