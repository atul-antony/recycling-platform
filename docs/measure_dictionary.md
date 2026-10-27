# Measure dictionary

Generated from `powerbi/measures.yaml` by `python -m pipeline measures`. Do not edit by hand.

Every number on the dashboard comes from one of these measures. Rates are percentages (0-100) and differences are percentage points (pp). A rate over several councils or years is summed recycled tonnes over summed generated tonnes, never an average of rates. Gap = benchmark minus rate, so a positive gap means short of the benchmark. The SQL column holds the same number, computed in the database, for checking the DAX (rule M07 and the cell check in `docs/powerbi_model.md`).

## 1 Observed

| Measure | Format | Definition | Same number in SQL |
|---|---|---|---|
| Generated (t) | `#,0` | Household waste generated, tonnes (SEPA). | `v_measure_reference.generated_t` |
| Recycled (t) | `#,0` | Household waste recycled, including composted, tonnes (SEPA). | `v_measure_reference.recycled_t` |
| Recycling rate (%) | `0.0` | Recycled tonnes divided by generated tonnes x 100, for whatever councils and years are selected. For one council-year this reproduces SEPA's published rate; for all 32 councils it is Scotland's rate. | `v_measure_reference.rate_pct` |
| Recycled per person (kg) | `0.0` | Recycled tonnes x 1000 divided by NRS mid-year population. | `dw.v_council_year_panel.recycled_kg_per_person` |
| Generated per person (kg) | `0.0` | Generated tonnes x 1000 divided by NRS mid-year population. | `dw.v_council_year_panel.generated_kg_per_person` |

## 2 Change over time

| Measure | Format | Definition | Same number in SQL |
|---|---|---|---|
| Recycling rate, previous year (%) | `0.0` | Recycling rate in the year before the one selected. Needs exactly one year in the filter context; other filters on the year table are removed so the previous year is not filtered out. | `v_measure_reference.rate_prev_pct` |
| Year-on-year change (pp) | `+0.0;-0.0;0.0` | Recycling rate minus the previous year's, in percentage points. Read with [Year-on-year note]: across 2013-14 and 2020-21 the figures are not like-for-like. | `v_measure_reference.yoy_change_pp` |
| Year-on-year like-for-like | `0` | 1 if the selected year is like-for-like with the year before, 0 if a definition change, the 2020/21 change of vintage and metals method, or the start of the forecasts falls between them. For conditional formatting. | `v_measure_reference.yoy_like_for_like` |
| Year-on-year note | `text` | Why the selected year is not like-for-like with the year before; blank if it is. | `bi.dim_year.break_note` |

## 3 Benchmark

| Measure | Format | Definition | Same number in SQL |
|---|---|---|---|
| Benchmark rate (%) | `0.0` | The project benchmark from dim_benchmark (60%). Blank if the table ever holds more than one benchmark and none is selected, so a gap is never computed against an unnamed target. | `v_measure_reference.benchmark_pct` |
| Benchmark year | `0` | Year the benchmark is applied to (2030). | `bi.dim_benchmark.target_year` |
| Benchmark caption | `text` | Label for visuals: the benchmark and whether Governance has confirmed it. Shows "proposed" until reference/benchmarks.csv records the confirmation. | `bi.dim_benchmark.label` |
| Latest observed year | `0` | Last year with SEPA data (2025), whatever years are filtered. | `v_measure_reference.year (is_latest_year)` |
| Recycling rate, latest year (%) | `0.0` | Recycling rate in the latest observed year, whatever years are filtered. | `v_measure_reference.rate_pct (is_latest_year)` |
| Gap to benchmark (pp) | `+0.0;-0.0;0.0` | Benchmark minus the recycling rate in the filtered years; positive = short of the benchmark. | `v_measure_reference.gap_to_benchmark_pp` |
| Gap to benchmark, latest year (pp) | `+0.0;-0.0;0.0` | The "current gap": benchmark minus the latest observed rate (2025), whatever years are filtered. Positive = short of the benchmark. | `v_measure_reference.gap_to_benchmark_pp (is_latest_year)` |
| Councils at or above benchmark, latest year | `0` | How many of the councils in the selection had a latest-year rate at or above the benchmark. | `count of v_measure_reference rows with is_latest_year and gap_to_benchmark_pp <= 0` |
| Rank, latest year | `0` | Council's position among all 32 by latest-year recycling rate (1 = highest; ties share a rank, as SQL RANK). Blank unless one council is selected. | `RANK() OVER (ORDER BY rate_pct DESC) on v_measure_reference latest-year council rows` |

## 4 Forecast

| Measure | Format | Definition | Same number in SQL |
|---|---|---|---|
| Selected scenario | `text` | Scenario code the forecast measures use: the one selected, or current_trend when no scenario filter is set. Blank if several are selected. | `bi.dim_scenario.scenario_code` |
| Forecast rate (%) | `0.0` | Forecast recycling rate (point estimate) for one council, one year and the selected scenario. | `bi.fact_forecast.point_pct` |
| Forecast lower 80 (%) | `0.0` | Lower bound of the 80% prediction interval (one council, one year, selected scenario). | `bi.fact_forecast.lower80_pct` |
| Forecast upper 80 (%) | `0.0` | Upper bound of the 80% prediction interval (one council, one year, selected scenario). | `bi.fact_forecast.upper80_pct` |
| Forecast lower 95 (%) | `0.0` | Lower bound of the 95% prediction interval (one council, one year, selected scenario). | `bi.fact_forecast.lower95_pct` |
| Forecast upper 95 (%) | `0.0` | Upper bound of the 95% prediction interval (one council, one year, selected scenario). | `bi.fact_forecast.upper95_pct` |
| Rate, observed or forecast (%) | `0.0` | SEPA's rate for observed years and the forecast for forecast years, so one line can run 2011-2030. Forecast years show a value only for one council. | `v_measure_reference.rate_pct / bi.fact_forecast.point_pct` |
| Forecast rate, benchmark year (%) | `0.0` | Forecast rate in the benchmark year (2030) for one council and the selected scenario. | `v_forecast_reference.point_pct` |
| Gap to benchmark, benchmark year (pp) | `+0.0;-0.0;0.0` | The "2030 gap": benchmark minus the forecast rate in the benchmark year, for one council and the selected scenario. Positive = forecast short of the benchmark. | `v_forecast_reference.gap_to_benchmark_pp` |
| Probability of reaching benchmark | `0%` | Forecasting's estimated probability (0-1) that the council reaches the benchmark by the benchmark year, for the selected scenario. | `v_forecast_reference.prob_reach_benchmark` |
| Probability dots | `text` | [Probability of reaching benchmark] as 10 dots for the Scenarios page: one filled dot per 10 percentage points, rounded to the nearest 10 (halves round up), so 0.73 shows 7 filled and 3 empty. Blank when the probability is blank. Show the percentage next to it: at 0.04 or 0.96 the dots read 0 or 10, but the event is not impossible or certain. | `repeat('●', round(prob_reach_benchmark * 10)::int) || repeat('○', 10 - round(prob_reach_benchmark * 10)::int) on v_forecast_reference` |
| Forecast status | `text` | Forecasting's classification in the benchmark year: "On track" or "At risk", with "(borderline)" when the 80% interval contains the benchmark. | `v_forecast_reference.status, v_forecast_reference.borderline` |
| Forecast table loaded | `0` | 1 once Forecasting's table is in the model, 0 before; for a "forecasts not yet available" banner. | `SELECT COUNT(*) > 0 FROM bi.fact_forecast` |

## 5 Checks

| Measure | Format | Definition | Same number in SQL |
|---|---|---|---|
| Published rate (%) | `0.0` | SEPA's published rate for one council-year, as stored (1 dp for most years). For reconciliation only: totals are never built from it. *(hidden)* | `bi.fact_waste.recycling_rate_pub` |
| Rate minus published (pp) | `+0.00;-0.00;0.00` | [Recycling rate (%)] minus SEPA's published rate for one council-year. Within 0.05 pp wherever SEPA rounds to 1 dp; rule V07/M07 checks all 480. *(hidden)* | `v_measure_reference.rate_pct - bi.fact_waste.recycling_rate_pub` |
| Data release, latest year | `text` | SEPA release the latest observed year comes from, for the data-source footnote. | `bi.dim_year.release_id (latest observed year)` |

## DAX

**Generated (t)**

```dax
SUM ( fact_waste[generated_t] )
```

**Recycled (t)**

```dax
SUM ( fact_waste[recycled_t] )
```

**Recycling rate (%)**

```dax
DIVIDE ( [Recycled (t)], [Generated (t)] ) * 100
```

**Recycled per person (kg)**

```dax
DIVIDE ( [Recycled (t)] * 1000, SUM ( fact_waste[population] ) )
```

**Generated per person (kg)**

```dax
DIVIDE ( [Generated (t)] * 1000, SUM ( fact_waste[population] ) )
```

**Recycling rate, previous year (%)**

```dax
VAR y = SELECTEDVALUE ( dim_year[year] )
RETURN
    IF (
        NOT ISBLANK ( y ),
        CALCULATE ( [Recycling rate (%)], REMOVEFILTERS ( dim_year ), dim_year[year] = y - 1 )
    )
```

**Year-on-year change (pp)**

```dax
VAR cur = [Recycling rate (%)]
VAR prev = [Recycling rate, previous year (%)]
RETURN
    IF ( NOT ISBLANK ( cur ) && NOT ISBLANK ( prev ), cur - prev )
```

**Year-on-year like-for-like**

```dax
VAR y = SELECTEDVALUE ( dim_year[year] )
VAR ok = CALCULATE ( SELECTEDVALUE ( dim_year[yoy_like_for_like] ), REMOVEFILTERS ( dim_year ), dim_year[year] = y )
RETURN
    IF ( NOT ISBLANK ( y ), IF ( ok, 1, 0 ) )
```

**Year-on-year note**

```dax
VAR y = SELECTEDVALUE ( dim_year[year] )
VAR note = CALCULATE ( MAX ( dim_year[break_note] ), REMOVEFILTERS ( dim_year ), dim_year[year] = y )
RETURN
    IF ( NOT ISBLANK ( note ), "Not like-for-like with " & ( y - 1 ) & ": " & note )
```

**Benchmark rate (%)**

```dax
SELECTEDVALUE ( dim_benchmark[rate_pct] )
```

**Benchmark year**

```dax
SELECTEDVALUE ( dim_benchmark[target_year] )
```

**Benchmark caption**

```dax
VAR lbl = SELECTEDVALUE ( dim_benchmark[label] )
VAR st = SELECTEDVALUE ( dim_benchmark[status] )
RETURN
    IF (
        NOT ISBLANK ( lbl ),
        lbl & IF ( st = "confirmed", "", " (proposed, awaiting Governance confirmation)" )
    )
```

**Latest observed year**

```dax
CALCULATE ( MAX ( dim_year[year] ), REMOVEFILTERS ( dim_year ), dim_year[is_observed] = TRUE () )
```

**Recycling rate, latest year (%)**

```dax
VAR ly = [Latest observed year]
RETURN
    CALCULATE ( [Recycling rate (%)], REMOVEFILTERS ( dim_year ), dim_year[year] = ly )
```

**Gap to benchmark (pp)**

```dax
VAR r = [Recycling rate (%)]
VAR b = [Benchmark rate (%)]
RETURN
    IF ( NOT ISBLANK ( r ) && NOT ISBLANK ( b ), b - r )
```

**Gap to benchmark, latest year (pp)**

```dax
VAR r = [Recycling rate, latest year (%)]
VAR b = [Benchmark rate (%)]
RETURN
    IF ( NOT ISBLANK ( r ) && NOT ISBLANK ( b ), b - r )
```

**Councils at or above benchmark, latest year**

```dax
VAR b = [Benchmark rate (%)]
RETURN
    IF (
        NOT ISBLANK ( b ),
        COUNTROWS (
            FILTER ( VALUES ( dim_council[council_code] ), [Recycling rate, latest year (%)] >= b )
        ) + 0
    )
```

**Rank, latest year**

```dax
IF (
    HASONEVALUE ( dim_council[council_code] ),
    RANKX ( ALL ( dim_council ), [Recycling rate, latest year (%)], , DESC )
)
```

**Selected scenario**

```dax
IF (
    ISFILTERED ( dim_scenario ),
    SELECTEDVALUE ( dim_scenario[scenario_code] ),
    "current_trend"
)
```

**Forecast rate (%)**

```dax
VAR sc = [Selected scenario]
RETURN
    IF (
        HASONEVALUE ( dim_council[council_code] ) && HASONEVALUE ( dim_year[year] ) && NOT ISBLANK ( sc ),
        CALCULATE ( MAX ( fact_forecast[point_pct] ), dim_scenario[scenario_code] = sc )
    )
```

**Forecast lower 80 (%)**

```dax
VAR sc = [Selected scenario]
RETURN
    IF (
        HASONEVALUE ( dim_council[council_code] ) && HASONEVALUE ( dim_year[year] ) && NOT ISBLANK ( sc ),
        CALCULATE ( MAX ( fact_forecast[lower80_pct] ), dim_scenario[scenario_code] = sc )
    )
```

**Forecast upper 80 (%)**

```dax
VAR sc = [Selected scenario]
RETURN
    IF (
        HASONEVALUE ( dim_council[council_code] ) && HASONEVALUE ( dim_year[year] ) && NOT ISBLANK ( sc ),
        CALCULATE ( MAX ( fact_forecast[upper80_pct] ), dim_scenario[scenario_code] = sc )
    )
```

**Forecast lower 95 (%)**

```dax
VAR sc = [Selected scenario]
RETURN
    IF (
        HASONEVALUE ( dim_council[council_code] ) && HASONEVALUE ( dim_year[year] ) && NOT ISBLANK ( sc ),
        CALCULATE ( MAX ( fact_forecast[lower95_pct] ), dim_scenario[scenario_code] = sc )
    )
```

**Forecast upper 95 (%)**

```dax
VAR sc = [Selected scenario]
RETURN
    IF (
        HASONEVALUE ( dim_council[council_code] ) && HASONEVALUE ( dim_year[year] ) && NOT ISBLANK ( sc ),
        CALCULATE ( MAX ( fact_forecast[upper95_pct] ), dim_scenario[scenario_code] = sc )
    )
```

**Rate, observed or forecast (%)**

```dax
IF (
    SELECTEDVALUE ( dim_year[is_observed] ),
    [Recycling rate (%)],
    [Forecast rate (%)]
)
```

**Forecast rate, benchmark year (%)**

```dax
VAR by = [Benchmark year]
RETURN
    CALCULATE ( [Forecast rate (%)], REMOVEFILTERS ( dim_year ), dim_year[year] = by )
```

**Gap to benchmark, benchmark year (pp)**

```dax
VAR f = [Forecast rate, benchmark year (%)]
VAR b = [Benchmark rate (%)]
RETURN
    IF ( NOT ISBLANK ( f ) && NOT ISBLANK ( b ), b - f )
```

**Probability of reaching benchmark**

```dax
VAR sc = [Selected scenario]
VAR by = [Benchmark year]
RETURN
    IF (
        HASONEVALUE ( dim_council[council_code] ) && NOT ISBLANK ( sc ),
        CALCULATE (
            MAX ( fact_forecast[prob_reach_benchmark] ),
            REMOVEFILTERS ( dim_year ), dim_year[year] = by,
            dim_scenario[scenario_code] = sc
        )
    )
```

**Probability dots**

```dax
VAR p = [Probability of reaching benchmark]
VAR n = MAX ( 0, MIN ( 10, ROUND ( p * 10, 0 ) ) )
RETURN
    IF ( NOT ISBLANK ( p ), REPT ( UNICHAR ( 9679 ), n ) & REPT ( UNICHAR ( 9675 ), 10 - n ) )
```

**Forecast status**

```dax
VAR sc = [Selected scenario]
VAR by = [Benchmark year]
VAR st =
    CALCULATE (
        MAX ( fact_forecast[status] ),
        REMOVEFILTERS ( dim_year ), dim_year[year] = by,
        dim_scenario[scenario_code] = sc
    )
VAR bl =
    CALCULATE (
        SELECTEDVALUE ( fact_forecast[borderline] ),
        REMOVEFILTERS ( dim_year ), dim_year[year] = by,
        dim_scenario[scenario_code] = sc
    )
RETURN
    IF (
        HASONEVALUE ( dim_council[council_code] ) && NOT ISBLANK ( st ),
        SWITCH ( st, "on_track", "On track", "at_risk", "At risk", st )
            & IF ( bl, " (borderline)", "" )
    )
```

**Forecast table loaded**

```dax
IF ( COUNTROWS ( ALL ( fact_forecast ) ) > 0, 1, 0 )
```

**Published rate (%)**

```dax
IF (
    HASONEVALUE ( dim_council[council_code] ) && HASONEVALUE ( dim_year[year] ),
    MAX ( fact_waste[recycling_rate_pub] )
)
```

**Rate minus published (pp)**

```dax
VAR p = [Published rate (%)]
RETURN
    IF ( NOT ISBLANK ( p ), [Recycling rate (%)] - p )
```

**Data release, latest year**

```dax
VAR ly = [Latest observed year]
RETURN
    CALCULATE ( MAX ( dim_year[release_id] ), REMOVEFILTERS ( dim_year ), dim_year[year] = ly )
```
