# Drivers analysis

**Question:** which council characteristics are associated with higher or lower
household recycling rates?

This is objective **O5** of the Drivers & Data Model specification (Raj Kumar,
form dated 18 October 2026). Atul Antony built it on 20 Oct 2026 while covering the role,
following the specification as written. Section 6 lists the few points where the
specification left a choice open. Code: `src/pipeline/drivers.py`. It runs on
every build, and rule V20 checks it. Results are in `bi.driver_*` (Power BI) and
`data/exports/driver_*.csv`.

## 1. Data

| | As specified |
|---|---|
| Unit | The 32 councils; no missing values, so no imputation |
| Outcome | 2024 household recycling rate (recycled / generated x 100, SEPA's current method), repeated for 2023 and 2022 |
| Deprivation | Share of the council's population in Scotland's most deprived fifth of data zones, SIMD 2020v2, 2017 populations. In the models: per **+10 pp** |
| Rural share | Population share in the two rural classes (accessible and remote rural) of the Urban Rural Classification 2022 council table. Per **+10 pp** |
| Log density | Natural log of 2024 mid-year population / land area (people per km²). Fixed at the outcome year by group decision (29 Oct 2026), so the model does not move when a newer population year arrives |

## 2. Method (as specified)

1. Scatter plots and **Spearman correlations** of each predictor with the 2024 rate.
2. **One regression with three predictors fixed before analysis** (ordinary least
   squares), reporting coefficients, 95% confidence intervals and diagnostics.
   The specification calls it descriptive: three predictors on 32 councils is
   the limit of Harrell's (2015) guide of about 15 cases per predictor, and
   nothing is selected from the data.
3. **Sensitivity checks:** the three island councils removed together, then each
   council removed in turn.
4. **Stability:** the same regression for 2023 and 2022.

Diagnostics: variance inflation factors, Cook's distance, Shapiro-Wilk test on
the residuals, Breusch-Pagan test for unequal variance, and HC3 robust intervals
next to the ordinary ones.

## 3. Results (v1.0 data)

**Spearman correlations with the 2024 rate**

| Predictor | All 32 | Mainland 29 |
|---|---|---|
| Deprivation | -0.08 (p = 0.66) | -0.40 (p = 0.03) |
| Rural share | 0.06 (p = 0.76) | 0.36 (p = 0.06) |
| Log density | -0.04 (p = 0.83) | -0.32 (p = 0.09) |

Across all councils, no single characteristic is related to the rate on its own.
On the mainland, councils with more deprivation, and more urban councils, tend
to recycle less. The islands, which are rural but recycle least, cancel this out
in the full set.

**Regression, 2024** (n = 32, R² = 0.51, adjusted 0.46):

| Term | Estimate (pp) | 95% CI | p |
|---|---|---|---|
| Deprivation (+10 pp) | -2.1 | -4.5 to 0.3 | 0.08 |
| Rural share (+10 pp) | -8.0 | -11.1 to -5.0 | < 0.001 |
| Log density (+1) | -8.5 | -12.3 to -4.8 | < 0.001 |

**Reading the rural and density terms.** Both are strongly negative, yet neither
correlates with the rate on its own. The reason is that they move together
(r = -0.92, VIF about 7). Each coefficient is the association with the *other*
held fixed, a situation that barely occurs among real councils, so the two should
not be read separately. Together they describe one pattern: compared with what
its density alone would suggest, a more rural council recycles less, and
compared with its rural share, a denser council recycles less. In practice,
rates are highest in mid-density, mixed councils and lowest in both the big
cities and the most remote areas. The coefficients describe that pattern; they
do not separate a "rural effect" from a "density effect".

**Deprivation** is negative in every model (-1.9 to -2.5 pp per 10 pp). Its
interval includes zero in 2024 and 2023 (p = 0.08) and excludes it in 2022
(p = 0.03). The direction is consistent; the size is uncertain with 32 councils.

**Sensitivity and stability**

| Check | Deprivation | Rural share | Log density | R² |
|---|---|---|---|---|
| Main (2024) | -2.1 | -8.0 | -8.5 | 0.51 |
| Without the 3 island councils | -1.9 | -4.3 (p = 0.04) | -5.2 (p = 0.02) | 0.33 |
| 2023 | -2.2 | -8.4 | -8.7 | 0.50 |
| 2022 | -2.5 | -8.8 | -9.1 | 0.57 |
| Leave one council out (range) | -2.4 to -1.6 | -8.8 to -6.9 | -9.4 to -7.5 | |

No coefficient changes sign when any one council is left out. Without the
islands, the rural and density terms roughly halve but keep their direction, so
the pattern is not just the islands.

**Diagnostics.** Residuals are consistent with normality (Shapiro-Wilk p = 0.84).
The Breusch-Pagan test does not detect unequal variance (p = 0.36), but with 32
councils it has little power, and the residual spread is uneven: about 7 pp for
councils with low or high deprivation, about 4 pp in the middle. The ordinary
intervals are the main ones; HC3 intervals are reported alongside them (`hc3_*`
columns), and for deprivation the two disagree (section 6). The largest VIF is 7.5 (rural share), below the usual severe
level of 10 but high: this is the collinearity described above. The most
influential councils are Shetland (Cook's distance 0.25) and Orkney (0.22).

**Councils against expectation** (2024, `bi.driver_council`). South Lanarkshire,
Shetland, Orkney, West Dunbartonshire and Highland recycle less than their
characteristics predict. Clackmannanshire, Moray, East Lothian and Na h-Eileanan
Siar recycle more.

## 4. How to read it

These are associations between council areas, not causes, and they say nothing
about individual households (Robinson, 1950). Deprivation (SIMD 2020v2, 2017
populations) and rurality (Census 2022) are snapshots, set against 2022-24
rates. Collection services, which Abbott, Nandeibam and O'Shea (2011) link to
recycling rates, are the main omitted variable. The group's collection-services
table is a 2026 snapshot. The group agreed to load it and report it separately as
descriptive evidence, not in this regression (`docs/collection_services_rq1.md`;
Raj Kumar agreed, no objections by 23 Oct 2026).

## 5. Checks

- **V20** (every build): each model is fitted on the expected councils, estimates
  are finite, fitted plus residual equals the outcome, there is one
  leave-one-out fit per council, and VIF is below 10.
- **Independent check, 20 Oct 2026:** the main model was recomputed from scratch
  (numpy OLS), with every input rebuilt from the source tables. Every estimate,
  CI and p-value matches within 0.001, R² is identical to 5 dp, and the
  leave-one-out results agree (0 sign flips).
- **Tests:** `tests/test_drivers.py` recovers known coefficients from made-up data
  (runs in CI) and checks the real results (needs the raw data).

## 6. Choices the specification left open (agreed by Raj, 4 Nov 2026)

Raj Kumar, owner of the Drivers specification, replied on 4 Nov 2026 that all three
choices below are OK: the interval type (OLS main, HC3 alongside), NRS land area,
and the display bands with their caption. Recorded in `docs/decisions.md` and
`docs/governance_approvals.md`.

1. **Interval type.** The specification does not name one. The main figures use
   ordinary OLS intervals (the statsmodels default); HC3
   robust intervals are reported too. For deprivation in 2024 OLS is the only
   method whose interval includes zero:

   | Method | 95% CI, deprivation (2024) |
   |---|---|
   | OLS (main) | -4.45 to 0.28 (p = 0.08) |
   | HC1 / HC2 | -3.79 to -0.39 (p = 0.02) |
   | HC3 | -3.90 to -0.28 (p = 0.03) |
   | Pairs bootstrap (5,000) | -4.06 to -0.32 |
   | Wild bootstrap (5,000) | -3.56 to -0.60 |

   The residual spread is uneven (see Diagnostics), and robust intervals can
   also be too narrow with 32 councils and high-leverage points (Glasgow, the
   three islands), so neither method is clearly right. The direction is negative
   in every model; whether the interval excludes zero depends on the method, so
   the evidence for deprivation is suggestive, not firm. The report should say
   this and should not quote whichever p-value is smaller.
2. **Land area.** The specification cites the Scottish Government land area. The
   group database uses NRS land area as primary, because it matches the NRS
   population. The two agree within 0.34% for every council (rule V16). Refitting
   with the Scottish Government land area moves log density by at most 0.003
   and changes the results only in the third decimal place (log density -8.538
   vs -8.534; R² 0.5120 vs 0.5118), so the choice does not matter.
3. **Above or below expected.** Councils are banded by studentized residual at
   ±1 and ±2 for the dashboard. The specification does not ask for this band; it
   is a display aid. The bands are the same with internal or external
   studentized residuals: 4 councils above, 4 below, 1 well below (South
   Lanarkshire). That is about what chance alone gives: with normal residuals,
   about 10 of 32 councils fall outside ±1 and about 1.5 outside ±2. No council
   is a statistical outlier (Bonferroni outlier test, smallest adjusted p = 1.0).
   The bands therefore have neutral labels ("Much higher", "Higher", "About as",
   "Lower" and "Much lower than predicted"), and the dashboard should add a caption such as "About a third of councils fall
   outside ±1 by chance alone; no council is a statistical outlier", so a band is
   not read as a judgement of performance.

Before reading the specification, an exploratory look at the data suggested a
curved density relationship. It is not used anywhere, because the specification
fixes the predictors in advance. The rural and density terms together capture
the same pattern.

## References

Abbott, A., Nandeibam, S. and O'Shea, L. (2011) 'Explaining the variation in
household recycling rates across the UK', *Ecological Economics*, 70(11),
pp. 2214-2223.

Harrell, F.E. (2015) *Regression modeling strategies*. 2nd edn. Cham: Springer.

Robinson, W.S. (1950) 'Ecological correlations and the behavior of individuals',
*American Sociological Review*, 15(3), pp. 351-357.
