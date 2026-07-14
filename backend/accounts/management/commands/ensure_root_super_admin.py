from django.core.management.base import BaseCommand

from accounts.security import ensure_root_super_admin


class Command(BaseCommand):
    help = "Create or repair the permanent root platform super admin."

    def handle(self, *args, **options):
        user, changed = ensure_root_super_admin()
        status = "ensured" if changed else "already valid"
        self.stdout.write(self.style.SUCCESS(f"Root super admin {status}: {user.email}"))
