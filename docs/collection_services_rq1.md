# RQ1: collection frequency and recycling (descriptive)

**Question (RQ1):** do councils that collect general waste less often recycle more?

**Status: proposed, not merged.** Proposed to the group on 25 Oct 2026; Raj Kumar
(owner of the Drivers specification) agreed the same day. The group's other
members have until Friday 30 Oct to object. Until then this work lives on the
branch `rq1-collection-services`.

## What is loaded

`Raw Data/Collection services (hand-compiled 2026-10)/collection_services_2026-10.csv`
(32 councils; parser P15; `dw.fact_collection_service`). The table was compiled by
hand from council web pages and Zero Waste Scotland's recycling sorter, so it is
**not official data**: every row has a source and a confidence rating (16 high,
15 medium, 1 low). It is a snapshot of October 2026. Only 9 of 32 councils have a
date for when the current general-waste frequency began (23 have none), and 6
changed frequency in or after 2024.

## What the data shows (2024 recycling rates, SEPA current method)

Main comparison: 26 councils, leaving out the 6 that changed in or after 2024
(Aberdeenshire, East Dunbartonshire, East Lothian, Highland, Midlothian, West
Dunbartonshire), because their 2024 rate was earned under another schedule.

| General waste collected | Councils | Median rate | Mean rate |
|---|---|---|---|
| every 2 weeks | 13 | 43.2% | 41.7% |
| every 3 weeks | 10 | 48.5% | 46.7% |
| every 4 weeks | 3 | 53.2% | 54.0% |

Spearman correlation between weeks between collections and the rate:
rho = 0.38, **p = 0.054** (n = 26). That is borderline: just above the usual 0.05
line, so it should be described as "goes with", not as a confirmed effect.
With all 32 councils (sensitivity check) rho = 0.39, p = 0.025. The direction
matches Abbott, Nandeibam and O'Shea (2011), cited in Raj's specification.

The four-weekly group has three councils (Clackmannanshire, Falkirk, Stirling),
so its median is fragile.

## Why this is not in the regression

1. The specification fixes the three predictors in advance and says collection
   services become a limitation where comparable data are not available. Adding
   the variable after seeing the pattern would be the data-driven selection the
   specification rules out.
2. Three predictors on 32 councils is already the limit (Harrell, 2015).
3. Timing: a 2026 snapshot set against 2024 rates, with changes in or after 2024.
4. Quality: compiled from web pages, not an official source.
5. Direction: councils with low recycling often reduce frequency to raise it
   (for example Midlothian and both Dunbartonshires recently), so a snapshot
   cannot show which causes which.

The main regression is unchanged. `docs/drivers_analysis.md` names collection
services as the main omitted variable.

## Where to find it

| What | Where |
|---|---|
| Loaded table (one row per council) | `dw.fact_collection_service`, `bi.collection_service` (adds the 2024 rate; join `dim_council` on `council_code`) |
| Group medians | `dw.rq1_group`, `bi.rq1_group`, `data/exports/rq1_groups.csv` |
| Correlation | `dw.rq1_correlation`, `bi.rq1_correlation`, `data/exports/rq1_correlation.csv` |
| Council services for the dashboard | `data/exports/collection_services.csv` |
| Check | rule V21 (log): group sizes add up, medians agree with PostgreSQL's `percentile_cont` |
| Tests | `tests/test_services.py` (13 run in CI on made-up data; 1 needs the raw data) |

## Reading the figures

These are associations between council areas, not causes, and they say nothing
about households (Robinson, 1950). Do not quote a council's frequency as if it
applied in 2024: use `changed_since_2024` and `has_start_date` to see which rows
are safe, and show `confidence` wherever a council's services are displayed.

## References

Abbott, A., Nandeibam, S. and O'Shea, L. (2011) 'Explaining the variation in
household recycling rates across the UK', *Ecological Economics*, 70(11),
pp. 2214-2223.

Harrell, F.E. (2015) *Regression modeling strategies*. 2nd edn. Cham: Springer.

Robinson, W.S. (1950) 'Ecological correlations and the behavior of individuals',
*American Sociological Review*, 15(3), pp. 351-357.
