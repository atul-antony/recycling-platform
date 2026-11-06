"""Build the empty schema and load the hand-maintained reference tables."""
from __future__ import annotations

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from . import config

SQL_FILES = [
    "00_schemas.sql",
    "01_reference.sql",
    "02_staging.sql",
    "03_curated.sql",
    "04_audit.sql",
    "05_views.sql",
    "06_drivers.sql",
    "06b_services.sql",
    "06c_facilities.sql",
    "07_model.sql",
    "07b_facility_views.sql",
    "08_grants.sql",
]


def _read(name: str) -> pd.DataFrame:
    return pd.read_csv(config.REFERENCE_DIR / name, dtype=str, keep_default_na=False)


def _none(v):
    return None if v == "" else v


def run_ddl(eng: Engine) -> None:
    # Run each file through the driver cursor with no parameters, so '%' in
    # comments is not read as a placeholder. One transaction: all or nothing.
    with eng.begin() as conn:
        cur = conn.connection.dbapi_connection.cursor()
        for name in SQL_FILES:
            cur.execute((config.SQL_DIR / name).read_text(encoding="utf-8"))


def dim_year_rows() -> list[dict]:
    s = config.sources()["series"]
    periods = _read("definition_periods.csv")
    rows = []
    for year in range(s["first_year"], s["last_forecast_year"] + 1):
        code = None
        for p in periods.itertuples():
            last = int(p.last_year) if p.last_year else 9999
            if int(p.first_year) <= year <= last:
                code = p.period_code
        if code is None:
            raise ValueError(f"No definition period for {year}")
        rows.append({
            "year": year,
            "period_code": code,
            "compost_modelled": year <= 2013,
            "is_observed": year <= s["last_observed_year"],
            "is_forecast": year > s["last_observed_year"],
        })
    return rows


def name_map_rows(councils: pd.DataFrame) -> list[dict]:
    rows = {r.council_name: (r.council_code, "canonical") for r in councils.itertuples()}
    for r in _read("council_name_map_extra.csv").itertuples():
        if r.name_variant in rows and rows[r.name_variant][0] != r.council_code:
            raise ValueError(f"Name {r.name_variant!r} maps to two codes")
        rows.setdefault(r.name_variant, (r.council_code, r.source))
    return [{"name_variant": k, "council_code": v[0], "source": v[1]} for k, v in rows.items()]


def load_reference(eng: Engine) -> dict[str, int]:
    councils = _read("council_reference.csv")
    loads = {
        "dw.dim_council": [
            {"council_code": r.council_code, "council_name": r.council_name,
             "is_council": r.is_council == "true", "former_code": _none(r.former_code),
             "code_change_ref": _none(r.code_change_ref)}
            for r in councils.itertuples()],
        "dw.council_code_map": _read("council_code_map.csv").to_dict("records"),
        "dw.council_name_map": name_map_rows(councils),
        "dw.ref_definition_period": [
            {"period_code": r.period_code, "first_year": int(r.first_year),
             "last_year": int(r.last_year) if r.last_year else None, "description": r.description}
            for r in _read("definition_periods.csv").itertuples()],
        "dw.dim_year": dim_year_rows(),
        "dw.dim_release": [{k: _none(v) for k, v in r.items()}
                           for r in _read("releases.csv").to_dict("records")],
        "dw.ref_reason_code": _read("reason_codes.csv").to_dict("records"),
        "dw.ref_ur6_class": [{"ur_class": int(r.ur_class), "ur_name": r.ur_name}
                             for r in _read("ur6_classes.csv").itertuples()],
        "dw.ref_known_exception": [
            {**{k: _none(v) for k, v in r.items()},
             "year_from": int(r["year_from"]), "year_to": int(r["year_to"])}
            for r in _read("known_exceptions.csv").to_dict("records")],
        "dw.ref_scenario": [{**r, "sort_order": int(r["sort_order"])}
                            for r in _read("scenarios.csv").to_dict("records")],
        "dw.ref_benchmark": [{**{k: _none(v) for k, v in r.items()},
                              "rate_pct": float(r["rate_pct"]), "target_year": int(r["target_year"])}
                             for r in _read("benchmarks.csv").to_dict("records")],
    }
    counts = {}
    with eng.begin() as conn:
        for table, rows in loads.items():
            cols = list(rows[0])
            sql = text(f"INSERT INTO {table} ({', '.join(cols)}) "
                       f"VALUES ({', '.join(':' + c for c in cols)})")
            conn.execute(sql, rows)
            counts[table] = len(rows)
    return counts


def verify(eng: Engine) -> list[tuple[str, bool, str]]:
    """Checks that the reference layer is complete before any data is loaded."""
    s = config.sources()["series"]
    checks = [
        ("32 councils + Scotland",
         "SELECT COUNT(*) FILTER (WHERE is_council) = 32 AND COUNT(*) = 33 FROM dw.dim_council"),
        ("Years 2011-2030, one period each",
         f"SELECT COUNT(*) = {s['last_forecast_year'] - s['first_year'] + 1} FROM dw.dim_year"),
        ("Every council's canonical name is in the name map",
         "SELECT NOT EXISTS (SELECT 1 FROM dw.dim_council c LEFT JOIN dw.council_name_map m "
         "ON m.name_variant = c.council_name WHERE m.name_variant IS NULL)"),
        ("Former codes map to current codes",
         "SELECT NOT EXISTS (SELECT 1 FROM dw.dim_council c WHERE c.former_code IS NOT NULL AND "
         "NOT EXISTS (SELECT 1 FROM dw.council_code_map m WHERE m.source_code = c.former_code "
         "AND m.council_code = c.council_code))"),
        ("Six urban-rural classes", "SELECT COUNT(*) = 6 FROM dw.ref_ur6_class"),
        ("Hand-off views compile",
         "SELECT COUNT(*) = 0 FROM dw.v_council_year_panel"),
        ("Reporting model: 32 councils, 20 years, one benchmark",
         "SELECT (SELECT COUNT(*) FROM bi.dim_council) = 32 AND (SELECT COUNT(*) FROM bi.dim_year) = 20 "
         "AND (SELECT COUNT(*) FROM bi.dim_benchmark) = 1 AND (SELECT COUNT(*) FROM bi.fact_waste) = 0"),
    ]
    out = []
    with eng.connect() as conn:
        for label, sql in checks:
            ok = bool(conn.execute(text(sql)).scalar())
            out.append((label, ok, sql))
    return out
