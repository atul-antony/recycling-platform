"""Reporting model (Drivers & Data Model role): SEPA's national series, the
forecast table, and the model test log (rules M01-M08, spec objective O6).

M01  duplicate keys in every model table                         stop
M02  unmatched records: facts without a council/year, councils
     without their 14 observed years                                stop
M03  zero or missing denominators (generated tonnes, population)    stop
M04  forecast table contract (when Forecasting has delivered it)    log: an invalid
     file is not loaded, so the model never shows a broken forecast
M05  wrong-year rows: observed facts only in observed years,
     forecasts only in forecast years, benchmark year in the model  stop
M06  Scotland rebuilt from the 32 councils vs SEPA's national series,
     like for like (rate from 2021; recycled + other diversion for the
     old-method years 2011-20), tolerance 0.1 pp                    log
M07  each council-year: measure rate (tonnes) vs SEPA published,
     tolerance 0.1 pp                                               log
M08  every column and measure the DAX refers to exists              log
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd
from sqlalchemy import text

from . import config, measures
from .parsers import sepa
from .validate import Result

SCOTLAND = "S92000003"
FORECAST_COLUMNS = ["council_code", "year", "scenario_code", "point_pct", "lower80_pct", "upper80_pct",
                    "lower95_pct", "upper95_pct", "prob_reach_benchmark", "status", "borderline",
                    "model", "run_date", "input_release"]


# ---------------------------------------------------------------------------
# SEPA national series (parser P14)
# ---------------------------------------------------------------------------

def _chart(path, title: str) -> pd.DataFrame:
    """SEPA chart file: title in row 1, header in row 2, data below."""
    raw = pd.read_excel(path, header=None, dtype=object)
    if str(raw.iat[0, 0]).strip() != title:
        raise ValueError(f"{path.name}: expected title {title!r}, found {raw.iat[0, 0]!r}")
    df = raw.iloc[2:].copy()
    df.columns = [str(v).strip() for v in raw.iloc[1].tolist()]
    df["src_row"] = df.index + 1                     # Excel row number
    return df


def parse_sepa_national(rate_path, generated_path, recycled_path, od_path,
                        expected_rows: int = 14) -> pd.DataFrame:
    """Scotland series 2011-2024 from four 2024-release chart files (parser P14); cross-check only."""
    rate = _chart(rate_path, "hh-recycle-rate")
    rate = rate.rename(columns={"Year": "year", "Recycling rate (%)": "recycling_rate_pct"})
    rate = rate.dropna(subset=["year"])[["year", "recycling_rate_pct", "src_row"]]
    gen = _chart(generated_path, "hh-waste-generated")
    total = gen[gen["Waste category"] == "Total"]
    if len(total) != 1:
        raise ValueError(f"{generated_path.name}: no single 'Total' row")
    gen = total.drop(columns=["Waste category", "src_row"]).T.reset_index()
    gen.columns = ["year", "generated_t"]
    rec = _chart(recycled_path, "hh-recycle-breakdown").rename(columns={"Year": "year", "Total": "recycled_t"})
    od = _chart(od_path, "hh-od").rename(columns={"Year": "year", "Total other diversion": "other_diversion_t"})
    df = rate
    for part in (gen[["year", "generated_t"]], rec[["year", "recycled_t"]], od[["year", "other_diversion_t"]]):
        part = part.dropna(subset=["year"]).astype({"year": int})
        df = df.astype({"year": int}).merge(part, on="year", how="outer", validate="one_to_one")
    df = df.astype({"year": int, "recycling_rate_pct": float, "generated_t": float,
                    "recycled_t": float, "other_diversion_t": float, "src_row": int})
    if len(df) != expected_rows or df.isna().any().any():
        raise ValueError(f"SEPA national charts: {len(df)} complete years, expected {expected_rows}")
    # the four charts must agree with each other: rate = recycled / generated (1 dp)
    bad = df[((df.recycled_t / df.generated_t * 100) - df.recycling_rate_pct).abs() > 0.05]
    if len(bad):
        raise ValueError(f"SEPA national charts disagree in {list(bad.year)}")
    return df.sort_values("year").reset_index(drop=True)


def stage_national(file_ids: dict[str, int]) -> pd.DataFrame:
    """Scotland's series 2011-2025 from the 2025 release workbook (Tables 5, 2, 6, 10)."""
    s = config.sources()
    first, last = s["series"]["first_year"], s["series"]["last_observed_year"]
    df = sepa.parse_sepa_national_2025(config.raw_dir() / s["sources"]["sepa_2025_tables"]["path"], first, last)
    return df.assign(src_file_id=file_ids["sepa_2025_tables"])


def national_charts() -> pd.DataFrame:
    """The 2011-2024 series as charted in the 2024 release: now a cross-check only (rule V23)."""
    s = config.sources()["sources"]
    raw = config.raw_dir()
    return parse_sepa_national(raw / s["sepa_national"]["path"], raw / s["sepa_national_generated"]["path"],
                               raw / s["sepa_national_recycled"]["path"], raw / s["sepa_national_od"]["path"],
                               s["sepa_national"].get("expected_rows", 14))


# ---------------------------------------------------------------------------
# Forecast table (rule M04)
# ---------------------------------------------------------------------------

@dataclass
class Forecast:
    frame: pd.DataFrame | None
    result: Result
    exceptions: list[dict] = field(default_factory=list)


def forecast_path():
    return config.REPO_ROOT / config.sources()["forecast"]["path"]


def check_forecast(df: pd.DataFrame, councils: set[str], forecast_years: set[int],
                   scenarios: set[str], releases: set[str], benchmark: tuple[float, int]) -> Result:
    """Contract for data/inputs/forecast_table.csv, from the Forecasting and
    Dashboard specifications. Returns M04; passed only if the file can be loaded."""
    problems: list[str] = []
    exc: list[dict] = []

    def bad(mask, what):
        n = int(mask.sum())
        if n:
            problems.append(f"{n} rows {what}")
            for r in df[mask].head(50).itertuples():
                exc.append({"rule_id": "M04", "council_code": str(r.council_code)[:9],
                            "year": int(r.year) if pd.notna(r.year) else None, "release_id": None,
                            "expected": None, "observed": None, "diff": None,
                            "note": f"forecast {r.scenario_code}: {what}"[:300]})

    missing_cols = [c for c in FORECAST_COLUMNS if c not in df.columns]
    if missing_cols:
        return Result("M04", "dw.fact_forecast", "log", False, len(missing_cols),
                      f"forecast file not loaded: missing columns {missing_cols}")
    num = ["point_pct", "lower80_pct", "upper80_pct", "lower95_pct", "upper95_pct", "prob_reach_benchmark"]
    for c in num + ["year"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    bad(~df.council_code.isin(councils), "with an unknown council code")
    bad(~df.year.isin(forecast_years), f"outside the forecast years {min(forecast_years)}-{max(forecast_years)}")
    bad(~df.scenario_code.isin(scenarios), f"with a scenario not in reference/scenarios.csv {sorted(scenarios)}")
    bad(~df.input_release.isin(releases), "with an input_release not in dw.dim_release")
    bad(df.duplicated(["council_code", "year", "scenario_code"], keep=False), "duplicating a council-year-scenario")
    bad(df[num[:5]].isna().any(axis=1), "missing a point or interval value")
    bad(((df[num[:5]] < 0) | (df[num[:5]] > 100)).any(axis=1), "with a rate outside 0-100")
    order = ((df.lower95_pct <= df.lower80_pct) & (df.lower80_pct <= df.point_pct) &
             (df.point_pct <= df.upper80_pct) & (df.upper80_pct <= df.upper95_pct))
    bad(~order & df[num[:5]].notna().all(axis=1), "whose intervals are not lower95 <= lower80 <= point <= upper80 <= upper95")
    bad(df.prob_reach_benchmark.notna() & ~df.prob_reach_benchmark.between(0, 1), "with a probability outside 0-1")
    bad(df.status.notna() & ~df.status.isin(["on_track", "at_risk"]), "with status not on_track / at_risk")
    bad(pd.to_datetime(df.run_date, errors="coerce").isna(), "with a run_date that is not a date")
    bad(df.model.isna(), "with no model name")
    rate, year = benchmark
    at_by = df.year == year
    bad(at_by & df.prob_reach_benchmark.isna(), f"missing prob_reach_benchmark in {year}")
    bad(at_by & df.status.isna(), f"missing status in {year}")
    # Forecasting's rule: on track if the point forecast is at least the benchmark
    mis = at_by & df.status.notna() & ((df.point_pct >= rate) != (df.status == "on_track"))
    bad(mis, f"whose status disagrees with point >= {rate:g} in {year}")
    # every council x forecast year x scenario that appears
    want = {(c, y, s) for c in councils for y in forecast_years for s in set(df.scenario_code) & scenarios}
    have = set(zip(df.council_code, df.year, df.scenario_code))
    gaps = want - have
    if gaps:
        problems.append(f"{len(gaps)} council-year-scenario rows missing (e.g. {sorted(gaps)[:3]})")
    ok = not problems
    detail = (f"{len(df)} rows, {df.council_code.nunique()} councils, {df.scenario_code.nunique()} scenarios, "
              f"{int(df.year.min())}-{int(df.year.max())}; contract met, loaded" if ok else
              "forecast file NOT loaded: " + "; ".join(problems))
    return Result("M04", "dw.fact_forecast", "log", ok, len(problems), detail, exc)


def load_forecast(councils, forecast_years, scenarios, releases, benchmark) -> Forecast:
    path = forecast_path()
    if not path.exists():
        return Forecast(None, Result("M04", "dw.fact_forecast", "log", True, 0,
                                     f"not delivered yet ({path.relative_to(config.REPO_ROOT).as_posix()}); "
                                     "forecast table empty, forecast measures blank"))
    # Read every column as text, then match headers ignoring case and stray
    # spaces ("Council_code " -> council_code): the names, not their spelling
    # style, are the contract. check_forecast converts the numeric columns.
    df = pd.read_csv(path, dtype=str)
    df.columns = df.columns.str.strip().str.lower()
    result = check_forecast(df, councils, forecast_years, scenarios, releases, benchmark)
    if not result.passed:
        return Forecast(None, result)
    out = df[FORECAST_COLUMNS].copy()
    out["year"] = out.year.astype(int)
    out["run_date"] = pd.to_datetime(out.run_date).dt.date
    out["borderline"] = out.borderline.map(
        lambda v: None if pd.isna(v) else str(v).strip().lower() in ("true", "1", "yes"))
    return Forecast(out, result)


# ---------------------------------------------------------------------------
# Model test log (rules M01-M03, M05-M08), run against the database
# ---------------------------------------------------------------------------

def _scalar(conn, sql):
    return conn.execute(text(sql)).scalar()


def m01_keys(conn) -> Result:
    keys = {
        "bi.dim_council": "council_code",
        "bi.dim_year": "year",
        "bi.dim_scenario": "scenario_code",
        "bi.dim_benchmark": "benchmark_id",
        "bi.fact_waste": "council_code, year",
        "bi.fact_forecast": "council_code, year, scenario_code",
    }
    dup = {}
    for t, k in keys.items():
        n = _scalar(conn, f"SELECT COUNT(*) FROM (SELECT {k} FROM {t} GROUP BY {k} HAVING COUNT(*) > 1) d")
        nulls = _scalar(conn, f"SELECT COUNT(*) FROM {t} WHERE "
                              + " OR ".join(f"{c.strip()} IS NULL" for c in k.split(",")))
        if n or nulls:
            dup[t] = f"{n} duplicated, {nulls} null keys"
    return Result("M01", "bi (all model tables)", "stop", not dup, len(dup),
                  "; ".join(f"{t}: {v}" for t, v in dup.items()) or
                  f"keys unique and not null in {len(keys)} model tables")


def m02_unmatched(conn) -> Result:
    checks = {
        "fact_waste rows without a council":
            "SELECT COUNT(*) FROM bi.fact_waste f LEFT JOIN bi.dim_council c USING (council_code) WHERE c.council_code IS NULL",
        "fact_waste rows without a year":
            "SELECT COUNT(*) FROM bi.fact_waste f LEFT JOIN bi.dim_year y USING (year) WHERE y.year IS NULL",
        "fact_forecast rows without a council":
            "SELECT COUNT(*) FROM bi.fact_forecast f LEFT JOIN bi.dim_council c USING (council_code) WHERE c.council_code IS NULL",
        "fact_forecast rows without a year":
            "SELECT COUNT(*) FROM bi.fact_forecast f LEFT JOIN bi.dim_year y USING (year) WHERE y.year IS NULL",
        "fact_forecast rows without a scenario":
            "SELECT COUNT(*) FROM bi.fact_forecast f LEFT JOIN bi.dim_scenario s USING (scenario_code) WHERE s.scenario_code IS NULL",
        "councils without every observed year":
            "SELECT COUNT(*) FROM bi.dim_council c WHERE (SELECT COUNT(*) FROM bi.fact_waste f "
            "WHERE f.council_code = c.council_code) <> (SELECT COUNT(*) FROM bi.dim_year WHERE is_observed)",
        "councils missing a characteristic":
            "SELECT COUNT(*) FROM bi.dim_council WHERE simd_q1_share IS NULL OR rural_share IS NULL "
            "OR density_per_km2_latest IS NULL OR population_latest IS NULL",
    }
    fails = {k: _scalar(conn, q) for k, q in checks.items()}
    fails = {k: v for k, v in fails.items() if v}
    n_waste = _scalar(conn, "SELECT COUNT(*) FROM bi.fact_waste")
    n_council = _scalar(conn, "SELECT COUNT(*) FROM bi.dim_council")
    return Result("M02", "bi.fact_waste / bi.fact_forecast", "stop", not fails, sum(fails.values()),
                  "; ".join(f"{k}: {v}" for k, v in fails.items()) or
                  f"every fact row matches its dimensions; {n_council} councils x observed years = {n_waste} rows")


def m03_denominators(conn) -> Result:
    zero_gen = _scalar(conn, "SELECT COUNT(*) FROM bi.fact_waste WHERE generated_t IS NULL OR generated_t <= 0")
    zero_pop = _scalar(conn, "SELECT COUNT(*) FROM bi.fact_waste WHERE population IS NULL OR population <= 0")
    no_rec = _scalar(conn, "SELECT COUNT(*) FROM bi.fact_waste WHERE recycled_t IS NULL")
    area = _scalar(conn, "SELECT COUNT(*) FROM bi.dim_council WHERE area_km2 IS NULL OR area_km2 <= 0")
    n = zero_gen + zero_pop + no_rec + area
    return Result("M03", "bi.fact_waste", "stop", n == 0, n,
                  f"generated_t <= 0 or null: {zero_gen}; population <= 0 or null: {zero_pop}; "
                  f"recycled_t null: {no_rec}; land area <= 0 or null: {area}")


def m05_years(conn) -> Result:
    checks = {
        "observed rows in a non-observed year":
            "SELECT COUNT(*) FROM bi.fact_waste f JOIN bi.dim_year y USING (year) WHERE NOT y.is_observed",
        "forecast rows in a non-forecast year":
            "SELECT COUNT(*) FROM bi.fact_forecast f JOIN bi.dim_year y USING (year) WHERE NOT y.is_forecast",
        "benchmark year not in the year table":
            "SELECT COUNT(*) FROM bi.dim_benchmark b LEFT JOIN bi.dim_year y ON y.year = b.target_year WHERE y.year IS NULL",
        "latest observed year differs from the last year of data":
            "SELECT COUNT(*) FROM (SELECT 1) x WHERE (SELECT MAX(year) FROM bi.dim_year WHERE is_observed) "
            "IS DISTINCT FROM (SELECT MAX(year) FROM bi.fact_waste)",
        "gaps in the year table":
            "SELECT COUNT(*) FROM (SELECT 1) x WHERE (SELECT MAX(year) - MIN(year) + 1 FROM bi.dim_year) "
            "<> (SELECT COUNT(*) FROM bi.dim_year)",
        "years both observed and forecast":
            "SELECT COUNT(*) FROM bi.dim_year WHERE is_observed = is_forecast",
    }
    fails = {k: _scalar(conn, q) for k, q in checks.items()}
    fails = {k: v for k, v in fails.items() if v}
    return Result("M05", "bi.dim_year", "stop", not fails, sum(fails.values()),
                  "; ".join(f"{k}: {v}" for k, v in fails.items()) or
                  "observed facts only in observed years; forecasts only in forecast years; "
                  "benchmark year present; year table contiguous")


def m06_scotland(conn, tol: float = 0.1) -> Result:
    """Scotland rebuilt from the councils vs SEPA's national series, like for like:
    rates where the council rows use SEPA's current method (2021 on); recycled +
    other diversion where they use the old method (2011-20), because SEPA's national
    series counts incinerator bottom-ash metals as recycled in every year."""
    df = pd.read_sql(text("SELECT * FROM bi.v_scotland_check ORDER BY year"), conn)
    d = df.like_for_like_diff_pp.astype(float)
    bad = df[d.abs() > tol]
    exc = [{"rule_id": "M06", "council_code": SCOTLAND, "year": int(r.year), "release_id": r.release_id,
            "expected": None, "observed": None, "diff": float(r.like_for_like_diff_pp),
            "note": f"Scotland rebuilt vs SEPA national series, compared on {r.compared_on}, pp"}
           for r in bad.itertuples()]
    old = df[~df.iba_metals_recycled.astype(bool)]
    effect = old.method_effect_pp.astype(float)
    detail = (f"{len(df)} years, tolerance {tol} pp: {len(df) - len(bad)} within "
              f"(largest {d.abs().max():.3f} pp)"
              + (f"; outside: {', '.join(str(int(y)) for y in bad.year)}" if len(bad) else "")
              + (f". Old-method years {int(old.year.min())}-{int(old.year.max())} compared on recycled + "
                 f"other diversion; metals method effect on the rate {effect.min():.2f}-{effect.max():.2f} pp"
                 if len(old) else ""))
    return Result("M06", "bi.v_scotland_check", "log", bad.empty, len(bad), detail, exc)


def m07_councils(conn, tol: float = 0.1) -> Result:
    df = pd.read_sql(text(
        "SELECT m.council_code, m.year, m.rate_pct, f.recycling_rate_pub, f.release_id "
        "FROM bi.v_measure_reference m JOIN bi.fact_waste f USING (council_code, year)"), conn)
    df["diff"] = df.rate_pct.astype(float) - df.recycling_rate_pub.astype(float)
    bad = df[df["diff"].abs() > tol]
    exc = [{"rule_id": "M07", "council_code": r.council_code, "year": int(r.year), "release_id": r.release_id,
            "expected": float(r.recycling_rate_pub), "observed": float(r.rate_pct), "diff": float(r.diff),
            "note": "recycling rate measure (tonnes) vs SEPA published rate, pp"} for r in bad.itertuples()]
    return Result("M07", "bi.v_measure_reference", "log", bad.empty, len(bad),
                  f"{len(df)} council-years, tolerance {tol} pp: {len(df) - len(bad)} within; "
                  f"largest {df['diff'].abs().max():.3f} pp", exc)


def m08_dax_references(conn) -> Result:
    cols = {}
    for t, c in conn.execute(text(
            "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'bi'")).all():
        cols.setdefault(t, set()).add(c)
    problems = measures.check_references(cols)
    n = len(measures.load()["measures"])
    return Result("M08", "powerbi/measures.yaml", "log", not problems, len(problems),
                  "; ".join(problems) or f"{n} measures: every table[column] and [measure] reference exists")


def model_checks(conn) -> list[Result]:
    return [m01_keys(conn), m02_unmatched(conn), m03_denominators(conn), m05_years(conn),
            m06_scotland(conn), m07_councils(conn), m08_dax_references(conn)]


# ---------------------------------------------------------------------------
# Model test log (docs/model_test_log.md), written on every successful build
# ---------------------------------------------------------------------------

TEST_LOG_FILE = config.REPO_ROOT / "docs" / "model_test_log.md"
# Dashboard spec's validation councils: lowest and highest 2024 rate, changed by the
# 2022 metals rule, revised in 2023; plus Scotland.
SAMPLE = [("S12000027", "lowest rate 2024"), ("S12000005", "highest rate 2024"),
          ("S12000036", "changed by the 2022 metals rule"), ("S12000008", "revised in 2023"),
          ("S92000003", "Scotland (all 32 councils)")]


def _fmt(v, nd=1, sign=False):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "(blank)"
    return f"{float(v):+.{nd}f}" if sign else f"{float(v):.{nd}f}"


def _previous_hand_check() -> tuple[dict, str | None]:
    """Power BI values already typed into part 2 of the log, keyed by (council, why, year,
    measure), so a rebuild does not erase a hand check. Returns (entries, 'Checked by' line)."""
    entries: dict = {}
    checked = None
    if not TEST_LOG_FILE.exists():
        return entries, checked
    for line in TEST_LOG_FILE.read_text(encoding="utf-8").splitlines():
        if line.startswith("Checked by:") and not line.startswith("Checked by: ________"):
            checked = line
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) == 7 and cells[5] not in ("", "Power BI") \
                and not cells[5].startswith("---"):
            entries[tuple(cells[:4])] = (cells[4], cells[5], cells[6])
    return entries, checked


def write_test_log(conn, results: list[Result], run_id: int, git_commit: str | None) -> None:
    m = [r for r in results if r.rule_id.startswith("M")]
    out = ["# Reporting model test log", "",
           "Generated by `python -m pipeline build`. Do not edit the automated part by hand; "
           "fill in the Power BI columns of part 2 after building the model (docs/powerbi_model.md).", "",
           f"Build run {run_id}, commit `{(git_commit or 'unknown')[:12]}`.", "",
           "## 1. Automated checks (every build)", "",
           "| Rule | Checks | Severity | Result | Detail |", "|---|---|---|---|---|"]
    what = {"M01": "duplicate keys", "M02": "unmatched records", "M03": "zero denominators",
            "M04": "forecast table contract", "M05": "wrong-year rows", "M06": "Scotland rebuilt vs SEPA (0.1 pp)",
            "M07": "council rates vs SEPA (0.1 pp)", "M08": "DAX references"}
    for r in sorted(m, key=lambda r: r.rule_id):
        out.append(f"| {r.rule_id} | {what.get(r.rule_id, '')} | {r.severity} | "
                   f"{'pass' if r.passed else ('STOP' if r.severity == 'stop' else 'logged')} | "
                   f"{r.detail.replace('|', '/')} |")
    sc = pd.read_sql(text("SELECT * FROM bi.v_scotland_check ORDER BY year"), conn)
    out += ["", "### M06 by year", "",
            "Scotland rebuilt from the 32 council rows against SEPA's national series in the 2024 release. "
            "SEPA counts metals recovered from incinerator bottom ash as recycled in every year of that "
            "series (2022 data tables, note 2), but the council rows for 2011-2020 come from the older "
            "statistics.gov.scot vintage on the old method, where those metals are other diversion. "
            "So rates are compared from 2021, and for 2011-2020 the check compares recycled + other "
            "diversion, which the method change does not affect. The last column is the size of the "
            "method effect on the rate in the old-method years.", "",
            "| Year | Council rows | Compared on | Rebuilt rate (%) | SEPA rate (%) | Like-for-like difference (pp) "
            "| Within 0.1 pp | Metals method effect (pp) |", "|---|---|---|---|---|---|---|---|"]
    for r in sc.itertuples():
        eff = "" if pd.isna(r.method_effect_pp) else _fmt(r.method_effect_pp, 2, True)
        out.append(f"| {r.year} | {r.release_id} ({r.version_flag}) | {r.compared_on} | "
                   f"{_fmt(r.rebuilt_rate_pct, 2)} | {_fmt(r.sepa_published_pct)} | "
                   f"{_fmt(r.like_for_like_diff_pp, 3, True)} | "
                   f"{'yes' if abs(float(r.like_for_like_diff_pp)) <= 0.1 else 'NO'} | {eff} |")

    ref = pd.read_sql(text(
        "SELECT council_code, council_name, year, rate_pct, yoy_change_pp, yoy_like_for_like, "
        "gap_to_benchmark_pp FROM bi.v_measure_reference "
        "WHERE year >= (SELECT MAX(year) - 3 FROM bi.dim_year WHERE is_observed) ORDER BY council_code, year"), conn)
    rank = dict(conn.execute(text(
        "SELECT council_code, RANK() OVER (ORDER BY rate_pct DESC) FROM bi.v_measure_reference "
        "WHERE is_latest_year AND council_code <> 'S92000003'")).all())
    out += ["", "## 2. DAX cell check (after each model build in Power BI)", "",
            "Build a table visual with `dim_council[council_name]`, `dim_year[year]` and the measures below, "
            "filtered to these councils and years, plus a card for Scotland (no council filter). "
            "Type each Power BI value in, then mark pass if it matches the expected value to the "
            "displayed decimals.", "",
            "| Council | Why | Year | Measure | Expected | Power BI | Pass |", "|---|---|---|---|---|---|---|"]
    # Keep hand-entered Power BI values whose expected value has not changed; a row whose
    # expected value moved is left blank so it has to be checked again.
    prev, prev_checked = _previous_hand_check()
    counts = {"rows": 0, "kept": 0}

    def add(council, why, year, measure, expected):
        counts["rows"] += 1
        pb = ps = ""
        old = prev.get((str(council), why, str(year), measure))
        if old and old[0] == expected:
            pb, ps = old[1], old[2]
            counts["kept"] += 1
        out.append(f"| {council} | {why} | {year} | {measure} | {expected} | {pb} | {ps} |")

    for code, why in SAMPLE:
        rows = ref[ref.council_code == code]
        for r in rows.itertuples():
            add(r.council_name, why, r.year, "Recycling rate (%)", _fmt(r.rate_pct))
            note = "" if r.yoy_like_for_like else " (not like-for-like)"
            add(r.council_name, why, r.year, "Year-on-year change (pp)",
                f"{_fmt(r.yoy_change_pp, 1, True)}{note}")
        last = rows.iloc[-1]
        add(last.council_name, why, "latest", "Gap to benchmark, latest year (pp)",
            _fmt(last.gap_to_benchmark_pp, 1, True))
        if code in rank:
            add(last.council_name, why, "latest", "Rank, latest year", str(rank[code]))
    n_at = int(conn.execute(text("SELECT COUNT(*) FROM bi.v_measure_reference WHERE is_latest_year "
                                 "AND council_code <> 'S92000003' AND gap_to_benchmark_pp <= 0")).scalar())
    add("All councils", "card", "latest", "Councils at or above benchmark, latest year", str(n_at))
    all_kept = counts["kept"] == counts["rows"] and counts["rows"] > 0
    out.append("")
    if counts["kept"] and not all_kept:
        out += [f"{counts['kept']} of {counts['rows']} hand-entered Power BI values were kept from the "
                "previous log; rows left blank have a new expected value and need checking again.", ""]
    out += [prev_checked if (all_kept and prev_checked)
            else "Checked by: ________  Date: ________  Power BI file / commit: ________", ""]
    TEST_LOG_FILE.write_text("\n".join(out), encoding="utf-8")
