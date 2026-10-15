"""Parsers P5-P12: population, deprivation, rurality, land area, boundaries,
SEPA per-person table. Each returns a tidy staging frame with src_row as the
row number Excel (or a text editor) shows, and checks the layout it expects.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .sepa import ParseError


def _clean(c) -> str:
    """'Area code \\n[note 3]' -> 'Area code'; 1981.0 -> '1981'."""
    s = str(c).split("\n")[0].strip()
    return s[:-2] if s.endswith(".0") and s[:-2].isdigit() else s


def _need(df: pd.DataFrame, cols: list[str], label: str) -> None:
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise ParseError(f"{label}: missing columns {missing}; found {list(df.columns)[:12]}")


def _rows(label: str, df: pd.DataFrame, expected: int | None) -> None:
    if expected is not None and len(df) != expected:
        raise ParseError(f"{label}: expected {expected} rows, found {len(df)}")


# --------------------------------------------------------------------- P5
P5_COLUMNS = ["Local authority", "Generated (tonnes per person)", "Recycled (tonnes per person)",
              "Other diversion from landfill (tonnes per person)", "Landfilled (tonnes per person)",
              "Carbon impact (tCO2e per person)"]


def parse_sepa_per_person(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path, header=1)
    if [str(c).strip() for c in df.columns] != P5_COLUMNS:
        raise ParseError(f"P5: unexpected columns {list(df.columns)}")
    df = df[pd.to_numeric(df.iloc[:, 1], errors="coerce").notna()]
    _rows("P5", df, 33)                                   # 32 councils + Scotland
    return pd.DataFrame({
        "src_row": df.index + 3,                           # title row 1, header row 2
        "council_name": df.iloc[:, 0].str.strip(),
        "generated_tpp": df.iloc[:, 1], "recycled_tpp": df.iloc[:, 2],
        "other_diversion_tpp": df.iloc[:, 3], "landfilled_tpp": df.iloc[:, 4],
        "carbon_tpp": df.iloc[:, 5]})


# --------------------------------------------------------------------- P6
def parse_nrs_time_series(path: Path, sheet: str = "Table 3", header_row: int = 5) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name=sheet, header=header_row - 1)
    df.columns = [_clean(c) for c in df.columns]
    _need(df, ["Area type", "Area code", "Area name", "Sex", "1981", "2025"], "P6")
    df = df[df["Area code"].notna()]
    years = [c for c in df.columns if c.isdigit()]
    df = df.assign(src_row=df.index + header_row + 1)
    long = df.melt(id_vars=["src_row", "Area type", "Area code", "Area name", "Sex"],
                   value_vars=years, var_name="year", value_name="population")
    return pd.DataFrame({
        "src_row": long.src_row, "area_type": long["Area type"].str.strip(),
        "area_code": long["Area code"].str.strip(), "area_name": long["Area name"].str.strip(),
        "sex": long.Sex.str.strip(), "year": long.year.astype(int),
        "population": pd.to_numeric(long.population, errors="coerce").round().astype("Int64")})


def parse_nrs_area(path: Path, sheet: str = "Table 4", header_row: int = 4) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name=sheet, header=header_row - 1)
    df.columns = [_clean(c) for c in df.columns]
    _need(df, ["Area name", "Area code", "Area type", "Estimated population",
               "Area (square kilometres)", "Population density (persons per square kilometre)"], "P6b")
    df = df[df["Area code"].notna()]
    return pd.DataFrame({
        "src_row": df.index + header_row + 1, "area_type": df["Area type"].str.strip(),
        "area_code": df["Area code"].str.strip(), "area_name": df["Area name"].str.strip(),
        "population": pd.to_numeric(df["Estimated population"]).round().astype("Int64"),
        "area_km2": pd.to_numeric(df["Area (square kilometres)"]),
        "density": pd.to_numeric(df["Population density (persons per square kilometre)"])})


# --------------------------------------------------------------------- P7
def parse_simd(path: Path, sheet: str, expected_rows: int = 6976) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name=sheet)
    _need(df, ["DZ", "LAcode", "Population", "SIMD2020v2_Rank", "SIMD2020v2_Decile",
               "SIMD2020v2_Quintile", "URclass"], "P7")
    _rows("P7", df, expected_rows)
    return pd.DataFrame({
        "src_row": df.index + 2, "dz_code": df.DZ.str.strip(), "la_code": df.LAcode.str.strip(),
        "population": df.Population.astype(int), "simd_rank": df.SIMD2020v2_Rank.astype(int),
        "simd_decile": df.SIMD2020v2_Decile.astype(int),
        "simd_quintile": df.SIMD2020v2_Quintile.astype(int), "ur_class": df.URclass.astype(int)})


# --------------------------------------------------------------------- P8
def parse_urc2020_dz(path: Path, expected_rows: int = 6976) -> pd.DataFrame:
    df = pd.read_csv(path)
    _need(df, ["DataZone", "UR6FOLD"], "P8")
    _rows("P8", df, expected_rows)
    return pd.DataFrame({"src_row": df.index + 2, "dz_code": df.DataZone.str.strip(),
                         "ur6fold": df.UR6FOLD.astype(int)})


# --------------------------------------------------------------------- P9
URC_CLASSES = ["Large urban", "Other urban", "Accessible small towns", "Remote small towns",
               "Accessible rural", "Remote rural"]


def parse_urc2022_ca(path: Path, sheet: str = "CA6FOLD", header_row: int = 3,
                     expected_rows: int = 32) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name=sheet, header=header_row - 1)
    df.columns = [_clean(c) for c in df.columns]
    _need(df, ["CACode", "Council Area", *URC_CLASSES], "P9")
    df = df[df.CACode.astype("string").str.match(r"^S12\d{6}$", na=False)]
    _rows("P9", df, expected_rows)
    df = df.assign(src_row=df.index + header_row + 1)
    long = df.melt(id_vars=["src_row", "CACode", "Council Area"], value_vars=URC_CLASSES,
                   var_name="class_name", value_name="share")
    return pd.DataFrame({
        "src_row": long.src_row, "ca_code": long.CACode.str.strip(),
        "ca_name": long["Council Area"].str.strip(),
        "ur_class": long.class_name.map({n: i + 1 for i, n in enumerate(URC_CLASSES)}),
        "share": pd.to_numeric(long.share)})


# --------------------------------------------------------------------- P10
def parse_dz2011(path: Path, encoding: str = "latin-1", expected_rows: int = 6976) -> pd.DataFrame:
    df = pd.read_csv(path, encoding=encoding, usecols=["DZ2011_Code", "LA_Code"])
    _rows("P10", df, expected_rows)
    return pd.DataFrame({"src_row": df.index + 2, "dz_code": df.DZ2011_Code.str.strip(),
                         "la_code": df.LA_Code.str.strip()})


# --------------------------------------------------------------------- P11
def parse_land_area(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    _need(df, ["GeographyCode", "GeographyName", "GeographyType", "DateCode", "Units", "Value"], "P11")
    if set(df.Units) != {"Hectares"}:
        raise ParseError(f"P11: unexpected units {set(df.Units)}")
    keep = df[df.GeographyType.isin(["Council Areas", "Country"])]
    _rows("P11 (councils + Scotland)", keep, 33)
    return pd.DataFrame({
        "src_row": keep.index + 2, "geography_code": keep.GeographyCode.str.strip(),
        "geography_name": keep.GeographyName.str.strip(), "geography_type": keep.GeographyType,
        "year": keep.DateCode.astype(int), "hectares": keep.Value})


# --------------------------------------------------------------------- P12
def parse_boundaries(path: Path, expected_rows: int = 32) -> pd.DataFrame:
    """Properties only; geometry is not loaded into the database."""
    with open(path, encoding="utf-8") as f:
        features = json.load(f)["features"]
    if len(features) != expected_rows:
        raise ParseError(f"P12: expected {expected_rows} features, found {len(features)}")
    props = [f["properties"] for f in features]
    for k in ["code", "local_authority", "hectares"]:
        if any(k not in p for p in props):
            raise ParseError(f"P12: property {k!r} missing")
    return pd.DataFrame({
        "src_row": range(1, len(props) + 1),               # feature number
        "code": [p["code"].strip() for p in props],
        "name": [p["local_authority"].strip() for p in props],
        "hectares": [float(p["hectares"]) for p in props]})
