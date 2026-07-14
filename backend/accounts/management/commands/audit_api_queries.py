import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient


DEFAULT_ENDPOINTS = [
    ("GET", "/api/admin/reports/dashboard/"),
    ("GET", "/api/admin/reports/project-dashboard/"),
    ("GET", "/api/admin/reports/performance/"),
    ("GET", "/api/admin/reports/tasks/"),
    ("GET", "/api/admin/tasks/?page_size=50"),
    ("GET", "/api/admin/work-updates/?page_size=50"),
    ("GET", "/api/admin/leave-requests/?page_size=50"),
    ("GET", "/api/admin/projects/?page_size=50"),
    ("GET", "/api/admin/teams/?page_size=50"),
    ("GET", "/api/admin/notifications/?page_size=50"),
    ("GET", "/api/employee/tasks/?page_size=50"),
    ("GET", "/api/employee/notifications/?page_size=50"),
]


class Command(BaseCommand):
    help = "Capture SQL/query counts for major API endpoints and optionally EXPLAIN captured SELECT statements."

    def add_arguments(self, parser):
        parser.add_argument("--admin-token", default="", help="JWT access token for admin endpoints.")
        parser.add_argument("--employee-token", default="", help="JWT access token for employee endpoints.")
        parser.add_argument("--output", default="docs/api-query-audit.json")
        parser.add_argument("--analyze", action="store_true", help="Run EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) for SELECT statements.")

    def handle(self, *args, **options):
        client = APIClient()
        results = []
        for method, path in DEFAULT_ENDPOINTS:
            token = options["employee_token"] if path.startswith("/api/employee/") else options["admin_token"]
            headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
            with CaptureQueriesContext(connection) as captured:
                response = getattr(client, method.lower())(path, **headers)
            queries = [query["sql"] for query in captured.captured_queries]
            duplicate_count = len(queries) - len(set(queries))
            result = {
                "method": method,
                "path": path,
                "status_code": response.status_code,
                "query_count": len(queries),
                "duplicate_query_count": duplicate_count,
                "sql": queries,
                "explains": [],
            }
            for sql in queries:
                if not sql.lstrip().upper().startswith("SELECT"):
                    continue
                explain_prefix = "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " if options["analyze"] else "EXPLAIN (FORMAT JSON) "
                try:
                    with connection.cursor() as cursor:
                        cursor.execute(explain_prefix + sql)
                        result["explains"].append(cursor.fetchone()[0])
                except Exception as exc:
                    result["explains"].append({"error": str(exc), "sql": sql})
            results.append(result)

        output = Path(options["output"])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
        self.stdout.write(self.style.SUCCESS(f"Wrote API query audit to {output}"))
