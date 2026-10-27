-- 07: reporting model (Drivers & Data Model role, O2/O3/O6).
--
-- dw  : the tables the model needs that the pipeline did not have yet
--       (scenarios, the benchmark, the forecast table, SEPA's national series).
-- bi  : the star schema Power BI imports. One view per model table; Power BI
--       sets the relationships (docs/powerbi_model.md). Every measure is defined
--       once, in DAX (powerbi/measures.yaml); bi.v_measure_reference computes the
--       same numbers in SQL so the DAX can be checked cell by cell.
--
-- Grain
--   bi.fact_waste     one council x one observed year (480 rows, 2011-2025)
--   bi.fact_forecast  one council x one forecast year x one scenario
--   bi.dim_council    one row per council (32); council characteristics are
--                     dated snapshots held as attributes, not yearly facts
--   bi.dim_year       one row per year 2011-2030 (observed and forecast)
--   bi.dim_scenario   one row per forecast scenario
--   bi.dim_benchmark  one row per benchmark (currently one: 60% by 2030);
--                     not related to the facts, read by the gap measures only

-- ---------------------------------------------------------------------------
-- dw: new reference tables and the forecast fact
-- ---------------------------------------------------------------------------

CREATE TABLE dw.ref_scenario (
    scenario_code   VARCHAR(20)  PRIMARY KEY,
    scenario_label  VARCHAR(40)  NOT NULL UNIQUE,
    description     VARCHAR(300) NOT NULL,
    sort_order      SMALLINT     NOT NULL UNIQUE
);

CREATE TABLE dw.ref_benchmark (
    benchmark_id    VARCHAR(20)  PRIMARY KEY,
    rate_pct        NUMERIC(5,2) NOT NULL CHECK (rate_pct BETWEEN 0 AND 100),
    target_year     SMALLINT     NOT NULL REFERENCES dw.dim_year,
    applies_to      VARCHAR(20)  NOT NULL CHECK (applies_to IN ('all_councils')),
    label           VARCHAR(60)  NOT NULL,
    basis           VARCHAR(400) NOT NULL,
    status          VARCHAR(12)  NOT NULL CHECK (status IN ('proposed','confirmed')),
    confirmed_by    VARCHAR(60),
    confirmed_on    DATE,
    citation        VARCHAR(60)  NOT NULL,
    CONSTRAINT ck_confirmed CHECK (status = 'proposed' OR (confirmed_by IS NOT NULL AND confirmed_on IS NOT NULL))
);

-- Forecast table from the Forecasting member (data/inputs/forecast_table.csv).
-- Rates are percentages (0-100), like SEPA's. The loader checks the contract
-- (rule M04) before inserting; the CHECKs below are a second line of defence.
CREATE TABLE dw.fact_forecast (
    council_code          CHAR(9)      NOT NULL REFERENCES dw.dim_council,
    year                  SMALLINT     NOT NULL REFERENCES dw.dim_year,
    scenario_code         VARCHAR(20)  NOT NULL REFERENCES dw.ref_scenario,
    point_pct             NUMERIC(7,3) NOT NULL,
    lower80_pct           NUMERIC(7,3) NOT NULL,
    upper80_pct           NUMERIC(7,3) NOT NULL,
    lower95_pct           NUMERIC(7,3) NOT NULL,
    upper95_pct           NUMERIC(7,3) NOT NULL,
    prob_reach_benchmark  NUMERIC(6,4) CHECK (prob_reach_benchmark BETWEEN 0 AND 1),
    status                VARCHAR(10)  CHECK (status IN ('on_track','at_risk')),
    borderline            BOOLEAN,
    model                 VARCHAR(60)  NOT NULL,
    run_date              DATE         NOT NULL,
    input_release         VARCHAR(20)  NOT NULL REFERENCES dw.dim_release,
    PRIMARY KEY (council_code, year, scenario_code),
    CONSTRAINT ck_forecast_range CHECK (lower95_pct >= 0 AND upper95_pct <= 100),
    CONSTRAINT ck_interval_order CHECK (
        lower95_pct <= lower80_pct AND lower80_pct <= point_pct AND
        point_pct <= upper80_pct AND upper80_pct <= upper95_pct)
);

-- SEPA's national series as charted in the 2024 release, for the Scotland
-- rebuild check (rule M06). SEPA applies the 2022 metals method (metals from
-- incinerator bottom ash count as recycled) to every year of this series.
CREATE TABLE stg.sepa_national (
    year                SMALLINT     PRIMARY KEY,
    recycling_rate_pct  NUMERIC(5,1) NOT NULL,
    generated_t         NUMERIC(12,0) NOT NULL,
    recycled_t          NUMERIC(12,0) NOT NULL,
    other_diversion_t   NUMERIC(12,0) NOT NULL,
    src_file_id         INT          NOT NULL REFERENCES stg.source_file,
    src_row             INT          NOT NULL
);

-- ---------------------------------------------------------------------------
-- bi: the tables Power BI imports
-- ---------------------------------------------------------------------------

-- Councils, with their characteristics for the drivers analysis.
-- Context values are snapshots: deprivation SIMD 2020v2 (2017 populations),
-- rurality URC 2022 (Census 2022 populations), population and density in the
-- latest observed year. They describe each council once; they are not yearly.
CREATE VIEW bi.dim_council AS
WITH latest AS (
    SELECT MAX(year) AS year FROM dw.dim_year WHERE is_observed
), rur AS (
    SELECT council_code,
           SUM(share) FILTER (WHERE ur_class IN (5, 6))  AS rural_share,
           SUM(share) FILTER (WHERE ur_class IN (1, 2))  AS urban_share
    FROM dw.fact_rurality
    WHERE ur_scheme = 'URC2022'
    GROUP BY council_code
), main_class AS (
    SELECT DISTINCT ON (r.council_code) r.council_code, c.ur_name
    FROM dw.fact_rurality r
    JOIN dw.ref_ur6_class c ON c.ur_class = r.ur_class
    WHERE r.ur_scheme = 'URC2022'
    ORDER BY r.council_code, r.share DESC, r.ur_class
), islands (council_code) AS (
    -- the three island councils (Raj's spec: kept in, then tested without them)
    VALUES ('S12000013'), ('S12000023'), ('S12000027')
)
SELECT c.council_code,
       c.council_name,
       (i.council_code IS NOT NULL)                             AS is_island,
       CASE WHEN i.council_code IS NOT NULL THEN 'Island' ELSE 'Mainland' END AS island_group,
       d.share_q1                                               AS simd_q1_share,
       r.rural_share,
       r.urban_share,
       m.ur_name                                                AS main_urban_rural_class,
       p.population                                             AS population_latest,
       ROUND(p.population / NULLIF(a.area_km2, 0), 2)           AS density_per_km2_latest,
       ROUND(LN(p.population / NULLIF(a.area_km2, 0))::NUMERIC, 4) AS log_density_latest,
       a.area_km2,
       l.year                                                   AS context_year,
       'SIMD 2020v2; URC 2022; NRS mid-' || l.year || ' population; NRS land area' AS context_sources
FROM dw.dim_council c
CROSS JOIN latest l
LEFT JOIN islands i            ON i.council_code = c.council_code
LEFT JOIN dw.fact_deprivation d ON d.council_code = c.council_code AND d.simd_version = '2020v2'
LEFT JOIN rur r                ON r.council_code = c.council_code
LEFT JOIN main_class m         ON m.council_code = c.council_code
LEFT JOIN dw.fact_population p ON p.council_code = c.council_code AND p.year = l.year
LEFT JOIN dw.fact_land_area a  ON a.council_code = c.council_code AND a.is_primary
WHERE c.is_council;

-- Years 2011-2030. break_type marks a year whose figures are not like-for-like
-- with the year before, so trend lines can show a marker and year-on-year
-- change can be flagged.
CREATE VIEW bi.dim_year AS
WITH breaks (year, break_type, break_note) AS (
    VALUES (2014, 'definition', 'From 2014 only PAS100/PAS110 compost counts as recycled; 2011-13 compost was partly modelled by SEPA'),
           (2021, 'method',     '2011-20 are the older statistics.gov.scot vintage on SEPA''s old method (metals from incinerator bottom ash counted as other diversion); from 2021 SEPA''s revised tables count them as recycled (see the seam estimate)'),
           (2026, 'forecast',   'First forecast year: values from 2026 are model forecasts, not SEPA data')
), rel AS (
    SELECT year, MIN(release_id) AS release_id, MIN(version_flag) AS version_flag
    FROM dw.fact_household_waste GROUP BY year
)
SELECT y.year,
       y.year::TEXT                                   AS year_label,
       y.period_code,
       p.description                                  AS period_description,
       y.compost_modelled,
       y.is_observed,
       y.is_forecast,
       CASE WHEN y.is_observed THEN 'Observed' ELSE 'Forecast' END AS data_type,
       -- Metals recovered from incinerator bottom ash counted as recycled? false for
       -- the sgov vintage (2011-20, old method), true from 2021 (SEPA revised 2021
       -- on the new method; 2022 data tables, note 2) and for forecast years.
       (r.version_flag IS DISTINCT FROM 'sgov_vintage')        AS iba_metals_recycled,
       b.break_type,
       b.break_note,
       (b.year IS NULL AND y.year > (SELECT MIN(year) FROM dw.dim_year)) AS yoy_like_for_like,
       r.release_id,
       r.version_flag
FROM dw.dim_year y
JOIN dw.ref_definition_period p ON p.period_code = y.period_code
LEFT JOIN breaks b ON b.year = y.year
LEFT JOIN rel r    ON r.year = y.year;

-- Observed waste: additive tonnes only. Rates are never stored here, because a
-- rate cannot be summed; the DAX measure divides summed tonnes instead.
-- recycling_rate_pub is kept for the reconciliation check, hidden in the model.
CREATE VIEW bi.fact_waste AS
SELECT w.council_code,
       w.year,
       w.generated_t,
       w.recycled_t,
       w.other_diversion_t,
       w.landfilled_t,
       p.population,
       w.recycling_rate_pub,
       w.release_id,
       w.version_flag
FROM dw.fact_household_waste w
JOIN dw.dim_council c ON c.council_code = w.council_code AND c.is_council
LEFT JOIN dw.fact_population p ON p.council_code = w.council_code AND p.year = w.year;

CREATE VIEW bi.fact_forecast AS
SELECT council_code, year, scenario_code, point_pct, lower80_pct, upper80_pct,
       lower95_pct, upper95_pct, prob_reach_benchmark, status, borderline,
       model, run_date, input_release
FROM dw.fact_forecast;

CREATE VIEW bi.dim_scenario AS
SELECT scenario_code, scenario_label, description, sort_order FROM dw.ref_scenario;

CREATE VIEW bi.dim_benchmark AS
SELECT benchmark_id, rate_pct, target_year, applies_to, label, basis, status,
       confirmed_by, confirmed_on, citation
FROM dw.ref_benchmark;

-- ---------------------------------------------------------------------------
-- bi: reference values for checking the DAX measures (O6 test log)
-- ---------------------------------------------------------------------------

-- The observed measures computed in SQL, for every council-year and for
-- Scotland (all 32 councils summed). After building the Power BI model, the
-- same cells are read from a matrix visual and compared (docs/powerbi_model.md).
CREATE VIEW bi.v_measure_reference AS
WITH bm AS (
    SELECT rate_pct, target_year FROM dw.ref_benchmark WHERE benchmark_id = 'ZWP60_2030'
), base AS (
    SELECT council_code, year, generated_t, recycled_t FROM bi.fact_waste
    UNION ALL
    SELECT 'S92000003', year, SUM(generated_t), SUM(recycled_t)
    FROM bi.fact_waste GROUP BY year
), r AS (
    SELECT b.council_code, b.year, b.generated_t, b.recycled_t,
           b.recycled_t / NULLIF(b.generated_t, 0) * 100 AS rate_pct
    FROM base b
), latest AS (
    SELECT MAX(year) AS year FROM dw.dim_year WHERE is_observed
)
SELECT r.council_code,
       COALESCE(c.council_name, 'Scotland')                    AS council_name,
       r.year,
       r.generated_t,
       r.recycled_t,
       ROUND(r.rate_pct, 4)                                    AS rate_pct,
       ROUND(LAG(r.rate_pct) OVER w, 4)                        AS rate_prev_pct,
       ROUND(r.rate_pct - LAG(r.rate_pct) OVER w, 4)           AS yoy_change_pp,
       y.yoy_like_for_like,
       bm.rate_pct                                             AS benchmark_pct,
       ROUND(bm.rate_pct - r.rate_pct, 4)                      AS gap_to_benchmark_pp,
       (r.year = l.year)                                       AS is_latest_year
FROM r
CROSS JOIN bm
CROSS JOIN latest l
JOIN bi.dim_year y ON y.year = r.year
LEFT JOIN bi.dim_council c ON c.council_code = r.council_code
WINDOW w AS (PARTITION BY r.council_code ORDER BY r.year);

-- The forecast measures at the benchmark year, per council and scenario.
CREATE VIEW bi.v_forecast_reference AS
WITH bm AS (
    SELECT rate_pct, target_year FROM dw.ref_benchmark WHERE benchmark_id = 'ZWP60_2030'
)
SELECT f.council_code,
       c.council_name,
       f.scenario_code,
       f.year,
       f.point_pct,
       f.lower80_pct, f.upper80_pct, f.lower95_pct, f.upper95_pct,
       bm.rate_pct                                 AS benchmark_pct,
       ROUND(bm.rate_pct - f.point_pct, 4)         AS gap_to_benchmark_pp,
       f.prob_reach_benchmark,
       f.status,
       f.borderline,
       m.rate_pct                                  AS rate_latest_pct,
       m.gap_to_benchmark_pp                       AS gap_latest_pp
FROM bi.fact_forecast f
CROSS JOIN bm
JOIN bi.dim_council c ON c.council_code = f.council_code
LEFT JOIN bi.v_measure_reference m ON m.council_code = f.council_code AND m.is_latest_year
WHERE f.year = bm.target_year;

-- Scotland rebuilt from the 32 council rows vs SEPA's national series (M06).
-- Like for like: where the council rows use SEPA's current method (2021 on),
-- the recycling rates are compared. Where they use the old method (sgov vintage,
-- 2011-20), the rate is not comparable, because SEPA's national series counts
-- incinerator bottom-ash metals as recycled in every year. The method only moves
-- tonnes between recycled and other diversion, so for those years the check
-- compares recycled + other diversion instead (as pp of generated), and the
-- rate difference is reported as the size of the method effect.
CREATE VIEW bi.v_scotland_check AS
WITH s AS (
    SELECT f.year,
           SUM(f.generated_t) AS generated_t, SUM(f.recycled_t) AS recycled_t,
           SUM(f.other_diversion_t) AS other_diversion_t
    FROM bi.fact_waste f GROUP BY f.year
)
SELECT s.year,
       y.release_id,
       y.version_flag,
       y.iba_metals_recycled,
       CASE WHEN y.iba_metals_recycled THEN 'rate' ELSE 'recycled + other diversion' END AS compared_on,
       ROUND(s.recycled_t / s.generated_t * 100, 4)                AS rebuilt_rate_pct,
       n.recycling_rate_pct                                        AS sepa_published_pct,
       ROUND(s.recycled_t / s.generated_t * 100 - n.recycling_rate_pct, 4) AS rate_diff_pp,
       s.generated_t                                               AS rebuilt_generated_t,
       n.generated_t                                               AS sepa_generated_t,
       s.recycled_t + s.other_diversion_t                          AS rebuilt_diverted_t,
       n.recycled_t + n.other_diversion_t                          AS sepa_diverted_t,
       ROUND(((s.recycled_t + s.other_diversion_t) - (n.recycled_t + n.other_diversion_t))
             / n.generated_t * 100, 4)                             AS diverted_diff_pp,
       ROUND(CASE WHEN y.iba_metals_recycled
                  THEN s.recycled_t / s.generated_t * 100 - n.recycling_rate_pct
                  ELSE ((s.recycled_t + s.other_diversion_t) - (n.recycled_t + n.other_diversion_t))
                       / n.generated_t * 100 END, 4)               AS like_for_like_diff_pp,
       CASE WHEN NOT y.iba_metals_recycled
            THEN ROUND((n.recycled_t - s.recycled_t) / n.generated_t * 100, 4) END AS method_effect_pp
FROM s
JOIN stg.sepa_national n ON n.year = s.year
JOIN bi.dim_year y       ON y.year = s.year;
