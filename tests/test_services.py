"""Collection services (RQ1). Parser and method tests use made-up data and run
in CI; the known-value test checks the real October 2026 file and needs RAW_DIR."""
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import text

from pipeline import services
from pipeline.parsers import services as p
from pipeline.parsers.sepa import ParseError

needs_data = pytest.mark.skipif(
    not (os.getenv("DB_URL") and os.getenv("RAW_DIR") and Path(os.getenv("RAW_DIR", "")).is_dir()),
    reason="needs DB_URL and RAW_DIR")


def made_up_file(tmp_path, **override) -> Path:
    """32 made-up councils in the real layout."""
    rows = []
    for i in range(32):
        rows.append({
            "council_code": f"S12{i + 1:06d}", "council_name": f"Council {i}",
            "residual_weeks": str(2 + i % 3), "residual_since": "2024-04" if i == 0 else "",
            "residual_planned": "", "dry_recycling_containers": "2", "glass_kerbside": "Y",
            "food_waste": "Y", "food_with_garden": "N", "containers": "black; blue",
            "residual_source": "https://example.org/a", "residual_source_date": "2026-08-19",
            "containers_source": "https://example.org/b", "confidence": "high", "notes": ""})
    df = pd.DataFrame(rows, columns=p.COLUMNS)
    for col, value in override.items():
        df.loc[0, col] = value
    path = tmp_path / "services.csv"
    df.to_csv(path, index=False)
    return path


def test_parser_reads_a_valid_file(tmp_path):
    df = p.parse_collection_services(made_up_file(tmp_path))
    assert len(df) == 32 and df.src_row.iloc[0] == 2
    assert df.residual_weeks.dtype.name == "Int64"
    assert df.residual_since.notna().sum() == 1            # blanks become missing, not ""


@pytest.mark.parametrize("override, message", [
    ({"residual_weeks": "5"}, "residual_weeks"),
    ({"confidence": "certain"}, "confidence"),
    ({"glass_kerbside": "maybe"}, "glass_kerbside"),
    ({"residual_since": "April 2024"}, "residual_since"),
    ({"council_code": "S92000003"}, "GSS code"),
    ({"residual_weeks": ""}, "residual_weeks"),
])
def test_parser_rejects_bad_values(tmp_path, override, message):
    with pytest.raises(ParseError, match=message):
        p.parse_collection_services(made_up_file(tmp_path, **override))


def test_parser_accepts_approximate_source_dates_only(tmp_path):
    assert len(p.parse_collection_services(made_up_file(tmp_path, residual_source_date="c.2022"))) == 32
    with pytest.raises(ParseError, match="residual_since"):
        p.parse_collection_services(made_up_file(tmp_path, residual_since="c.2022"))


def test_parser_rejects_wrong_layout(tmp_path):
    path = made_up_file(tmp_path)
    pd.read_csv(path).drop(columns=["confidence"]).to_csv(path, index=False)
    with pytest.raises(ParseError, match="columns"):
        p.parse_collection_services(path)
    with pytest.raises(ParseError, match="rows"):
        p.parse_collection_services(made_up_file(tmp_path), expected_rows=31)


def test_parser_rejects_duplicate_councils(tmp_path):
    path = made_up_file(tmp_path)
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df.loc[1, "council_code"] = df.loc[0, "council_code"]
    df.to_csv(path, index=False)
    with pytest.raises(ParseError, match="duplicate"):
        p.parse_collection_services(path)


def test_changed_flag_is_2024_or_later(tmp_path):
    b = services.Services()
    staged = p.parse_collection_services(made_up_file(tmp_path)).assign(src_file_id=1)
    staged.loc[1, "residual_since"] = "2023-12"
    staged.loc[2, "residual_since"] = "2025-03-30"
    staged.loc[3, "residual_since"] = "2024"
    b.staging["stg.collection_service"] = staged
    services.curate(b, "COLLSERV_2026")
    c = b.curated.set_index("council_code")
    assert list(c.changed_since_2024[:4]) == [True, False, True, True]      # 2024-04, 2023-12, 2025, 2024
    assert (c.in_rq1_comparison == ~c.changed_since_2024).all()
    assert c.has_start_date.sum() == 4 and not c.has_start_date.iloc[10]
    assert c.residual_since_year.iloc[2] == 2025


def made_up_rates():
    """Rates that rise with weeks between collections (plus noise), so rho is strongly positive."""
    rng = np.random.default_rng(3)
    weeks = np.array([2] * 12 + [3] * 8 + [4] * 4)
    d = pd.DataFrame({"council_code": [f"S12{i:06d}" for i in range(24)], "residual_weeks": weeks,
                      "in_rq1_comparison": [i not in (0, 12, 20, 21) for i in range(24)]})   # some left out in every group
    d["rate"] = 40 + 5 * (weeks - 2) + rng.uniform(0, 1, len(d))
    return d


def test_analysis_groups_and_correlation():
    d = made_up_rates()
    t = services.analyse(d)
    g, c = t["dw.rq1_group"], t["dw.rq1_correlation"]
    main = g[g["sample"] == "unchanged"].set_index("residual_weeks")
    assert list(main.n) == [d[d.in_rq1_comparison & (d.residual_weeks == w)].shape[0] for w in (2, 3, 4)]
    assert main.n.sum() == 20 and g[g["sample"] == "all"].n.sum() == 24
    assert float(main.loc[2, "median_rate"]) == pytest.approx(
        d[d.in_rq1_comparison & (d.residual_weeks == 2)].rate.median(), abs=1e-6)
    assert float(main.loc[3, "median_rate"]) > float(main.loc[2, "median_rate"])
    row = c.set_index("sample")
    assert row.loc["unchanged", "n"] == 20 and row.loc["all", "n"] == 24
    from scipy.stats import spearmanr          # ties inside a group keep rho below 1, so compare with scipy
    main_sample = d[d.in_rq1_comparison]
    assert float(row.loc["unchanged", "spearman_rho"]) == pytest.approx(
        spearmanr(main_sample.residual_weeks, main_sample.rate)[0], abs=1e-6)
    assert float(row.loc["all", "spearman_rho"]) == pytest.approx(spearmanr(d.residual_weeks, d.rate)[0], abs=1e-6)
    assert float(row.loc["unchanged", "spearman_rho"]) > 0.8


def test_analysis_with_no_relationship_is_near_zero():
    rng = np.random.default_rng(7)
    d = made_up_rates()
    d["rate"] = rng.uniform(30, 55, len(d))
    rho = float(services.analyse(d)["dw.rq1_correlation"].set_index("sample").loc["all", "spearman_rho"])
    assert abs(rho) < 0.5


@needs_data
def test_real_file_known_values():
    """The numbers in the group's 25 Oct 2026 proposal, recomputed from the database."""
    from pipeline import build, db
    eng = db.engine()
    assert build.run(eng) == 0
    with eng.connect() as conn:
        f = pd.read_sql(text("SELECT * FROM dw.fact_collection_service"), conn)
        g = pd.read_sql(text("SELECT * FROM dw.rq1_group WHERE sample = 'unchanged' ORDER BY residual_weeks"), conn)
        c = pd.read_sql(text("SELECT * FROM dw.rq1_correlation WHERE sample = 'unchanged'"), conn).iloc[0]
        v21 = conn.execute(text("SELECT passed FROM audit.validation_result WHERE rule_id = 'V21' "
                                "ORDER BY run_id DESC LIMIT 1")).scalar()
    assert len(f) == 32 and int(f.changed_since_2024.sum()) == 6 and int((~f.has_start_date).sum()) == 23
    assert f.confidence.value_counts().to_dict() == {"high": 16, "medium": 15, "low": 1}
    assert list(g.n) == [13, 10, 3]
    assert [float(x) for x in g.median_rate] == pytest.approx([43.16, 48.53, 53.17], abs=0.01)
    assert c.n == 26 and float(c.spearman_rho) == pytest.approx(0.382, abs=0.001)
    assert float(c.spearman_p) == pytest.approx(0.054, abs=0.001)
    assert v21
