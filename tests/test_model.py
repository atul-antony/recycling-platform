"""Reporting model (bi schema, Power BI measures, forecast contract).

The forecast-contract and measure-file tests need no database and run in CI.
The others build the real database and are skipped without RAW_DIR."""
import os
from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import text

from pipeline import build_model, measures

needs_data = pytest.mark.skipif(
    not (os.getenv("DB_URL") and os.getenv("RAW_DIR") and Path(os.getenv("RAW_DIR", "")).is_dir()),
    reason="needs DB_URL and RAW_DIR")

COUNCILS = {f"S12{n:06d}" for n in range(1, 33)}
YEARS = set(range(2026, 2031))
SCENARIOS = {"current_trend", "policy_change"}
RELEASES = {"SEPA_2026"}
BENCHMARK = (60.0, 2030)


def synthetic_forecast(councils=COUNCILS, scenarios=SCENARIOS) -> pd.DataFrame:
    """A structurally valid forecast table for testing the contract and the load.
    The numbers are made up (a flat 45% with fixed bands); they are never exported."""
    rows = []
    for c in sorted(councils):
        for s in sorted(scenarios):
            for y in sorted(YEARS):
                p = 45.0 + (2.0 if s == "policy_change" else 0.0) + (y - 2026) * 0.5
                rows.append({"council_code": c, "year": y, "scenario_code": s, "point_pct": p,
                             "lower80_pct": p - 3, "upper80_pct": p + 3, "lower95_pct": p - 5,
                             "upper95_pct": p + 5,
                             "prob_reach_benchmark": 0.1 if y == 2030 else None,
                             "status": "at_risk" if y == 2030 else None,
                             "borderline": False if y == 2030 else None,
                             "model": "TEST_ONLY", "run_date": "2026-11-09", "input_release": "SEPA_2026"})
    return pd.DataFrame(rows)


def check(df):
    return build_model.check_forecast(df.copy(), COUNCILS, YEARS, SCENARIOS, RELEASES, BENCHMARK)


# ---- forecast contract (no database) ---------------------------------------

def test_valid_forecast_passes():
    r = check(synthetic_forecast())
    assert r.passed, r.detail


@pytest.mark.parametrize("breakit, words", [
    (lambda d: d.assign(lower80_pct=d.point_pct + 1), "intervals"),
    (lambda d: d.assign(year=d.year.replace(2026, 2025)), "outside the forecast years"),
    (lambda d: pd.concat([d, d.head(1)]), "duplicating"),
    (lambda d: d.assign(scenario_code=d.scenario_code.replace("policy_change", "optimistic")), "scenario"),
    (lambda d: d.assign(council_code=d.council_code.replace("S12000001", "S12999999")), "unknown council"),
    (lambda d: d.assign(prob_reach_benchmark=d.prob_reach_benchmark * 100), "probability"),
    (lambda d: d.assign(status=d.status.replace("at_risk", "on_track")), "disagrees"),
    (lambda d: d[~((d.council_code == "S12000001") & (d.year == 2027))], "missing"),
    (lambda d: d.drop(columns="upper95_pct"), "missing columns"),
])
def test_broken_forecast_is_not_loaded(breakit, words):
    r = check(breakit(synthetic_forecast()))
    assert not r.passed
    assert "NOT loaded" in r.detail or "not loaded" in r.detail
    assert words in r.detail


# ---- measure files (no database) --------------------------------------------

def test_measure_files_are_up_to_date(tmp_path, monkeypatch):
    committed = {f: f.read_text(encoding="utf-8") for f in
                 [measures.DAX_FILE, measures.CSX_FILE, measures.MD_FILE]}
    for name in ["DAX_FILE", "CSX_FILE", "MD_FILE"]:
        monkeypatch.setattr(measures, name, tmp_path / getattr(measures, name).name)
    measures.write_outputs()
    for f, text_ in committed.items():
        assert (tmp_path / f.name).read_text(encoding="utf-8") == text_, \
            f"{f.name} is stale: run `python -m pipeline measures`"


def test_reference_checker_catches_mistakes(monkeypatch):
    good = measures.load()
    bad = {**good, "measures": good["measures"] + [
        {"name": "Broken", "folder": "x", "description": "x", "sql": "x", "format": "0",
         "dax": "SUM ( fact_waste[no_such_column] ) + [No such measure] + COUNTROWS ( ALL ( nowhere ) )"}]}
    monkeypatch.setattr(measures, "load", lambda: bad)
    cols = {t: {"council_code"} for t in measures.MODEL_TABLES}
    problems = " | ".join(measures.check_references(cols))
    assert "no_such_column" in problems and "No such measure" in problems and "nowhere" in problems


# ---- the model on the real data ---------------------------------------------

@pytest.fixture(scope="module")
def built():
    from pipeline import build, db
    eng = db.engine()
    assert build.run(eng) == 0
    return eng


def q(eng, sql):
    with eng.connect() as c:
        return c.execute(text(sql)).all()


@needs_data
def test_model_shape(built):
    n = dict(q(built, "SELECT 'council', COUNT(*) FROM bi.dim_council UNION ALL "
                      "SELECT 'year', COUNT(*) FROM bi.dim_year UNION ALL "
                      "SELECT 'waste', COUNT(*) FROM bi.fact_waste UNION ALL "
                      "SELECT 'scenario', COUNT(*) FROM bi.dim_scenario UNION ALL "
                      "SELECT 'benchmark', COUNT(*) FROM bi.dim_benchmark"))
    assert n == {"council": 32, "year": 20, "waste": 480, "scenario": 2, "benchmark": 1}


@needs_data
def test_model_rules(built):
    r = {rule: (passed, detail) for rule, passed, detail in q(
        built, "SELECT rule_id, passed, detail FROM audit.validation_result WHERE rule_id LIKE 'M%'")}
    for rule in ["M01", "M02", "M03", "M05", "M06", "M07", "M08"]:
        assert r[rule][0], (rule, r[rule][1])
    # M04: the delivered forecast file was fitted to data to 2024 and has 2025 rows.
    # Until Forecasting re-delivers for 2026-2030 it is refused, and that is the only
    # acceptable reason for M04 not to pass.
    assert r["M04"][0] or "outside the forecast years" in r["M04"][1], r["M04"][1]


@needs_data
def test_scotland_check_explains_the_metals_method(built):
    """2011-20 council rows are on SEPA's old method, so their rate sits below SEPA's
    new-method national rate by exactly the tonnes moved from other diversion to
    recycled; recycled + other diversion and generated tonnes still match."""
    rows = q(built, "SELECT year, iba_metals_recycled, rate_diff_pp, diverted_diff_pp, method_effect_pp, "
                    "rebuilt_generated_t, sepa_generated_t FROM bi.v_scotland_check ORDER BY year")
    assert [r.year for r in rows] == list(range(2011, 2026))
    for r in rows:
        assert r.iba_metals_recycled == (r.year >= 2021)
        if r.year <= 2020:
            assert abs(float(r.diverted_diff_pp)) < 0.01, r.year             # same tonnes diverted
            assert float(r.method_effect_pp) > 0, r.year                    # metals move to recycled
            assert float(r.rate_diff_pp) == pytest.approx(-float(r.method_effect_pp), abs=0.051), r.year  # SEPA rate is 1 dp
            assert abs(float(r.rebuilt_generated_t) - float(r.sepa_generated_t)) < 100, r.year
        else:
            assert abs(float(r.rate_diff_pp)) <= 0.1, r.year
    effect = {r.year: float(r.method_effect_pp) for r in rows if r.year <= 2020}
    assert max(effect, key=effect.get) == 2020


@needs_data
def test_known_measure_values(built):
    v = {(c, y): (float(rate), float(gap)) for c, y, rate, gap in q(
        built, "SELECT council_code, year, rate_pct, gap_to_benchmark_pp FROM bi.v_measure_reference")}
    assert v[("S12000005", 2024)][0] == pytest.approx(57.2, abs=0.05)    # Clackmannanshire, highest 2024
    assert v[("S12000027", 2024)][0] == pytest.approx(20.5, abs=0.05)    # Shetland, lowest 2024
    assert v[("S92000003", 2024)][0] == pytest.approx(44.3, abs=0.05)    # Scotland (SEPA 44.3%)
    assert v[("S92000003", 2024)][1] == pytest.approx(60 - v[("S92000003", 2024)][0])


@needs_data
def test_measure_reference_matches_independent_calculation(built):
    """Recompute the observed measures in pandas from bi.fact_waste, independently of
    the SQL view, the way the DAX defines them."""
    with built.connect() as c:
        f = pd.read_sql(text("SELECT council_code, year, generated_t, recycled_t FROM bi.fact_waste"), c)
        ref = pd.read_sql(text("SELECT * FROM bi.v_measure_reference"), c)
        like = dict(c.execute(text("SELECT year, yoy_like_for_like FROM bi.dim_year")).all())
    f[["generated_t", "recycled_t"]] = f[["generated_t", "recycled_t"]].astype(float)
    scot = f.groupby("year", as_index=False)[["generated_t", "recycled_t"]].sum().assign(council_code="S92000003")
    allr = pd.concat([f, scot]).sort_values(["council_code", "year"])
    allr["rate"] = allr.recycled_t / allr.generated_t * 100
    allr["prev"] = allr.groupby("council_code").rate.shift()
    allr["yoy"] = allr.rate - allr.prev
    allr["gap"] = 60 - allr.rate
    m = allr.merge(ref, on=["council_code", "year"], validate="one_to_one")
    assert len(m) == 480 + 15
    for mine, theirs in [("rate", "rate_pct"), ("prev", "rate_prev_pct"), ("yoy", "yoy_change_pp"),
                         ("gap", "gap_to_benchmark_pp")]:
        d = (m[mine] - m[theirs].astype(float)).abs()
        assert d.max(skipna=True) < 1e-3, mine
        assert (m[mine].isna() == m[theirs].isna()).all(), mine
    assert (m.yoy_like_for_like == m.year.map(like)).all()


@needs_data
def test_forecast_loads_end_to_end(built, tmp_path, monkeypatch):
    from pipeline import build
    with built.connect() as c:
        councils = set(c.execute(text("SELECT council_code FROM bi.dim_council")).scalars())
    path = tmp_path / "forecast_table.csv"
    synthetic_forecast(councils).to_csv(path, index=False)
    monkeypatch.setattr(build_model, "forecast_path", lambda: path)
    try:
        assert build.run(built) == 0
        assert q(built, "SELECT COUNT(*) FROM bi.fact_forecast")[0][0] == 32 * 5 * 2
        assert q(built, "SELECT COUNT(*) FROM bi.v_forecast_reference")[0][0] == 32 * 2
        gap = q(built, "SELECT MIN(gap_to_benchmark_pp), MAX(gap_to_benchmark_pp) FROM bi.v_forecast_reference "
                       "WHERE scenario_code = 'current_trend'")[0]
        assert float(gap[0]) == float(gap[1]) == pytest.approx(60 - 47.0)
        assert q(built, "SELECT passed FROM audit.validation_result WHERE rule_id = 'M04' "
                        "AND run_id = (SELECT MAX(run_id) FROM audit.load_run)")[0][0]
    finally:
        monkeypatch.undo()
        assert build.run(built) == 0          # back to the delivered forecast file, or none
    real = build_model.forecast_path()
    expected = 0
    if real.exists():
        df = pd.read_csv(real)
        df.columns = [c.strip().lower() for c in df.columns]
        # a file fitted to data to 2024 has 2025 rows and is refused (M04) until re-delivered
        expected = len(df) if set(df["year"]) <= YEARS else 0
    assert q(built, "SELECT COUNT(*) FROM bi.fact_forecast")[0][0] == expected


def test_forecast_headers_ignore_case_and_spaces(tmp_path, monkeypatch):
    """A file saved with capitalised or padded headers (as delivered on
    23 Oct 2026: "Council_code", "Point_pct", ...) still meets the contract."""
    df = synthetic_forecast()
    df.columns = [c.capitalize() + (" " if i % 2 else "") for i, c in enumerate(df.columns)]
    path = tmp_path / "forecast_table.csv"
    df.to_csv(path, index=False)
    monkeypatch.setattr(build_model, "forecast_path", lambda: path)
    fc = build_model.load_forecast(COUNCILS, YEARS, SCENARIOS, RELEASES, BENCHMARK)
    assert fc.result.passed, fc.result.detail
    assert len(fc.frame) == 32 * 5 * 2
    assert list(fc.frame.columns) == build_model.FORECAST_COLUMNS
