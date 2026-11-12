"""Lineage table (objective O6, rule V27).

One row per object at each pipeline stage, written to audit.lineage on every
successful build:

    raw        a file in Raw Data, as downloaded or hand-compiled (checksum of the file)
    reference  a hand-maintained file in the repository (reference/, config/)
    input      a file a teammate hands in (data/inputs/forecast_table.csv)
    staging    a stg table: one source file as parsed, row by row
    curated    a dw table built in Python or loaded from reference files
    view       a dw view (hand-off and O5 views)
    model      a bi view (the Power BI reporting model)

Each row says what the object was built from (`inputs`, its direct inputs),
which published files it goes back to (`raw_sources`, followed through every
step), how it was built, its row count and a sha256 of its rows.

Where the inputs come from:
- staging tables: the source files their rows point at (src_file_id), read
  from the database, so they cannot drift from the data;
- views: PostgreSQL's own record of the tables each view reads
  (information_schema.view_table_usage);
- tables built in Python: declared below, next to the code that builds them.
  Rule V27 checks the declaration is complete (every stg, dw and bi object
  has a row, every input exists, every raw file is used).

The row-level trace for the main fact table is the view
audit.v_lineage_council_year (sql/04_audit.sql): each council-year back to its
source file, sheet and row.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

from sqlalchemy import text

from . import config
from .validate import Result

# Tables built in Python: direct inputs and the code that builds them.
# Keep this next to any change in build_sepa, build_context, services, sites,
# drivers or build_model: V27 flags a table that is missing here.
CURATED = {
    "dw.waste_versions": (["stg.sepa_sgov", "stg.sepa_summary", "stg.sepa_revision"],
                          "build_sepa.assemble: every value from every SEPA release, long form"),
    "dw.fact_household_waste": (["stg.sepa_sgov", "dw.waste_versions"],
                                "build_sepa.assemble: one row per council-year from the latest release"),
    "dw.seam_estimate": (["dw.waste_versions"], "build_sepa.assemble: 2021 original vs revised rate (Table 16)"),
    "dw.fact_population": (["stg.nrs_population"], "build_context.curate: council areas, persons"),
    "dw.fact_deprivation": (["stg.simd_dz"], "build_context.curate: SIMD quintile populations summed by council"),
    "dw.fact_rurality": (["stg.urc2022_ca6"], "build_context.curate: URC 2022 council shares as published"),
    "dw.fact_land_area": (["stg.nrs_area", "stg.land_area", "stg.boundary_props"],
                          "build_context.curate: three land areas, NRS primary"),
    "dw.ref_lgbf_indicator": (["raw:lgbf_indicators"], "build_context.stage: LGBF indicator metadata"),
    "dw.fact_lgbf_waste": (["stg.lgbf"], "build_context.curate: LGBF waste indicators, years in dim_year"),
    "dw.fact_forecast": (["data/inputs/forecast_table.csv"],
                         "build_model.load_forecast: loaded only if the contract (M04) is met"),
    "dw.fact_collection_service": (["stg.collection_service"], "services.curate"),
    "dw.fact_licensed_site": (["stg.sepa_site_licensed"],
                              "sites.curate: duplicate and mobile-plant rows left out (V25)"),
    "dw.fact_landfill_site": (["stg.sepa_site_landfill"], "sites.curate"),
    "dw.rq1_group": (["dw.fact_collection_service", "dw.fact_household_waste"], "services.run (V21)"),
    "dw.rq1_correlation": (["dw.fact_collection_service", "dw.fact_household_waste"], "services.run (V21)"),
}
_DRIVER_INPUTS = ["bi.dim_council", "dw.fact_population", "dw.fact_land_area", "dw.fact_household_waste"]
for _t in ("dw.driver_model", "dw.driver_coef", "dw.driver_council", "dw.driver_loo", "dw.driver_correlation"):
    CURATED[_t] = (_DRIVER_INPUTS, "drivers.run (V20)")

# Tables loaded from hand-maintained files by init_db.load_reference.
REFERENCE = {
    "dw.dim_council": ["reference/council_reference.csv", "stg.boundary_props"],
    "dw.council_code_map": ["reference/council_code_map.csv"],
    "dw.council_name_map": ["reference/council_reference.csv", "reference/council_name_map_extra.csv"],
    "dw.ref_definition_period": ["reference/definition_periods.csv"],
    "dw.dim_year": ["reference/definition_periods.csv", "config/sources.yaml"],
    "dw.dim_release": ["reference/releases.csv"],
    "dw.ref_reason_code": ["reference/reason_codes.csv"],
    "dw.ref_ur6_class": ["reference/ur6_classes.csv"],
    "dw.ref_known_exception": ["reference/known_exceptions.csv"],
    "dw.ref_scenario": ["reference/scenarios.csv"],
    "dw.ref_benchmark": ["reference/benchmarks.csv"],
}

# Raw files a staging table reads besides the one its rows point at.
STAGING_EXTRA = {"stg.lgbf": ["raw:lgbf_real"]}       # real-terms values joined onto the cash rows

# Raw files read only by a check, never stored: source -> rule. stg.sepa_national is staged
# from the 2025 data tables; the 2024 release's national charts are the V23 cross-check.
CHECK_ONLY = {
    "sepa_national": "V23", "sepa_national_generated": "V23", "sepa_national_recycled": "V23",
    "sepa_national_od": "V23",
}

STAGE_ORDER = ["raw", "reference", "input", "staging", "curated", "view", "model"]


@dataclass
class Lineage:
    rows: list[dict] = field(default_factory=list)
    result: Result | None = None


def _file_sha(path) -> str | None:
    """sha256 of a text file with line endings normalised to LF, so Windows and Linux agree."""
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _rows_sha(conn, obj: str) -> tuple[int, str]:
    """Row count and sha256 over every row as PostgreSQL text, in byte order (collation-free)."""
    rows = conn.execute(text(f'SELECT t::text FROM {obj} t ORDER BY (t::text) COLLATE "C"')).scalars()
    h, n = hashlib.sha256(), 0
    for r in rows:
        h.update(r.encode("utf-8") + b"\n")
        n += 1
    return n, h.hexdigest()


def _sql_file_of() -> dict[str, str]:
    """Which sql/*.sql file creates each view."""
    out = {}
    pat = re.compile(r"CREATE\s+VIEW\s+([a-z_]+\.[a-z_0-9]+)", re.I)
    for f in sorted(config.SQL_DIR.glob("*.sql")):
        for m in pat.finditer(f.read_text(encoding="utf-8")):
            out[m.group(1).lower()] = f"sql/{f.name}"
    return out


def build(conn, run_id: int, source_checks: list[dict], checksums: dict[str, tuple[int, str]]) -> Lineage:
    """Collect the lineage rows for this run. `checksums` holds the key-ordered checksums already
    written to audit.table_checksum, reused so the two tables agree."""
    src = config.sources()["sources"]
    objects = dict(conn.execute(text(
        "SELECT table_schema || '.' || table_name, table_type FROM information_schema.tables "
        "WHERE table_schema IN ('stg', 'dw', 'bi')")).all())
    view_inputs: dict[str, list[str]] = {}
    for v, t in conn.execute(text(
            "SELECT view_schema || '.' || view_name, table_schema || '.' || table_name "
            "FROM information_schema.view_table_usage WHERE view_schema IN ('dw', 'bi')")).all():
        view_inputs.setdefault(v, []).append(t)
    file_source = dict(conn.execute(text("SELECT src_file_id, source_id FROM stg.source_file")).all())
    sql_file = _sql_file_of()

    rows: dict[str, dict] = {}

    def add(stage, name, otype, built_by, inputs, count=None, sha=None):
        rows[name] = {"run_id": run_id, "stage": stage, "object_name": name, "object_type": otype,
                      "built_by": built_by, "inputs": sorted(set(inputs)), "row_count": count, "sha256": sha}

    # raw files: the checksum verified by V01
    for c in source_checks:
        s = src[c["source_id"]]
        add("raw", f"raw:{c['source_id']}", "file",
            f"Raw Data/{s['path']} (release {s['release_id']}, parser {s['parser']})", [],
            sha=c["observed_sha"])
    # hand-maintained and hand-in files
    for rel in sorted({i for ins in REFERENCE.values() for i in ins if "/" in i}):
        add("reference", rel, "file", "hand-maintained in the repository", [],
            sha=_file_sha(config.REPO_ROOT / rel))
    fc = "data/inputs/forecast_table.csv"
    add("input", fc, "file", "handed in by Forecasting", [], sha=_file_sha(config.REPO_ROOT / fc))

    # database objects
    for obj, ttype in sorted(objects.items()):
        schema = obj.split(".")[0]
        if obj in checksums:
            count, sha = checksums[obj]
        else:
            count, sha = _rows_sha(conn, obj)
        if ttype == "VIEW":
            add("model" if schema == "bi" else "view", obj, "view", f"view in {sql_file.get(obj, 'sql/')}",
                view_inputs.get(obj, []), count, sha)
        elif schema == "stg":
            if obj == "stg.source_file":
                add("staging", obj, "table", "build: registry of the raw files (config/sources.yaml)",
                    ["config/sources.yaml"], count, sha)
                continue
            ids = conn.execute(text(f"SELECT DISTINCT src_file_id FROM {obj}")).scalars().all()
            ins = [f"raw:{file_source[i]}" for i in ids] + STAGING_EXTRA.get(obj, [])
            parsers = sorted({src[i.split(':', 1)[1]]['parser'] for i in ins})
            add("staging", obj, "table", f"parser {', '.join(parsers)} (one row per source row)", ins,
                count, sha)
        elif obj in REFERENCE:
            add("curated", obj, "table", "init_db.load_reference", REFERENCE[obj], count, sha)
        elif obj in CURATED:
            ins, how = CURATED[obj]
            add("curated", obj, "table", how, ins, count, sha)
        else:
            add("curated", obj, "table", "UNDECLARED", [], count, sha)

    # raw files each object goes back to, followed through every step
    memo: dict[str, set[str]] = {}

    def raw_of(name: str, seen=()) -> set[str]:
        if name in memo:
            return memo[name]
        if name.startswith("raw:"):
            return {name[4:]}
        if name.startswith("data/inputs/"):        # a teammate's hand-in file counts as a source
            return {name}
        r = rows.get(name)
        out = set()
        if r and name not in seen:
            for i in r["inputs"]:
                out |= raw_of(i, seen + (name,))
        memo[name] = out
        return out

    for name, r in rows.items():
        r["raw_sources"] = sorted(raw_of(name)) if r["stage"] not in ("raw", "reference", "input") else []

    lin = Lineage(rows=sorted(rows.values(), key=lambda r: (STAGE_ORDER.index(r["stage"]), r["object_name"])))
    lin.result = check(rows, src)
    return lin


def check(rows: dict[str, dict], src: dict) -> Result:
    """V27: the lineage is complete and closed."""
    problems = []
    undeclared = [n for n, r in rows.items() if r["built_by"] == "UNDECLARED"]
    if undeclared:
        problems.append(f"tables not declared in lineage.py: {undeclared}")
    no_inputs = [n for n, r in rows.items() if r["stage"] not in ("raw", "reference", "input") and not r["inputs"]
                 and r["built_by"] != "UNDECLARED"]
    if no_inputs:
        problems.append(f"objects with no inputs: {no_inputs}")
    dangling = sorted({i for r in rows.values() for i in r["inputs"] if i not in rows})
    if dangling:
        problems.append(f"inputs that are not lineage objects: {dangling}")
    used = {i for r in rows.values() for i in r["inputs"]}
    unused = [s for s in src if f"raw:{s}" not in used and s not in CHECK_ONLY]
    if unused:
        problems.append(f"raw files not used by any object or check: {unused}")
    missing_sha = [n for n, r in rows.items() if r["sha256"] is None and r["stage"] != "input"]
    if missing_sha:
        problems.append(f"no checksum: {missing_sha}")
    stages = {s: sum(r["stage"] == s for r in rows.values()) for s in STAGE_ORDER}
    detail = ("; ".join(problems) if problems else
              f"{len(rows)} objects ({', '.join(f'{k} {v}' for k, v in stages.items() if v)}); every object "
              f"traced to its inputs; {len(src) - len(CHECK_ONLY)} raw files stored, "
              f"{len(CHECK_ONLY)} read by checks only")
    return Result("V27", "audit.lineage", "log", not problems, len(problems), detail)


def write(conn, lin: Lineage) -> None:
    conn.execute(text(
        "INSERT INTO audit.lineage (run_id, stage, object_name, object_type, built_by, inputs, raw_sources, "
        "row_count, sha256) VALUES (:run_id, :stage, :object_name, :object_type, :built_by, :inputs, "
        ":raw_sources, :row_count, :sha256)"),
        [{**r, "inputs": ", ".join(r["inputs"]) or None, "raw_sources": ", ".join(r["raw_sources"]) or None}
         for r in lin.rows])
