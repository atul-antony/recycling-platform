"""Test database safety.

Tests drop and rebuild every schema (sql/00_schemas.sql), so they must only
ever run against a disposable local database. They use TEST_DB_URL, and only
when it points at this machine (localhost) and the database name ends in
"_test". Otherwise DB_URL is cleared and every database test skips, so the
working copy and any shared database are never wiped. DB_URL from .env is
never used by the tests.
"""
import os
from urllib.parse import urlparse

import pipeline.config  # noqa: F401  (loads .env)

_url = os.getenv("TEST_DB_URL") or ""
_parts = urlparse(_url.replace("+psycopg", "")) if _url else None
_host = _parts.hostname if _parts else None
_db = _parts.path.lstrip("/") if _parts else ""

if _host in ("localhost", "127.0.0.1", "::1") and _db.endswith("_test"):
    os.environ["DB_URL"] = _url
else:
    os.environ.pop("DB_URL", None)


def pytest_report_header(config):
    if os.getenv("DB_URL"):
        return f"test database: {_db} on {_host}"
    return ("test database: none, database tests skip "
            "(set TEST_DB_URL to a local database whose name ends in _test)")
