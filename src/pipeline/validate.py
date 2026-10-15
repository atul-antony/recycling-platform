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
