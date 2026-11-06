"""Parsers P17 and P18: SEPA Waste Capacity Maps downloads (waste sites and capacity).

Two files from SEPA's "Scottish waste sites and capacity" tool, downloaded in
November 2026: licensed waste sites (P17) and the landfill table (P18). Both are
UTF-16 tab-separated text with quoted fields, one row per site per year.

Numbers are written with thousands separators, in two styles in the same column:
western ("63,821") and Indian ("1,47,000" = 147,000; "25,00,000" = 2,500,000).
Removing every comma gives the right value in both styles, so that is the rule;
anything that is still not a plain number afterwards stops the load. Excel's empty-date
placeholder (31/12/1899) is read as blank. The parsers
check the column layout and the allowed values and fail loudly if either changes.
Values are kept as published: nothing is corrected here.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from .sepa import ParseError

LICENSED_COLUMNS = [
    "Year", "Permit or Licence Number", "Operator Organisation", "Site Name and or Address",
    "Local Authority of site", "Annual Capacity", "Daily or Annual", "Waste Type",
    "Waste inputs to site (Table B)", "Waste outputs from site (Table D)",
    "Operational Status of Site", "Waste Site Activity", "Longitude", "Latitude"]

LANDFILL_COLUMNS = [
    "Year", "Permit or Licence Number", "Operator Organisation", "Site Name and or Address",
    "Operational status", "Type of landfill site", "Local Authority",
    "Annual Capacity on Permit (tonnes)", "Total landfill capacity (lifetime) on permit (Tonnes)",
    "Estimated date for ceasing landfill", "Remaining Capacity as at 31 December (tonnes)",
    "Waste Accepted", "Annual Capacity landfill capacity on permit (tonnes)", "Remaining Capacity",
    "Longitude", "Latitude"]

LICENSED_STATUS = {"Operational", "Not operational", "Not applicable"}
LANDFILL_STATUS = {"Operational", "Not operational", "Not authorised by SEPA"}
LANDFILL_TYPE = {"Inert", "Non-Hazardous", "Hazardous", "Historical - Unavailable", "Pet cemetery"}

NUMBER = re.compile(r"^-?\d+(\.\d+)?$")
DATE = re.compile(r"^\d{2}-\d{2}-\d{4}$")          # 01-07-2010
EXCEL_ZERO_DATE = "31/12/1899"                      # Excel's empty date: one row in the November 2026 download


def read_tsv(path: Path, columns: list[str], label: str) -> pd.DataFrame:
    """UTF-16, tab-separated, quoted fields; every value kept as text, blanks as None."""
    try:
        df = pd.read_csv(path, sep="\t", encoding="utf-16", dtype=str, keep_default_na=False, quotechar='"')
    except (UnicodeError, pd.errors.ParserError) as e:
        raise ParseError(f"{label}: cannot read {path.name} as UTF-16 tab-separated text: {e}") from e
    if list(df.columns) != columns:
        raise ParseError(f"{label}: columns are {list(df.columns)}, expected {columns}")
    return df.apply(lambda col: col.str.strip()).replace({"": None})


def number(s: pd.Series, label: str, column: str) -> pd.Series:
    """Remove thousands separators (western and Indian grouping) and convert to float."""
    plain = s.str.replace(",", "", regex=False)
    bad = plain[plain.notna() & ~plain.fillna("0").str.match(NUMBER)]
    if len(bad):
        raise ParseError(f"{label}: {column} has non-numeric values {sorted(set(s[bad.index]))[:5]}")
    out = pd.to_numeric(plain)
    if (out < 0).any():
        raise ParseError(f"{label}: {column} has negative values")
    return out


def _years(s: pd.Series, label: str) -> pd.Series:
    bad = s[~s.fillna("").str.match(r"^\d{4}$")]
    if len(bad):
        raise ParseError(f"{label}: Year has unexpected values {sorted(set(bad.fillna('(blank)')))[:5]}")
    return s.astype(int)


def _allowed(s: pd.Series, ok: set[str], label: str, column: str) -> None:
    bad = sorted(set(s.dropna()) - ok)
    if bad or s.isna().any():
        raise ParseError(f"{label}: {column} has unexpected values {bad or '(blank)'}; allowed {sorted(ok)}")


def _required(df: pd.DataFrame, cols: list[str], label: str) -> None:
    for c in cols:
        if df[c].isna().any():
            raise ParseError(f"{label}: {c} is blank in {int(df[c].isna().sum())} rows")


def parse_licensed(path: Path, expected_rows: int) -> pd.DataFrame:
    """P17: one row per licensed site (permit) per year and activity."""
    df = read_tsv(path, LICENSED_COLUMNS, "P17")
    if len(df) != expected_rows:
        raise ParseError(f"P17: expected {expected_rows} rows, found {len(df)}")
    _required(df, ["Year", "Permit or Licence Number", "Local Authority of site", "Operational Status of Site",
                   "Waste Site Activity"], "P17")
    _allowed(df["Operational Status of Site"], LICENSED_STATUS, "P17", "Operational Status of Site")
    _allowed(df["Daily or Annual"], {"Annual"}, "P17", "Daily or Annual")
    return pd.DataFrame({
        "src_row": df.index + 2,                       # record number in the file, header = 1
        "year": _years(df["Year"], "P17"),
        "permit_number": df["Permit or Licence Number"],
        "operator_organisation": df["Operator Organisation"],
        "site_name_address": df["Site Name and or Address"],
        "local_authority": df["Local Authority of site"],
        "annual_capacity_t": number(df["Annual Capacity"], "P17", "Annual Capacity"),
        "waste_type": df["Waste Type"],
        "inputs_t": number(df["Waste inputs to site (Table B)"], "P17", "Waste inputs to site (Table B)"),
        "outputs_t": number(df["Waste outputs from site (Table D)"], "P17", "Waste outputs from site (Table D)"),
        "status": df["Operational Status of Site"],
        "activity": df["Waste Site Activity"],
        "longitude": pd.to_numeric(df["Longitude"].str.replace(",", "", regex=False), errors="raise"),
        "latitude": pd.to_numeric(df["Latitude"].str.replace(",", "", regex=False), errors="raise"),
    })


def parse_landfill(path: Path, expected_rows: int) -> pd.DataFrame:
    """P18: one row per landfill permit per year."""
    df = read_tsv(path, LANDFILL_COLUMNS, "P18")
    if len(df) != expected_rows:
        raise ParseError(f"P18: expected {expected_rows} rows, found {len(df)}")
    _required(df, ["Year", "Permit or Licence Number", "Local Authority", "Longitude", "Latitude"], "P18")
    _allowed(df["Operational status"], LANDFILL_STATUS, "P18", "Operational status")
    _allowed(df["Type of landfill site"], LANDFILL_TYPE, "P18", "Type of landfill site")
    ceasing = df["Estimated date for ceasing landfill"]
    ceasing = ceasing.where(ceasing != EXCEL_ZERO_DATE)          # a placeholder, not a date: treated as blank
    bad = ceasing[ceasing.notna() & ~ceasing.fillna("").str.match(DATE)]
    if len(bad):
        raise ParseError(f"P18: Estimated date for ceasing landfill has unexpected formats {sorted(set(bad))[:5]}")
    return pd.DataFrame({
        "src_row": df.index + 2,
        "year": _years(df["Year"], "P18"),
        "permit_number": df["Permit or Licence Number"],
        "operator_organisation": df["Operator Organisation"],
        "site_name_address": df["Site Name and or Address"],
        "status": df["Operational status"],
        "landfill_type": df["Type of landfill site"],
        "local_authority": df["Local Authority"],
        "annual_capacity_t": number(df["Annual Capacity on Permit (tonnes)"], "P18", "Annual Capacity on Permit"),
        "lifetime_capacity_t": number(df["Total landfill capacity (lifetime) on permit (Tonnes)"], "P18",
                                      "Total landfill capacity (lifetime)"),
        "ceasing_date": pd.to_datetime(ceasing, format="%d-%m-%Y").dt.date,
        "remaining_capacity_t": number(df["Remaining Capacity as at 31 December (tonnes)"], "P18",
                                       "Remaining Capacity as at 31 December"),
        "waste_accepted_t": number(df["Waste Accepted"], "P18", "Waste Accepted"),
        # SEPA's download repeats two columns; kept so rule V25 can report any difference
        "annual_capacity_alt_t": number(df["Annual Capacity landfill capacity on permit (tonnes)"], "P18",
                                        "Annual Capacity landfill capacity on permit"),
        "remaining_capacity_alt_t": number(df["Remaining Capacity"], "P18", "Remaining Capacity"),
        "longitude": pd.to_numeric(df["Longitude"], errors="raise"),
        "latitude": pd.to_numeric(df["Latitude"], errors="raise"),
    })
