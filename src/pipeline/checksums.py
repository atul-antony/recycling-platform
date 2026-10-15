"""Rule V01: every raw file matches the checksum recorded in sources.yaml."""
from __future__ import annotations

import hashlib
from pathlib import Path

from . import config


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_sources() -> list[dict]:
    raw = config.raw_dir()
    results = []
    for source_id, spec in config.sources()["sources"].items():
        path = raw / spec["path"]
        observed = sha256(path) if path.exists() else None
        results.append({
            "source_id": source_id,
            "file_path": spec["path"],
            "expected_sha": spec["sha256"],
            "observed_sha": observed,
            "ok": observed == spec["sha256"],
        })
    return results
