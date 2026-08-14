"""Run the GovMate MCP server over stdio.

Usage:  python manage.py mcp_server --user admin@example.com
"""

from django.core.management.base import BaseCommand

from govmate.assistant.mcp_server import McpGovMateServer


class Command(BaseCommand):
    help = "Run the GovMate Model Context Protocol (MCP) server over stdio."

    def add_arguments(self, parser):
        parser.add_argument(
            "--user",
            default="",
            help="Email of the GovMate user the MCP tools act on behalf of.",
        )

    def handle(self, *args, **options) -> None:
        import sys

        server = McpGovMateServer(user_email=options["user"])
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            response = server.handle(line)
            if response is not None:
                sys.stdout.write(response + "\n")
                sys.stdout.flush()
