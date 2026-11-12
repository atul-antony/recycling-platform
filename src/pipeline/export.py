"""Export the hand-off tables to CSV for teammates working in Python, R or Excel.

Files are written to data/exports/ with rows in a fixed order, so the same
database always gives byte-identical files. A manifest records row counts,
sha256 checksums and the load run they came from.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from . import config

EXPORT_DIR = config.REPO_ROOT / "data" / "exports"

EXPORTS = {
    "council_year_panel.csv": (
        "SELECT * FROM dw.v_council_year_panel ORDER BY council_code, year",
        "One row per council per year (2011-2025): SEPA waste series plus population, deprivation, "
        "rurality, density, LGBF costs and satisfaction. The main analysis table."),
    "waste_versions.csv": (
        "SELECT * FROM dw.waste_versions ORDER BY council_code, year, release_id, version, method, measure",
        "Every value from every SEPA release in long form (original, revised, old/new method). For O5."),
    "waste_versions_compare.csv": (
        "SELECT * FROM dw.v_waste_versions_compare ORDER BY council_code, year, release_id, method",
        "Original vs revised recycling rate by council for each revised year, with change in pp."),
    "seam_estimate.csv": (
        "SELECT * FROM dw.seam_estimate ORDER BY council_code",
        "Per-council size of the 2020/21 vintage break (2021 original vs revised rate)."),
    "o5_council.csv": (
        "SELECT * FROM dw.v_o5_council ORDER BY comparison, council_code",
        "O5: each council's recycling rate, rank and tonnes before and after the 2021 revision (R21), "
        "the 2022 method change (M22) and the 2023 revision (R23)."),
    "o5_summary.csv": (
        "SELECT * FROM dw.v_o5_summary ORDER BY comparison",
        "O5: one row per comparison: Scotland change, mean/median/max council change, rank changes, Spearman rho."),
    "driver_models.csv": (
        "SELECT * FROM bi.driver_model ORDER BY sort_order",
        "Drivers analysis: the four models (main 2024, without islands, 2023 and 2022 repeats) with n, R2 and diagnostics."),
    "driver_coefficients.csv": (
        "SELECT * FROM bi.driver_coef ORDER BY model_id, sort_order",
        "Drivers analysis: coefficient, 95% CI, p-value, standardised beta and VIF for every term of every model."),
    "driver_councils.csv": (
        "SELECT c.council_name, d.* FROM bi.driver_council d JOIN dw.dim_council c USING (council_code) "
        "ORDER BY d.council_code",
        "Drivers analysis: each council's actual vs expected recycling rate (main model) and how far it is above or below."),
    "driver_correlations.csv": (
        "SELECT * FROM bi.driver_correlation ORDER BY sample, sort_order",
        "Drivers analysis: Spearman correlation of each predictor with the 2024 rate (all 32; mainland 29)."),
    "driver_leave_one_out.csv": (
        "SELECT c.council_name, l.* FROM bi.driver_loo l JOIN dw.dim_council c ON c.council_code = l.dropped_council "
        "ORDER BY l.dropped_council, l.term",
        "Drivers analysis: main-model coefficients refitted with each council left out in turn."),
    "collection_services.csv": (
        "SELECT c.council_name, s.* FROM bi.collection_service s JOIN dw.dim_council c USING (council_code) "
        "ORDER BY s.council_code",
        "RQ1 context: how each council collects waste (general-waste frequency, containers, glass, food), a "
        "hand-compiled October 2026 snapshot with a confidence rating per council, plus its 2024 recycling rate. "
        "Descriptive only; not a regression predictor."),
    "rq1_groups.csv": (
        "SELECT * FROM bi.rq1_group ORDER BY sample DESC, residual_weeks",
        "RQ1: 2024 recycling rate by general-waste collection frequency (every 2, 3 or 4 weeks): number of councils, "
        "median, mean, range. Main sample leaves out councils that changed frequency in or after 2024."),
    "rq1_correlation.csv": (
        "SELECT * FROM bi.rq1_correlation ORDER BY sample DESC",
        "RQ1: Spearman correlation between weeks between collections and the 2024 recycling rate (main sample and all 32)."),
    "facility_council_year.csv": (
        "SELECT c.council_name, f.* FROM bi.facility_council_year f JOIN dw.dim_council c USING (council_code) "
        "ORDER BY f.council_code, f.year",
        "Waste sites context: operational licensed waste sites and their permitted annual capacity by council "
        "and year, 2015-2025 (SEPA Waste Capacity Maps, downloaded Nov 2026). Council totals only: no site names "
        "or addresses. Descriptive only; not a regression predictor."),
    "landfill_council_year.csv": (
        "SELECT c.council_name, l.* FROM bi.landfill_council_year l JOIN dw.dim_council c USING (council_code) "
        "ORDER BY l.council_code, l.year",
        "Waste sites context: operational landfills, permitted annual capacity, remaining capacity (31 Dec) and "
        "waste accepted by council and year, 2015-2025 (SEPA Waste Capacity Maps). Council totals only."),
    "facility_dashboard.csv": (
        "SELECT c.council_name, d.* FROM bi.facility_dashboard d JOIN dw.dim_council c USING (council_code) "
        "ORDER BY d.council_code, d.year",
        "Dashboard table for waste sites context: site counts, rates per 100,000 people, landfill capacity, "
        "population and recycling rate by council and year, 2015-2025. 2025 is provisional (is_provisional); "
        "licensed capacity is in assumed tonnes. Council totals only. Descriptive only; not a regression predictor."),
    "landfill_national_year.csv": (
        "SELECT * FROM bi.landfill_national_year ORDER BY year",
        "Scotland totals by year for the landfill trend: operational landfills, annual and remaining capacity "
        "(31 Dec), operational licensed sites and civic amenity sites. 2025 is provisional."),
    "lgbf_waste.csv": (
        "SELECT * FROM dw.fact_lgbf_waste ORDER BY council_code, year, indicator_code",
        "LGBF waste indicators (ENV01a, ENV02a, ENV06, ENV07a), cash and real terms."),
    "councils.csv": (
        "SELECT * FROM dw.dim_council ORDER BY council_code",
        "Council reference table (GSS codes, names, former codes)."),
    "model_dim_council.csv": (
        "SELECT * FROM bi.dim_council ORDER BY council_code",
        "Power BI model: councils with their characteristics (deprivation, rurality, density, island flag)."),
    "model_dim_year.csv": (
        "SELECT * FROM bi.dim_year ORDER BY year",
        "Power BI model: years 2011-2030 with definition periods, break markers and like-for-like flags."),
    "model_fact_waste.csv": (
        "SELECT * FROM bi.fact_waste ORDER BY council_code, year",
        "Power BI model: observed tonnes and population by council and year (480 rows)."),
    "model_fact_forecast.csv": (
        "SELECT * FROM bi.fact_forecast ORDER BY council_code, year, scenario_code",
        "Power BI model: forecasts by council, year and scenario (empty until Forecasting delivers)."),
    "model_dim_scenario.csv": (
        "SELECT * FROM bi.dim_scenario ORDER BY sort_order",
        "Power BI model: forecast scenarios."),
    "model_dim_benchmark.csv": (
        "SELECT * FROM bi.dim_benchmark ORDER BY benchmark_id",
        "Power BI model: the 60% benchmark, its year, source and status."),
    "measure_reference.csv": (
        "SELECT * FROM bi.v_measure_reference ORDER BY council_code, year",
        "Expected values of the observed DAX measures for every council-year and Scotland, for checking the model."),
    "forecast_reference.csv": (
        "SELECT * FROM bi.v_forecast_reference ORDER BY council_code, scenario_code",
        "Expected values of the forecast DAX measures in the benchmark year (empty until forecasts are loaded)."),
    "scotland_check.csv": (
        "SELECT * FROM bi.v_scotland_check ORDER BY year",
        "Scotland's rate rebuilt from the 32 councils vs SEPA's published national rate (rule M06)."),
    "data_dictionary.csv": (
        "SELECT * FROM audit.data_dictionary ORDER BY table_name, column_name",
        "Column definitions for the curated tables."),
    "validation_results.csv": (
        "SELECT rule_id, table_name, severity, passed, rows_failed, detail FROM audit.validation_result "
        "ORDER BY rule_id, table_name",
        "Results of every validation rule in the build these files came from."),
    "lineage.csv": (
        "SELECT stage, object_name, object_type, built_by, inputs, raw_sources, row_count, sha256 "
        "FROM audit.lineage WHERE run_id = (SELECT MAX(run_id) FROM audit.lineage) "
        "ORDER BY CASE stage WHEN 'raw' THEN 1 WHEN 'reference' THEN 2 WHEN 'input' THEN 3 "
        "WHEN 'staging' THEN 4 WHEN 'curated' THEN 5 WHEN 'view' THEN 6 ELSE 7 END, object_name",
        "Lineage (O6): every object at every pipeline stage (raw file, staging, curated, view, Power BI model), "
        "what it was built from, the published files it goes back to, its row count and sha256."),
    "lineage_council_year.csv": (
        "SELECT * FROM audit.v_lineage_council_year ORDER BY council_code, year",
        "Lineage of the 480 council-years: each one back to its SEPA release, file, checksum, sheet and row."),
    "exceptions.csv": (
        "SELECT rule_id, council_code, year, release_id, expected, observed, diff, known, note "
        "FROM audit.exception ORDER BY rule_id, council_code, year, release_id, note",
        "Logged issues (tonnage imbalances, cross-source differences), not corrected in the data."),
}


def run(eng: Engine) -> dict:
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    with eng.connect() as c:
        run_row = c.execute(text("SELECT run_id, status, git_commit FROM audit.load_run "
                                 "ORDER BY run_id DESC LIMIT 1")).first()
        if run_row is None or run_row.status != "ok":
            raise SystemExit("No successful build in the database. Run `python -m pipeline build` first.")
        files = {}
        for name, (sql, description) in EXPORTS.items():
            df = pd.read_sql(text(sql), c)
            path = EXPORT_DIR / name
            df.to_csv(path, index=False, lineterminator="\n", encoding="utf-8")
            files[name] = {"rows": len(df), "columns": len(df.columns),
                           "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                           "description": description}
    manifest = {"exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                "load_run_id": run_row.run_id, "git_commit": run_row.git_commit, "files": files}
    (EXPORT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    _write_readme(files)
    return manifest


PANEL_COLUMNS = [
    ("council_code, council_name", "GSS code and name (32 councils)"),
    ("year", "Calendar year 2011-2025"),
    ("period_code", "SEPA definition period: P1 2011-13, P2 2014-21, P3 2022+"),
    ("compost_modelled", "true for 2011-13 (compost partly modelled by SEPA)"),
    ("version_flag, release_id", "Which SEPA release the year comes from; sgov_vintage = 2011-20 older vintage"),
    ("generated_t, recycled_t, other_diversion_t, landfilled_t", "Household waste, tonnes (as published)"),
    ("recycling_rate_pub", "SEPA's published recycling rate, %"),
    ("recycling_rate_calc", "recycled_t / generated_t x 100"),
    ("carbon_tco2e", "Carbon impact, tCO2e (blank 2011-20)"),
    ("population", "NRS mid-year population"),
    ("generated_kg_per_person, recycled_kg_per_person", "Tonnes x 1000 / population"),
    ("simd_q1_share", "Share of population in Scotland's most deprived 20% of data zones (SIMD 2020v2; same every year)"),
    ("ur1_large_urban ... ur6_remote_rural", "Share of population in each urban-rural class (URC 2022; same every year)"),
    ("density_per_km2", "Population / NRS land area"),
    ("seam_delta_pp", "Council's 2021 revised minus original rate: size of the 2020/21 break"),
    ("collection_cost_per_premise_real, disposal_cost_per_premise_real",
     "LGBF net cost per premises, GBP at 2024-25 prices (financial year starting April of `year`; from 2012)"),
    ("refuse_satisfaction_3yr", "LGBF share of adults satisfied with refuse collection, 3-year rolling (from 2013)"),
]


def _write_readme(files: dict) -> None:
    lines = ["# Exports", "",
             "Generated by `python -m pipeline export` from a successful build. Do not edit by hand;",
             "rebuild and re-export instead. Checksums are in `manifest.json`.", "",
             "| File | Rows | Contents |", "|---|---|---|"]
    lines += [f"| `{n}` | {f['rows']} | {f['description']} |" for n, f in files.items()]
    lines += ["", "## council_year_panel.csv columns", "", "| Column | Meaning |", "|---|---|"]
    lines += [f"| `{c}` | {m} |" for c, m in PANEL_COLUMNS]
    lines += ["", "Blank cells are values that are not published for that council-year, never zeros.",
              "Full definitions: `docs/data_dictionary.md`. Decisions behind the data: `docs/decisions.md`.", ""]
    (EXPORT_DIR / "README.md").write_text("\n".join(lines), encoding="utf-8")
