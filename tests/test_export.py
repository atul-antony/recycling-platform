"""Export tests: files written, row counts, identical bytes on re-export."""
import json
import os
from pathlib import Path

import pytest

needs_data = pytest.mark.skipif(
    not (os.getenv("DB_URL") and os.getenv("RAW_DIR") and Path(os.getenv("RAW_DIR", "")).is_dir()),
    reason="needs DB_URL and RAW_DIR")


@needs_data
def test_export_is_complete_and_repeatable(tmp_path, monkeypatch):
    from pipeline import build, db, export
    monkeypatch.setattr(export, "EXPORT_DIR", tmp_path)
    eng = db.engine()
    assert build.run(eng) == 0
    first = export.run(eng)["files"]
    assert first["council_year_panel.csv"]["rows"] == 480
    assert first["seam_estimate.csv"]["rows"] == 32
    assert first["councils.csv"]["rows"] == 33
    assert first["o5_council.csv"]["rows"] == 96
    assert first["o5_summary.csv"]["rows"] == 3
    assert first["driver_models.csv"]["rows"] == 4
    assert first["driver_coefficients.csv"]["rows"] == 16
    assert first["driver_councils.csv"]["rows"] == 32
    assert first["driver_correlations.csv"]["rows"] == 6
    assert first["driver_leave_one_out.csv"]["rows"] == 128
    assert first["collection_services.csv"]["rows"] == 32
    assert first["facility_council_year.csv"]["rows"] == 32 * 11
    assert first["landfill_council_year.csv"]["rows"] == 32 * 11
    assert first["facility_dashboard.csv"]["rows"] == 32 * 11
    assert first["landfill_national_year.csv"]["rows"] == 11
    assert first["rq1_groups.csv"]["rows"] == 6
    assert first["rq1_correlation.csv"]["rows"] == 2
    assert first["model_dim_council.csv"]["rows"] == 32
    assert first["model_dim_year.csv"]["rows"] == 20
    assert first["model_fact_waste.csv"]["rows"] == 480
    assert first["measure_reference.csv"]["rows"] == 480 + 15
    assert first["scotland_check.csv"]["rows"] == 15
    assert first["lineage.csv"]["rows"] == 111
    assert first["lineage_council_year.csv"]["rows"] == 480
    second = export.run(eng)["files"]
    assert {k: v["sha256"] for k, v in first.items()} == {k: v["sha256"] for k, v in second.items()}
    m = json.loads((tmp_path / "manifest.json").read_text())
    assert set(m["files"]) == set(export.EXPORTS)
    assert (tmp_path / "README.md").exists()
