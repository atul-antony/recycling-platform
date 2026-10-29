"""Drivers analysis (objective O5 of Raj Kumar's specification). The method
tests use made-up data and run in CI; the known-value test needs RAW_DIR."""
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import text

from pipeline import drivers

needs_data = pytest.mark.skipif(
    not (os.getenv("DB_URL") and os.getenv("RAW_DIR") and Path(os.getenv("RAW_DIR", "")).is_dir()),
    reason="needs DB_URL and RAW_DIR")


def synthetic(n=32, seed=1):
    """Made-up councils with a known relationship:
    rate = 60 - 2 * simd10 - 1 * rural10 - 1.5 * log_density + noise."""
    rng = np.random.default_rng(seed)
    d = pd.DataFrame({
        "council_name": [f"C{i}" for i in range(n)],
        "simd_q1_share": rng.uniform(0, 0.45, n),
        "rural_share": rng.uniform(0, 0.75, n),
        "log_density": rng.uniform(2, 8.2, n),
    }, index=[f"S12{i:06d}" for i in range(n)])
    d["island"] = [True] * 3 + [False] * (n - 3)
    d["simd10"] = d.simd_q1_share * 10
    d["rural10"] = d.rural_share * 10
    for y in (drivers.MAIN_YEAR, *drivers.REPEAT_YEARS):
        d[f"rate_{y}"] = 60 - 2 * d.simd10 - 1 * d.rural10 - 1.5 * d.log_density + rng.normal(0, 0.5, n)
    return d


def test_recovers_known_coefficients():
    d = synthetic()
    t = drivers.fit_all(d)
    c = t["dw.driver_coef"].set_index(["model_id", "term"]).estimate.astype(float)
    assert c["main", "simd10"] == pytest.approx(-2, abs=0.3)
    assert c["main", "rural10"] == pytest.approx(-1, abs=0.3)
    assert c["main", "log_density"] == pytest.approx(-1.5, abs=0.3)
    assert list(t["dw.driver_model"].model_id) == [m[0] for m in drivers.MODELS]
    assert t["dw.driver_model"].set_index("model_id").n.to_dict() == {
        "main": 32, "no_islands": 29, "year_2023": 32, "year_2022": 32}
    assert len(t["dw.driver_loo"]) == 32 * 4
    k = t["dw.driver_council"]
    assert (k.fitted_main + k.residual_main - k.outcome_rate).abs().max() < 1e-5
    assert drivers.check(t, d).passed


def test_check_flags_wrong_sample():
    d = synthetic()
    t = drivers.fit_all(d)
    assert not drivers.check(t, d.iloc[:-1]).passed     # one council missing


def test_bands():
    assert [drivers._band(s) for s in (2.5, 1.2, 0, -1.5, -2)] == [
        "Much higher than predicted", "Higher than predicted", "About as predicted", "Lower than predicted",
        "Much lower than predicted"]


@needs_data
def test_known_values():
    """Checked on 20 Oct 2026 against an independent numpy calculation (OLS)."""
    from pipeline import build, db
    eng = db.engine()
    assert build.run(eng) == 0
    with eng.connect() as conn:
        m = dict(conn.execute(text("SELECT model_id, r2 FROM dw.driver_model")).all())
        c = {(r.model_id, r.term): r for r in conn.execute(text("SELECT * FROM dw.driver_coef")).all()}
        flips = conn.execute(text("SELECT COUNT(*) FROM dw.driver_loo WHERE sign_flipped AND term <> 'Intercept'")).scalar()
    assert float(m["main"]) == pytest.approx(0.512, abs=1e-3)
    assert float(c["main", "simd10"].estimate) == pytest.approx(-2.09, abs=0.01)
    assert float(c["main", "rural10"].estimate) == pytest.approx(-8.02, abs=0.01)
    assert float(c["main", "log_density"].estimate) == pytest.approx(-8.54, abs=0.01)
    assert flips == 0                                       # no coefficient changes sign leaving any council out
    for mid in ("main", "no_islands", "year_2023", "year_2022"):  # same direction in every check
        assert all(float(c[mid, t].estimate) < 0 for t in ("simd10", "rural10", "log_density"))


@needs_data
def test_density_fixed_at_the_outcome_year():
    """Group decision 29 Oct 2026: log density uses MAIN_YEAR population, so the specified
    model does not move when a newer year of population data arrives."""
    from pipeline import db
    with db.engine().connect() as conn:
        d = drivers.council_frame(conn)
        ref = pd.read_sql(text("SELECT p.council_code, LN(p.population / a.area_km2) AS x "
                               "FROM dw.fact_population p JOIN dw.fact_land_area a "
                               "ON a.council_code = p.council_code AND a.is_primary "
                               f"WHERE p.year = {drivers.MAIN_YEAR}"), conn).set_index("council_code").x.astype(float)
    assert (d.log_density - ref.reindex(d.index)).abs().max() < 1e-9
