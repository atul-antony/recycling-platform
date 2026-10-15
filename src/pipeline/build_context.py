"""Stage and curate the context sources: NRS population and land area, SIMD
deprivation, urban-rural classification, boundary areas, SEPA per-person.
All these sources carry GSS codes, so councils are matched on code (former
codes go through dw.council_code_map), never on name.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from . import config
from .parsers import context as p
from .parsers import lgbf as lg

SCOTLAND = "S92000003"


@dataclass
class ContextBuild:
    staging: dict[str, pd.DataFrame] = field(default_factory=dict)
    curated: dict[str, pd.DataFrame] = field(default_factory=dict)
    boundary_hectares: dict[str, float] = field(default_factory=dict)
    unknown_codes: list[tuple[str, str]] = field(default_factory=list)
    lgbf_indicators: pd.DataFrame | None = None


def stage(file_ids: dict[str, int], name_map: dict[str, str]) -> ContextBuild:
    raw = config.raw_dir()
    src = config.sources()["sources"]
    b = ContextBuild()

    def add(table, source_id, df):
        b.staging[table] = df.assign(src_file_id=file_ids[source_id])

    s = src["sepa_2024_per_person"]
    pp = p.parse_sepa_per_person(raw / s["path"])
    pp["council_code"] = pp.council_name.map(name_map)
    b.unknown_codes += [("stg.sepa_per_person", n) for n in pp.loc[pp.council_code.isna(), "council_name"]]
    add("stg.sepa_per_person", "sepa_2024_per_person", pp)

    s = src["nrs_time_series"]
    add("stg.nrs_population", "nrs_time_series",
        p.parse_nrs_time_series(raw / s["path"], s.get("sheet", "Table 3"), s.get("header_row", 5)))
    s = src["nrs_mid2025"]
    add("stg.nrs_area", "nrs_mid2025",
        p.parse_nrs_area(raw / s["path"], s.get("sheet", "Table 4"), s.get("header_row", 4)))
    s = src["simd_lookup"]
    add("stg.simd_dz", "simd_lookup", p.parse_simd(raw / s["path"], s["sheet"], s.get("expected_rows", 6976)))
    s = src["urc2020_dz"]
    add("stg.urc2020_dz", "urc2020_dz", p.parse_urc2020_dz(raw / s["path"], s.get("expected_rows", 6976)))
    s = src["urc2022_ca"]
    add("stg.urc2022_ca6", "urc2022_ca",
        p.parse_urc2022_ca(raw / s["path"], s.get("sheet", "CA6FOLD"), s.get("header_row", 3),
                           s.get("expected_rows", 32)))
    s = src["dz2011_lookup"]
    add("stg.dz2011_lookup", "dz2011_lookup",
        p.parse_dz2011(raw / s["path"], s.get("encoding", "latin-1"), s.get("expected_rows", 6976)))
    s = src["land_area"]
    add("stg.land_area", "land_area", p.parse_land_area(raw / s["path"]))
    s = src["boundaries"]
    add("stg.boundary_props", "boundaries", p.parse_boundaries(raw / s["path"], s.get("expected_rows", 32)))

    s = src["lgbf_cash"]
    lgb = lg.parse_lgbf(raw / s["path"], raw / src["lgbf_real"]["path"], s["indicators"])
    lgb["council_code"] = lgb.la_name.map(name_map)
    b.unknown_codes += [("stg.lgbf", n) for n in sorted(lgb.loc[lgb.council_code.isna(), "la_name"].unique())]
    add("stg.lgbf", "lgbf_cash", lgb)
    info = pd.read_csv(raw / src["lgbf_indicators"]["path"], encoding="utf-8-sig")
    info = info[info.Code.isin(s["indicators"])]
    b.lgbf_indicators = pd.DataFrame({
        "indicator_code": info.Code, "title": info.Title.str.strip(), "unit": info.Unit,
        "reporting_period": info.ReportingPeriod,
        "series_break": info.SeriesBreakText.fillna("").str.replace(r"\s+", " ", regex=True).str[:500]})
    return b


def curate(b: ContextBuild, councils: set[str], code_map: dict[str, str], years: set[int]) -> None:
    def conform(codes: pd.Series, label: str) -> pd.Series:
        out = codes.map(lambda c: code_map.get(c, c))
        for c in sorted(set(out) - councils - {SCOTLAND}):
            b.unknown_codes.append((label, c))
        return out

    # population: council areas, persons, years in dim_year
    pop = b.staging["stg.nrs_population"]
    pop = pop[(pop.area_type == "Council area") & (pop.sex == "Persons") & pop.year.isin(years)]
    b.curated["dw.fact_population"] = pd.DataFrame({
        "council_code": conform(pop.area_code, "nrs_population"), "year": pop.year,
        "population": pop.population, "release_id": "NRS_MYE2025"})

    # deprivation: SIMD 2020v2 quintile populations by council
    simd = b.staging["stg.simd_dz"].copy()
    simd["council_code"] = conform(simd.la_code, "simd")
    q = simd.pivot_table(index="council_code", columns="simd_quintile", values="population",
                         aggfunc="sum", fill_value=0)
    dep = pd.DataFrame({
        "council_code": q.index, "simd_version": "2020v2",
        "dz_count": simd.groupby("council_code").size().reindex(q.index).values,
        "pop_total": q.sum(axis=1).values,
        **{f"pop_q{i}": q.get(i, pd.Series(0, index=q.index)).values for i in range(1, 6)},
        "release_id": "SIMD_2020V2"})
    b.curated["dw.fact_deprivation"] = dep

    # rurality: URC 2022 published council shares
    u = b.staging["stg.urc2022_ca6"]
    b.curated["dw.fact_rurality"] = pd.DataFrame({
        "council_code": conform(u.ca_code, "urc2022"), "ur_scheme": "URC2022",
        "ur_class": u.ur_class, "share": u.share, "release_id": "URC_2022"})

    # land area: three sources, NRS primary
    a = b.staging["stg.nrs_area"]
    a = a[a.area_type == "Council area"]
    la = b.staging["stg.land_area"]
    la = la[la.geography_type == "Council Areas"]
    bd = b.staging["stg.boundary_props"]
    b.curated["dw.fact_land_area"] = pd.concat([
        pd.DataFrame({"council_code": conform(a.area_code, "nrs_area"), "source": "nrs",
                      "area_km2": a.area_km2, "is_primary": True, "release_id": "NRS_MYE2025"}),
        pd.DataFrame({"council_code": conform(la.geography_code, "land_area"), "source": "sg_land_2014",
                      "area_km2": la.hectares / 100, "is_primary": False, "release_id": "SG_LAND2014"}),
        pd.DataFrame({"council_code": conform(bd.code, "boundaries"), "source": "boundary",
                      "area_km2": bd.hectares / 100, "is_primary": False, "release_id": "SPATIALHUB_LA"}),
    ], ignore_index=True)
    b.boundary_hectares = dict(zip(conform(bd.code, "boundaries"), bd.hectares))

    # LGBF waste indicators: years inside dim_year only (ENV06 2010 is dropped)
    g = b.staging["stg.lgbf"]
    g = g[g.year.isin(years) & g.council_code.notna()]
    b.curated["dw.ref_lgbf_indicator"] = b.lgbf_indicators
    b.curated["dw.fact_lgbf_waste"] = pd.DataFrame({
        "council_code": g.council_code, "year": g.year, "indicator_code": g.indicator_code,
        "fin_year": g.fin_year, "value_cash": g.value_cash, "value_real": g.value_real,
        "numerator_cash": g.numerator_cash, "denominator": g.denominator, "release_id": "LGBF_2026"})
