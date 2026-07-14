from django.core.management.base import BaseCommand
from django.utils import timezone
from django.utils.dateparse import parse_date

from tasks.email_notifications import queue_daily_summary_emails


class Command(BaseCommand):
    help = "Queue one daily summary email per admin for the selected date."

    def add_arguments(self, parser):
        parser.add_argument("--date", help="Summary date in YYYY-MM-DD format. Defaults to today.")

    def handle(self, *args, **options):
        summary_date = parse_date(options.get("date") or "") or timezone.localdate()
        logs = queue_daily_summary_emails(summary_date, send_immediately=True)
        self.stdout.write(self.style.SUCCESS(f"Processed {len(logs)} daily summary email(s) for {summary_date}."))
