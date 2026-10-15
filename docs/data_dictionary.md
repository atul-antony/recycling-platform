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
