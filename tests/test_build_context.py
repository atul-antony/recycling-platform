"""Integration tests for population, deprivation, rurality and land area.
Need DB_URL (test database) and RAW_DIR; CI skips them."""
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
def test_panel_complete(built):
    """Every council-year of the waste series has every context variable."""
    row = q(built, "SELECT COUNT(*), COUNT(population), COUNT(simd_q1_share), COUNT(ur1_large_urban), "
                   "COUNT(ur6_remote_rural), COUNT(density_per_km2), COUNT(seam_delta_pp) "
                   "FROM dw.v_council_year_panel")[0]
    assert row == (448,) * 7


@needs_data
def test_population_values(built):
    v = dict(((c, y), p) for c, y, p in q(built, "SELECT council_code, year, population FROM dw.fact_population"))
    assert v[("S12000033", 2025)] == 230180          # Aberdeen City, NRS mid-2025 Table 4
    assert v[("S12000033", 2011)] > 0
    total_2025 = sum(p for (c, y), p in v.items() if y == 2025)
    assert total_2025 == 5545500                       # Scotland, NRS mid-2025


@needs_data
def test_deprivation(built):
    rows = q(built, "SELECT COUNT(*), SUM(dz_count), SUM(pop_total), SUM(pop_q1) FROM dw.fact_deprivation")[0]
    assert rows[0] == 32 and rows[1] == 6976 and rows[2] == 5424800
    # Quintile 1 is 20% of data zones nationally (1,395 of 6,976)
    dz_q1 = q(built, "SELECT COUNT(*) FROM stg.simd_dz WHERE simd_quintile = 1")[0][0]
    assert dz_q1 == 1395


@needs_data
def test_rurality_shares(built):
    sums = q(built, "SELECT council_code, SUM(share) FROM dw.fact_rurality GROUP BY 1")
    assert len(sums) == 32 and all(abs(float(s) - 1) < 1e-3 for _, s in sums)
    edin = dict(q(built, "SELECT ur_class, share FROM dw.fact_rurality WHERE council_code='S12000036'"))
    assert float(edin[1]) == pytest.approx(0.961574, abs=1e-6)   # URC 2022 CA6FOLD, read by eye


@needs_data
def test_land_area_primary_is_nrs(built):
    rows = q(built, "SELECT source, COUNT(*) FROM dw.fact_land_area WHERE is_primary GROUP BY 1")
    assert rows == [("nrs", 32)]
    aber = q(built, "SELECT area_km2 FROM dw.fact_land_area WHERE council_code='S12000033' AND source='nrs'")
    assert float(aber[0][0]) == pytest.approx(185.5726)


@needs_data
def test_kg_per_person_matches_sepa(built):
    """Our 2024 generated kg/person agrees with SEPA's per-person table (3 dp tonnes)."""
    rows = q(built, """SELECT p.generated_kg_per_person, s.generated_tpp * 1000
                       FROM dw.v_council_year_panel p
                       JOIN stg.sepa_per_person s ON s.council_code = p.council_code
                       WHERE p.year = 2024""")
    assert len(rows) == 32
    diffs = sorted(abs(float(a) - float(b)) / float(b) for a, b in rows)
    assert diffs[-2] < 0.01          # all but one within 1% (Shetland differs by 1.6%; logged as V15)


@needs_data
def test_lgbf_loaded_and_mapped(built):
    rows = dict(q(built, "SELECT indicator_code, COUNT(*) FROM dw.fact_lgbf_waste GROUP BY 1"))
    assert rows == {"ENV01a": 416, "ENV02a": 416, "ENV06": 448, "ENV07a": 384}
    # Aberdeen City 2024-25 collection cost per premises, cash = real (2024-25 prices)
    v = q(built, "SELECT value_cash, value_real FROM dw.fact_lgbf_waste "
                 "WHERE council_code='S12000033' AND year=2024 AND indicator_code='ENV01a'")[0]
    assert float(v[0]) == pytest.approx(57.08) and float(v[1]) == pytest.approx(57.08)


@needs_data
def test_lgbf_recycling_matches_sepa_from_2014(built):
    """Year mapping check: LGBF ENV06 equals the SEPA rate for almost all years from 2014."""
    n = q(built, """SELECT COUNT(*) FILTER (WHERE abs(l.value_cash*100 - w.recycling_rate_pub) <= 0.1), COUNT(*)
                    FROM dw.fact_lgbf_waste l JOIN dw.fact_household_waste w USING (council_code, year)
                    WHERE l.indicator_code='ENV06' AND l.year >= 2014""")[0]
    assert n[1] == 352 and n[0] >= 345
