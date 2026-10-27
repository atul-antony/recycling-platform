"""Validation rules for the SEPA series (spec Table 3, plan section 7).

Each rule returns a Result. 'stop' rules block the curated load; 'log' rules
write one audit.exception row per failing council-year and carry on.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

SCOTLAND = "S92000003"


@dataclass
class Result:
    rule_id: str
    table_name: str
    severity: str           # stop | log
    passed: bool
    rows_failed: int = 0
    detail: str = ""
    exceptions: list[dict] = field(default_factory=list)


def _exc(rule, r, expected, observed, release=None, note=""):
    return {"rule_id": rule, "council_code": r.council_code, "year": int(r.year),
            "release_id": release or getattr(r, "release_id", None),
            "expected": None if pd.isna(expected) else float(expected),
            "observed": None if pd.isna(observed) else float(observed),
            "diff": None if pd.isna(expected) or pd.isna(observed) else float(observed - expected),
            "note": note}


def v02_completeness(fact: pd.DataFrame, councils: set[str], years: range) -> Result:
    want = {(c, y) for c in councils for y in years}
    have = set(zip(fact.council_code, fact.year))
    missing, extra = want - have, have - want
    return Result("V02", "dw.fact_household_waste", "stop", not missing and not extra,
                  len(missing) + len(extra),
                  f"expected {len(want)} council-years, found {len(have)}; "
                  f"missing {sorted(missing)[:5]} extra {sorted(extra)[:5]}")


def v03_unique(fact: pd.DataFrame, versions: pd.DataFrame) -> list[Result]:
    d1 = fact.duplicated(["council_code", "year"]).sum()
    keys = ["council_code", "year", "release_id", "version", "method", "measure"]
    d2 = versions.duplicated(keys).sum()
    return [Result("V03", "dw.fact_household_waste", "stop", d1 == 0, int(d1), "council x year"),
            Result("V03", "dw.waste_versions", "stop", d2 == 0, int(d2), " x ".join(keys))]


def v04_names(unresolved: list[tuple[str, str]]) -> Result:
    return Result("V04", "stg.sepa_*", "stop", not unresolved, len(unresolved),
                  "; ".join(f"{t}: {n!r}" for t, n in unresolved)[:500])


def v05_ranges(fact: pd.DataFrame) -> Result:
    t = ["generated_t", "recycled_t", "other_diversion_t", "landfilled_t"]
    bad_t = (fact[t] < 0).any(axis=1)
    bad_r = ~fact.recycling_rate_pub.between(0, 100)
    nulls = fact[t + ["recycling_rate_pub"]].isna().any(axis=1)
    bad = bad_t | bad_r | nulls
    return Result("V05", "dw.fact_household_waste", "stop", not bad.any(), int(bad.sum()),
                  "tonnages >= 0, rate 0-100, no missing values")


def v06_balance(fact: pd.DataFrame, known: pd.DataFrame, tol: float = 1.0) -> Result:
    f = fact.copy()
    f["dest"] = f.recycled_t + f.other_diversion_t + f.landfilled_t
    f["diff"] = f.dest - f.generated_t
    bad = f[f["diff"].abs() > tol]
    k = set()
    for r in known[known.rule_id == "V06"].itertuples():
        for y in range(int(r.year_from), int(r.year_to) + 1):
            k.add((r.council_code, y, r.release_id))
    exc = []
    for r in bad.itertuples():
        e = _exc("V06", r, r.generated_t, r.dest,
                 note="recycled + other diversion + landfilled vs generated (tonnes)")
        e["known"] = (r.council_code, int(r.year), r.release_id) in k
        exc.append(e)
    n_known = sum(e["known"] for e in exc)
    return Result("V06", "dw.fact_household_waste", "log", bad.empty, len(bad),
                  f"|imbalance| > {tol} t in {len(bad)} council-years ({n_known} documented)", exc)


def v07_rate(fact: pd.DataFrame, tol: float = 0.1) -> Result:
    f = fact.copy()
    f["calc"] = f.recycled_t / f.generated_t * 100
    bad = f[(f.calc - f.recycling_rate_pub).abs() > tol]
    exc = [_exc("V07", r, r.recycling_rate_pub, r.calc, note="recalculated vs published rate (pp)")
           for r in bad.itertuples()]
    worst = (f.calc - f.recycling_rate_pub).abs().max()
    return Result("V07", "dw.fact_household_waste", "log", bad.empty, len(bad),
                  f"tolerance {tol} pp; largest difference {worst:.3f} pp", exc)


def v09_scotland(versions: pd.DataFrame, tol: float = 1.0) -> Result:
    """Council sums vs SEPA's own Scotland row, wherever a release has one.

    Releases published in whole tonnes can differ by up to 32 x 0.5 = 16 t
    through rounding alone, so their tolerance is 16 t; otherwise `tol`."""
    t = versions[versions.measure.isin(["generated_t", "recycled_t", "other_diversion_t",
                                        "landfilled_t"])]
    keys = ["year", "release_id", "version", "method", "measure"]
    scot = t[t.council_code == SCOTLAND].set_index(keys).value
    councils = t[t.council_code != SCOTLAND].groupby(keys).value.agg(["sum", "count"])
    j = councils.join(scot.rename("scotland"), how="inner")
    j = j[j["count"] == 32]
    j["diff"] = j["sum"] - j["scotland"]
    whole = t.groupby(keys).value.apply(lambda s: bool((s.dropna() % 1 == 0).all()))
    j["tol"] = [16.0 if whole.get(k, False) else tol for k in j.index]
    bad = j[j["diff"].abs() > j["tol"]].reset_index()
    exc = [{"rule_id": "V09", "council_code": SCOTLAND, "year": int(r.year),
            "release_id": r.release_id, "expected": float(r.scotland), "observed": float(r.sum),
            "diff": float(r.diff), "note": f"sum of 32 councils, {r.measure} ({r.version})"}
           for r in bad.itertuples()]
    return Result("V09", "dw.waste_versions", "log", bad.empty, len(bad),
                  f"{len(j)} release/measure totals compared, tolerance {tol} t "
                  f"(16 t for whole-tonne releases)", exc)


def v10_restated(versions: pd.DataFrame, tol: float = 0.1) -> list[Result]:
    """A later file's restated rate agrees with the revision it restates."""
    out = []
    for year, release in [(2023, "SEPA_2025"), (2021, "SEPA_2023")]:
        p = versions[(versions.year == year) & (versions.release_id == release) &
                     (versions.measure == "recycled_pct") &
                     (versions.version.isin(["revised", "restated"])) &
                     (versions.council_code != SCOTLAND)]
        w = p.pivot_table(index="council_code", columns="version", values="value")
        bad = w[(w.revised - w.restated).abs() > tol]
        exc = [{"rule_id": "V10", "council_code": c, "year": year, "release_id": release,
                "expected": float(r.revised), "observed": float(r.restated),
                "diff": float(r.restated - r.revised), "note": "restated vs revised rate (pp)"}
               for c, r in bad.iterrows()]
        out.append(Result("V10", f"waste_versions {year}", "log", bad.empty and len(w) == 32,
                          len(bad), f"{len(w)} councils compared, tolerance {tol} pp", exc))
    return out


def v11_positional(versions: pd.DataFrame, tol: float = 0.1) -> Result:
    """P3 maps columns by position. If the mapping is right, revised recycled
    / revised generated reproduces the revised rate for every row."""
    p = versions[(versions.year == 2023) & (versions.release_id == "SEPA_2025") &
                 (versions.version.isin(["original", "revised"]))]
    w = p.pivot_table(index=["council_code", "version"], columns="measure", values="value")
    # Each % column must equal its own tonnes / generated. This tests the
    # position of every measure without depending on the tonnages balancing
    # (imbalance is V06's job; Orkney's shares do not sum to 100 in SEPA's file).
    bad = pd.Series(False, index=w.index)
    for t, pct in [("recycled_t", "recycled_pct"), ("other_diversion_t", "other_diversion_pct"),
                   ("landfilled_t", "landfilled_pct")]:
        bad |= ((w[t] / w.generated_t * 100) - w[pct]).abs() > tol
    return Result("V11", "stg.sepa_revision (2023)", "stop", not bad.any() and len(w) == 66,
                  int(bad.sum()), f"{len(w)} rows checked (33 areas x 2 versions); "
                  f"each % = its tonnes / generated within {tol} pp")


def v_t15_matches_t1(versions: pd.DataFrame, staging_revision: pd.DataFrame) -> Result:
    """Table 15's new-method figures equal Table 1's (Table 15 'new' is dropped as a repeat)."""
    t15 = staging_revision[(staging_revision.src_sheet == "Table 15") &
                           (staging_revision.method == "new")]
    t1 = versions[(versions.year == 2022) & (versions.release_id == "SEPA_2023") &
                  (versions.method == "new") & (versions.version == "first_published")]
    m = t15.merge(t1, on=["council_code", "measure"], suffixes=("_15", "_1"))
    bad = (m.value_15 - m.value_1).abs() > 1e-6
    return Result("V12a", "stg.sepa_revision (Table 15)", "log", not bad.any() and len(m) == 132,
                  int(bad.sum()), f"{len(m)} values compared")


# ======================================================== context sources
def v04_codes(unknown: list[tuple[str, str]]) -> Result:
    return Result("V04", "context sources", "stop", not unknown, len(unknown),
                  "every code / name resolves to dim_council; " +
                  "; ".join(f"{t}: {c!r}" for t, c in unknown)[:400])


def v08_population(stg_pop: pd.DataFrame, fact_pop: pd.DataFrame, nrs_area: pd.DataFrame,
                   councils: set[str], years: list[int]) -> list[Result]:
    """32 councils sum to Scotland in every year; every council-year present;
    the mid-2025 table agrees with the time series."""
    p = stg_pop[stg_pop.sex == "Persons"]
    ca = p[p.area_type == "Council area"].groupby("year").population.sum()
    sc = p[p.area_type == "Country"].set_index("year").population
    diff = (ca - sc).dropna()
    bad = diff[diff != 0]
    r1 = Result("V08", "stg.nrs_population", "stop", bad.empty and len(diff) > 0, len(bad),
                f"{len(diff)} years ({diff.index.min()}-{diff.index.max()}): council sum = Scotland"
                + (f"; differs in {list(bad.index)[:5]}" if len(bad) else ""))
    want = {(c, y) for c in councils for y in years}
    have = set(zip(fact_pop.council_code, fact_pop.year))
    miss = sorted(want - have)
    r2 = Result("V08", "dw.fact_population", "stop", not miss, len(miss),
                f"{len(want)} council-years required for the waste series; missing {miss[:5]}")
    t4 = nrs_area[nrs_area.area_type == "Council area"].set_index("area_code").population
    ts = p[(p.area_type == "Council area") & (p.year == 2025)].set_index("area_code").population
    j = pd.concat([t4.rename("t4"), ts.rename("ts")], axis=1).dropna()
    d = j[j.t4 != j.ts]
    exc = [{"rule_id": "V08", "council_code": c, "year": 2025, "release_id": "NRS_MYE2025",
            "expected": float(r.ts), "observed": float(r.t4), "diff": float(r.t4 - r.ts),
            "note": "mid-2025 Table 4 population vs time series"} for c, r in d.iterrows()]
    r3 = Result("V08b", "stg.nrs_area", "log", d.empty and len(j) == 32, len(d),
                f"{len(j)} councils: mid-2025 Table 4 = time-series 2025", exc)
    return [r1, r2, r3]


def v12_datazones(simd: pd.DataFrame, urc20: pd.DataFrame, dz11: pd.DataFrame) -> list[Result]:
    s, u, z = set(simd.dz_code), set(urc20.dz_code), set(dz11.dz_code)
    same = s == u == z and len(s) == 6976
    r1 = Result("V12", "data zones", "stop", same, len(s ^ u) + len(s ^ z),
                f"6,976 identical 2011 data zones in SIMD, URC 2020 and the 2011 lookup: "
                f"{len(s)}/{len(u)}/{len(z)}")
    m = simd[["dz_code", "la_code"]].merge(dz11[["dz_code", "la_code"]], on="dz_code", suffixes=("_s", "_z"))
    bad = m[m.la_code_s != m.la_code_z]
    r2 = Result("V12", "data zone -> council", "stop", bad.empty, len(bad),
                f"{len(m)} data zones: SIMD council = 2011 lookup council")
    return [r1, r2]


def v13_rurality(rur: pd.DataFrame, simd: pd.DataFrame, urc20: pd.DataFrame,
                 councils: set[str], pp_tol: float = 5.0) -> list[Result]:
    s = rur.groupby("council_code").share.sum()
    bad = s[(s - 1).abs() > 0.001]
    r1 = Result("V13", "dw.fact_rurality", "stop",
                bad.empty and set(s.index) == councils and len(rur) == 192, len(bad),
                f"{len(s)} councils x 6 classes; shares sum to 1 (+/-0.001)")
    # cross-check: URC 2020 class of each 2011 data zone, weighted by SIMD (2017) population
    d = simd[["dz_code", "la_code", "population"]].merge(urc20[["dz_code", "ur6fold"]], on="dz_code")
    alt = d.groupby(["la_code", "ur6fold"]).population.sum() / d.groupby("la_code").population.sum()
    alt = alt.rename("share_2020").reset_index().rename(columns={"la_code": "council_code",
                                                                 "ur6fold": "ur_class"})
    j = rur.merge(alt, on=["council_code", "ur_class"], how="left").fillna({"share_2020": 0})
    j["diff_pp"] = (j.share - j.share_2020) * 100
    big = j[j.diff_pp.abs() > pp_tol]
    exc = [{"rule_id": "V13b", "council_code": r.council_code, "year": 2022, "release_id": "URC_2022",
            "expected": float(r.share_2020 * 100), "observed": float(r.share * 100),
            "diff": float(r.diff_pp), "note": f"class {int(r.ur_class)}: URC 2022 % vs URC 2020 data-zone build %"}
           for r in big.itertuples()]
    r2 = Result("V13b", "dw.fact_rurality vs URC 2020", "log", big.empty, len(big),
                f"council-class shares differing by > {pp_tol} pp: {len(big)} of {len(j)}; "
                f"largest {j.diff_pp.abs().max():.1f} pp", exc)
    return [r1, r2]


def v14_deprivation(dep: pd.DataFrame, simd: pd.DataFrame, councils: set[str]) -> Result:
    ok = (set(dep.council_code) == councils and int(dep.pop_total.sum()) == int(simd.population.sum())
          and int(dep.dz_count.sum()) == len(simd))
    share = dep.pop_q1 / dep.pop_total
    ok &= bool(share.between(0, 1).all())
    return Result("V14", "dw.fact_deprivation", "stop", ok, 0 if ok else 1,
                  f"{len(dep)} councils; {int(dep.dz_count.sum())} data zones; population "
                  f"{int(dep.pop_total.sum()):,} = SIMD total; Q1 share "
                  f"{share.min():.3f}-{share.max():.3f}")


def v15_per_person(fact: pd.DataFrame, pop: pd.DataFrame, pp: pd.DataFrame, rel_tol: float = 0.01,
                   year: int = 2024, release: str = "SEPA_2025") -> Result:
    """Our tonnes per person (SEPA tonnes / NRS population) vs SEPA's per-person table for `year`."""
    f = fact[fact.year == year][["council_code", "generated_t"]].merge(
        pop[pop.year == year][["council_code", "population"]], on="council_code")
    f["ours"] = f.generated_t.astype(float) / f.population.astype(float)
    j = f.merge(pp[["council_code", "generated_tpp"]], on="council_code")
    j["rel"] = (j.ours - j.generated_tpp) / j.generated_tpp
    bad = j[j.rel.abs() > rel_tol]
    exc = [{"rule_id": "V15", "council_code": r.council_code, "year": year, "release_id": release,
            "expected": float(r.generated_tpp), "observed": float(round(r.ours, 4)),
            "diff": float(round(r.ours - r.generated_tpp, 4)),
            "note": f"generated tonnes per person: SEPA table vs SEPA tonnes / NRS mid-{year}"}
           for r in bad.itertuples()]
    return Result("V15", f"SEPA per-person {year}", "log", bad.empty and len(j) == 32, len(bad),
                  f"{len(j)} councils compared, tolerance {rel_tol:.0%}: {len(j) - len(bad)} within; "
                  f"largest {j.rel.abs().max():.2%}", exc)


def v16_land_area(area: pd.DataFrame, rel_tol: float = 0.01) -> Result:
    """NRS (primary) vs SG 2014 land area must agree within rel_tol. The
    boundary file is reported only: it measures to a different coastline and
    includes some water, so it runs larger (not used for density)."""
    w = area.pivot_table(index="council_code", columns="source", values="area_km2")
    sg = (w.sg_land_2014 / w.nrs - 1)
    bd = (w.boundary / w.nrs - 1)
    big = sg[sg.abs() > rel_tol]
    exc = [{"rule_id": "V16", "council_code": c, "year": None, "release_id": "SG_LAND2014",
            "expected": float(w.loc[c, "nrs"]), "observed": float(w.loc[c, "sg_land_2014"]),
            "diff": float(sg[c] * 100), "note": "land area: SG 2014 vs NRS primary (% difference)"}
           for c in big.index]
    primary = area[area.is_primary].council_code
    ok_primary = primary.is_unique and len(primary) == 32
    return Result("V16", "dw.fact_land_area", "log" if ok_primary else "stop",
                  big.empty and ok_primary, len(big),
                  f"NRS vs SG 2014 max {sg.abs().max():.2%} (tolerance {rel_tol:.0%}); boundary file "
                  f"vs NRS mean {bd.abs().mean():.1%}, max {bd.abs().max():.1%} (info only)", exc)


def v17_lgbf_recycling(lgbf: pd.DataFrame, fact: pd.DataFrame, tol: float = 0.1) -> Result:
    """LGBF ENV06 (SEPA rate re-published by the Improvement Service) vs our series.
    Confirms the year mapping and shows where LGBF holds an older SEPA vintage."""
    e = lgbf[lgbf.indicator_code == "ENV06"][["council_code", "year", "value_cash"]]
    j = e.merge(fact[["council_code", "year", "recycling_rate_pub", "version_flag"]], on=["council_code", "year"])
    j["diff"] = j.value_cash.astype(float) * 100 - j.recycling_rate_pub.astype(float)
    bad = j[j["diff"].abs() > tol]
    exc = [{"rule_id": "V17", "council_code": r.council_code, "year": int(r.year), "release_id": "LGBF_2026",
            "expected": float(r.recycling_rate_pub), "observed": float(round(r.value_cash * 100, 3)),
            "diff": float(round(r.diff, 3)), "note": f"LGBF ENV06 vs SEPA rate ({r.version_flag}), pp"}
           for r in bad.itertuples()]
    by_year = bad.groupby("year").size().to_dict()
    return Result("V17", "dw.fact_lgbf_waste ENV06", "log", bad.empty, len(bad),
                  f"{len(j)} council-years compared, tolerance {tol} pp; {len(j) - len(bad)} agree; "
                  f"differences by year {by_year}", exc)


def v18_lgbf_coverage(lgbf: pd.DataFrame, councils: set[str]) -> Result:
    """Each waste indicator: all 32 councils in every year it is published."""
    gaps = []
    for code, g in lgbf.groupby("indicator_code"):
        for y, gy in g.groupby("year"):
            miss = councils - set(gy.council_code)
            if miss:
                gaps.append(f"{code} {y}: {len(miss)} missing")
    spans = {c: f"{g.year.min()}-{g.year.max()}" for c, g in lgbf.groupby("indicator_code")}
    return Result("V18", "dw.fact_lgbf_waste", "stop", not gaps, len(gaps),
                  f"years by indicator {spans}; " + ("; ".join(gaps)[:300] if gaps else "no gaps"))


def v19_o5(conn) -> Result:
    """O5 views: 3 comparisons x 32 councils, both rates present, and each 'after' rate is the
    value used in the series (2021 revised, 2022 new method, 2023 revised)."""
    from sqlalchemy import text
    rows = conn.execute(text("""
        SELECT o.comparison, COUNT(*) AS n,
               COUNT(*) FILTER (WHERE o.rate_before IS NULL OR o.rate_after IS NULL) AS missing,
               COUNT(*) FILTER (WHERE ABS(o.rate_after - f.recycling_rate_pub) > 0.00005  -- fact rate is NUMERIC(9,4)
                                   OR f.recycling_rate_pub IS NULL) AS not_series
        FROM dw.v_o5_council o
        LEFT JOIN dw.fact_household_waste f ON f.council_code = o.council_code AND f.year = o.year
        GROUP BY o.comparison ORDER BY o.comparison""")).all()
    got = {r.comparison: r for r in rows}
    bad = [f"{c}: {r.n} councils, {r.missing} missing, {r.not_series} differ from series"
           for c, r in got.items() if r.n != 32 or r.missing or r.not_series]
    if set(got) != {"M22", "R21", "R23"}:
        bad.append(f"comparisons found: {sorted(got)}")
    return Result("V19", "dw.v_o5_council", "stop", not bad, len(bad),
                  "; ".join(bad) if bad else "M22, R21, R23: 32 councils each; after-rates = series values")


def v22_no_2024_revision(versions: pd.DataFrame, tol: float = 0.1) -> Result:
    """The 2025 release says the 2024 council data were not revised. It restates each
    council's 2024 recycling rate, which must equal the 2024 release's (3 dp vs 1 dp)."""
    def rate(release, version):
        w = versions[(versions.year == 2024) & (versions.release_id == release) &
                     (versions.version == version) & (versions.measure == "recycled_pct") &
                     (versions.council_code != SCOTLAND)]
        return w.set_index("council_code").value.astype(float)
    j = pd.concat([rate("SEPA_2025", "current").rename("published"),
                   rate("SEPA_2026", "restated").rename("restated")], axis=1)
    bad = j[(j.published - j.restated).abs().gt(tol) | j.isna().any(axis=1)]
    exc = [{"rule_id": "V22", "council_code": c, "year": 2024, "release_id": "SEPA_2026",
            "expected": None if pd.isna(r.published) else float(r.published),
            "observed": None if pd.isna(r.restated) else float(r.restated),
            "diff": None if r.isna().any() else float(r.restated - r.published),
            "note": "2024 rate: 2025 release vs 2024 release (pp)"} for c, r in bad.iterrows()]
    return Result("V22", "waste_versions 2024", "log", bad.empty and len(j) == 32, len(bad),
                  f"{len(j)} councils compared, tolerance {tol} pp; 2024 not revised" if bad.empty
                  else f"{len(bad)} councils differ between the 2024 and 2025 releases", exc)


def v23_national(series: pd.DataFrame, charts: pd.DataFrame, rate_tol: float = 0.05, t_tol: float = 1.0) -> Result:
    """Scotland 2011-2024 in the 2025 workbook equals the 2024 release's chart files
    (rate within 0.05 pp, tonnes within 1 t): no earlier year was restated nationally."""
    j = series.merge(charts, on="year", suffixes=("_new", "_old"))
    bad = j[((j.recycling_rate_pct_new - j.recycling_rate_pct_old).abs() > rate_tol)
            | ((j.generated_t_new - j.generated_t_old).abs() > t_tol)
            | ((j.recycled_t_new - j.recycled_t_old).abs() > t_tol)
            | ((j.other_diversion_t_new - j.other_diversion_t_old).abs() > t_tol)]
    return Result("V23", "stg.sepa_national", "log", bad.empty and len(j) == len(charts), len(bad),
                  f"{len(j)} years compared (2025 workbook vs 2024 charts)" if bad.empty
                  else f"years differing: {sorted(bad.year)}")
