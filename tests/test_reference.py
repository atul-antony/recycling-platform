"""Reference-layer tests. Need a PostgreSQL database in DB_URL (CI provides one)."""
import os

import pandas as pd
import pytest

from pipeline import config, init_db

pytestmark = pytest.mark.skipif(not os.getenv("DB_URL"), reason="DB_URL not set")


def test_reference_csvs_consistent():
    councils = pd.read_csv(config.REFERENCE_DIR / "council_reference.csv", dtype=str)
    assert councils.council_code.is_unique and councils.council_name.is_unique
    assert (councils.is_council == "true").sum() == 32
    codes = set(councils.council_code)
    for f in ["council_code_map.csv", "council_name_map_extra.csv", "known_exceptions.csv"]:
        assert set(pd.read_csv(config.REFERENCE_DIR / f, dtype=str).council_code) <= codes, f


def test_init_db_builds_and_verifies():
    from pipeline import db
    eng = db.engine()
    init_db.run_ddl(eng)
    counts = init_db.load_reference(eng)
    assert counts["dw.dim_council"] == 33
    assert counts["dw.dim_year"] == 20
    failed = [label for label, ok, _ in init_db.verify(eng) if not ok]
    assert not failed, failed


def test_rebuild_is_repeatable():
    from pipeline import db
    eng = db.engine()
    for _ in range(2):
        init_db.run_ddl(eng)
        init_db.load_reference(eng)
