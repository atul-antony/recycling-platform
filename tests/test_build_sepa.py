"""Integration tests on the real SEPA files. Skipped unless RAW_DIR and DB_URL
are set (raw data is never committed, so CI skips these)."""
import os
from pathlib import Path

import pytest
from sqlalchemy import text

needs_data = pytest.mark.skipif(
    not (os.getenv("DB_URL") and os.getenv("RAW_DIR") and Path(os.getenv("RAW_DIR", "")).is_dir()),
    reason="needs DB_URL and RAW_DIR")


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
def test_no_stop_rule_failed(built):
    assert q(built, "SELECT rule_id FROM audit.validation_result WHERE severity='stop' AND NOT passed") == []


@needs_data
def test_480_council_years(built):
    assert q(built, "SELECT COUNT(*), COUNT(DISTINCT council_code), MIN(year), MAX(year) "
                    "FROM dw.fact_household_waste")[0] == (480, 32, 2011, 2025)


@needs_data
def test_release_per_year(built):
    rows = dict(q(built, "SELECT year, string_agg(DISTINCT release_id || '/' || version_flag, ',') "
                         "FROM dw.fact_household_waste GROUP BY year"))
    assert all(rows[y] == "SEPA_SGOV/sgov_vintage" for y in range(2011, 2021))
    assert rows[2021] == "SEPA_2023/revised"
    assert rows[2022] == "SEPA_2023/first_published"
    assert rows[2023] == "SEPA_2025/revised"
    assert rows[2024] == "SEPA_2025/current"
    assert rows[2025] == "SEPA_2026/current"


@needs_data
def test_known_values(built):
    """Spot checks against values read by eye from the source files."""
    v = dict(((c, y), float(r)) for c, y, r in q(
        built, "SELECT council_code, year, recycling_rate_pub FROM dw.fact_household_waste"))
    assert v[("S12000033", 2021)] == pytest.approx(46.790188, abs=1e-4)   # Table 16 revised
    assert v[("S12000033", 2022)] == pytest.approx(41.768338, abs=1e-4)   # Table 1
    assert v[("S12000033", 2023)] == pytest.approx(41.8)                  # 2023 revisions
    assert v[("S12000033", 2024)] == pytest.approx(43.1)                  # 2024 summary


@needs_data
def test_scotland_matches_sepa_national_series(built):
    """Council sums vs SEPA's published national rate (hh-recycle-rate.xlsx)."""
    sepa_national = {2021: 43.0, 2022: 43.3, 2023: 43.5, 2024: 44.3}
    got = dict(q(built, "SELECT year, recycled_t / generated_t * 100 FROM dw.v_scotland_year"))
    for y, rate in sepa_national.items():
        assert float(got[y]) == pytest.approx(rate, abs=0.05), y


@needs_data
def test_rebuild_gives_identical_tables(built):
    from pipeline import build
    first = dict(q(built, "SELECT table_name, sha256 FROM audit.table_checksum"))
    assert build.run(built) == 0
    second = dict(q(built, "SELECT table_name, sha256 FROM audit.table_checksum"))
    assert first == second and len(first) == 20


@needs_data
def test_o5_known_values(built):
    """O5 summary checked against SEPA Tables 15/16 and the 2023 revisions file
    (recomputed independently from the spreadsheets on 18 Oct 2026)."""
    s = {r[0]: r[1:] for r in q(built, "SELECT comparison, councils, max_change_council, max_abs_change_pp, "
                                      "councils_rank_changed, spearman_rho FROM dw.v_o5_summary")}
    assert set(s) == {"R21", "M22", "R23"}
    assert s["R21"][:2] == (32, "City of Edinburgh") and float(s["R21"][2]) == pytest.approx(1.6746, abs=1e-4)
    assert s["M22"][:2] == (32, "City of Edinburgh") and float(s["M22"][2]) == pytest.approx(1.1837, abs=1e-4)
    assert s["R23"][:2] == (32, "East Ayrshire") and float(s["R23"][2]) == pytest.approx(1.3, abs=1e-9)
    assert [s[k][3] for k in ("R21", "M22", "R23")] == [3, 2, 5]
    assert all(0.99 < float(v[4]) <= 1 for v in s.values())
