"""Stage the four SEPA sources, assemble the council series and check it.

Assembly rule (spec, Table 2): each council-year comes from the most recent
release that holds it.

    2011-2020  statistics.gov.scot file   as published   sgov_vintage
    2021       2022 data tables, Table 16  revised        revised
    2022       2022 data tables, Table 1   new method     first_published
    2023       2023 revisions file         revised        revised
    2024       2024 summary table          current        current
    2025       2025 data tables, Table 1A  current        current

The 2025 release (27 Oct 2026) holds only the 2025 tonnes; it restates each
council's 2024 rate (no 2024 revision, checked by V22) but not the 2024 tonnes,
so 2024 stays with the 2024 summary table. SEPA dropped the carbon metric in 2025.

Every value from every release is also kept, in long form, in waste_versions.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from . import config
from .parsers import sepa

SCOTLAND = "S92000003"


@dataclass
class SepaBuild:
    staging: dict[str, pd.DataFrame] = field(default_factory=dict)
    versions: pd.DataFrame | None = None
    fact: pd.DataFrame | None = None
    seam: pd.DataFrame | None = None
    sgov_cy: pd.DataFrame | None = None
    unresolved: list[tuple[str, str]] = field(default_factory=list)


def _resolve(df: pd.DataFrame, name_map: dict[str, str], label: str, build: SepaBuild) -> pd.DataFrame:
    df = df.copy()
    df["council_code"] = df.council_name.map(name_map)
    for n in sorted(df.loc[df.council_code.isna(), "council_name"].unique()):
        build.unresolved.append((label, n))
    return df


def stage(name_map: dict[str, str], file_ids: dict[str, int]) -> SepaBuild:
    raw = config.raw_dir()
    src = config.sources()["sources"]
    b = SepaBuild()

    s = src["sepa_sgov"]
    sgov = sepa.parse_sgov(raw / s["path"], s.get("expected_rows"))
    sgov["src_file_id"] = file_ids["sepa_sgov"]
    b.staging["stg.sepa_sgov"] = sgov
    b.sgov_cy = sepa.sgov_council_year(sgov)

    f22 = raw / src["sepa_2022_tables"]["path"]
    t1, t1_restated = sepa.parse_2022_table1(f22)
    t15 = sepa.parse_2022_table15(f22)
    t16 = sepa.parse_2022_table16(f22)
    rev23 = sepa.parse_2023_revisions(raw / src["sepa_2023_revisions"]["path"],
                                      src["sepa_2023_revisions"].get("expected_columns", 17))
    s24, s24_restated = sepa.parse_2024_summary(raw / src["sepa_2024_summary"]["path"],
                                                src["sepa_2024_summary"].get("expected_rows", 32))

    s25, s25_restated = sepa.parse_2025_tables(raw / src["sepa_2025_tables"]["path"],
                                               src["sepa_2025_tables"].get("expected_rows", 32))

    ids = {"t1": file_ids["sepa_2022_tables"], "rev23": file_ids["sepa_2023_revisions"],
           "s24": file_ids["sepa_2024_summary"], "s25": file_ids["sepa_2025_tables"]}
    summary = pd.concat([t1.assign(src_file_id=ids["t1"]), s24.assign(src_file_id=ids["s24"]),
                         s25.assign(src_file_id=ids["s25"])], ignore_index=True)
    revision = pd.concat([
        t1_restated.assign(src_file_id=ids["t1"]),
        t15.assign(src_file_id=ids["t1"]),
        t16.assign(src_file_id=ids["t1"]),
        rev23.assign(src_file_id=ids["rev23"]),
        s24_restated.assign(src_file_id=ids["s24"]),
        s25_restated.assign(src_file_id=ids["s25"]),
    ], ignore_index=True)
    b.staging["stg.sepa_summary"] = _resolve(summary, name_map, "summary", b)
    b.staging["stg.sepa_revision"] = _resolve(revision, name_map, "revision", b)
    return b


def assemble(b: SepaBuild, release_of: dict[int, str]) -> None:
    """Build waste_versions, the council-year fact (32 x observed years) and the seam estimate."""
    series = config.sources()["series"]
    first, last = series["first_year"], series["last_observed_year"]
    summary = b.staging["stg.sepa_summary"]
    revision = b.staging["stg.sepa_revision"]

    # ---- waste_versions: long form, every release
    cy = b.sgov_cy
    sg = cy.melt(id_vars=["feature_code", "year"],
                 value_vars=[m for m in sepa.MEASURES if m in cy.columns],
                 var_name="measure", value_name="value")
    sg = sg.rename(columns={"feature_code": "council_code"}).assign(
        release_id="SEPA_SGOV", version="original", method="n/a",
        src_file_id=int(b.staging["stg.sepa_sgov"].src_file_id.iloc[0]),
        src_sheet=None, src_row=None)

    sm = summary.melt(id_vars=["council_code", "data_year", "src_file_id", "src_sheet", "src_row"],
                      value_vars=sepa.MEASURES, var_name="measure", value_name="value")
    sm = sm[~((sm.measure == "carbon_tco2e") & sm.value.isna())]       # no carbon metric from 2025 (and none in 2022 file)
    sm["version"] = sm.data_year.map({2022: "first_published", 2024: "current", 2025: "current"})
    sm["method"] = sm.data_year.map({2022: "new"}).fillna("n/a")
    sm["release_id"] = sm.src_file_id.map(release_of)

    rv = revision.copy()
    rv["release_id"] = rv.src_file_id.map(release_of)
    # Table 15 'new method' repeats Table 1; keep only its old-method values
    rv = rv[~((rv.src_sheet == "Table 15") & (rv.method == "new"))]

    cols = ["council_code", "year", "release_id", "version", "method", "measure", "value",
            "src_file_id", "src_sheet", "src_row"]
    v = pd.concat([
        sg[cols],
        sm.rename(columns={"data_year": "year"})[cols],
        rv.rename(columns={"data_year": "year"})[cols],
    ], ignore_index=True)
    b.versions = v.dropna(subset=["council_code"])

    # ---- fact: one row per council-year from the latest release
    pick = []
    sgy = cy[(cy.year >= first) & (cy.year <= min(2020, last))].assign(
        release_id="SEPA_SGOV", version_flag="sgov_vintage",
        src_file_id=int(b.staging["stg.sepa_sgov"].src_file_id.iloc[0]), src_sheet=None, src_row=None,
        carbon_tco2e=float("nan")).rename(columns={"feature_code": "council_code"})
    pick.append(sgy)

    def from_versions(year, release, version, method, flag):
        w = v[(v.year == year) & (v.release_id == release) & (v.version == version) & (v.method == method)]
        wide = w.pivot_table(index=["council_code", "src_file_id", "src_sheet", "src_row"],
                             columns="measure", values="value", aggfunc="first").reset_index()
        return wide.assign(year=year, release_id=release, version_flag=flag)

    plan = [(2021, "SEPA_2023", "revised", "n/a", "revised"),
            (2022, "SEPA_2023", "first_published", "new", "first_published"),
            (2023, "SEPA_2025", "revised", "n/a", "revised"),
            (2024, "SEPA_2025", "current", "n/a", "current"),
            (2025, "SEPA_2026", "current", "n/a", "current")]
    for year, release, version, method, flag in plan:
        if first <= year <= last:
            pick.append(from_versions(year, release, version, method, flag))

    fact = pd.concat(pick, ignore_index=True)
    fact = fact[fact.council_code != SCOTLAND]
    fact = fact.rename(columns={"recycled_pct": "recycling_rate_pub"})
    fact["src_row"] = fact.src_row.astype("Int64")
    b.fact = fact[["council_code", "year", "release_id", "version_flag", "generated_t", "recycled_t",
                   "other_diversion_t", "landfilled_t", "recycling_rate_pub", "carbon_tco2e",
                   "src_file_id", "src_sheet", "src_row"]].sort_values(["council_code", "year"])

    # ---- seam: 2021 original vs revised recycling rate, same table (Table 16)
    t16 = v[(v.year == 2021) & (v.src_sheet == "Table 16") & (v.measure == "recycled_pct")]
    seam = t16.pivot_table(index="council_code", columns="version", values="value").reset_index()
    seam = seam[seam.council_code != SCOTLAND]
    b.seam = seam.rename(columns={"original": "rate_2021_original", "revised": "rate_2021_revised"})[
        ["council_code", "rate_2021_original", "rate_2021_revised"]]
