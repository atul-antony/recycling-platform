"""Drivers analysis (Drivers & Data Model role, objective O5 in Raj Kumar's
specification): which council characteristics are associated with higher or
lower household recycling rates.

Follows the specification (docs/drivers_analysis.md):
- Unit: the 32 councils. Outcome: the 2024 recycling rate, repeated for 2022
  and 2023 (all on SEPA's current method).
- Three predictors fixed before analysis: deprivation share (SIMD 2020v2),
  rural population share (URC 2022 classes 5-6) and log population density.
  Nothing is selected from the data.
- Spearman correlations; one OLS regression with coefficients and 95% CIs;
  sensitivity checks without the three island councils and leaving out each
  council in turn; repeats for 2022 and 2023.
- Diagnostics: VIF, Cook's distance, Shapiro-Wilk on residuals, Breusch-Pagan,
  and HC3 robust intervals alongside the ordinary ones.
Associations between areas, not causes.

Numbers are rounded to 6 dp before loading, so table checksums are identical
on every machine.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats
from sqlalchemy import text
from statsmodels.stats.diagnostic import het_breuschpagan
from statsmodels.stats.outliers_influence import variance_inflation_factor

from .validate import Result

MAIN_YEAR = 2024                 # specification: "model 2024 recycling rates"
REPEAT_YEARS = (2023, 2022)      # specification: "repeats for 2022 and 2023"
ISLANDS = ("S12000013", "S12000023", "S12000027")
FORMULA = "{y} ~ simd10 + rural10 + log_density"

TERM_LABELS = {
    "Intercept": "Intercept",
    "simd10": "Deprivation (+10 pp of people in the most deprived 20%)",
    "rural10": "Rural share (+10 pp of people in rural areas)",
    "log_density": "Log population density (+1 = density x 2.7)",
}

# model_id, label, outcome year, sample, is_main, note
MODELS = [
    ("main", f"Main model ({MAIN_YEAR})", MAIN_YEAR, "all", True,
     "The specified model: three predictors fixed in advance, all 32 councils including the islands."),
    ("no_islands", f"Without island councils ({MAIN_YEAR})", MAIN_YEAR, "mainland", False,
     "Sensitivity check: Na h-Eileanan Siar, Orkney and Shetland removed together."),
    ("year_2023", "Repeat for 2023", 2023, "all", False, "Stability check: same model, 2023 rates."),
    ("year_2022", "Repeat for 2022", 2022, "all", False, "Stability check: same model, 2022 rates."),
]

CORRELATES = [
    ("simd_q1_share", "Deprivation (share in most deprived 20%)"),
    ("rural_share", "Rural share"),
    ("log_density", "Log population density"),
]


@dataclass
class Drivers:
    tables: dict[str, pd.DataFrame]
    result: Result


def council_frame(conn) -> pd.DataFrame:
    """One row per council: rates for the modelled years and the three predictors."""
    years = (MAIN_YEAR, *REPEAT_YEARS)
    c = pd.read_sql(text("SELECT council_code, council_name, simd_q1_share, rural_share "
                         "FROM bi.dim_council"), conn).set_index("council_code")
    # Density is fixed at the outcome year (group decision, 2026-10-29): the specified model
    # must not move when a newer year of population data arrives. bi.dim_council shows the
    # latest year for display; the model does not use it.
    dens = pd.read_sql(text("SELECT p.council_code, LN(p.population / a.area_km2) AS log_density "
                            "FROM dw.fact_population p "
                            "JOIN dw.fact_land_area a ON a.council_code = p.council_code AND a.is_primary "
                            "WHERE p.year = :y"), conn, params={"y": MAIN_YEAR}).set_index("council_code")
    c["log_density"] = dens.log_density
    w = pd.read_sql(text("SELECT council_code, year, recycled_t, generated_t FROM dw.fact_household_waste "
                         "WHERE year BETWEEN :a AND :b"), conn, params={"a": min(years), "b": max(years)})
    d = pd.DataFrame({
        "council_name": c.council_name,
        "simd_q1_share": c.simd_q1_share.astype(float),
        "rural_share": c.rural_share.astype(float),
        "log_density": c.log_density.astype(float),
    }).sort_index()
    for y in years:
        wy = w[w.year == y].set_index("council_code")
        d[f"rate_{y}"] = wy.recycled_t.astype(float) / wy.generated_t.astype(float) * 100
    d["island"] = d.index.isin(ISLANDS)
    d["simd10"] = d.simd_q1_share * 10
    d["rural10"] = d.rural_share * 10
    return d


def _sample(d: pd.DataFrame, sample: str) -> pd.DataFrame:
    return d if sample == "all" else d[~d.island]


def fit_all(d: pd.DataFrame) -> dict[str, pd.DataFrame]:
    models, coefs = [], []
    for order, (mid, label, year, sample, is_main, note) in enumerate(MODELS, 1):
        data = _sample(d, sample)
        f = FORMULA.format(y=f"rate_{year}")
        r = smf.ols(f, data).fit()
        rh = smf.ols(f, data).fit(cov_type="HC3", use_t=True)
        exog, names = r.model.exog, r.model.exog_names
        ci, cih = r.conf_int(0.05), rh.conf_int(0.05)
        sd_y = data[f"rate_{year}"].std(ddof=1)
        vifs = {t: variance_inflation_factor(exog, i) for i, t in enumerate(names) if t != "Intercept"}
        models.append({
            "model_id": mid, "label": label, "formula": f.replace(f"rate_{year}", "rate"),
            "outcome": f"Recycling rate {year} (%)", "outcome_year": year, "sample": sample,
            "n": int(r.nobs), "r2": r.rsquared, "adj_r2": r.rsquared_adj, "is_main": is_main,
            "max_vif": max(vifs.values()), "shapiro_p": stats.shapiro(r.resid).pvalue,
            "breusch_pagan_p": het_breuschpagan(r.resid, exog)[1], "sort_order": order, "note": note})
        for i, term in enumerate(names):
            coefs.append({
                "model_id": mid, "term": term, "term_label": TERM_LABELS[term],
                "estimate": r.params[term], "std_error": r.bse[term],
                "ci95_low": ci.loc[term, 0], "ci95_high": ci.loc[term, 1], "p_value": r.pvalues[term],
                "hc3_ci95_low": cih.loc[term, 0], "hc3_ci95_high": cih.loc[term, 1], "hc3_p_value": rh.pvalues[term],
                "std_beta": None if term == "Intercept" else r.params[term] * data[term].std(ddof=1) / sd_y,
                "vif": vifs.get(term), "sort_order": i})

    # main model: councils against expectation, and leave-one-out
    f = FORMULA.format(y=f"rate_{MAIN_YEAR}")
    main = smf.ols(f, d).fit()
    infl = main.get_influence()
    std_resid = infl.resid_studentized_internal
    council = pd.DataFrame({
        "council_code": d.index, "outcome_rate": d[f"rate_{MAIN_YEAR}"].values,
        "fitted_main": main.fittedvalues.values, "residual_main": main.resid.values,
        "std_resid_main": std_resid, "vs_expected": [_band(s) for s in std_resid],
        "cooks_d_main": infl.cooks_distance[0]})
    loo = []
    for code in d.index:
        rr = smf.ols(f, d.drop(code)).fit()
        loo += [{"dropped_council": code, "term": t, "estimate": rr.params[t],
                 "change_vs_full": rr.params[t] - main.params[t],
                 "sign_flipped": bool(np.sign(rr.params[t]) != np.sign(main.params[t]))}
                for t in rr.params.index]

    corr = []
    for sample in ("all", "mainland"):
        data = _sample(d, sample)
        for order, (var, label) in enumerate(CORRELATES, 1):
            rho, p = stats.spearmanr(data[f"rate_{MAIN_YEAR}"], data[var])
            corr.append({"sample": sample, "predictor": var, "predictor_label": label, "n": len(data),
                         "pearson_r": data[f"rate_{MAIN_YEAR}"].corr(data[var]), "spearman_rho": rho,
                         "spearman_p": p, "sort_order": order})
    return {"dw.driver_model": _round(pd.DataFrame(models)),
            "dw.driver_coef": _round(pd.DataFrame(coefs)),
            "dw.driver_council": _round(council),
            "dw.driver_loo": _round(pd.DataFrame(loo)),
            "dw.driver_correlation": _round(pd.DataFrame(corr))}


def _band(s: float) -> str:
    """Studentized residual of the main model -> neutral plain-language band.
    About a third of councils fall outside +/-1 by chance alone, so the labels
    describe the gap from the prediction, not performance."""
    if s >= 2:
        return "Much higher than predicted"
    if s >= 1:
        return "Higher than predicted"
    if s > -1:
        return "About as predicted"
    if s > -2:
        return "Lower than predicted"
    return "Much lower than predicted"


def _round(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        if out[col].dtype == object and out[col].map(lambda v: isinstance(v, float)).any():
            out[col] = out[col].map(lambda v: None if v is None or pd.isna(v) else round(float(v), 6))
        elif pd.api.types.is_float_dtype(out[col]):
            out[col] = out[col].round(6)
    return out


def check(tables: dict[str, pd.DataFrame], d: pd.DataFrame) -> Result:
    """V20: each model fitted on the expected councils, estimates finite,
    fitted + residual = outcome, one leave-one-out fit per council.
    Collinearity is reported, not failed: the predictors are fixed by the
    specification, and VIF above 10 is the usual 'severe' level."""
    m, c, k, loo = (tables[t] for t in ("dw.driver_model", "dw.driver_coef", "dw.driver_council", "dw.driver_loo"))
    problems = []
    expected_n = {"all": len(d), "mainland": int((~d.island).sum())}
    for r in m.itertuples():
        if r.n != expected_n[r.sample]:
            problems.append(f"{r.model_id}: n={r.n}, expected {expected_n[r.sample]}")
    if not np.isfinite(c[["estimate", "std_error", "p_value"]].astype(float).to_numpy()).all():
        problems.append("non-finite estimate")
    gap = (k.fitted_main + k.residual_main - k.outcome_rate).abs().max()
    if gap > 1e-5 or len(k) != len(d):
        problems.append(f"council table: {len(k)} rows, fitted + residual off by {gap:.2e}")
    if loo.dropped_council.nunique() != len(d):
        problems.append(f"leave-one-out: {loo.dropped_council.nunique()} fits, expected {len(d)}")
    main = m[m.model_id == "main"].iloc[0]
    if float(main.max_vif) >= 10:
        problems.append(f"main model VIF {float(main.max_vif):.1f} (severe)")
    flips = int(loo[loo.term != "Intercept"].sign_flipped.sum())
    detail = ("; ".join(problems) if problems else
              f"{len(m)} models; main n={main.n}, R2={float(main.r2):.3f}, max VIF {float(main.max_vif):.1f}; "
              f"leave-one-out sign flips {flips}")
    return Result("V20", "dw.driver_*", "log", not problems, len(problems), detail)


def run(conn) -> Drivers:
    d = council_frame(conn)
    tables = fit_all(d)
    return Drivers(tables, check(tables, d))
