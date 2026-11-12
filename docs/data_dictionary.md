# Data dictionary

Generated from `docs/dictionary.yaml` by `python -m pipeline build`. Do not edit by hand.

Governance approvals and variance decisions are in `docs/governance_approvals.md` (hand-maintained, not generated).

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
| version_flag | character varying | no |  | sgov_vintage (2011-20, older vintage), revised (2021, 2023), first_published (2022), current (2024, 2025; each from the latest release for that year) |  |
| period_code | character | no |  | Definition period in force that year | dw.dim_year |
| generated_t | numeric | yes | tonnes | Household waste generated | sgov: sum of 'Waste Generated' over 23 categories; otherwise the published column |
| recycled_t | numeric | yes | tonnes | Household waste recycled (incl. composted) | as generated_t |
| other_diversion_t | numeric | yes | tonnes | Household waste diverted from landfill other than by recycling | as generated_t |
| landfilled_t | numeric | yes | tonnes | Household waste landfilled | as generated_t |
| recycling_rate_pub | numeric | yes | % | Recycling rate as published by SEPA (1 dp in sgov, 2023, 2024 and 2025 files; full precision in 2022 tables) |  |
| recycling_rate_calc | numeric | yes | % | recycled_t / generated_t x 100, computed in the database | generated column |
| carbon_tco2e | numeric | yes | tCO2e | Carbon impact as published; NULL for 2011-20 (not in the sgov file) and for 2025 (not in the 2025 data tables) |  |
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

## dw.ref_scenario

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| scenario_code | character varying | no |  | Forecast scenario key: current_trend, policy_change | reference/scenarios.csv |
| scenario_label | character varying | no |  | Label shown on the dashboard | reference/scenarios.csv |
| description | character varying | no |  | What the scenario assumes | Forecasting specification |
| sort_order | smallint | no |  | Display order | reference/scenarios.csv |

## dw.ref_benchmark

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| benchmark_id | character varying | no |  | Benchmark key; ZWP60_2030 is the only one | reference/benchmarks.csv |
| rate_pct | numeric | no | % | Benchmark household recycling rate | Scottish Government (2010) Zero Waste Plan |
| target_year | smallint | no |  | Year the benchmark is applied to | group specifications |
| applies_to | character varying | no |  | Which councils the benchmark applies to (all_councils) |  |
| label | character varying | no |  | Label shown on the dashboard |  |
| basis | character varying | no |  | Where the figure comes from and why it is a benchmark, not a statutory council target |  |
| status | character varying | no |  | proposed until the Governance lead confirms it; then confirmed | Governance lead |
| confirmed_by | character varying | yes |  | Who confirmed the benchmark (required when status = confirmed) |  |
| confirmed_on | date | yes |  | Date of confirmation |  |
| citation | character varying | no |  | Reference in Cite Them Right Harvard short form |  |

## dw.fact_forecast

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | no | GSS code | Council | data/inputs/forecast_table.csv (Forecasting) |
| year | smallint | no |  | Forecast year (2025-2030 only; rule M05) |  |
| scenario_code | character varying | no |  | Scenario | dw.ref_scenario |
| point_pct | numeric | no | % | Point forecast of the household recycling rate |  |
| lower80_pct | numeric | no | % | Lower bound of the 80% prediction interval |  |
| upper80_pct | numeric | no | % | Upper bound of the 80% prediction interval |  |
| lower95_pct | numeric | no | % | Lower bound of the 95% prediction interval |  |
| upper95_pct | numeric | no | % | Upper bound of the 95% prediction interval |  |
| prob_reach_benchmark | numeric | yes | probability 0-1 | Probability of reaching the benchmark by the benchmark year; required in the benchmark year |  |
| status | character varying | yes |  | on_track if the benchmark-year point forecast is at least the benchmark, else at_risk (Forecasting's rule; M04 checks it) |  |
| borderline | boolean | yes |  | true when the 80% interval contains the benchmark |  |
| model | character varying | no |  | Model used for the row | Forecasting |
| run_date | date | no |  | Date the forecasts were produced |  |
| input_release | character varying | no |  | SEPA release the model was fitted on | dw.dim_release |

## bi.dim_council

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | yes | GSS code | Council key (32 councils; Scotland is the total of all 32, not a row) |  |
| council_name | character varying | yes |  | Council name |  |
| is_island | boolean | yes |  | true for Na h-Eileanan Siar, Orkney Islands and Shetland Islands |  |
| island_group | text | yes |  | Island or Mainland, for slicers and the island sensitivity check |  |
| simd_q1_share | numeric | yes | share 0-1 | Share of population in Scotland's most deprived 20% of data zones | dw.fact_deprivation (SIMD 2020v2, 2017 populations) |
| rural_share | numeric | yes | share 0-1 | Share of population in the two rural classes (accessible rural + remote rural) | dw.fact_rurality (URC 2022) |
| urban_share | numeric | yes | share 0-1 | Share of population in large urban areas + other urban areas | dw.fact_rurality (URC 2022) |
| main_urban_rural_class | character varying | yes |  | Urban-rural class holding the largest share of the council's population (6-fold) | dw.fact_rurality (URC 2022) |
| population_latest | integer | yes | people | NRS mid-year population in the latest observed year | dw.fact_population |
| density_per_km2_latest | numeric | yes | people per km² | Latest-year population / NRS land area | dw.fact_population, dw.fact_land_area (primary) |
| log_density_latest | numeric | yes |  | Natural log of density_per_km2_latest (display only; the regression uses density at the outcome year, 2024) |  |
| area_km2 | numeric | yes | km² | NRS land area | dw.fact_land_area (primary) |
| context_year | smallint | yes |  | Latest observed year used for population and density |  |
| context_sources | text | yes |  | Editions of the context sources |  |

## bi.dim_year

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| year | smallint | yes |  | Calendar year 2011-2030 |  |
| year_label | text | yes |  | Year as text |  |
| period_code | character | yes |  | SEPA definition period: P1 2011-13, P2 2014-21, P3 2022+ |  |
| period_description | character varying | yes |  | What changed in the definition period |  |
| compost_modelled | boolean | yes |  | true for 2011-13 (compost partly modelled by SEPA) |  |
| is_observed | boolean | yes |  | Year has SEPA data |  |
| is_forecast | boolean | yes |  | Year is in the forecast horizon |  |
| data_type | text | yes |  | Observed or Forecast, for legends |  |
| iba_metals_recycled | boolean | yes |  | true if metals recovered from incinerator bottom ash count as recycled in the council figures: false for 2011-20 (sgov vintage, old method), true from 2021 (SEPA revised tables, new method) | SEPA 2022 data tables, note 2 |
| break_type | text | yes |  | definition (2014), method (2021: old-vintage to revised tables, and the metals method) or forecast (2025): the year is not like-for-like with the one before |  |
| break_note | text | yes |  | Why the year is not like-for-like with the year before |  |
| yoy_like_for_like | boolean | yes |  | false for 2011 (no earlier year) and for every break year; year-on-year change is flagged when false |  |
| release_id | text | yes |  | SEPA release the year's figures come from (observed years) | dw.fact_household_waste |
| version_flag | text | yes |  | sgov_vintage, revised, first_published or current | dw.fact_household_waste |

## bi.fact_waste

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | yes | GSS code | Council |  |
| year | smallint | yes |  | Observed year |  |
| generated_t | numeric | yes | tonnes | Household waste generated | dw.fact_household_waste |
| recycled_t | numeric | yes | tonnes | Household waste recycled (incl. composted) | dw.fact_household_waste |
| other_diversion_t | numeric | yes | tonnes | Diverted from landfill other than by recycling | dw.fact_household_waste |
| landfilled_t | numeric | yes | tonnes | Landfilled | dw.fact_household_waste |
| population | integer | yes | people | NRS mid-year population that year | dw.fact_population |
| recycling_rate_pub | numeric | yes | % | SEPA's published rate, for reconciliation only (hidden in the model) | dw.fact_household_waste |
| release_id | character varying | yes |  | SEPA release of the row |  |
| version_flag | character varying | yes |  | sgov_vintage, revised, first_published or current |  |

## bi.fact_forecast

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | yes | GSS code | Council | dw.fact_forecast |
| year | smallint | yes |  | Forecast year |  |
| scenario_code | character varying | yes |  | Scenario |  |
| point_pct | numeric | yes | % | Point forecast |  |
| lower80_pct | numeric | yes | % | 80% interval lower bound |  |
| upper80_pct | numeric | yes | % | 80% interval upper bound |  |
| lower95_pct | numeric | yes | % | 95% interval lower bound |  |
| upper95_pct | numeric | yes | % | 95% interval upper bound |  |
| prob_reach_benchmark | numeric | yes | probability 0-1 | Probability of reaching the benchmark by the benchmark year |  |
| status | character varying | yes |  | on_track or at_risk in the benchmark year |  |
| borderline | boolean | yes |  | 80% interval contains the benchmark |  |
| model | character varying | yes |  | Forecast model |  |
| run_date | date | yes |  | Date of the forecast run |  |
| input_release | character varying | yes |  | SEPA release the forecasts were fitted on |  |

## bi.dim_scenario

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| scenario_code | character varying | yes |  | Scenario key |  |
| scenario_label | character varying | yes |  | Label |  |
| description | character varying | yes |  | Assumption |  |
| sort_order | smallint | yes |  | Display order |  |

## bi.dim_benchmark

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| benchmark_id | character varying | yes |  | Benchmark key |  |
| rate_pct | numeric | yes | % | Benchmark rate |  |
| target_year | smallint | yes |  | Year the benchmark applies to |  |
| applies_to | character varying | yes |  | Councils covered |  |
| label | character varying | yes |  | Label |  |
| basis | character varying | yes |  | Source and status of the figure |  |
| status | character varying | yes |  | proposed or confirmed |  |
| confirmed_by | character varying | yes |  | Who confirmed it |  |
| confirmed_on | date | yes |  | When |  |
| citation | character varying | yes |  | Reference |  |

## bi.v_measure_reference

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | yes | GSS code | Council, or S92000003 for Scotland (sum of the 32) |  |
| council_name | character varying | yes |  | Council name or Scotland |  |
| year | smallint | yes |  | Observed year |  |
| generated_t | numeric | yes | tonnes | = [Generated (t)] |  |
| recycled_t | numeric | yes | tonnes | = [Recycled (t)] |  |
| rate_pct | numeric | yes | % | = [Recycling rate (%)]: recycled / generated x 100 |  |
| rate_prev_pct | numeric | yes | % | = [Recycling rate, previous year (%)] |  |
| yoy_change_pp | numeric | yes | pp | = [Year-on-year change (pp)] |  |
| yoy_like_for_like | boolean | yes |  | = [Year-on-year like-for-like] |  |
| benchmark_pct | numeric | yes | % | = [Benchmark rate (%)] |  |
| gap_to_benchmark_pp | numeric | yes | pp | = [Gap to benchmark (pp)]; in the latest year = [Gap to benchmark, latest year (pp)] |  |
| is_latest_year | boolean | yes |  | Row is the latest observed year |  |

## bi.v_forecast_reference

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | yes | GSS code | Council |  |
| council_name | character varying | yes |  | Council name |  |
| scenario_code | character varying | yes |  | Scenario |  |
| year | smallint | yes |  | Benchmark year |  |
| point_pct | numeric | yes | % | = [Forecast rate, benchmark year (%)] |  |
| lower80_pct | numeric | yes | % | = [Forecast lower 80 (%)] in the benchmark year |  |
| upper80_pct | numeric | yes | % | = [Forecast upper 80 (%)] in the benchmark year |  |
| lower95_pct | numeric | yes | % | = [Forecast lower 95 (%)] in the benchmark year |  |
| upper95_pct | numeric | yes | % | = [Forecast upper 95 (%)] in the benchmark year |  |
| benchmark_pct | numeric | yes | % | = [Benchmark rate (%)] |  |
| gap_to_benchmark_pp | numeric | yes | pp | = [Gap to benchmark, benchmark year (pp)] |  |
| prob_reach_benchmark | numeric | yes | probability 0-1 | = [Probability of reaching benchmark] |  |
| status | character varying | yes |  | with borderline, = [Forecast status] |  |
| borderline | boolean | yes |  | 80% interval contains the benchmark |  |
| rate_latest_pct | numeric | yes | % | = [Recycling rate, latest year (%)] |  |
| gap_latest_pp | numeric | yes | pp | = [Gap to benchmark, latest year (pp)] |  |

## bi.v_scotland_check

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| year | smallint | yes |  | Observed year |  |
| release_id | text | yes |  | Release of the council rows that year |  |
| version_flag | text | yes |  | Vintage of the council rows that year |  |
| iba_metals_recycled | boolean | yes |  | Council rows count incinerator bottom-ash metals as recycled (new method) | bi.dim_year |
| compared_on | text | yes |  | rate (new-method years) or recycled + other diversion (old-method years): what M06 compares |  |
| rebuilt_rate_pct | numeric | yes | % | Scotland's rate rebuilt from the 32 council rows (summed tonnes) |  |
| sepa_published_pct | numeric | yes | % | SEPA's national rate as charted in the 2024 release (new method in every year) | stg.sepa_national (hh-recycle-rate.xlsx) |
| rate_diff_pp | numeric | yes | pp | rebuilt minus published rate |  |
| rebuilt_generated_t | numeric | yes | tonnes | Sum of the 32 councils' generated tonnes |  |
| sepa_generated_t | numeric | yes | tonnes | SEPA national generated tonnes | hh-waste-generated.xlsx |
| rebuilt_diverted_t | numeric | yes | tonnes | Sum of the councils' recycled + other diversion tonnes |  |
| sepa_diverted_t | numeric | yes | tonnes | SEPA national recycled + other diversion tonnes | hh-recycle-breakdown.xlsx, hh-od.xlsx |
| diverted_diff_pp | numeric | yes | pp | (rebuilt minus SEPA diverted tonnes) / SEPA generated x 100 |  |
| like_for_like_diff_pp | numeric | yes | pp | rate_diff_pp in new-method years, diverted_diff_pp in old-method years; rule M06 tolerance 0.1 pp |  |
| method_effect_pp | numeric | yes | pp | Old-method years only: (SEPA national recycled minus rebuilt recycled) / SEPA generated x 100 = how much the metals method adds to Scotland's rate |  |

## dw.driver_model

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| model_id | character varying | no |  | main | no_islands | year_2023 | year_2022 |  |
| label | character varying | no |  | Model name for the dashboard |  |
| formula | character varying | no |  | rate ~ simd10 + rural10 + log_density (predictors fixed in the specification); terms defined in dw.driver_coef |  |
| outcome | character varying | no |  | Outcome in words |  |
| outcome_year | smallint | no |  | Year of the recycling rate modelled (2024 main; 2023 and 2022 repeats) |  |
| sample | character varying | no |  | all (32 councils) or mainland (29: the three island councils removed) |  |
| n | smallint | no |  | Councils in the model |  |
| r2 | numeric | no | proportion 0-1 | Share of the variation between councils the model accounts for |  |
| adj_r2 | numeric | no | proportion 0-1 | R2 adjusted for the number of predictors |  |
| is_main | boolean | no |  | true for the main model (2024 |  |
| max_vif | numeric | no |  | Largest variance inflation factor: rural share and density are correlated (r = -0.92), so about 7; above 10 counts as severe |  |
| shapiro_p | numeric | no |  | Shapiro-Wilk p-value for normal residuals (below 0.05 suggests non-normal) |  |
| breusch_pagan_p | numeric | no |  | Breusch-Pagan p-value for constant residual variance (below 0.05 suggests it varies; then prefer the HC3 intervals) |  |
| sort_order | smallint | no |  | Display order |  |
| note | character varying | yes |  | What the model checks |  |

## dw.driver_coef

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| model_id | character varying | no |  | Model | dw.driver_model |
| term | character varying | no |  | Intercept | simd10 | rural10 | log_density |  |
| term_label | character varying | no |  | Plain-language name with the unit of change |  |
| estimate | numeric | no | percentage points | Change in the recycling rate for the stated change in the predictor with the other two held fixed (association, not cause). Rural share and density move together, so read those two jointly | OLS (statsmodels 0.14) |
| std_error | numeric | no | percentage points | Ordinary least-squares standard error |  |
| ci95_low | numeric | no | percentage points | Lower 95% confidence limit (ordinary OLS; the specification's main interval) |  |
| ci95_high | numeric | no | percentage points | Upper 95% confidence limit (ordinary OLS) |  |
| p_value | numeric | no |  | Two-sided p-value for estimate = 0 (ordinary OLS t test); rounded to 6 dp |  |
| hc3_ci95_low | numeric | no | percentage points | Lower 95% limit with HC3 robust errors (diagnostic: robust to unequal variance) |  |
| hc3_ci95_high | numeric | no | percentage points | Upper 95% limit with HC3 robust errors |  |
| hc3_p_value | numeric | no |  | p-value with HC3 robust errors |  |
| std_beta | numeric | yes |  | Standardised coefficient: estimate x SD(predictor) / SD(outcome); blank for the intercept |  |
| vif | numeric | yes |  | Variance inflation factor (collinearity); blank for the intercept |  |
| sort_order | smallint | no |  | Display order within the model |  |

## dw.driver_council

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | no | GSS code | Council | dw.dim_council |
| outcome_rate | numeric | no | % | 2024 recycling rate, recycled / generated x 100 | dw.fact_household_waste |
| fitted_main | numeric | no | % | Rate the main model expects for a council with these characteristics |  |
| residual_main | numeric | no | percentage points | outcome_rate - fitted_main: positive = recycles more than its characteristics predict |  |
| std_resid_main | numeric | no |  | Studentized residual of the main model (residual / its standard error) |  |
| vs_expected | character varying | no |  | Band from std_resid_main: 'Much higher than predicted' >= 2, 'Higher than predicted' >= 1, 'About as predicted' between -1 and 1, 'Lower than predicted' > -2, 'Much lower than predicted' <= -2. About a third of councils fall outside +/-1 by chance; no council is a statistical outlier |  |
| cooks_d_main | numeric | no |  | Cook's distance: how much this council moves the main model; above 4/n (0.125) is influential |  |

## dw.driver_loo

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| dropped_council | character | no | GSS code | Council left out of this refit of the main model |  |
| term | character varying | no |  | Model term | dw.driver_coef |
| estimate | numeric | no | percentage points | Coefficient with that council left out |  |
| change_vs_full | numeric | no | percentage points | estimate minus the full-sample estimate |  |
| sign_flipped | boolean | no |  | true if leaving the council out reverses the sign of the coefficient |  |

## dw.driver_correlation

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| sample | character varying | no |  | all (32) or mainland (29) |  |
| predictor | character varying | no |  | simd_q1_share | rural_share | log_density |  |
| predictor_label | character varying | no |  | Plain-language name |  |
| n | smallint | no |  | Councils |  |
| pearson_r | numeric | no |  | Pearson correlation with the 2024 recycling rate |  |
| spearman_rho | numeric | no |  | Spearman rank correlation with the 2024 recycling rate (the specification's descriptive measure) |  |
| spearman_p | numeric | no |  | Two-sided p-value for spearman_rho |  |
| sort_order | smallint | no |  | Display order |  |

## dw.fact_collection_service

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | no | GSS code | Council (32) | collection_services_2026-10.csv |
| residual_weeks | smallint | no | weeks | Weeks between general-waste (residual) bin collections: 2, 3 or 4; the council's schedule in October 2026 | council web pages |
| residual_since | character varying | yes |  | When the current frequency began, as compiled (year, year-month or date); blank = no start date found (23 of 32) |  |
| residual_since_year | smallint | yes |  | Year part of residual_since; NULL when no start date |  |
| residual_planned | character varying | yes |  | Planned future frequency, if announced (East Ayrshire: 4-weekly from May 2026 to spring 2027) |  |
| changed_since_2024 | boolean | no |  | true if residual_since_year is 2024 or later: the 2024 rate was earned under another schedule or a change was under way |  |
| has_start_date | boolean | no |  | true if the date the current frequency began is known |  |
| in_rq1_comparison | boolean | no |  | true if the council is in the main RQ1 comparison (not changed in or after 2024); 26 of 32 | not changed_since_2024 |
| dry_recycling_containers | smallint | yes | containers | Number of containers for dry recycling (paper, plastics, cans, glass where mixed); NULL where not found |  |
| glass_kerbside | character varying | yes |  | Kerbside glass collection: Y, N or partial (some areas); NULL where not found |  |
| food_waste | character varying | yes |  | Separate food-waste collection: Y, N or partial (some areas); NULL where not found |  |
| food_with_garden | character varying | yes |  | Y if food waste is collected with garden waste, N if not |  |
| containers | text | yes |  | Free-text description of the bins and what goes in each |  |
| residual_source | text | yes |  | Web page the frequency was taken from |  |
| residual_source_date | character varying | yes |  | Date the frequency source was read or published (as compiled) |  |
| containers_source | text | yes |  | Web page the container details were taken from |  |
| confidence | character varying | no |  | Compiler's rating of the row: high (council page), medium (inferred or partly sourced), low (independent site only; confirm) |  |
| notes | text | yes |  | Compiler's notes, e.g. how the frequency was inferred |  |
| release_id | character varying | no |  | Release | dw.dim_release |
| src_file_id | integer | no |  | Source file | stg.source_file |
| src_row | integer | no |  | Row in the CSV (header = row 1) |  |

## dw.rq1_group

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| sample | character varying | no |  | unchanged = main comparison (councils whose frequency did not change in or after 2024); all = all 32 councils (sensitivity) |  |
| residual_weeks | smallint | no | weeks | Weeks between general-waste collections |  |
| n | smallint | no |  | Councils in the group |  |
| median_rate | numeric | no | % | Median 2024 household recycling rate of the councils in the group | dw.fact_household_waste; recycled_t / generated_t x 100 |
| mean_rate | numeric | no | % | Mean 2024 recycling rate in the group |  |
| min_rate | numeric | no | % | Lowest 2024 recycling rate in the group |  |
| max_rate | numeric | no | % | Highest 2024 recycling rate in the group |  |

## dw.rq1_correlation

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| sample | character varying | no |  | unchanged (main) or all |  |
| label | character varying | no |  | Plain-language name of the sample |  |
| n | smallint | no |  | Councils in the sample |  |
| spearman_rho | numeric | no |  | Spearman rank correlation between weeks between collections and the 2024 recycling rate; positive = less frequent collection goes with higher recycling |  |
| spearman_p | numeric | no |  | Two-sided p-value for rho (about 0.05 in the main sample, so borderline). Association only: councils with low recycling often cut frequency to raise it |  |
| note | character varying | yes |  | What the sample includes and why |  |

## dw.fact_licensed_site

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| src_file_id | integer | no |  | Source file (stg.source_file); with src_row leads back to the published row |  |
| src_row | integer | no |  | Record number in the SEPA download, header = 1 |  |
| year | smallint | no | year | Year of the SEPA waste sites return (2015-2025; 2025 may be provisional) | Waste Capacity Maps - Licensed sites information for download.csv |
| permit_number | character varying | no |  | SEPA permit or licence number (WML or PPC) |  |
| council_code | character | no | GSS code | Council the site is in, from SEPA's 'Local Authority of site'; mobile plant labelled 'Scotland' is not loaded | council name resolved through dw.council_name_map |
| activity | text | no |  | Waste site activity as published; several activities are separated by ' / ' |  |
| waste_type | character varying | yes |  | Waste types the site is licensed for, as published (household, commercial, industrial, ...) |  |
| status | character varying | no |  | Operational status of the site in that year: Operational | Not operational | Not applicable |  |
| annual_capacity_t | numeric | yes | tonnes per year | Permitted annual capacity as published; the file gives no unit, tonnes assumed (the landfill file states tonnes). NULL when blank (about 4%); 0 is as published | thousands separators removed (western and Indian grouping) |
| inputs_t | numeric | yes | tonnes | Waste inputs to the site (SEPA Table B) as returned; blank for about 38% of rows, so a total understates inputs | thousands separators removed |
| outputs_t | numeric | yes | tonnes | Waste outputs from the site (SEPA Table D) as returned; blank for about 40% of rows | thousands separators removed |
| latitude | numeric | yes | degrees | WGS84 latitude as published; NULL unless coords_status = ok |  |
| longitude | numeric | yes | degrees | WGS84 longitude as published; NULL unless coords_status = ok |  |
| coords_status | character varying | no |  | ok = a Scottish location; missing = blank in the file; invalid = outside Scotland (for example latitude 557.78), not kept and not corrected |  |
| civic_amenity | boolean | no |  | true if the activity includes 'Civic amenity' (household waste recycling centre) |  |
| transfer_station | boolean | no |  | true if the activity includes 'Transfer station' |  |
| composting | boolean | no |  | true if the activity includes 'Composting' |  |
| anaerobic_digestion | boolean | no |  | true if the activity includes 'Anaerobic digestion' |  |
| incineration | boolean | no |  | true if the activity includes 'Incineration' or 'Co-incineration' |  |
| landfill | boolean | no |  | true if the activity includes 'Landfill'; 'Landfill (not operational)' is not flagged |  |
| metal_recycler | boolean | no |  | true if the activity includes 'Metal recycler' |  |
| other_treatment | boolean | no |  | true if the activity includes 'Other treatment' |  |
| release_id | character varying | no |  | Release (SEPA_SITES_2026) |  |

## dw.fact_landfill_site

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| src_file_id | integer | no |  | Source file (stg.source_file) |  |
| src_row | integer | no |  | Record number in the SEPA download, header = 1 |  |
| year | smallint | no | year | Year of the SEPA landfill return (2015-2025; 2025 may be provisional) | Waste Capacity Maps - Landfill table for download.csv |
| permit_number | character varying | no |  | SEPA permit or licence number |  |
| council_code | character | no | GSS code | Council the landfill is in, from SEPA's 'Local Authority' | council name resolved through dw.council_name_map |
| status | character varying | no |  | Operational status in that year: Operational | Not operational | Not authorised by SEPA |  |
| landfill_type | character varying | no |  | Inert | Non-Hazardous | Hazardous | Historical - Unavailable | Pet cemetery |  |
| annual_capacity_t | numeric | yes | tonnes per year | Annual capacity on permit as published; NULL when blank | thousands separators removed (western and Indian grouping) |
| lifetime_capacity_t | numeric | yes | tonnes | Total landfill capacity (lifetime) on permit as published; in 5 rows remaining capacity is larger (rule V25) |  |
| remaining_capacity_t | numeric | yes | tonnes | Remaining capacity as at 31 December, from the column 'Remaining Capacity as at 31 December (tonnes)'; SEPA's repeated 'Remaining Capacity' column differs by 1 t in 9 rows (rule V25) |  |
| waste_accepted_t | numeric | yes | tonnes | Waste accepted that year as published; blank for most rows (reported for about 20%); in 26 rows it exceeds annual capacity (rule V25) |  |
| ceasing_date | date | yes |  | Estimated date for ceasing landfill, as published (blank for most rows); Excel's empty date 31/12/1899 is read as blank |  |
| latitude | numeric | yes | degrees | WGS84 latitude as published; NULL unless coords_status = ok |  |
| longitude | numeric | yes | degrees | WGS84 longitude as published; NULL unless coords_status = ok |  |
| coords_status | character varying | no |  | ok | missing | invalid, as for licensed sites |  |
| release_id | character varying | no |  | Release (SEPA_SITES_2026) |  |

## bi.facility_council_year

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | yes | GSS code | Council (32) |  |
| year | smallint | yes | year | 2015-2025; a council with no operational sites shows zeros |  |
| operational_licences | bigint | yes |  | Distinct permits with status Operational in that council and year |  |
| civic_amenity_sites | bigint | yes |  | Operational permits whose activity includes civic amenity; a permit with several activities is counted under each, so the activity columns do not add up to operational_licences |  |
| transfer_station_sites | bigint | yes |  | Operational permits that include a transfer station |  |
| composting_sites | bigint | yes |  | Operational permits that include composting |  |
| anaerobic_digestion_sites | bigint | yes |  | Operational permits that include anaerobic digestion |  |
| incineration_sites | bigint | yes |  | Operational permits that include incineration or co-incineration |  |
| landfill_licences | bigint | yes |  | Operational permits whose activity includes an operating landfill (see bi.landfill_council_year for capacity) |  |
| metal_recycler_sites | bigint | yes |  | Operational permits that include a metal recycler |  |
| annual_capacity_assumed_t | numeric | yes | assumed tonnes per year | Sum of permitted annual capacity over operational rows. SEPA does not state the unit for the licensed file, so tonnes are assumed (condition agreed with Raj, 6 Nov 2026) until SEPA confirms. Permitted, not throughput; blanks count as 0, so it understates where capacity is not stated |  |
| civic_amenity_capacity_assumed_t | numeric | yes | assumed tonnes per year | Permitted annual capacity (assumed tonnes, as above) of operational rows that include a civic amenity site; a multi-activity permit's capacity counts here in full |  |
| inputs_t_reported | numeric | yes | tonnes | Sum of inputs reported (Table B) by operational rows; not every site reports, see licences_reporting_inputs |  |
| licences_reporting_inputs | bigint | yes |  | Operational rows with a reported inputs figure |  |
| is_provisional | boolean | yes |  | true for 2025: SEPA's page covers 2014-2024, so 2025 rows are treated as provisional until SEPA confirms (condition agreed with Raj, 6 Nov 2026); show them as provisional on any chart or table |  |
| capacity_unit | text | yes |  | Unit label for the capacity columns: assumed tonnes (unit not stated by SEPA) |  |

## bi.landfill_council_year

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | yes | GSS code | Council (32) |  |
| year | smallint | yes | year | 2015-2025; a council with no operational landfill shows zeros |  |
| operational_landfills | bigint | yes |  | Landfill permits with status Operational in that council and year |  |
| operational_non_hazardous | bigint | yes |  | Of these, Non-Hazardous |  |
| operational_inert | bigint | yes |  | Of these, Inert |  |
| annual_capacity_t | numeric | yes | tonnes per year | Sum of annual capacity on permit, operational landfills |  |
| remaining_capacity_t | numeric | yes | tonnes | Sum of remaining capacity as at 31 December, operational landfills; permitted capacity, not an estimate of years left |  |
| waste_accepted_t | numeric | yes | tonnes | Sum of waste accepted that year, operational landfills; only those reporting it (see landfills_reporting_waste) |  |
| landfills_reporting_waste | bigint | yes |  | Operational landfills with a waste-accepted figure |  |
| is_provisional | boolean | yes |  | true for 2025: SEPA's page covers 2014-2024, so 2025 rows are treated as provisional until SEPA confirms (condition agreed with Raj, 6 Nov 2026) |  |

## bi.facility_dashboard

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | yes | GSS code | Council (32) |  |
| year | smallint | yes | year | 2015-2025 |  |
| is_provisional | boolean | yes |  | true for 2025 (SEPA's page covers 2014-2024); show as provisional (condition agreed with Raj, 6 Nov 2026) |  |
| population | integer | yes | persons | Mid-year population from NRS (bi.fact_waste) |  |
| recycling_rate_pct | numeric | yes | percent 0-100 | Recycled tonnes / generated tonnes x 100 for the year (bi.fact_waste), 1 dp; context only, not part of the facilities data |  |
| operational_licences | bigint | yes |  | Distinct operational licensed permits (see bi.facility_council_year) |  |
| civic_amenity_sites | bigint | yes |  | Operational permits with a civic amenity activity |  |
| transfer_station_sites | bigint | yes |  | Operational permits with a transfer station |  |
| composting_sites | bigint | yes |  | Operational permits with composting |  |
| anaerobic_digestion_sites | bigint | yes |  | Operational permits with anaerobic digestion |  |
| incineration_sites | bigint | yes |  | Operational permits with incineration or co-incineration |  |
| metal_recycler_sites | bigint | yes |  | Operational permits with a metal recycler |  |
| operational_licences_per_100k | numeric | yes | per 100 | operational_licences / population x 100,000, 2 dp |  |
| civic_amenity_sites_per_100k | numeric | yes | per 100 | civic_amenity_sites / population x 100,000, 2 dp; small populations (islands) give high values |  |
| composting_ad_sites_per_100k | numeric | yes | per 100 | (composting + anaerobic digestion sites) / population x 100,000, 2 dp; a permit with both counts twice |  |
| annual_capacity_assumed_t | numeric | yes | assumed tonnes per year | Permitted annual capacity of operational licensed sites; unit assumed, not stated by SEPA (condition agreed with Raj, 6 Nov 2026) |  |
| civic_amenity_capacity_assumed_t | numeric | yes | assumed tonnes per year | Permitted annual capacity of operational civic amenity sites; unit assumed |  |
| capacity_unit | text | yes |  | Label for the licensed capacity columns: assumed tonnes (unit not stated by SEPA) |  |
| operational_landfills | bigint | yes |  | Landfill permits with status Operational |  |
| operational_non_hazardous | bigint | yes |  | Of these, Non-Hazardous |  |
| operational_inert | bigint | yes |  | Of these, Inert |  |
| landfill_annual_capacity_t | numeric | yes | tonnes per year | Annual capacity on permit of operational landfills (stated in tonnes by SEPA) |  |
| remaining_capacity_t | numeric | yes | tonnes | Remaining capacity at 31 December of operational landfills; permitted, not an estimate of years left |  |
| waste_accepted_t | numeric | yes | tonnes | Waste accepted by operational landfills that reported it (see landfills_reporting_waste); all waste, not only household |  |
| landfills_reporting_waste | bigint | yes |  | Operational landfills with a waste-accepted figure |  |

## bi.landfill_national_year

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| year | smallint | yes | year | 2015-2025 |  |
| is_provisional | boolean | yes |  | true for 2025 |  |
| operational_landfills | integer | yes |  | Operational landfills in Scotland, sum over councils |  |
| landfill_annual_capacity_t | numeric | yes | tonnes per year | Annual capacity on permit, operational landfills |  |
| remaining_capacity_t | numeric | yes | tonnes | Remaining capacity at 31 December, operational landfills only (SEPA's headline totals include non-operational permits and are higher) |  |
| operational_licences | integer | yes |  | Operational licensed permits in Scotland (council sum; excludes 7 unattributed mobile-plant rows) |  |
| civic_amenity_sites | integer | yes |  | Operational civic amenity permits in Scotland (council sum) |  |

## audit.lineage

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| run_id | integer | no |  | Build that wrote the row | audit.load_run |
| stage | character varying | no |  | raw (file in Raw Data, checksum in config/sources.yaml), reference (hand-maintained file), input (hand-in file), staging (stg table), curated (dw table), view (dw view), model (bi view, Power BI) |  |
| object_name | character varying | no |  | schema.table, raw:<source_id> (config/sources.yaml) or a repository path |  |
| object_type | character varying | no |  | file, table or view |  |
| built_by | text | no |  | Parser, Python function or SQL file that builds the object |  |
| inputs | text | yes |  | Direct inputs, comma-separated lineage object names | staging: from src_file_id; views: information_schema.view_table_usage; Python-built tables: declared in src/pipeline/lineage.py and checked by V27 |
| raw_sources | text | yes |  | Raw Data files (source_id) and hand-in files the object goes back to, following every step | inputs followed recursively to raw and input rows |
| row_count | integer | yes |  | Rows in the object; NULL for files |  |
| sha256 | character | yes |  | Tables and views: sha256 of every row as text, in byte order (key order for the tables in audit.table_checksum, same value). Files: sha256 of the file (reference and input files with line endings normalised to LF) |  |

## audit.v_lineage_council_year

| Column | Type | Null | Unit | Definition | Source / transformation |
|---|---|---|---|---|---|
| council_code | character | yes | GSS code | Council |  |
| council_name | character varying | yes |  | Council name |  |
| year | smallint | yes |  | Calendar year of the waste data |  |
| release_id | character varying | yes |  | SEPA release the council-year comes from | dw.fact_household_waste |
| version_flag | character varying | yes |  | sgov_vintage, revised, first_published or current | dw.fact_household_waste |
| source_id | character varying | yes |  | Source file id in config/sources.yaml | stg.source_file |
| file_path | character varying | yes |  | Path of the published file under Raw Data | stg.source_file |
| file_sha256 | character | yes |  | sha256 of the published file, verified on every build (V01) | stg.source_file |
| src_sheet | character varying | yes |  | Worksheet as recorded by the pipeline; for the 2023 revisions and 2024 summary files this is the title in cell A1 of their one worksheet (Sheet1); NULL for the sgov CSV |  |
| src_row | integer | yes |  | Row number as Excel shows it; NULL for the sgov CSV |  |
| source_rows | integer | yes |  | Source rows behind the values: 1, or the CSV lines summed for sgov years |  |
| locator | text | yes |  | Where to find the values in the published file, in words |  |
| generated_t | numeric | yes | tonnes | Household waste generated | dw.fact_household_waste |
| recycled_t | numeric | yes | tonnes | Household waste recycled | dw.fact_household_waste |
| recycling_rate_pub | numeric | yes | % | Recycling rate as published | dw.fact_household_waste |
