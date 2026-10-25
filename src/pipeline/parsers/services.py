"""Parser P15: household collection services by council (RQ1 context).

A hand-compiled snapshot (October 2026) from council web pages and Zero Waste
Scotland's recycling sorter, one row per council. It is not official data, so
every row carries a `confidence` rating and its source. The parser checks the
layout and the allowed values, and fails loudly if either changes.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from .sepa import ParseError

COLUMNS = ["council_code", "council_name", "residual_weeks", "residual_since", "residual_planned",
           "dry_recycling_containers", "glass_kerbside", "food_waste", "food_with_garden", "containers",
           "residual_source", "residual_source_date", "containers_source", "confidence", "notes"]

ALLOWED = {
    "residual_weeks": {"2", "3", "4"},                 # weeks between general-waste collections
    "dry_recycling_containers": {"1", "2", "3"},
    "glass_kerbside": {"Y", "N", "partial"},
    "food_waste": {"Y", "N", "partial"},
    "food_with_garden": {"Y", "N"},
    "confidence": {"high", "medium", "low"},
}
DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")        # 2016 | 2024-04 | 2025-03-30
APPROX_DATE = re.compile(r"^(c\.)?\d{4}(-\d{2}(-\d{2})?)?$")   # source dates may be approximate: c.2022
CODE = re.compile(r"^S12\d{6}$")


def parse_collection_services(path: Path, expected_rows: int = 32) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if list(df.columns) != COLUMNS:
        raise ParseError(f"P15: columns are {list(df.columns)}, expected {COLUMNS}")
    df = df.apply(lambda col: col.str.strip()).replace({"": None})
    if len(df) != expected_rows:
        raise ParseError(f"P15: expected {expected_rows} rows, found {len(df)}")
    if not df.council_code.map(lambda c: bool(c and CODE.match(c))).all():
        raise ParseError("P15: a council_code is not a council-area GSS code (S12......)")
    if df.council_code.duplicated().any():
        raise ParseError(f"P15: duplicate councils {sorted(df.council_code[df.council_code.duplicated()])}")
    for col, ok in ALLOWED.items():
        bad = sorted(set(df[col].dropna()) - ok)
        if bad:
            raise ParseError(f"P15: {col} has unexpected values {bad}; allowed {sorted(ok)}")
    if df.residual_weeks.isna().any():
        raise ParseError("P15: every council needs residual_weeks")
    if df.confidence.isna().any():
        raise ParseError("P15: every council needs a confidence rating")
    for col, pattern in (("residual_since", DATE), ("residual_source_date", APPROX_DATE)):
        bad = df.loc[df[col].notna() & ~df[col].fillna("").str.match(pattern), col].tolist()
        if bad:
            raise ParseError(f"P15: {col} has unexpected formats {bad}")
    df.insert(0, "src_row", df.index + 2)                  # row in the CSV, header = row 1
    for col in ("residual_weeks", "dry_recycling_containers"):
        df[col] = pd.to_numeric(df[col]).astype("Int64")
    return df
