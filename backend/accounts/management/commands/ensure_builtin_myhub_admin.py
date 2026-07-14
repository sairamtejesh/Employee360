from django.core.management.base import BaseCommand

from accounts.security import ensure_builtin_myhub_admin


class Command(BaseCommand):
    help = "Create or repair the permanent built-in MyHub organization admin."

    def handle(self, *args, **options):
        user, changed = ensure_builtin_myhub_admin()
        status = "created" if changed else "ensured"
        self.stdout.write(
            self.style.SUCCESS(
                f"Built-in MyHub admin {status}: {user.email} ({user.organization})"
            )
        )
