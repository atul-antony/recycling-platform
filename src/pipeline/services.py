"""Collection services (RQ1): stage, curate and describe.

RQ1 asks whether councils that collect general waste less often recycle more.
The group's decision (proposal of 25 Oct 2026, Raj Kumar agreed) is to report
this as descriptive evidence beside the drivers regression, not inside it:
the table is a hand-compiled 2026 snapshot, some councils changed frequency in
or after 2024, and councils with low recycling often cut frequency to raise it,
so a snapshot cannot show which causes which. See docs/collection_services_rq1.md.

Rule V21 (log): the comparison is internally consistent and its medians agree
with PostgreSQL's own percentile_cont.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import stats
from sqlalchemy import text

from . import config
from .drivers import _round
from .parsers import services as p
from .validate import Result

RATE_YEAR = 2024                 # the year of the recycling rate compared with
CHANGED_FROM = 2024              # frequency changed in or after this year -> left out of the main comparison

SAMPLES = {
    "unchanged": ("Councils whose frequency did not change in or after 2024 (main)",
                  "Main comparison: leaves out councils that changed general-waste frequency in or after "
                  f"{CHANGED_FROM}, because their {RATE_YEAR} rate was earned under another schedule."),
    "all": ("All 32 councils",
            "Sensitivity check: includes the councils that changed frequency in or after 2024."),
}


@dataclass
class Services:
    staging: dict[str, pd.DataFrame] = field(default_factory=dict)
    curated: pd.DataFrame | None = None
    unknown_codes: list[tuple[str, str]] = field(default_factory=list)


def stage(file_ids: dict[str, int], councils: set[str]) -> Services:
    s = config.sources()["sources"]["collection_services"]
    df = p.parse_collection_services(config.raw_dir() / s["path"], s.get("expected_rows", 32))
    b = Services()
    b.unknown_codes = [("collection_services", c) for c in sorted(set(df.council_code) - councils)]
    b.staging["stg.collection_service"] = df.assign(src_file_id=file_ids["collection_services"])
    return b


def curate(b: Services, release_id: str) -> None:
    d = b.staging["stg.collection_service"]
    year = pd.to_numeric(d.residual_since.str[:4]).astype("Int64")
    changed = (year >= CHANGED_FROM).fillna(False).astype(bool)
    b.curated = pd.DataFrame({
        "council_code": d.council_code, "residual_weeks": d.residual_weeks,
        "residual_since": d.residual_since, "residual_since_year": year,
        "residual_planned": d.residual_planned, "changed_since_2024": changed,
        "has_start_date": d.residual_since.notna(), "in_rq1_comparison": ~changed,
        "dry_recycling_containers": d.dry_recycling_containers, "glass_kerbside": d.glass_kerbside,
        "food_waste": d.food_waste, "food_with_garden": d.food_with_garden, "containers": d.containers,
        "residual_source": d.residual_source, "residual_source_date": d.residual_source_date,
        "containers_source": d.containers_source, "confidence": d.confidence,
        "notes": d.notes, "release_id": release_id, "src_file_id": d.src_file_id, "src_row": d.src_row,
    }).sort_values("council_code").reset_index(drop=True)


def council_rates(conn) -> pd.DataFrame:
    """Services joined to each council's 2024 household recycling rate."""
    return pd.read_sql(text(
        "SELECT s.council_code, s.residual_weeks, s.in_rq1_comparison, "
        "w.recycled_t::float8 / w.generated_t::float8 * 100 AS rate "
        "FROM dw.fact_collection_service s "
        "JOIN dw.fact_household_waste w ON w.council_code = s.council_code AND w.year = :y "
        "ORDER BY s.council_code"), conn, params={"y": RATE_YEAR})


def _samples(d: pd.DataFrame) -> dict[str, pd.DataFrame]:
    return {"unchanged": d[d.in_rq1_comparison], "all": d}


def analyse(d: pd.DataFrame) -> dict[str, pd.DataFrame]:
    groups, corr = [], []
    for name, data in _samples(d).items():
        for weeks, g in data.groupby("residual_weeks"):
            groups.append({"sample": name, "residual_weeks": int(weeks), "n": len(g),
                           "median_rate": g.rate.median(), "mean_rate": g.rate.mean(),
                           "min_rate": g.rate.min(), "max_rate": g.rate.max()})
        rho, pv = stats.spearmanr(data.residual_weeks.astype(float), data.rate)
        corr.append({"sample": name, "label": SAMPLES[name][0], "n": len(data),
                     "spearman_rho": rho, "spearman_p": pv, "note": SAMPLES[name][1]})
    return {"dw.rq1_group": _round(pd.DataFrame(groups)), "dw.rq1_correlation": _round(pd.DataFrame(corr))}


def check(conn, tables: dict[str, pd.DataFrame], d: pd.DataFrame) -> Result:
    """V21: 32 councils; group sizes add up to each sample; medians agree with
    PostgreSQL's percentile_cont; correlation signs and bounds are sane."""
    g, c = tables["dw.rq1_group"], tables["dw.rq1_correlation"]
    problems = []
    if len(d) != 32 or d.rate.isna().any():
        problems.append(f"{len(d)} councils with {int(d.rate.isna().sum())} missing rates")
    for name, data in _samples(d).items():
        n_groups = int(g[g["sample"] == name].n.sum())
        if n_groups != len(data):
            problems.append(f"{name}: groups hold {n_groups} councils, sample has {len(data)}")
        n_corr = int(c[c["sample"] == name].n.iloc[0])
        if n_corr != len(data):
            problems.append(f"{name}: correlation n={n_corr}, sample has {len(data)}")
    sql_med = conn.execute(text(
        "SELECT CASE WHEN s.in_rq1_comparison THEN 'unchanged' ELSE 'changed' END AS grp, s.residual_weeks, "
        "percentile_cont(0.5) WITHIN GROUP (ORDER BY w.recycled_t::float8 / w.generated_t::float8 * 100) "
        "FROM dw.fact_collection_service s JOIN dw.fact_household_waste w "
        "ON w.council_code = s.council_code AND w.year = :y GROUP BY 1, 2"), {"y": RATE_YEAR}).all()
    for grp, weeks, med in sql_med:
        if grp != "unchanged":
            continue
        mine = g[(g["sample"] == "unchanged") & (g.residual_weeks == weeks)].median_rate.astype(float)
        if mine.empty or abs(float(mine.iloc[0]) - float(med)) > 1e-5:
            problems.append(f"median for every {weeks} weeks differs from PostgreSQL")
    if not (-1 <= c.spearman_rho.astype(float)).all() or not (c.spearman_rho.astype(float) <= 1).all():
        problems.append("Spearman rho outside -1..1")
    main = c[c["sample"] == "unchanged"].iloc[0]
    changed = int((~d.in_rq1_comparison).sum())
    detail = ("; ".join(problems) if problems else
              f"{len(d)} councils; main sample n={int(main.n)} ({changed} left out: changed in or after "
              f"{CHANGED_FROM}); rho={float(main.spearman_rho):.2f}, p={float(main.spearman_p):.3f}")
    return Result("V21", "dw.rq1_*", "log", not problems, len(problems), detail)


def run(conn) -> tuple[dict[str, pd.DataFrame], Result]:
    d = council_rates(conn)
    tables = analyse(d)
    return tables, check(conn, tables, d)
