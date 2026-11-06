"""SEPA waste sites and capacity (P17, P18): parsers, activity flags, coordinates, loaded figures."""
import os
from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import text

from pipeline import sites
from pipeline.parsers import sites as p
from pipeline.parsers.sepa import ParseError

needs_data = pytest.mark.skipif(
    not (os.getenv("DB_URL") and os.getenv("RAW_DIR") and Path(os.getenv("RAW_DIR", "")).is_dir()),
    reason="needs DB_URL and RAW_DIR")


def write(path, columns, rows):
    """A SEPA-style file: UTF-16, tab-separated, every field quoted."""
    lines = ["\t".join(f'"{c}"' for c in columns)] + ["\t".join(f'"{v}"' for v in r) for r in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-16")
    return path


def licensed_row(**kw):
    r = {"Year": "2024", "Permit or Licence Number": "WML/L/1", "Operator Organisation": "Op",
         "Site Name and or Address": "Site", "Local Authority of site": "Fife", "Annual Capacity": "63,821",
         "Daily or Annual": "Annual", "Waste Type": "Household", "Waste inputs to site (Table B)": "",
         "Waste outputs from site (Table D)": "", "Operational Status of Site": "Operational",
         "Waste Site Activity": "Civic amenity", "Longitude": "-3.1", "Latitude": "56.2"}
    r.update(kw)
    return [r[c] for c in p.LICENSED_COLUMNS]


def landfill_row(**kw):
    r = {"Year": "2024", "Permit or Licence Number": "PPC/L/1", "Operator Organisation": "Op",
         "Site Name and or Address": "Site", "Operational status": "Operational",
         "Type of landfill site": "Non-Hazardous", "Local Authority": "Fife",
         "Annual Capacity on Permit (tonnes)": "1,47,000",
         "Total landfill capacity (lifetime) on permit (Tonnes)": "25,00,000",
         "Estimated date for ceasing landfill": "", "Remaining Capacity as at 31 December (tonnes)": "1,000,000",
         "Waste Accepted": "", "Annual Capacity landfill capacity on permit (tonnes)": "1,47,000",
         "Remaining Capacity": "1,000,000", "Longitude": "-3.1", "Latitude": "56.2"}
    r.update(kw)
    return [r[c] for c in p.LANDFILL_COLUMNS]


def test_licensed_thousands_separators(tmp_path):
    f = write(tmp_path / "l.csv", p.LICENSED_COLUMNS,
              [licensed_row(), licensed_row(**{"Annual Capacity": "1,47,000"}), licensed_row(**{"Annual Capacity": ""})])
    df = p.parse_licensed(f, 3)
    assert df.annual_capacity_t.iloc[:2].tolist() == [63821, 147000]
    assert pd.isna(df.annual_capacity_t.iloc[2])
    assert df.src_row.tolist() == [2, 3, 4]


def test_landfill_indian_grouping_and_excel_zero_date(tmp_path):
    f = write(tmp_path / "f.csv", p.LANDFILL_COLUMNS,
              [landfill_row(**{"Estimated date for ceasing landfill": "31/12/1899"}),
               landfill_row(**{"Estimated date for ceasing landfill": "01-07-2030"})])
    df = p.parse_landfill(f, 2)
    assert df.annual_capacity_t.tolist() == [147000, 147000]
    assert df.lifetime_capacity_t.tolist() == [2500000, 2500000]
    assert pd.isna(df.ceasing_date.iloc[0]) and str(df.ceasing_date.iloc[1]) == "2030-07-01"


@pytest.mark.parametrize("override,message", [
    ({"Annual Capacity": "12 tonnes"}, "non-numeric"),
    ({"Operational Status of Site": "Closed"}, "unexpected values"),
    ({"Local Authority of site": ""}, "blank"),
    ({"Daily or Annual": "Daily"}, "unexpected values"),
    ({"Year": "24"}, "Year"),
])
def test_licensed_rejects_bad_values(tmp_path, override, message):
    f = write(tmp_path / "l.csv", p.LICENSED_COLUMNS, [licensed_row(**override)])
    with pytest.raises(ParseError, match=message):
        p.parse_licensed(f, 1)


@pytest.mark.parametrize("override", [
    {"Operational status": "Open"}, {"Type of landfill site": "Mixed"},
    {"Estimated date for ceasing landfill": "2030/07/01"}, {"Waste Accepted": "n/a"}])
def test_landfill_rejects_bad_values(tmp_path, override):
    f = write(tmp_path / "f.csv", p.LANDFILL_COLUMNS, [landfill_row(**override)])
    with pytest.raises(ParseError):
        p.parse_landfill(f, 1)


def test_wrong_layout_and_row_count(tmp_path):
    f = write(tmp_path / "l.csv", p.LICENSED_COLUMNS[:-1], [licensed_row()[:-1]])
    with pytest.raises(ParseError, match="columns"):
        p.parse_licensed(f, 1)
    g = write(tmp_path / "g.csv", p.LICENSED_COLUMNS, [licensed_row()])
    with pytest.raises(ParseError, match="expected 5 rows"):
        p.parse_licensed(g, 5)


def test_activity_flags():
    a = pd.Series(["Civic amenity / Transfer station", "Landfill (not operational)", "Landfill",
                   "Co-incineration", "Metal recycler"])
    fl = sites._flags(a)
    assert fl.civic_amenity.tolist() == [True, False, False, False, False]
    assert fl.transfer_station.tolist() == [True, False, False, False, False]
    assert fl.landfill.tolist() == [False, False, True, False, False]
    assert fl.incineration.tolist() == [False, False, False, True, False]
    assert fl.metal_recycler.tolist() == [False, False, False, False, True]


def test_coordinates_status():
    lat = pd.Series([56.2, 557.78, None, 56.0])
    lon = pd.Series([-3.1, -3.0, -3.0, 5.0])
    assert sites._coords(lat, lon).tolist() == ["ok", "invalid", "missing", "invalid"]


@needs_data
def test_real_files_known_values():
    """Figures from the November 2026 download, recomputed from the raw files."""
    from pipeline import build, db
    eng = db.engine()
    assert build.run(eng) == 0
    raw = Path(os.environ["RAW_DIR"]) / "SEPA waste sites (downloaded 2026-11)"
    lf = p.parse_landfill(raw / "Waste Capacity Maps - Landfill table for download.csv", 4448)
    lic = p.parse_licensed(raw / "Waste Capacity Maps - Licensed sites information for download.csv", 14019)
    with eng.connect() as conn:
        v = pd.read_sql(text("SELECT * FROM bi.landfill_council_year"), conn)
        f = pd.read_sql(text("SELECT * FROM bi.facility_council_year"), conn)
        n_lic = conn.execute(text("SELECT count(*) FROM dw.fact_licensed_site")).scalar()
        n_lf = conn.execute(text("SELECT count(*) FROM dw.fact_landfill_site")).scalar()
        passed = conn.execute(text("SELECT passed FROM audit.validation_result WHERE rule_id = 'V26' "
                                   "ORDER BY run_id DESC LIMIT 1")).scalar()
    assert passed and n_lf == 4448 and n_lic == 14019 - 1 - 7
    assert len(v) == 32 * 11 and len(f) == 32 * 11
    # Raj's conditions (6 Nov 2026): 2025 shown as provisional, capacity labelled as assumed tonnes
    assert set(v[v.is_provisional].year) == {2025} and set(f[f.is_provisional].year) == {2025}
    assert set(f.capacity_unit) == {"assumed tonnes (unit not stated by SEPA)"}
    assert "annual_capacity_assumed_t" in f.columns and "annual_capacity_t" not in f.columns
    for year, expect in [(2015, 56), (2025, 34)]:
        assert int(v[v.year == year].operational_landfills.sum()) == expect
    ref = lf[(lf.year == 2025) & (lf.status == "Operational")].remaining_capacity_t.sum()
    assert float(v[v.year == 2025].remaining_capacity_t.sum()) == pytest.approx(ref)
    ops = lic[(lic.year == 2025) & (lic.status == "Operational") & (lic.local_authority != "Scotland")]
    assert int(f[f.year == 2025].operational_licences.sum()) == ops.permit_number.nunique()
    with eng.connect() as conn:
        d = pd.read_sql(text("SELECT * FROM bi.facility_dashboard"), conn)
        n = pd.read_sql(text("SELECT * FROM bi.landfill_national_year ORDER BY year"), conn)
        w = pd.read_sql(text("SELECT council_code, year, population, recycled_t, generated_t FROM bi.fact_waste"), conn)
    assert len(d) == 352 and not d.isna().any().any() and len(n) == 11
    x = d.merge(w, on=["council_code", "year"], suffixes=("", "_w"))
    assert (x.population == x.population_w).all()
    assert ((x.civic_amenity_sites / x.population * 1e5).round(2) - x.civic_amenity_sites_per_100k).abs().max() < 0.006
    assert ((100 * x.recycled_t / x.generated_t).round(1) - x.recycling_rate_pct).abs().max() < 0.06
    assert n.set_index("year").operational_landfills.to_dict() == v.groupby("year").operational_landfills.sum().to_dict()
    assert n.set_index("year").loc[2025, "is_provisional"] and not n.set_index("year").loc[2024, "is_provisional"]
    assert set(d.capacity_unit) == {"assumed tonnes (unit not stated by SEPA)"}
