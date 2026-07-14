from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User


class Command(BaseCommand):
    help = "Delete employee users and their dependent employee data."

    def add_arguments(self, parser):
        parser.add_argument("--organization-id", type=int, default=None)
        parser.add_argument("--confirm", default="")

    @transaction.atomic
    def handle(self, *args, **options):
        if options["confirm"] != "DELETE_EMPLOYEES":
            raise CommandError("Pass --confirm DELETE_EMPLOYEES to delete employee data.")

        queryset = User.objects.filter(role=User.Role.EMPLOYEE)
        if options["organization_id"]:
            queryset = queryset.filter(organization_id=options["organization_id"])

        count = queryset.count()
        queryset.delete()
        self.stdout.write(self.style.SUCCESS(f"Deleted {count} employee users and related employee data."))
