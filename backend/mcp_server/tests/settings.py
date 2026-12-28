"""Minimal isolated settings for protocol tests, never for a running server."""

SECRET_KEY = "mcp-protocol-tests-only"
INSTALLED_APPS = []
# No database is configured: protocol tests must never access a real library.
DATABASES = {}
USE_TZ = True
