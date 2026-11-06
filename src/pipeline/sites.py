"""Waste sites and capacity (SEPA Waste Capacity Maps): stage, curate and check.

Licensed waste sites (P17) and the landfill table (P18), 2015-2025, one row per
site per year. The group treats them as descriptive context about waste
infrastructure by council, outside the drivers regression (docs/facilities_capacity.md):
they record permitted capacity and operating status, not what households do,
and Raj's specification fixes the regression predictors in advance.

Nothing in the published rows is corrected. Where a row cannot be attributed to
a council (mobile plant), or a coordinate is not a Scottish location, the row is
kept or flagged and the count is reported by rule V25.

Rules:
  V24 (stop)  staging integrity: row counts, every year present, keys unique,
              every council name resolved, curated rows reconcile with the file
  V25 (log)   source anomalies, counted and listed in the detail (not corrected)
  V26 (stop)  the council-year views reconcile with the curated tables and with
              an independent pandas calculation from the file
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd
from sqlalchemy import text

from . import config
from .parsers import sites as p
from .validate import Result

UNATTRIBUTED = "Scotland"               # SEPA's label for mobile plant with no fixed site
# A site's activity text lists its activities separated by " / ". Eight groups are flagged.
ACTIVITY_FLAGS = {
    "civic_amenity": {"civic amenity"},
    "transfer_station": {"transfer station"},
    "composting": {"composting"},
    "anaerobic_digestion": {"anaerobic digestion"},
    "incineration": {"incineration", "co-incineration"},
    "landfill": {"landfill"},            # "Landfill (not operational)" is a different token and is not flagged
    "metal_recycler": {"metal recycler"},
    "other_treatment": {"other treatment"},
}
# Scotland, with a margin: latitude 54.5 to 61.0, longitude -8.7 to -0.7
LAT_RANGE, LON_RANGE = (54.5, 61.0), (-8.7, -0.7)
LICENSED_KEY = ["year", "permit_number", "activity", "waste_type"]
LICENSED_DATA = ["year", "permit_number", "operator_organisation", "site_name_address", "local_authority",
                 "annual_capacity_t", "waste_type", "inputs_t", "outputs_t", "status", "activity",
                 "longitude", "latitude"]


@dataclass
class Sites:
    staging: dict[str, pd.DataFrame] = field(default_factory=dict)
    curated: dict[str, pd.DataFrame] = field(default_factory=dict)
    unresolved: list[tuple[str, str]] = field(default_factory=list)
    notes: dict[str, object] = field(default_factory=dict)


def stage(file_ids: dict[str, int], name_map: dict[str, str]) -> Sites:
    src = config.sources()["sources"]
    lic, lf = src["sepa_sites_licensed"], src["sepa_sites_landfill"]
    L = p.parse_licensed(config.raw_dir() / lic["path"], lic["expected_rows"])
    G = p.parse_landfill(config.raw_dir() / lf["path"], lf["expected_rows"])
    b = Sites()
    for source, df in (("sepa_sites_licensed", L), ("sepa_sites_landfill", G)):
        names = set(df.local_authority) - set(name_map) - {UNATTRIBUTED}
        b.unresolved += [(source, n) for n in sorted(names)]
    b.staging["stg.sepa_site_licensed"] = L.assign(src_file_id=file_ids["sepa_sites_licensed"])
    b.staging["stg.sepa_site_landfill"] = G.assign(src_file_id=file_ids["sepa_sites_landfill"])
    return b


def _flags(activity: pd.Series) -> pd.DataFrame:
    tokens = activity.fillna("").map(lambda a: {t.strip().lower() for t in a.split(" / ")})
    return pd.DataFrame({f: tokens.map(lambda t, k=keys: bool(t & k)) for f, keys in ACTIVITY_FLAGS.items()})


def _coords(lat: pd.Series, lon: pd.Series) -> pd.Series:
    """'ok' | 'missing' | 'invalid' (not a Scottish location). Invalid values are not kept."""
    ok = lat.between(*LAT_RANGE) & lon.between(*LON_RANGE)
    missing = lat.isna() | lon.isna()
    return pd.Series(["missing" if m else ("ok" if g else "invalid") for m, g in zip(missing, ok)], index=lat.index)


def curate(b: Sites, name_map: dict[str, str], release_id: str) -> None:
    L = b.staging["stg.sepa_site_licensed"]
    G = b.staging["stg.sepa_site_landfill"]
    b.notes["licensed_rows"], b.notes["landfill_rows"] = len(L), len(G)

    dupe = L.duplicated(subset=LICENSED_DATA, keep="first")
    b.notes["licensed_duplicates"] = L.loc[dupe, "src_row"].tolist()
    unattributed = (L.local_authority == UNATTRIBUTED) & ~dupe
    b.notes["licensed_unattributed"] = L.loc[unattributed, "src_row"].tolist()
    keep = L[~dupe & ~unattributed].copy()
    keep["council_code"] = keep.local_authority.map(name_map)
    keep["coords_status"] = _coords(keep.latitude, keep.longitude)
    bad = keep.coords_status != "ok"
    keep.loc[bad, ["latitude", "longitude"]] = None
    lic = pd.concat([keep, _flags(keep.activity)], axis=1)
    b.curated["dw.fact_licensed_site"] = lic.assign(release_id=release_id)[[
        "src_file_id", "src_row", "year", "permit_number", "council_code", "activity", "waste_type", "status",
        "annual_capacity_t", "inputs_t", "outputs_t", "latitude", "longitude", "coords_status",
        *ACTIVITY_FLAGS, "release_id"]].reset_index(drop=True)

    lf = G.copy()
    lf["council_code"] = lf.local_authority.map(name_map)
    lf["coords_status"] = _coords(lf.latitude, lf.longitude)
    bad = lf.coords_status != "ok"
    lf.loc[bad, ["latitude", "longitude"]] = None
    b.curated["dw.fact_landfill_site"] = lf.assign(release_id=release_id)[[
        "src_file_id", "src_row", "year", "permit_number", "council_code", "status", "landfill_type",
        "annual_capacity_t", "lifetime_capacity_t", "remaining_capacity_t", "waste_accepted_t", "ceasing_date",
        "latitude", "longitude", "coords_status", "release_id"]].reset_index(drop=True)


def check_stage(b: Sites, councils: set[str]) -> Result:
    """V24: the staged files are complete and the curated rows reconcile with them."""
    L, G = b.staging["stg.sepa_site_licensed"], b.staging["stg.sepa_site_landfill"]
    cl, cg = b.curated["dw.fact_licensed_site"], b.curated["dw.fact_landfill_site"]
    problems = []
    for name, df in (("licensed", L), ("landfill", G)):
        years = sorted(df.year.unique())
        if years != list(range(years[0], years[-1] + 1)):
            problems.append(f"{name}: years {years} are not consecutive")
    if sorted(L.year.unique()) != sorted(G.year.unique()):
        problems.append("licensed and landfill files cover different years")
    if b.unresolved:
        problems.append(f"council names not resolved: {b.unresolved}")
    if len(cl) != len(L) - len(b.notes["licensed_duplicates"]) - len(b.notes["licensed_unattributed"]):
        problems.append("licensed rows do not reconcile with the file")
    if len(cg) != len(G):
        problems.append("landfill rows do not reconcile with the file")
    if cl.duplicated(subset=LICENSED_KEY).any():
        problems.append(f"licensed key {LICENSED_KEY} not unique after removing exact duplicates")
    if cg.duplicated(subset=["year", "permit_number"]).any():
        problems.append("landfill (year, permit) not unique")
    for name, df in (("licensed", cl), ("landfill", cg)):
        stray = sorted(set(df.council_code.dropna()) - councils)
        if stray or df.council_code.isna().any():
            problems.append(f"{name}: council codes missing or unknown {stray}")
    years_n = f"{int(L.year.min())}-{int(L.year.max())}"
    detail = (f"{len(L):,} licensed + {len(G):,} landfill rows, {years_n}; every council name resolved; "
              f"curated {len(cl):,} + {len(cg):,} rows reconcile with the files") if not problems else "; ".join(problems)
    return Result("V24", "stg.sepa_site_*", "stop", not problems, len(problems), detail)


def anomalies(b: Sites) -> Result:
    """V25: source anomalies, counted. Nothing is corrected."""
    L, G = b.staging["stg.sepa_site_licensed"], b.staging["stg.sepa_site_landfill"]
    cl, cg = b.curated["dw.fact_licensed_site"], b.curated["dw.fact_landfill_site"]
    items = {
        "exact duplicate licensed rows dropped": len(b.notes["licensed_duplicates"]),
        "licensed rows not tied to a council (mobile plant)": len(b.notes["licensed_unattributed"]),
        "licensed coordinates invalid": int((cl.coords_status == "invalid").sum()),
        "licensed coordinates missing": int((cl.coords_status == "missing").sum()),
        "landfill coordinates invalid": int((cg.coords_status == "invalid").sum()),
        "landfill remaining capacity > lifetime capacity": int((G.remaining_capacity_t > G.lifetime_capacity_t).sum()),
        "landfill waste accepted > annual capacity": int((G.waste_accepted_t > G.annual_capacity_t).sum()),
        "landfill remaining capacity columns differ (rounding)": int(
            ((G.remaining_capacity_t - G.remaining_capacity_alt_t).abs() > 0).sum()),
        "landfill annual capacity columns differ": int(((G.annual_capacity_t - G.annual_capacity_alt_t).abs() > 0).sum()),
    }
    # operational landfill permits (landfill table) with no licensed-site row in the same year
    op = G[G.status == "Operational"][["year", "permit_number"]].drop_duplicates()
    lic = L[["year", "permit_number"]].drop_duplicates()
    missing = op.merge(lic, how="left", indicator=True).query("_merge == 'left_only'")
    items["operational landfill permit-years missing from the licensed file"] = len(missing)
    detail = "; ".join(f"{k}: {v}" for k, v in items.items() if v)
    return Result("V25", "dw.fact_licensed_site / dw.fact_landfill_site", "log", not any(items.values()),
                  int(sum(items.values())), detail or "no anomalies")


def check_views(conn, b: Sites) -> Result:
    """V26: the council-year views reconcile with the curated tables, and with pandas from the file."""
    L, G = b.staging["stg.sepa_site_licensed"], b.staging["stg.sepa_site_landfill"]
    problems = []
    years = sorted(L.year.unique())
    n_fac = conn.execute(text("SELECT COUNT(*) FROM bi.facility_council_year")).scalar()
    n_lf = conn.execute(text("SELECT COUNT(*) FROM bi.landfill_council_year")).scalar()
    if n_fac != 32 * len(years) or n_lf != 32 * len(years):
        problems.append(f"views hold {n_fac} / {n_lf} rows, expected {32 * len(years)} each (32 councils x {len(years)} years)")
    # licences: Scotland-wide operational licences per year, view vs file (councils only)
    view = dict(conn.execute(text(
        "SELECT year, SUM(operational_licences) FROM bi.facility_council_year GROUP BY year")).all())
    lic = L[(L.status == "Operational") & (L.local_authority != UNATTRIBUTED)]
    pandas_n = lic.drop_duplicates(["year", "permit_number", "local_authority"]).groupby("year").size()
    # a permit counted once per council-year in the view; the same permit never spans two councils in one year here
    bad = [y for y in years if int(view.get(y, 0)) != int(pandas_n.get(y, 0))]
    if bad:
        problems.append(f"operational licences differ from the file in {bad}")
    # landfill: remaining capacity of operational sites per year, view vs file
    vr = dict(conn.execute(text(
        "SELECT year, SUM(remaining_capacity_t) FROM bi.landfill_council_year GROUP BY year")).all())
    pr = G[G.status == "Operational"].groupby("year").remaining_capacity_t.sum()
    bad = [y for y in years if abs(float(vr.get(y) or 0) - float(pr.get(y, 0))) > 0.5]
    if bad:
        problems.append(f"operational landfill remaining capacity differs from the file in {bad}")
    vw = dict(conn.execute(text(
        "SELECT year, SUM(operational_landfills) FROM bi.landfill_council_year GROUP BY year")).all())
    pw = G[G.status == "Operational"].groupby("year").size()
    bad = [y for y in years if int(vw.get(y, 0)) != int(pw.get(y, 0))]
    if bad:
        problems.append(f"operational landfills differ from the file in {bad}")
    detail = (f"32 councils x {len(years)} years in both views; operational licences, landfills and remaining "
              "capacity match an independent calculation from the files in every year") if not problems else "; ".join(problems)
    return Result("V26", "bi.facility_council_year / bi.landfill_council_year", "stop", not problems,
                  len(problems), detail)
