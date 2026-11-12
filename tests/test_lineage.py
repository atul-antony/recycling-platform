"""Lineage (O6, rule V27). The declaration check runs anywhere; the full
lineage needs the real raw files (skipped in CI)."""
import os
from pathlib import Path

import pytest
from sqlalchemy import text

from pipeline import lineage

needs_data = pytest.mark.skipif(
    not (os.getenv("DB_URL") and os.getenv("RAW_DIR") and Path(os.getenv("RAW_DIR", "")).is_dir()),
    reason="needs DB_URL and RAW_DIR")


def test_declared_inputs_are_lineage_names():
    """Every declared input is a table name, raw:<source_id> or a repository path."""
    from pipeline import config
    sources = config.sources()["sources"]
    declared = [i for ins, _ in lineage.CURATED.values() for i in ins]
    declared += [i for ins in lineage.REFERENCE.values() for i in ins]
    declared += [i for ins in lineage.STAGING_EXTRA.values() for i in ins]
    for i in declared:
        if i.startswith("raw:"):
            assert i[4:] in sources, i
        elif "/" in i:
            assert (config.REPO_ROOT / i).exists() or i.startswith("data/inputs/"), i
        else:
            assert i.split(".")[0] in ("stg", "dw", "bi"), i
    assert set(lineage.CHECK_ONLY) <= set(sources)


def test_check_flags_gaps():
    src = {"a": {}, "b": {}}
    rows = {
        "raw:a": {"stage": "raw", "inputs": [], "built_by": "f", "sha256": "x"},
        "stg.t": {"stage": "staging", "inputs": ["raw:a"], "built_by": "p", "sha256": "x"},
        "dw.u": {"stage": "curated", "inputs": ["dw.missing"], "built_by": "f", "sha256": "x"},
        "dw.v": {"stage": "curated", "inputs": [], "built_by": "UNDECLARED", "sha256": "x"},
    }
    r = lineage.check(rows, src)
    assert not r.passed
    assert "dw.v" in r.detail and "dw.missing" in r.detail and "['b']" in r.detail


@pytest.fixture(scope="module")
def built():
    from pipeline import build, db
    eng = db.engine()
    assert build.run(eng) == 0
    return eng


def q(eng, sql):
    with eng.connect() as c:
        return c.execute(text(sql)).all()


@needs_data
def test_lineage_complete(built):
    assert q(built, "SELECT passed FROM audit.validation_result WHERE rule_id = 'V27'") == [(True,)]
    objs = {r[0] for r in q(built, "SELECT table_schema || '.' || table_name FROM information_schema.tables "
                                   "WHERE table_schema IN ('stg', 'dw', 'bi')")}
    lin = dict(q(built, "SELECT object_name, stage FROM audit.lineage"))
    assert objs <= set(lin)
    assert sum(s == "raw" for s in lin.values()) == 24


@needs_data
def test_lineage_matches_table_checksums(built):
    """The lineage reuses the key-ordered checksums, so the two audit tables agree."""
    assert q(built, "SELECT COUNT(*) FROM audit.table_checksum t JOIN audit.lineage l "
                    "ON l.run_id = t.run_id AND l.object_name = t.table_name "
                    "WHERE l.sha256 <> t.sha256 OR l.row_count <> t.row_count") == [(0,)]


@needs_data
def test_dashboard_table_goes_back_to_sepa(built):
    raw = q(built, "SELECT raw_sources FROM audit.lineage WHERE object_name = 'bi.fact_waste'")[0][0]
    for s in ("sepa_sgov", "sepa_2022_tables", "sepa_2023_revisions", "sepa_2024_summary", "sepa_2025_tables",
              "nrs_time_series"):
        assert s in raw
    fc = q(built, "SELECT raw_sources FROM audit.lineage WHERE object_name = 'bi.fact_forecast'")[0][0]
    assert fc == "data/inputs/forecast_table.csv"


@needs_data
def test_every_council_year_traced(built):
    rows = q(built, "SELECT version_flag, COUNT(*), COUNT(locator), MIN(source_rows) "
                    "FROM audit.v_lineage_council_year GROUP BY 1")
    assert sum(r[1] for r in rows) == 480
    assert all(r[1] == r[2] and r[3] >= 1 for r in rows)
    # Aberdeen City 2015 (sgov): 79 CSV lines, generated tonnes = their sum
    assert q(built, "SELECT source_rows, generated_t::float FROM audit.v_lineage_council_year "
                    "WHERE council_code = 'S12000033' AND year = 2015") == [(79, pytest.approx(95240.7))]


@needs_data
def test_lineage_repeatable(built):
    """A rebuild gives the same lineage (checksums included)."""
    from pipeline import build
    sql = ("SELECT stage, object_name, inputs, raw_sources, row_count, sha256 FROM audit.lineage "
           "WHERE run_id = (SELECT MAX(run_id) FROM audit.lineage) ORDER BY object_name")
    first = q(built, sql)
    assert build.run(built) == 0
    assert q(built, sql) == first
