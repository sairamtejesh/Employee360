import json
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import AdminOTPVerification, User


class Command(BaseCommand):
    help = "Remove tenant/demo data while preserving one super admin account. Dry-run by default."

    preserve_models = {
        "admin.LogEntry",
        "auth.Group",
        "auth.Permission",
        "contenttypes.ContentType",
        "sessions.Session",
        "accounts.User",
    }

    cleanup_models = [
        "tasks.TaskComment",
        "tasks.EmailLog",
        "tasks.TaskAssignmentEmailLog",
        "projects.AdminNotification",
        "projects.Notification",
        "projects.PushSubscription",
        "work_updates.DailyWorkUpdate",
        "tasks.Task",
        "projects.TeamMember",
        "projects.Team",
        "projects.Project",
        "employees.EmployeeActivityLog",
        "employees.EmployeeSessionLog",
        "employees.OTPVerification",
        "employees.EmployeeProfile",
        "accounts.AdminOTPVerification",
        "holidays.Holiday",
        "organizations.Organization",
    ]

    def add_arguments(self, parser):
        parser.add_argument("--email", default=settings.ROOT_SUPER_ADMIN_EMAIL, help="Super admin email to preserve.")
        parser.add_argument("--execute", action="store_true", help="Actually delete data. Without this flag only a dry run is shown.")
        parser.add_argument("--backup-dir", default=str(settings.BASE_DIR / "production_backups"), help="Directory for JSON backups.")
        parser.add_argument("--delete-media", action="store_true", help="Delete uploaded media files after data cleanup.")

    def handle(self, *args, **options):
        email = options["email"].strip().lower()
        execute = options["execute"]
        backup_dir = Path(options["backup_dir"])
        backup_dir.mkdir(parents=True, exist_ok=True)

        try:
            preserved_user = User.objects.get(email__iexact=email)
        except User.DoesNotExist as exc:
            raise CommandError(f"Preserved super admin not found: {email}") from exc

        counts = {}
        for label in self.cleanup_models:
            model = apps.get_model(label)
            counts[label] = model.objects.count()
        root_email = settings.ROOT_SUPER_ADMIN_EMAIL
        preserved_ids = list(User.objects.filter(email__in=[email, root_email]).values_list("id", flat=True))
        counts["accounts.User:deleted"] = User.objects.exclude(id__in=preserved_ids).count()
        counts["accounts.User:preserved"] = 1

        backup_file = backup_dir / f"production-cleanup-{timezone.now().strftime('%Y%m%d-%H%M%S')}.json"
        self.stdout.write(json.dumps({"dry_run": not execute, "preserve_email": email, "counts": counts}, indent=2))

        if not execute:
            self.stdout.write(self.style.WARNING("Dry run only. Re-run with --execute to delete data."))
            return

        call_command(
            "dumpdata",
            "--natural-foreign",
            "--natural-primary",
            "--indent",
            "2",
            output=str(backup_file),
        )

        with transaction.atomic():
            for label in self.cleanup_models:
                model = apps.get_model(label)
                model.objects.all().delete()
            User.objects.exclude(id__in=preserved_ids).delete()
            preserved_user.organization = None
            preserved_user.role = User.Role.SUPER_ADMIN
            preserved_user.is_active = True
            preserved_user.is_staff = True
            preserved_user.is_superuser = True
            preserved_user.permitted_screens = []
            preserved_user.save(update_fields=["organization", "role", "is_active", "is_staff", "is_superuser", "permitted_screens", "updated_at"])
            AdminOTPVerification.objects.filter(user=preserved_user).delete()

        media_removed = []
        if options["delete_media"]:
            media_root = Path(settings.MEDIA_ROOT)
            if media_root.exists() and media_root.is_dir():
                for path in sorted(media_root.rglob("*"), reverse=True):
                    if path.is_file():
                        media_removed.append(str(path))
                        path.unlink()
                    elif path.is_dir():
                        try:
                            path.rmdir()
                        except OSError:
                            pass

        report = {
            "backup_file": str(backup_file),
            "preserved_user": email,
            "deleted_counts": counts,
            "media_files_removed": media_removed,
        }
        report_file = backup_dir / "production-cleanup-report.json"
        report_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
        self.stdout.write(self.style.SUCCESS(f"Production cleanup complete. Backup: {backup_file}"))
