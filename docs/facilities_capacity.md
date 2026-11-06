# Waste sites and capacity

Status: **approved by Raj Kumar (Drivers), 6 Nov 2026**, on two conditions: 2025 is shown as provisional
(`is_provisional`) and licensed capacity is labelled "assumed tonnes" (`annual_capacity_assumed_t`,
`capacity_unit`) until SEPA confirms the unit. Not to be used as a predictor: the predictors are fixed in the
specification, and facility counts may result from recycling performance rather than explain it.
Prepared by Atul Antony, 6 Nov 2026.

## 1. Purpose
The dashboard and the report can say which council has what infrastructure: how many licensed
sites operate, how many are civic amenity sites, composting or anaerobic digestion plants,
how many landfills operate and how much landfill capacity is left. It is **descriptive context
only**. It is not a predictor in the Drivers model (3 predictors on 32 councils is the limit,
see the 25 Oct RQ1 entry) and it does not change any series, forecast or specified model.

## 2. Data
SEPA's "Waste Capacity Maps" tool, exported November 2026 (folder `Raw Data/SEPA waste sites (downloaded 2026-11)`).

| File | Parser | Rows | Years | One row per |
|---|---|---|---|---|
| Licensed sites information | P17 | 14,019 | 2015-2025 | permit, year, activity and waste type |
| Landfill table | P18 | 4,448 | 2015-2025 | landfill permit and year (405 permits x 11 years) |

Exempt sites are **not loaded**: that file has no council column (it needs a spatial join to
council boundaries) and 478 rows have no coordinates. This can be added later if wanted.

## 3. How it is loaded
Raw files -> `stg.sepa_site_licensed` / `stg.sepa_site_landfill` (as published) ->
`dw.fact_licensed_site` / `dw.fact_landfill_site` (curated) -> views `bi.facility_council_year`
and `bi.landfill_council_year` (32 councils x 11 years, zeros where a council has none).
Council names resolve through the existing `dw.council_name_map`. The files are UTF-16 tab-separated;
numbers use western ("63,821") and Indian ("1,47,000" = 147,000) grouping, so all commas are removed
and anything still not a number stops the load. The two tables are in the rebuild checksums (now 20).
CSV exports (`facility_council_year.csv`, `landfill_council_year.csv`) hold council totals only.

Two further views (built after the reporting model, `sql/07b_facility_views.sql`) serve the dashboard:
`bi.facility_dashboard` (council by year: site counts, rates per 100,000 people, landfill capacity, population and
recycling rate) and `bi.landfill_national_year` (Scotland totals for the landfill trend). Both carry `is_provisional`
and the "assumed tonnes" label, and are exported as `facility_dashboard.csv` and `landfill_national_year.csv`.

## 4. Quality findings (rule V25, logged, nothing corrected)
- 1 exact duplicate licensed row (dropped); 7 mobile-plant rows labelled "Scotland" have no council (left out of the council views).
- 14 licensed coordinates are outside Scotland (e.g. latitude 557.78) and 1 is missing; set to NULL, not corrected.
- Landfill: SEPA repeats two columns; annual capacity is identical, remaining capacity differs by 1 t in 9 rows;
  remaining capacity is larger than lifetime capacity in 5 rows; waste accepted exceeds annual capacity in 26 rows;
  one ceasing date is Excel's empty date (31/12/1899) and is read as blank.
- Inputs and outputs are blank for about 40% of licensed rows, so reported inputs understate; the views show how many sites report.

## 5. Checks
V24 (stop): row counts, years and allowed values, every council name resolved. V26 (stop): the two views match the curated
tables and an independent pandas recomputation from the raw files. Tests: `tests/test_sites.py`.
Headline values: operational licences 795 (2015) to 731 (2025); operational landfills 56 to 34;
remaining landfill capacity 59,969,565 t to 16,215,667 t.

## 6. Limits
- Capacities are **permitted** tonnes, not throughput or what is actually left in practice.
- A permit with several activities is counted under each, so the activity columns do not add to the total.
- Operator names and site addresses are in the database only, never in the GitHub exports.
- The 2025 rows exist although SEPA's page says 2014-2024: treated as provisional.

## 7. Open questions
1. Unit of the licensed "Annual Capacity" column: SEPA does not say (assumed tonnes; the landfill headers say tonnes).
2. Whether reuse licences are included: the SEPA page does not say.
3. Whether the 2025 rows are final.

## 8. Decision
Agreed by Raj on 6 Nov 2026 (see top). SEPA's landfill summary table (council by year) was also compared with the loaded
landfill data: all 352 council-years match on sites and annual capacity; remaining capacity is within 1 t. Note SEPA's summary
counts every permit; the view counts operational landfills only.
