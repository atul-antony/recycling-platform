"""Paths and settings. Secrets and machine-specific paths come from .env."""
from __future__ import annotations

import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = REPO_ROOT / "sql"
REFERENCE_DIR = REPO_ROOT / "reference"
CONFIG_FILE = REPO_ROOT / "config" / "sources.yaml"

load_dotenv(REPO_ROOT / ".env")


def db_url() -> str:
    url = os.getenv("DB_URL")
    if not url:
        raise SystemExit("DB_URL is not set. Copy .env.example to .env and fill it in.")
    return url


def raw_dir() -> Path:
    p = os.getenv("RAW_DIR")
    if not p:
        raise SystemExit("RAW_DIR is not set. Point it at the 'Raw Data' folder in .env.")
    path = Path(p)
    if not path.is_dir():
        raise SystemExit(f"RAW_DIR does not exist: {path}")
    return path


def sources() -> dict:
    with open(CONFIG_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f)
