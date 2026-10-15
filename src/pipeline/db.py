"""Database connection."""
from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from . import config


def engine() -> Engine:
    return create_engine(config.db_url(), future=True, hide_parameters=True)
