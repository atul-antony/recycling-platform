"""Data dictionary: docs/dictionary.yaml -> markdown, plus a coverage check."""
from __future__ import annotations

import yaml
from sqlalchemy import text
from sqlalchemy.engine import Engine

from . import config

DICT_FILE = config.REPO_ROOT / "docs" / "dictionary.yaml"
MD_FILE = config.REPO_ROOT / "docs" / "data_dictionary.md"


def load() -> dict:
    with open(DICT_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f)


def schema_columns(eng: Engine, table: str) -> list[tuple[str, str, bool]]:
    schema, name = table.split(".")
    with eng.connect() as c:
        return [tuple(r) for r in c.execute(text(
            "SELECT column_name, data_type, is_nullable = 'YES' FROM information_schema.columns "
            "WHERE table_schema = :s AND table_name = :t ORDER BY ordinal_position"),
            {"s": schema, "t": name}).all()]


def undocumented(eng: Engine) -> dict[str, list[str]]:
    d = load()
    gaps = {}
    for table, cols in d.items():
        real = [c for c, _, _ in schema_columns(eng, table)]
        missing = [c for c in real if c not in cols]
        stale = [c for c in cols if c not in real]
        if missing or stale:
            gaps[table] = missing + [f"(not in table) {c}" for c in stale]
    return gaps


def write_markdown(eng: Engine) -> None:
    d = load()
    out = ["# Data dictionary", "",
           "Generated from `docs/dictionary.yaml` by `python -m pipeline build`. Do not edit by hand.", "",
           "Governance approvals and variance decisions are in `docs/governance_approvals.md` (hand-maintained, not generated).", ""]
    rows = []
    for table, cols in d.items():
        types = {c: (t, n) for c, t, n in schema_columns(eng, table)}
        out += [f"## {table}", "", "| Column | Type | Null | Unit | Definition | Source / transformation |",
                "|---|---|---|---|---|---|"]
        for col, meta in cols.items():
            t, n = types.get(col, ("?", True))
            src = "; ".join(x for x in [meta.get("source"), meta.get("transformation")] if x)
            out.append(f"| {col} | {t} | {'yes' if n else 'no'} | {meta.get('unit', '')} | "
                       f"{meta['definition']} | {src} |")
            rows.append({"table_name": table, "column_name": col, "data_type": t,
                         "unit": meta.get("unit"), "definition": meta["definition"],
                         "source": meta.get("source"), "transformation": meta.get("transformation"),
                         "nullable": n})
        out.append("")
    MD_FILE.write_text("\n".join(out), encoding="utf-8")
    with eng.begin() as c:
        c.execute(text("DELETE FROM audit.data_dictionary"))
        c.execute(text("INSERT INTO audit.data_dictionary VALUES (:table_name, :column_name, :data_type, "
                       ":unit, :definition, :source, :transformation, :nullable)"), rows)
