# Design decisions

Newest first. Each entry: date, decision, reason, who agreed.

| Date | Decision | Reason | Agreed |
|---|---|---|---|
| 2026-10-18 | Data tests run locally against the real releases and are skipped in CI; CI uses `pytest -ra` so the skips are listed in the log | Raw files are not committed (published data kept as downloaded, checked by sha256), so CI covers only the 4 schema/reference tests. A trimmed fixture workbook would only test the parsers on made-up data, not the published values the tests check | Atul |
| 2026-10-15 | Hand-off tables exported as CSV to data/exports/ and committed to GitHub, with a manifest of row counts and checksums | Teammates can use the data in Python, R or Excel without setting up PostgreSQL; files are byte-identical on re-export, so changes in git show real data changes | Atul |
| 2026-10-15 | LGBF waste indicators added (ENV01a/ENV02a costs per premises, ENV06 recycling rate, ENV07a satisfaction); costs used in real terms (2024-25 prices); LGBF year label 2024-25 mapped to year 2024 | Official, annual, all 32 councils; the year mapping is confirmed by ENV06 matching SEPA's calendar-year rate for 345+ of 352 council-years from 2014 | Atul |
| 2026-10-15 | LGBF ENV06 kept as a check only (V17), not used as the recycling series | For 2011-13 LGBF holds earlier SEPA figures (up to 13.5 pp higher for Na h-Eileanan Siar and Orkney), likely before SEPA's compost modelling; the SEPA series stays the source | Atul |
| 2026-10-15 | Collection services table (hand-compiled 15 Oct 2026) saved in Raw Data but not loaded | It is a current snapshot; loading waits for the group's decision on RQ1 | Atul |
| 2026-10-15 | Land area for density: NRS mid-2025 Table 4 confirmed as primary | NRS and SG 2014 land area agree within 0.34% for all 32 councils; the boundary file is up to 15% larger (mean 3.6%), probably a different coastline and some water, so it is kept for maps only | Atul |
| 2026-10-15 | Rurality uses URC 2022 as published; differences from a URC 2020 data-zone build are logged (V13b), not reconciled | The 2022 edition reclassifies parts of North and South Lanarkshire from Other urban to Large urban (shifts up to 29 pp); the Drivers member should know the variable depends on the edition | Atul |
| 2026-10-15 | Deprivation (SIMD 2020v2) is one value per council, from the 2017 data-zone populations in the lookup | SIMD is not annual; models must treat it as time-invariant | Spec |
| 2026-10-15 | SEPA's per-person table used as a check only (V15) | It matches SEPA tonnes / NRS mid-2024 population (mean 0.24%); Shetland differs by 1.6% and is logged | Atul |
| 2026-10-15 | Each member builds their own local copy of the database from the GitHub repo (a shared hosted database was considered and not adopted) | Matches the reproducibility aim: every member can rebuild identical tables from the raw files; no hosting account needed | Atul |
| 2026-10-15 | Seam estimate taken from Table 16 original vs revised 2021 rates (same table, full precision), not from the statistics.gov.scot 2021 rate (1 dp) | Isolates the revision effect; the sgov 2021 rate is still kept in waste_versions | Atul |
| 2026-10-15 | V11 (2023 column-position guard) checks each % against its own tonnes / generated, not that the three % shares sum to 100 | Orkney's shares sum to 92.8% in SEPA's file because of its tonnage imbalance, which V06 already logs | Atul |
| 2026-10-15 | V09 tolerance 16 t for releases published in whole tonnes (32 councils x 0.5 t rounding); 1 t otherwise | 2023 council sums differ from SEPA's Scotland row by 5 t from rounding alone | Atul |
| 2026-10-15 | Tonnage imbalances (V06) are logged, never corrected; 24 of 75 match documented patterns | Values stay as published; Forecasting decides how to treat them | Spec |
| 2026-10-15 | Rurality from the URC 2022 council table (CA6FOLD, Census 2022 populations); URC 2020 data-zone build kept as a cross-check only | URC 2022 is the latest classification and has no lookup to 2011 data zones | Atul |
| 2026-10-15 | Primary land area: NRS mid-2025 Table 4 (km²); SG 2014 land area and boundary hectares loaded for comparison | Consistent with the NRS population used for density | Atul (confirmed 15 Oct, see above) |
| 2026-10-15 | Database changed from SQL Server 2022 Express (as in the spec) to PostgreSQL 17 | Runs on every member's OS; group can share one instance; CI tests against the real engine; native Power BI connector. The spec's portable-SQL design allowed the switch | Atul, Dashboard member |
| 2026-10-15 | Pre-2018 council codes (S12000015/24/44/46) kept in a code map as a guard only | Checked 15 Oct: every current source already uses current codes | Atul |
| 2026-10-04 | Each council-year taken from the latest SEPA release that holds it | Uses SEPA's revised figures where they exist; older values kept in waste_versions for O5 | Spec |
