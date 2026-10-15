import os

import pytest

pytestmark = pytest.mark.skipif(not os.getenv("DB_URL"), reason="DB_URL not set")


def test_every_column_documented():
    from pipeline import db, dictionary, init_db
    eng = db.engine()
    init_db.run_ddl(eng)
    assert dictionary.undocumented(eng) == {}
