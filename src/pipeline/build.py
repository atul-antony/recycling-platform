"""Full build: verify raw files, rebuild schema, load and check each source.

Staging and audit rows are always written. Curated tables are written only if
no 'stop' rule fails; otherwise the run is marked 'stopped' and exits 1.
"""
from __future__ import annotations

import hashlib
import platform
import subprocess
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from . import (build_context, build_model, build_sepa, checksums, config, dictionary, drivers, init_db, lineage,
               measures, services, sites, validate)

CHECKSUM_TABLES = {
    "dw.fact_household_waste": ["council_code", "year"],
    "dw.waste_versions": ["council_code", "year", "release_id", "version", "method", "measure"],
    "dw.seam_estimate": ["council_code"],
    "dw.fact_population": ["council_code", "year"],
    "dw.fact_deprivation": ["council_code", "simd_version"],
    "dw.fact_rurality": ["council_code", "ur_scheme", "ur_class"],
    "dw.fact_land_area": ["council_code", "source"],
    "dw.dim_council": ["council_code"],
    "dw.fact_lgbf_waste": ["council_code", "year", "indicator_code"],
    "dw.fact_forecast": ["council_code", "year", "scenario_code"],
    "dw.driver_model": ["model_id"],
    "dw.driver_coef": ["model_id", "term"],
    "dw.driver_council": ["council_code"],
    "dw.driver_loo": ["dropped_council", "term"],
    "dw.driver_correlation": ["sample", "predictor"],
    "dw.fact_collection_service": ["council_code"],
    "dw.rq1_group": ["sample", "residual_weeks"],
    "dw.rq1_correlation": ["sample"],
    "dw.fact_licensed_site": ["src_file_id", "src_row"],
    "dw.fact_landfill_site": ["src_file_id", "src_row"],
}


def _git_commit() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=config.REPO_ROOT,
                              capture_output=True, text=True, timeout=5).stdout.strip() or None
    except Exception:
        return None


def _insert(conn, table: str, df: pd.DataFrame) -> int:
    if df.empty:
        return 0
    # Plain parameterised INSERT: the column types come from the table DDL,
    # not from guessing at the first rows (which breaks on leading NULLs).
    clean = df.astype(object).where(pd.notna(df), None)
    cols = list(clean.columns)
    sql = text(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)})")
    conn.execute(sql, clean.to_dict("records"))
    return len(df)


def table_checksum(conn, table: str, keys: list[str]) -> tuple[int, str]:
    """sha256 over every row, ordered by key, values as PostgreSQL text."""
    rows = conn.execute(text(f"SELECT t::text FROM {table} t ORDER BY {', '.join(keys)}")).scalars()
    h, n = hashlib.sha256(), 0
    for r in rows:
        h.update(r.encode("utf-8") + b"\n")
        n += 1
    return n, h.hexdigest()


def _v15_2025(fact, pop, name_map, src):
    """V15 for 2025: Table 1B of the 2025 release against our tonnes / NRS mid-2025 population."""
    pp = build_sepa.sepa.parse_2025_per_person(config.raw_dir() / src["sepa_2025_tables"]["path"])
    pp["council_code"] = pp.council_name.map(name_map)
    return validate.v15_per_person(fact, pop, pp[pp.council_code != build_sepa.SCOTLAND], year=2025,
                                   release="SEPA_2026")


def run(eng: Engine) -> int:
    # 1. raw files (V01) -----------------------------------------------------
    checks = checksums.check_sources()
    # 2. schema + reference ----------------------------------------------------
    init_db.run_ddl(eng)
    init_db.load_reference(eng)
    src = config.sources()
    series = src["series"]
    years = range(series["first_year"], series["last_observed_year"] + 1)

    with eng.begin() as conn:
        run_id = conn.execute(text(
            "INSERT INTO audit.load_run (git_commit, environment) VALUES (:g, :e) RETURNING run_id"),
            {"g": _git_commit(),
             "e": f"python {platform.python_version()}, pandas {pd.__version__}"}).scalar()
        conn.execute(text(
            "INSERT INTO audit.source_check VALUES (:run_id, :source_id, :file_path, "
            ":expected_sha, :observed_sha, :ok)"), [{"run_id": run_id, **c} for c in checks])
    bad_files = [c["source_id"] for c in checks if not c["ok"]]
    results = [validate.Result("V01", "raw files", "stop", not bad_files, len(bad_files),
                               ", ".join(bad_files) or f"{len(checks)} files match")]
    if bad_files:
        return _finish(eng, run_id, results, "stopped")

    # 3. register source files -------------------------------------------------
    with eng.begin() as conn:
        for sid, s in src["sources"].items():
            conn.execute(text("INSERT INTO stg.source_file (source_id, file_path, release_id, sha256) "
                              "VALUES (:i, :p, :r, :s)"),
                         {"i": sid, "p": s["path"], "r": s["release_id"], "s": s["sha256"]})
        file_ids = dict(conn.execute(text("SELECT source_id, src_file_id FROM stg.source_file")).all())
        release_of = dict(conn.execute(text("SELECT src_file_id, release_id FROM stg.source_file")).all())
        name_map = dict(conn.execute(text("SELECT name_variant, council_code FROM dw.council_name_map")).all())
        councils = set(conn.execute(text("SELECT council_code FROM dw.dim_council WHERE is_council")).scalars())
        period_of = dict(conn.execute(text("SELECT year, period_code FROM dw.dim_year")).all())
        known = pd.read_sql(text("SELECT * FROM dw.ref_known_exception"), conn)
        code_map = dict(conn.execute(text("SELECT source_code, council_code FROM dw.council_code_map")).all())
        dim_years = set(conn.execute(text("SELECT year FROM dw.dim_year")).scalars())

    # 4. SEPA: stage, assemble, validate ---------------------------------------
    b = build_sepa.stage(name_map, file_ids)
    results.append(validate.v04_names(b.unresolved))
    with eng.begin() as conn:
        for table, df in b.staging.items():
            _insert(conn, table, df)

    build_sepa.assemble(b, release_of)
    b.fact["period_code"] = b.fact.year.map(period_of)
    results += [validate.v02_completeness(b.fact, councils, years),
                *validate.v03_unique(b.fact, b.versions),
                validate.v05_ranges(b.fact),
                validate.v06_balance(b.fact, known),
                validate.v07_rate(b.fact),
                validate.v09_scotland(b.versions),
                *validate.v10_restated(b.versions),
                validate.v11_positional(b.versions),
                validate.v_t15_matches_t1(b.versions, b.staging["stg.sepa_revision"]),
                validate.v22_no_2024_revision(b.versions)]

    # 5. context sources: stage, curate, validate -----------------------------
    c = build_context.stage(file_ids, name_map)
    with eng.begin() as conn:
        for table, df in c.staging.items():
            _insert(conn, table, df)
    build_context.curate(c, councils, code_map, dim_years)
    cur = c.curated
    # collection services (RQ1 context): staged here, curated and described in step 6
    sv = services.stage(file_ids, councils)
    c.unknown_codes += sv.unknown_codes
    if not sv.unknown_codes:                 # otherwise V04 stops the build below
        with eng.begin() as conn:
            _insert(conn, "stg.collection_service", sv.staging["stg.collection_service"])
    services.curate(sv, src["sources"]["collection_services"]["release_id"])
    # waste sites and capacity (SEPA Waste Capacity Maps): staged here, curated tables loaded in step 6
    st = sites.stage(file_ids, name_map)
    if not st.unresolved:                    # otherwise V24 stops the build below
        with eng.begin() as conn:
            for table, df in st.staging.items():
                _insert(conn, table, df)
        sites.curate(st, name_map, src["sources"]["sepa_sites_licensed"]["release_id"])
    results += [validate.v04_codes(c.unknown_codes),
                *validate.v08_population(c.staging["stg.nrs_population"], cur["dw.fact_population"],
                                         c.staging["stg.nrs_area"], councils, list(years)),
                *validate.v12_datazones(c.staging["stg.simd_dz"], c.staging["stg.urc2020_dz"],
                                        c.staging["stg.dz2011_lookup"]),
                *validate.v13_rurality(cur["dw.fact_rurality"], c.staging["stg.simd_dz"],
                                       c.staging["stg.urc2020_dz"], councils),
                validate.v14_deprivation(cur["dw.fact_deprivation"], c.staging["stg.simd_dz"], councils),
                validate.v15_per_person(b.fact, cur["dw.fact_population"], c.staging["stg.sepa_per_person"]),
                _v15_2025(b.fact, cur["dw.fact_population"], name_map, src["sources"]),
                validate.v16_land_area(cur["dw.fact_land_area"]),
                validate.v17_lgbf_recycling(cur["dw.fact_lgbf_waste"], b.fact),
                validate.v18_lgbf_coverage(cur["dw.fact_lgbf_waste"], councils)]
    if st.unresolved:
        results.append(sites.Result("V24", "stg.sepa_site_*", "stop", False, len(st.unresolved),
                                    f"council names not resolved: {st.unresolved}"))
    else:
        results += [sites.check_stage(st, councils), sites.anomalies(st)]

    # 5b. reporting model inputs: SEPA national series, forecast table (M04)
    national = build_model.stage_national(file_ids)
    results.append(validate.v23_national(national, build_model.national_charts()))
    with eng.begin() as conn:
        _insert(conn, "stg.sepa_national", national)
        scenarios = set(conn.execute(text("SELECT scenario_code FROM dw.ref_scenario")).scalars())
        releases = set(conn.execute(text("SELECT release_id FROM dw.dim_release")).scalars())
        forecast_years = set(conn.execute(text("SELECT year FROM dw.dim_year WHERE is_forecast")).scalars())
        bm = conn.execute(text("SELECT rate_pct, target_year FROM dw.ref_benchmark")).first()
    fc = build_model.load_forecast(councils, forecast_years, scenarios, releases,
                                   (float(bm.rate_pct), int(bm.target_year)))
    results.append(fc.result)

    if any(r.severity == "stop" and not r.passed for r in results):
        return _finish(eng, run_id, results, "stopped")

    # 6. curated load + checksums ----------------------------------------------
    with eng.begin() as conn:
        _insert(conn, "dw.waste_versions", b.versions)
        _insert(conn, "dw.fact_household_waste", b.fact)
        _insert(conn, "dw.seam_estimate", b.seam)
        for table, df in cur.items():
            _insert(conn, table, df)
        if fc.frame is not None:
            _insert(conn, "dw.fact_forecast", fc.frame)
        conn.execute(text("UPDATE dw.dim_council SET boundary_hectares = :h WHERE council_code = :c"),
                     [{"c": k, "h": v} for k, v in c.boundary_hectares.items()])
        _insert(conn, "dw.fact_collection_service", sv.curated)
        for table, df in st.curated.items():
            _insert(conn, table, df)
        # drivers analysis: fitted on the curated tables loaded above (V20)
        drv = drivers.run(conn)
        for table, df in drv.tables.items():
            _insert(conn, table, df)
        results.append(drv.result)
        # RQ1: collection frequency against the 2024 rate, descriptive only (V21)
        rq1_tables, rq1_result = services.run(conn)
        for table, df in rq1_tables.items():
            _insert(conn, table, df)
        results.append(rq1_result)
        results.append(sites.check_views(conn, st))
        sums = [{"run_id": run_id, "table_name": t, **dict(zip(["row_count", "sha256"],
                                                              table_checksum(conn, t, k)))}
                for t, k in CHECKSUM_TABLES.items()]
        conn.execute(text("INSERT INTO audit.table_checksum VALUES (:run_id, :table_name, "
                          ":row_count, :sha256)"), sums)
        # lineage table (O6): every object at every stage, its inputs, row count and checksum (V27)
        lin = lineage.build(conn, run_id, checks,
                            {s["table_name"]: (s["row_count"], s["sha256"]) for s in sums})
        lineage.write(conn, lin)
        results.append(lin.result)
    with eng.connect() as conn:
        results.append(validate.v19_o5(conn))
        # 7. reporting model test log (O6)
        results += build_model.model_checks(conn)
    if any(r.severity == "stop" and not r.passed for r in results):
        return _finish(eng, run_id, results, "stopped")
    dictionary.write_markdown(eng)
    measures.write_outputs()
    with eng.connect() as conn:
        build_model.write_test_log(conn, results, run_id, _git_commit())
    gaps = dictionary.undocumented(eng)
    results.append(validate.Result("D01", "docs/dictionary.yaml", "log", not gaps,
                                   sum(len(v) for v in gaps.values()),
                                   "every curated column documented" if not gaps else str(gaps)))
    return _finish(eng, run_id, results, "ok")


def _finish(eng: Engine, run_id: int, results: list[validate.Result], status: str) -> int:
    with eng.begin() as conn:
        conn.execute(text(
            "INSERT INTO audit.validation_result (run_id, rule_id, table_name, severity, passed, "
            "rows_failed, detail) VALUES (:run_id, :rule_id, :table_name, :severity, :passed, "
            ":rows_failed, :detail)"),
            [{"run_id": run_id, "rule_id": r.rule_id, "table_name": r.table_name,
              "severity": r.severity, "passed": bool(r.passed), "rows_failed": int(r.rows_failed),
              "detail": r.detail[:500]} for r in results])
        exc = [{"run_id": run_id, "known": False, **e} for r in results for e in r.exceptions]
        if exc:
            conn.execute(text(
                "INSERT INTO audit.exception (run_id, rule_id, council_code, year, release_id, "
                "expected, observed, diff, known, note) VALUES (:run_id, :rule_id, :council_code, "
                ":year, :release_id, :expected, :observed, :diff, :known, :note)"), exc)
        conn.execute(text("UPDATE audit.load_run SET status = :s, finished_at = :f WHERE run_id = :r"),
                     {"s": status, "f": datetime.now(timezone.utc), "r": run_id})

    print(f"Run {run_id}: {status.upper()}")
    for r in results:
        mark = "PASS" if r.passed else ("STOP" if r.severity == "stop" else "LOG ")
        print(f"  {mark}  {r.rule_id:5} {r.table_name:32} {r.detail[:110]}")
    return 0 if status == "ok" else 1
