"""Health-check management command for Docker HEALTHCHECK probes.

Exits 0 when the database backend is reachable, 1 otherwise.
"""

from django.core.management.base import BaseCommand
from django.db import connections


class Command(BaseCommand):
    help = "Check database connectivity; exit 0 on success."

    def handle(self, *args, **options) -> None:
        try:
            connections["default"].ensure_connection()
        except Exception as exc:  # noqa: BLE001 - boundary command
            self.stderr.write(f"database unreachable: {exc}")
            raise SystemExit(1) from exc
        self.stdout.write("database: ok")
