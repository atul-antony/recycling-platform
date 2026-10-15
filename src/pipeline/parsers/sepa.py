"""Parsers P1-P4: SEPA household waste files -> tidy staging frames.

Every frame keeps the source sheet and the source row number as Excel (or a
text editor, for CSV) shows it, so any value can be traced back by eye.
Values are kept exactly as published; nothing is rounded or corrected here.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

MEASURES = [
    "generated_t", "recycled_t", "recycled_pct", "other_diversion_t",
    "other_diversion_pct", "landfilled_t", "landfilled_pct", "carbon_tco2e",
]


class ParseError(ValueError):
    pass


def _excel(path: Path, sheet=0) -> pd.DataFrame:
    """Whole sheet, no header, with Excel's 1-based row number as src_row."""
    df = pd.read_excel(path, sheet_name=sheet, header=None)
    df.insert(0, "src_row", df.index + 1)
    return df


def _data_rows(df: pd.DataFrame, name_col, first_value_col) -> pd.DataFrame:
    """Keep rows that have a council name and a numeric first value.

    This drops titles, header rows, blank rows and footnotes without relying
    on fixed row positions.
    """
    vals = pd.to_numeric(df[first_value_col], errors="coerce")
    names = df[name_col].astype("string").str.strip()
    return df[vals.notna() & names.notna() & (names != "")].copy()


# --------------------------------------------------------------------- P1
def parse_sgov(path: Path, expected_rows: int | None = None) -> pd.DataFrame:
    df = pd.read_csv(path)
    if expected_rows is not None and len(df) != expected_rows:
        raise ParseError(f"P1: expected {expected_rows} rows, found {len(df)}")
    need = ["FeatureCode", "FeatureName", "FeatureType", "DateCode", "Measurement",
            "Units", "Value", "Waste Management", "Waste Category"]
    missing = set(need) - set(df.columns)
    if missing:
        raise ParseError(f"P1: missing columns {sorted(missing)}")
    out = pd.DataFrame({
        "src_row": df.index + 2,                    # line 1 is the header
        "feature_code": df.FeatureCode.str.strip(),
        "feature_name": df.FeatureName.str.strip(),
        "year": df.DateCode.astype(int),
        "measurement": df.Measurement,
        "units": df.Units,
        "waste_management": df["Waste Management"],
        "waste_category": df["Waste Category"],
        "value": df.Value,
    })
    return out


def sgov_council_year(stg: pd.DataFrame) -> pd.DataFrame:
    """One row per council-year: tonnes summed over waste categories, plus the
    published recycling rate (Ratio rows exist only for 'Total Waste')."""
    t = stg[(stg.measurement == "Count") & (stg.units == "Tonnes")]
    if (t.waste_category == "Total Waste").any():
        raise ParseError("P1: tonnage rows include 'Total Waste'; summing would double count")
    wide = (t.pivot_table(index=["feature_code", "year"], columns="waste_management",
                          values="value", aggfunc="sum")
             .rename(columns={"Waste Generated": "generated_t", "Recycled": "recycled_t",
                              "Other Diversion": "other_diversion_t",
                              "Landfilled": "landfilled_t"}))
    r = stg[(stg.measurement == "Ratio") & (stg.waste_category == "Total Waste")]
    rates = (r.pivot_table(index=["feature_code", "year"], columns="waste_management",
                           values="value")
              .rename(columns={"Recycled": "recycled_pct",
                               "Other Diversion": "other_diversion_pct",
                               "Landfilled": "landfilled_pct"}))
    out = wide.join(rates).reset_index()
    cols = ["generated_t", "recycled_t", "other_diversion_t", "landfilled_t"]
    out[cols] = out[cols].round(3)       # float sums of 1-dp values
    return out


# --------------------------------------------------------------------- P2
def parse_2022_table1(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """2022 by council (new method). Returns (summary, restated 2021 rate)."""
    df = _excel(path, "Table 1")
    header = df[df[1].astype("string").str.strip() == "LOCAL AUTHORITY"]
    if len(header) != 1:
        raise ParseError("P2 Table 1: header row 'LOCAL AUTHORITY' not found once")
    h = [str(v).replace("\n", " ").strip().upper() for v in header.iloc[0]]
    expect = ["GENERATED", "RECYCLED (TONNES)", "RECYCLED (%)", "OTHER DIVERSION FROM LANDFILL (TONNES)",
              "OTHER DIVERSION FROM LANDFILL (%)", "LANDFILLED (TONNES)", "LANDFILLED (%)",
              "CARBON IMPACT"]
    got = [" ".join(x.split()) for x in h[3:11]]
    for e, g in zip(expect, got):
        if not g.startswith(e) and e not in g:
            raise ParseError(f"P2 Table 1: expected column like {e!r}, found {g!r}")
    if "2021 RECYCLED" not in " ".join(h[12].split()):
        raise ParseError(f"P2 Table 1: expected '2021 RECYCLED (%)' in column 12, found {h[12]!r}")
    rows = _data_rows(df, 1, 2)
    summary = pd.DataFrame({
        "src_sheet": "Table 1", "src_row": rows.src_row, "data_year": 2022,
        "council_name": rows[1].str.strip(),
        **{m: pd.to_numeric(rows[i], errors="coerce") for m, i in zip(MEASURES, range(2, 10))},
    })
    restated = pd.DataFrame({
        "src_sheet": "Table 1", "src_row": rows.src_row, "data_year": 2021,
        "council_name": rows[1].str.strip(), "measure": "recycled_pct",
        "version": "restated", "method": "new",
        "value": pd.to_numeric(rows[11], errors="coerce"),
    })
    return summary, restated


def parse_2022_table15(path: Path) -> pd.DataFrame:
    """2022 recycled and other diversion: new vs old method, long form."""
    df = _excel(path, "Table 15")
    rows = _data_rows(df, 1, 2)
    spec = [  # (column, measure, method)
        (2, "recycled_t", "new"), (3, "recycled_t", "old"),
        (4, "recycled_pct", "new"), (5, "recycled_pct", "old"),
        (6, "other_diversion_t", "new"), (7, "other_diversion_t", "old"),
        (8, "other_diversion_pct", "new"), (9, "other_diversion_pct", "old"),
    ]
    header = df[df[1].astype("string").str.strip() == "LOCAL AUTHORITY"].iloc[0]
    for col, measure, method in spec:
        label = str(header[col]).upper()
        if method.upper() + " METHOD" not in label:
            raise ParseError(f"P2 Table 15: column {col} is {label!r}, expected {method} method")
    parts = [pd.DataFrame({
        "src_sheet": "Table 15", "src_row": rows.src_row, "data_year": 2022,
        "council_name": rows[1].str.strip(), "measure": measure,
        "version": "first_published", "method": method,
        "value": pd.to_numeric(rows[col], errors="coerce")}) for col, measure, method in spec]
    return pd.concat(parts, ignore_index=True)


def _paired(rows: pd.DataFrame, sheet: str, year: int, name_col, first_col) -> pd.DataFrame:
    """Original/Revised column pairs for the 8 measures, in MEASURES order."""
    parts = []
    for k, measure in enumerate(MEASURES):
        for j, version in enumerate(["original", "revised"]):
            parts.append(pd.DataFrame({
                "src_sheet": sheet, "src_row": rows.src_row, "data_year": year,
                "council_name": rows[name_col].astype(str).str.strip(),
                "measure": measure, "version": version, "method": "n/a",
                "value": pd.to_numeric(rows[first_col + 2 * k + j], errors="coerce")}))
    return pd.concat(parts, ignore_index=True)


def parse_2022_table16(path: Path) -> pd.DataFrame:
    """2021 original vs revised (two-row header: measure, then ORIGINAL/REVISED)."""
    df = _excel(path, "Table 16")
    hdr = df[df[1].astype("string").str.strip() == "LOCAL AUTHORITY"]
    if len(hdr) != 1:
        raise ParseError("P2 Table 16: header row not found once")
    sub = df.loc[hdr.index[0] + 1]
    labels = [str(sub[c]).strip().upper() for c in range(2, 18)]
    if labels != ["ORIGINAL", "REVISED"] * 8:
        raise ParseError(f"P2 Table 16: unexpected sub-header {labels}")
    top = " | ".join(str(hdr.iloc[0][c]).upper() for c in range(2, 18, 2))
    for word in ["GENERATED", "RECYCLED (TONNES)", "PERCENTAGE RECYCLED", "OTHER DIVERSION",
                 "LANDFILLED (TONNES)", "PERCENTAGE LANDFILLED", "CARBON"]:
        if word not in top:
            raise ParseError(f"P2 Table 16: header missing {word!r}")
    return _paired(_data_rows(df, 1, 2), "Table 16", 2021, 1, 2)


# --------------------------------------------------------------------- P3
def parse_2023_revisions(path: Path, expected_columns: int = 17) -> pd.DataFrame:
    """2023 original vs revised. The header names only 'Original'/'Revised',
    so measures are assigned by position and checked by guard V11."""
    df = _excel(path)
    if df.shape[1] - 1 != expected_columns:
        raise ParseError(f"P3: expected {expected_columns} columns, found {df.shape[1] - 1}")
    hdr = df[df[0].astype("string").str.strip() == "Local authority"]
    if len(hdr) != 1:
        raise ParseError("P3: header row 'Local authority' not found once")
    labels = [str(v).strip() for v in hdr.iloc[0, 2:].tolist()]
    if labels != ["Original", "Revised"] * 8:
        raise ParseError(f"P3: unexpected header {labels}")
    return _paired(_data_rows(df, 0, 1), "2023-hh-revisions", 2023, 0, 1)


# --------------------------------------------------------------------- P4
P4_COLUMNS = ["Local authority", "Generated (tonnes)", "Recycled (tonnes)", "Recycled (%)",
              "Other diversion from landfill (tonnes)", "Other diversion from landfill (%)",
              "Landfilled (tonnes)", "Landfilled (%)", "Carbon impact (tCO2e)", "2023 Recycled (%)"]


def parse_2024_summary(path: Path, expected_rows: int = 32) -> tuple[pd.DataFrame, pd.DataFrame]:
    df = _excel(path)
    hdr = df[df[0].astype("string").str.strip() == "Local authority"]
    if len(hdr) != 1:
        raise ParseError("P4: header row not found once")
    labels = [str(v).strip() for v in hdr.iloc[0, 1:].tolist()]
    if labels != P4_COLUMNS:
        raise ParseError(f"P4: unexpected columns {labels}")
    rows = _data_rows(df, 0, 1)
    if len(rows) != expected_rows:
        raise ParseError(f"P4: expected {expected_rows} councils, found {len(rows)}")
    summary = pd.DataFrame({
        "src_sheet": "summary-table", "src_row": rows.src_row, "data_year": 2024,
        "council_name": rows[0].str.strip(),
        **{m: pd.to_numeric(rows[i], errors="coerce") for m, i in zip(MEASURES, range(1, 9))},
    })
    restated = pd.DataFrame({
        "src_sheet": "summary-table", "src_row": rows.src_row, "data_year": 2023,
        "council_name": rows[0].str.strip(), "measure": "recycled_pct",
        "version": "restated", "method": "n/a",
        "value": pd.to_numeric(rows[9], errors="coerce"),
    })
    return summary, restated
