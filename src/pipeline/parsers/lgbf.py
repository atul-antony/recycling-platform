"""Parser P13: Local Government Benchmarking Framework (Improvement Service).

Reads the cash and real-terms data tables, keeps the waste indicators and
joins them on indicator, council and year. LGBF labels years as financial
years ("2024-25"); `year` is the first calendar year of the label. For ENV06
that is the SEPA calendar year (checked by V17); for the costs it is the
financial year starting in April of `year`.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .sepa import ParseError

CASH = {"Indicators_Information_Code": "indicator_code", "LA_Information_LocalAuthority": "la_name",
        "LA_Data_LGBF_Year": "fin_year", "LA_Data_LA_IndicatorCash": "value_cash",
        "LA_Data_LA_Numerator_Cash": "numerator_cash", "LA_Data_LA_Den_Cash": "denominator",
        "Scotland_Data_Scotland_Indicator_Cash": "scotland_value_cash"}
REAL = {"Indicators_Information_Code": "indicator_code", "LA_Information_LocalAuthority": "la_name",
        "LA_Data_LGBF_Year": "fin_year", "LA_Data_LA_IndicatorReal": "value_real",
        "LA_Data_LA_Numerator_real": "numerator_real"}


def parse_lgbf(cash_path: Path, real_path: Path, indicators: list[str]) -> pd.DataFrame:
    cash = pd.read_csv(cash_path, encoding="utf-8-sig")
    real = pd.read_csv(real_path, encoding="utf-8-sig")
    for df, cols, label in [(cash, CASH, "cash"), (real, REAL, "real")]:
        missing = set(cols) - set(df.columns)
        if missing:
            raise ParseError(f"P13 {label}: missing columns {sorted(missing)}")
    cash = cash.assign(src_row=cash.index + 2)[["src_row", *CASH]].rename(columns=CASH)
    real = real[list(REAL)].rename(columns=REAL)
    cash = cash[cash.indicator_code.isin(indicators)]
    real = real[real.indicator_code.isin(indicators)]
    found = set(cash.indicator_code)
    if found != set(indicators):
        raise ParseError(f"P13: indicators not found: {sorted(set(indicators) - found)}")
    out = cash.merge(real, on=["indicator_code", "la_name", "fin_year"], how="left", validate="1:1")
    if out.value_real.isna().any():
        raise ParseError(f"P13: {int(out.value_real.isna().sum())} rows have no real-terms match")
    if not out.fin_year.str.match(r"^\d{4}-\d{2}$").all():
        raise ParseError("P13: unexpected year label format")
    out["year"] = out.fin_year.str[:4].astype(int)
    out["la_name"] = out.la_name.str.strip()
    return out
