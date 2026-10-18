# Data dictionary

Generated from `docs/dictionary.yaml` by `python -m pipeline build`. Do not edit by hand.

## dw.dim_council

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | no | GSS code | Current 9-character GSS code; S92000003 = Scotland | reference/council_reference.csv |
| council_name | character varying | no |  | Canonical council name | reference/council_reference.csv |
| is_council | boolean | no |  | true for the 32 councils, false for Scotland | reference/council_reference.csv |
| former_code | character | yes | GSS code | Pre-2018 code, where the code changed | SSI 2017/430; SSI 2018/308 |
| code_change_ref | character varying | yes |  | Statutory instrument that changed the boundary and code | legislation.gov.uk |
| boundary_hectares | numeric | yes | hectares | Area from the council boundary file (loaded later) | Spatial Hub boundaries |

## dw.dim_year

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| year | smallint | no |  | Calendar year, 2011-2030 | config/sources.yaml (series) |
| period_code | character | no |  | Definition period: P1 2011-13, P2 2014-21, P3 2022+ | reference/definition_periods.csv |
| compost_modelled | boolean | no |  | true for 2011-13, when SEPA modelled part of compost tonnage from 2014-15 proportions | SEPA quality report |
| is_observed | boolean | no |  | Year has published SEPA data in the series | config/sources.yaml |
| is_forecast | boolean | no |  | Year is in the forecast horizon only | config/sources.yaml |

## dw.fact_household_waste

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | no | GSS code | Council | all SEPA files; names matched via dw.council_name_map; sgov file already has codes |
| year | smallint | no |  | Calendar year of the waste data |  |
| release_id | character varying | no |  | SEPA release the row comes from (latest release holding that year) | dw.dim_release |
| version_flag | character varying | no |  | sgov_vintage (2011-20, older vintage), revised (2021, 2023), first_published (2022), current (2024) |  |
| period_code | character | no |  | Definition period in force that year | dw.dim_year |
| generated_t | numeric | yes | tonnes | Household waste generated | sgov: sum of 'Waste Generated' over 23 categories; otherwise the published column |
| recycled_t | numeric | yes | tonnes | Household waste recycled (incl. composted) | as generated_t |
| other_diversion_t | numeric | yes | tonnes | Household waste diverted from landfill other than by recycling | as generated_t |
| landfilled_t | numeric | yes | tonnes | Household waste landfilled | as generated_t |
| recycling_rate_pub | numeric | yes | % | Recycling rate as published by SEPA (1 dp in sgov, 2023 and 2024 files; full precision in 2022 tables) |  |
| recycling_rate_calc | numeric | yes | % | recycled_t / generated_t x 100, computed in the database | generated column |
| carbon_tco2e | numeric | yes | tCO2e | Carbon impact as published; NULL for 2011-20 (not in the sgov file) |  |
| null_reason | character varying | yes |  | Reason code when a value is missing | dw.ref_reason_code |
| src_file_id | integer | no |  | Source file of the row | stg.source_file |
| src_sheet | character varying | yes |  | Worksheet in the source file; NULL for the sgov CSV |  |
| src_row | integer | yes |  | Row number as Excel shows it; NULL for sgov rows, which are sums over many CSV rows |  |

## dw.waste_versions

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | no | GSS code | Council or Scotland (S92000003) |  |
| year | smallint | no |  | Calendar year of the waste data |  |
| release_id | character varying | no |  | SEPA release | dw.dim_release |
| version | character varying | no |  | original | revised | first_published | current | restated (a rate repeated in a later file) |  |
| method | character varying | no |  | 2022 only: new (IBA metals counted as recycled) or old method; otherwise n/a |  |
| measure | character varying | no |  | generated_t, recycled_t, recycled_pct, other_diversion_t, other_diversion_pct, landfilled_t, landfilled_pct, carbon_tco2e |  |
| value | numeric | yes | tonnes, % or tCO2e by measure | Value exactly as published |  |
| src_file_id | integer | no |  | Source file | stg.source_file |
| src_sheet | character varying | yes |  | Worksheet |  |
| src_row | integer | yes |  | Row number as Excel shows it |  |

## dw.seam_estimate

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | no | GSS code | Council |  |
| rate_2021_original | numeric | yes | % | 2021 recycling rate as first published | SEPA (2023) Table 16, ORIGINAL |
| rate_2021_revised | numeric | yes | % | 2021 recycling rate after SEPA's revisions | SEPA (2023) Table 16, REVISED |
| delta_pp | numeric | yes | percentage points | revised - original: estimated size of the 2020/21 vintage break for the council | generated column |

## dw.fact_population

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | no | GSS code | Council |  |
| year | smallint | no |  | Mid-year (30 June) of the estimate, 2011-2025 |  |
| population | integer | no | persons | Mid-year population estimate, all persons | NRS mid-year estimates time series, Table 3 (rebased series to mid-2025) |
| release_id | character varying | no |  | Release | dw.dim_release |

## dw.fact_deprivation

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | no | GSS code | Council |  |
| simd_version | character varying | no |  | SIMD edition: 2020v2 (time-invariant; one value per council) |  |
| dz_count | smallint | no | data zones | Number of 2011 data zones in the council | SIMD 2020v2 data zone lookup |
| pop_total | integer | no | persons | Sum of data-zone populations (2017 base used by SIMD 2020v2) | SIMD 2020v2 lookup 'Population' |
| pop_q1 | integer | no | persons | Population in data zones in SIMD quintile 1 (most deprived 20% in Scotland) |  |
| pop_q2 | integer | no | persons | Population in SIMD quintile 2 |  |
| pop_q3 | integer | no | persons | Population in SIMD quintile 3 |  |
| pop_q4 | integer | no | persons | Population in SIMD quintile 4 |  |
| pop_q5 | integer | no | persons | Population in SIMD quintile 5 (least deprived) |  |
| share_q1 | numeric | yes | proportion 0-1 | Share of the council's population living in quintile-1 data zones | pop_q1 / pop_total (generated column) |
| release_id | character varying | no |  | Release | dw.dim_release |

## dw.fact_rurality

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | no | GSS code | Council |  |
| ur_scheme | character varying | no |  | Classification edition: URC2022 |  |
| ur_class | smallint | no |  | 6-fold class 1-6 (Large urban ... Remote rural) | dw.ref_ur6_class |
| share | numeric | no | proportion 0-1 | Share of the council's Census 2022 population in the class, as published | SG Urban Rural Classification 2022, CA6FOLD sheet |
| release_id | character varying | no |  | Release | dw.dim_release |

## dw.fact_land_area

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | no | GSS code | Council |  |
| source | character varying | no |  | nrs (NRS mid-2025 Table 4) | sg_land_2014 (SG land area, 2011 data zones) | boundary (Spatial Hub boundary file) |  |
| area_km2 | numeric | no | km2 | Land area; hectares / 100 for the SG and boundary sources |  |
| is_primary | boolean | no |  | true for the source used for density (NRS) |  |
| release_id | character varying | no |  | Release | dw.dim_release |

## dw.ref_lgbf_indicator

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| indicator_code | character varying | no |  | LGBF indicator code (ENV01a, ENV02a, ENV06, ENV07a) | LGBF Indicator_Information.csv |
| title | character varying | no |  | Indicator title as published |  |
| unit | character varying | yes |  | Unit as published |  |
| reporting_period | character varying | yes |  | Annual, or 3 Year Aggregates for satisfaction |  |
| series_break | character varying | yes |  | Published series-break note |  |

## dw.fact_lgbf_waste

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | no | GSS code | Council | LGBF names matched via dw.council_name_map |
| year | smallint | no |  | First calendar year of the LGBF label (2024-25 -> 2024). For ENV06 this is SEPA's calendar year (checked by V17); for costs it is the financial year starting April of that year; for ENV07a the last year of a 3-year rolling window |  |
| indicator_code | character varying | no |  | LGBF indicator | dw.ref_lgbf_indicator |
| fin_year | character | no |  | Year label as published (e.g. 2024-25) |  |
| value_cash | numeric | yes | GBP per premises / proportion 0-1 | Indicator value in cash terms | LGBF_Data_Table_Cash.csv |
| value_real | numeric | yes | GBP per premises at 2024-25 prices / proportion | Indicator value in real terms | LGBF_Data_Table_Real.csv |
| numerator_cash | numeric | yes | GBP thousand (costs) | Numerator, e.g. net expenditure on waste collection |  |
| denominator | numeric | yes | premises | Denominator |  |
| release_id | character varying | no |  | Release | dw.dim_release |

## dw.v_o5_council

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| comparison | text | yes |  | R21 = 2021 original vs revised (Table 16); M22 = 2022 old vs new method (Table 15); R23 = 2023 original vs revised (2024 release) | dw.waste_versions |
| year | integer | yes |  | Data year being compared |  |
| period_code | character | yes |  | Definition period of that year | dw.dim_year |
| council_code | character | yes | GSS code | Council (32; Scotland excluded) |  |
| council_name | character varying | yes |  | Canonical council name | dw.dim_council |
| rate_before | numeric | yes | % | Recycling rate as first published (R21, R23) or under the old method (M22) | dw.waste_versions (recycled_pct) |
| rate_after | numeric | yes | % | Recycling rate as revised (R21, R23) or under the new method (M22); equals the series value (V19) | dw.waste_versions (recycled_pct) |
| change_pp | numeric | yes | percentage points | rate_after - rate_before |  |
| rank_before | bigint | yes |  | Rank among the 32 councils by rate_before, 1 = highest; ties share the lowest rank |  |
| rank_after | bigint | yes |  | Rank by rate_after, 1 = highest |  |
| rank_change | bigint | yes |  | rank_before - rank_after; positive = moved up the table |  |
| recycled_t_before | numeric | yes | tonnes | Household waste recycled |  |
| recycled_t_after | numeric | yes | tonnes | Household waste recycled |  |
| recycled_t_change | numeric | yes | tonnes | recycled_t_after - recycled_t_before |  |
| generated_t_before | numeric | yes | tonnes | Household waste generated, before (blank for M22: Table 15 has no generated column) |  |
| generated_t_after | numeric | yes | tonnes | Household waste generated, after (blank for M22) |  |
| generated_t_change | numeric | yes | tonnes | generated_t_after - generated_t_before; R21 differences of a few tonnes come from the original being published in whole tonnes |  |

## dw.v_o5_summary

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| comparison | text | yes |  | R21, M22 or R23 (see dw.v_o5_council) |  |
| year | integer | yes |  | Data year being compared |  |
| period_code | character | yes |  | Definition period of that year |  |
| councils | bigint | yes |  | Councils compared (32) |  |
| scotland_rate_before | numeric | yes | % | Scotland rate before, as published (2023 file: 1 dp) |  |
| scotland_rate_after | numeric | yes | % | Scotland rate after |  |
| scotland_change_pp | numeric | yes | percentage points | Change in the published Scotland rate |  |
| scotland_rate_calc_before | numeric | yes | % | Scotland recycled / generated x 100, before (M22 uses the new-method generated, which the method does not change) |  |
| scotland_rate_calc_after | numeric | yes | % | Scotland recycled / generated x 100 |  |
| scotland_change_calc_pp | numeric | yes | percentage points | Change from tonnes; shows the 2023 national change hidden by 1 dp rounding |  |
| mean_change_pp | numeric | yes | percentage points | Mean council change (signed) |  |
| mean_abs_change_pp | numeric | yes | percentage points | Mean absolute council change |  |
| median_abs_change_pp | double precision | yes | percentage points | Median absolute council change |  |
| max_abs_change_pp | numeric | yes | percentage points | Largest absolute council change |  |
| max_change_council | text | yes |  | Council with the largest absolute change |  |
| councils_up | bigint | yes |  | Councils whose rate rose by more than 0.005 pp |  |
| councils_down | bigint | yes |  | Councils whose rate fell by more than 0.005 pp |  |
| councils_over_half_pp | bigint | yes |  | Councils that moved by more than 0.5 pp |  |
| councils_over_1pp | bigint | yes |  | Councils that moved by more than 1 pp |  |
| councils_rank_changed | bigint | yes |  | Councils whose rank changed |  |
| max_abs_rank_change | bigint | yes |  | Largest change in rank (places) |  |
| spearman_rho | double precision | yes |  | Spearman rank correlation between before and after rates (average ranks for ties); 1 = order unchanged |  |
