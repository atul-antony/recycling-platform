"""Test database safety.

Tests drop and rebuild every schema, so they must never run against the
shared group database. They use TEST_DB_URL if set; otherwise DB_URL only
when it points at this machine (localhost). Anything else skips the database
tests instead of wiping the shared copy.
"""
import os
from urllib.parse import urlparse

import pipeline.config  # noqa: F401  (loads .env)

_url = os.getenv("TEST_DB_URL") or os.getenv("DB_URL") or ""
_host = urlparse(_url.replace("+psycopg", "")).hostname if _url else None

if _host in ("localhost", "127.0.0.1", "::1"):
    os.environ["DB_URL"] = _url
else:
    os.environ.pop("DB_URL", None)
