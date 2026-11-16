# Power BI reporting model

The reporting model is the layer between the database and the dashboard. It joins the
SEPA series and the forecasts through shared council and year tables, and it defines
every number the dashboard shows exactly once, as a DAX measure. The dashboard uses
these measures only, never its own calculations, so a figure means the same thing on
every page.

The model lives in two places:

- **The database (`bi` schema)** holds the six model tables as views, built by
  `python -m pipeline build`. They are also exported as `data/exports/model_*.csv`.
- **Power BI Desktop** imports those tables, sets the relationships and holds the
  measures from `powerbi/measures.yaml`.

Owner: Drivers & Data Model (Raj Kumar).

## 1. Design

```mermaid
erDiagram
    dim_council ||--o{ fact_waste : council_code
    dim_year    ||--o{ fact_waste : year
    dim_council ||--o{ fact_forecast : council_code
    dim_year    ||--o{ fact_forecast : year
    dim_scenario ||--o{ fact_forecast : scenario_code
    dim_benchmark {
        string benchmark_id "not related: read by the gap measures"
    }
```

| Table | Grain (one row is) | Rows | Notes |
|---|---|---|---|
| `fact_waste` | one council in one observed year | 480 | Tonnes and population only. No rates: a rate cannot be summed, so the measure divides summed tonnes. |
| `fact_forecast` | one council, one forecast year, one scenario | 320 (32 councils x 5 years x 2 scenarios, 2026-2030; delivered 30 Oct 2026) | Rates and intervals as delivered. Kept apart from SEPA tonnes, because forecast rates cannot be added across councils. |
| `dim_council` | one council | 32 | Includes the council characteristics for the drivers analysis: deprivation (SIMD 2020v2), rural share (URC 2022), density and population (latest year), island flag. These are dated snapshots, not yearly values. |
| `dim_year` | one year | 20 (2011-2030) | Observed or forecast, SEPA definition period, the metals method of each year, and a break marker for 2014, 2021 and 2026 with the reason. |
| `dim_scenario` | one forecast scenario | 2 | `current_trend`, `policy_change` (Forecasting spec). |
| `dim_benchmark` | one benchmark | 1 | 60% in 2030, its source and status: **confirmed** by the Governance lead on 20 Oct 2026 (`reference/benchmarks.csv`). Not related to the facts. |

Decisions behind the design are in `docs/decisions.md` (18 Oct 2026 entries).

### Why it is built this way

- **Shared council and year tables.** Each one filters both facts, so a slicer on a
  council or a year moves observed and forecast values together. This is a star schema
  with conformed dimensions (Kimball and Ross, 2013).
- **Tonnes, not rates, in the observed fact.** Scotland's rate is total recycled over
  total generated, not the average of 32 council rates. Summing tonnes first gives the
  right answer for any selection: Scotland, island councils or a single council. Rule
  M06 checks the rebuilt Scotland figures against SEPA's, like for like (section 5).
- **Forecasts in their own fact.** A council's forecast rate has no tonnes behind it,
  so it cannot be summed. The forecast measures return a value only when one council
  and one year are in context.
- **Breaks as data.** `dim_year.break_type` lets trend charts mark the 2014 compost
  definition change, the 2020/21 change of vintage and metals method, and the first
  forecast year. It also flags year-on-year change across those years. 2021 to 2022 is
  like-for-like: both years are on SEPA's new method.

## 2. Build the model in Power BI Desktop

Power BI Desktop runs on Windows. You need a successful `python -m pipeline build` in
your local `recycling` database, or the CSV exports.

### 2.1 Get the tables

**From PostgreSQL (preferred):**

1. Get data → PostgreSQL database → Server `localhost`, Database `recycling` → OK.
   Data Connectivity mode **Import**. Sign in under Database with your own login.
2. In the Navigator, tick these six views in the `bi` schema: `dim_council`, `dim_year`,
   `fact_waste`, `fact_forecast`, `dim_scenario`, `dim_benchmark`. Click **Transform Data**.
3. In Power Query, rename each query to exactly the name in the Table column above
   (for example `bi dim_council` → `dim_council`). The DAX uses these names.
4. Close & Apply.

**From the CSV exports (no database):** Get data → Text/CSV, once per file:
`data/exports/model_dim_council.csv`, `model_dim_year.csv`, `model_fact_waste.csv`,
`model_fact_forecast.csv`, `model_dim_scenario.csv`, `model_dim_benchmark.csv`. Rename
each query as above (drop `model_`). Check the column types: `year` whole number, rates
and tonnes decimal, `is_*` / `yoy_like_for_like` / `borderline` True/False. Then
Close & Apply.

### 2.2 Relationships

In Model view, delete any relationship Power BI created by itself, then create these five.
All are many-to-one, with single cross-filter direction (dimension filters fact):

| From (many) | To (one) |
|---|---|
| `fact_waste[council_code]` | `dim_council[council_code]` |
| `fact_waste[year]` | `dim_year[year]` |
| `fact_forecast[council_code]` | `dim_council[council_code]` |
| `fact_forecast[year]` | `dim_year[year]` |
| `fact_forecast[scenario_code]` | `dim_scenario[scenario_code]` |

`dim_benchmark` stays unrelated.

### 2.3 Column settings

- **Hide every column of `fact_waste` and `fact_forecast`.** This is deliberate: report
  builders then reach the numbers only through measures (Dashboard spec O4).
- `dim_year[year]`, `dim_council[population_latest]` and the other numeric columns of
  `dim_council`: set Summarization to **Don't summarize**.
- `dim_scenario[scenario_label]`: Sort by column → `sort_order`.
- `dim_council[council_name]`: Data category → **Place**. Use `council_code` to match
  the boundary file in the Shape Map visual.

### 2.4 Measures

1. Home → Enter data. Name the table `_Measures` and load it with its one empty
   column. Hide that column once the measures are in.
2. Add the measures one of two ways:
   - **All at once (recommended):** install Tabular Editor 2 (free). In Power BI open
     External Tools → Tabular Editor → C# Script, open `powerbi/create_measures.csx`,
     Run (F5), then Save (Ctrl+S). This creates all 34 measures with their format
     strings, display folders and descriptions. Run it again after any change to
     `measures.yaml`: it replaces existing measures rather than duplicating them.
   - **By hand:** for each block in `powerbi/measures.dax`, select `_Measures` → New
     measure. Paste from the measure name to the end of its expression, then set the
     format string and display folder given in the comment above it.
3. Never type a measure straight into Power BI. Change `powerbi/measures.yaml` and run
   `python -m pipeline measures`, so the DAX file, the script and
   `docs/measure_dictionary.md` stay in step.

### 2.5 Check the model (O6)

Fill in part 2 of `docs/model_test_log.md`, which every build regenerates with expected
values:

1. Add a table visual with `dim_council[council_name]`, `dim_year[year]`,
   `[Recycling rate (%)]` and `[Year-on-year change (pp)]`. Filter it to the listed
   councils and the last four years.
2. Add cards for `[Gap to benchmark, latest year (pp)]`, `[Rank, latest year]` (with one
   council selected) and `[Councils at or above benchmark, latest year]`.
3. Clear the council filter: the table total is Scotland and must match the Scotland
   rows.
4. Type each Power BI value into the log and mark it pass or fail. A mismatch means the
   model differs from the database. Fix it before handing the model on, and record the
   cause in the log.

`data/exports/measure_reference.csv` holds the expected value of every observed measure
for all 480 council-years and Scotland, for wider checks (Governance's audit).

### 2.6 Save and hand over

Save as `powerbi/recycling_model.pbix` and commit it with the build commit you used. The
Dashboard lead builds report pages on this file, or connects to it as a published
semantic model.

## 3. Refreshing

After a rebuild (new SEPA year, new forecast file), use Home → Refresh in Power BI. The
measures need no change. When a new observed year arrives, `config/sources.yaml`
`last_observed_year` moves forward and `dim_year` follows. The latest-year measures move
with it, because they read the latest year from `dim_year`, not a typed-in year.

## 4. Forecast table (for the Forecasting lead)

Save the forecasts as `data/inputs/forecast_table.csv`; the next build loads them.
`data/inputs/forecast_table_TEMPLATE.csv` has the exact header. The build checks the
contract below (rule M04). If any check fails, the file is **not loaded**: the model
keeps an empty forecast table, and the build output and `docs/model_test_log.md` say
why.

| Column | Type | Rule |
|---|---|---|
| `council_code` | text | one of the 32 GSS codes in `dim_council` |
| `year` | integer | 2026-2030 only (forecast years); never an observed year |
| `scenario_code` | text | `current_trend` or `policy_change` (`reference/scenarios.csv`) |
| `point_pct` | number | percentage 0-100, like SEPA's rates (not 0-1) |
| `lower80_pct`, `upper80_pct`, `lower95_pct`, `upper95_pct` | number | 0-100 and lower95 ≤ lower80 ≤ point ≤ upper80 ≤ upper95 |
| `prob_reach_benchmark` | number | 0-1; required in 2030, may be blank in other years |
| `status` | text | `on_track` or `at_risk`; required in 2030, and must equal "point ≥ 60" |
| `borderline` | true/false | true if the 80% interval contains 60; 2030 rows |
| `model` | text | model name, e.g. `ETS_damped` |
| `run_date` | date | YYYY-MM-DD |
| `input_release` | text | SEPA release fitted on, e.g. `SEPA_2026` (`reference/releases.csv`) |

Every council must have every forecast year for every scenario it includes, and no
council-year-scenario may appear twice. Extra columns, such as a definition-period
flag, are allowed and ignored; the definition period of each year is already in
`dim_year`.

## 4b. Drivers page tables

The drivers analysis (`docs/drivers_analysis.md`, objective O5) runs on every
build. Import these five views alongside the model. They are results tables, not
part of the star:

| Table | Rows | Use on the Drivers page |
|---|---|---|
| `bi.driver_correlation` | 6 | Spearman correlation of each predictor with the 2024 rate (bar chart); `sample` slicer for all / mainland. With a scatter of `dim_council` predictors against the 2024 rate, this is the specification's descriptive step. |
| `bi.driver_coef` | 16 | Coefficient chart: `estimate` with `ci95_low`/`ci95_high` error bars, `term_label` as the axis, `model_id = "main"`. A `model_id` slicer shows the island and 2022/2023 checks. Leave out `term = "Intercept"`. Caption the rural and density bars "read together" (`docs/drivers_analysis.md` section 3). |
| `bi.driver_model` | 4 | Model cards: `label`, `n`, `r2`, `note`. Relate to `driver_coef` on `model_id` (one to many). |
| `bi.driver_council` | 32 | Actual vs expected scatter (`fitted_main` vs `outcome_rate`) and a table sorted by `residual_main`, coloured by `vs_expected`. Relate to `dim_council` on `council_code` (one to one). |
| `bi.driver_loo` | 128 | Leave-one-out check: each coefficient with each council left out (`dropped_council` to `dim_council`). Optional; good for the report. |

Caption the page: *associations between council areas, not causes*.

## 5. Known limits

- **Context variables are single snapshots.** SIMD 2020v2, URC 2022 and latest-year
  density sit on `dim_council`, so they describe each council once. They do not change
  across the 2011-2025 trend.
- **2011-2020 council figures use SEPA's old recycling method.** In 2022 SEPA began
  counting metals recovered from incinerator bottom ash as recycled (previously other
  diversion) and re-applied this to its national series for every year (2022 data
  tables, note 2). Council-level figures on the new method start in 2021; 2011-2020 come
  from the older statistics.gov.scot vintage on the old method. Scotland rebuilt from
  the councils is therefore 0.01-0.22 pp below SEPA's current national rate in
  2011-2020, most in 2019 and 2020 as incineration grew. M06 compares those years on
  recycled + other diversion, which the method does not change; all 15 years match
  within 0.1 pp. The data are not adjusted, because SEPA publishes no new-method
  council figures before 2021. `dim_year[iba_metals_recycled]` marks the method, and
  the per-council size of the change is the seam estimate (largest: Edinburgh, Aberdeen,
  Shetland, which send residual waste to incinerators). Forecasting should treat 2021 as a
  break (Blessing's spec already does).
- **The benchmark is confirmed, not statutory.** 60% in 2030 is the group's common
  benchmark, confirmed by the Governance lead on 20 Oct 2026 (`reference/benchmarks.csv`).
  It is not a statutory council target. `[Benchmark caption]` would show "proposed" only
  if that status were changed back.
- **Rank ties share a rank** (SQL `RANK`; DAX `RANKX` with Skip).

## References

Kimball, R. and Ross, M. (2013) *The data warehouse toolkit: the definitive guide to
dimensional modeling*. 3rd edn. Indianapolis, IN: Wiley.

Microsoft (no date) *Understand star schema and the importance for Power BI*. Available
at: https://learn.microsoft.com/power-bi/guidance/star-schema
