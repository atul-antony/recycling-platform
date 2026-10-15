-- 03: curated facts (dw)

-- The assembled SEPA series: exactly one row per council per observed year
-- (448 for 2011-2024). Values come from the latest release holding that year.
CREATE TABLE dw.fact_household_waste (
    council_code        CHAR(9)      NOT NULL REFERENCES dw.dim_council,
    year                SMALLINT     NOT NULL REFERENCES dw.dim_year,
    release_id          VARCHAR(20)  NOT NULL REFERENCES dw.dim_release,
    version_flag        VARCHAR(16)  NOT NULL
        CHECK (version_flag IN ('sgov_vintage','revised','first_published','current')),
    period_code         CHAR(2)      NOT NULL REFERENCES dw.ref_definition_period,
    generated_t         NUMERIC(14,3),
    recycled_t          NUMERIC(14,3),
    other_diversion_t   NUMERIC(14,3),
    landfilled_t        NUMERIC(14,3),
    recycling_rate_pub  NUMERIC(9,4),
    recycling_rate_calc NUMERIC(9,4) GENERATED ALWAYS AS (
        CASE WHEN generated_t > 0 THEN ROUND(recycled_t / generated_t * 100, 4) END
    ) STORED,
    carbon_tco2e        NUMERIC(14,2),
    null_reason         VARCHAR(12)  REFERENCES dw.ref_reason_code,
    src_file_id         INT          NOT NULL REFERENCES stg.source_file,
    src_sheet           VARCHAR(40),
    src_row             INT,
    PRIMARY KEY (council_code, year),
    CONSTRAINT ck_tonnes_nonneg CHECK (
        COALESCE(generated_t,0) >= 0 AND COALESCE(recycled_t,0) >= 0 AND
        COALESCE(other_diversion_t,0) >= 0 AND COALESCE(landfilled_t,0) >= 0),
    CONSTRAINT ck_rate_range CHECK (recycling_rate_pub IS NULL OR recycling_rate_pub BETWEEN 0 AND 100)
);

-- Every value from every release, for O5 and the 2020/21 seam
CREATE TABLE dw.waste_versions (
    council_code  CHAR(9)      NOT NULL REFERENCES dw.dim_council,
    year          SMALLINT     NOT NULL REFERENCES dw.dim_year,
    release_id    VARCHAR(20)  NOT NULL REFERENCES dw.dim_release,
    version       VARCHAR(16)  NOT NULL
        CHECK (version IN ('original','revised','first_published','current','restated')),
    method        VARCHAR(4)   NOT NULL DEFAULT 'n/a' CHECK (method IN ('old','new','n/a')),
    measure       VARCHAR(30)  NOT NULL,
    value         NUMERIC,
    src_file_id   INT          NOT NULL REFERENCES stg.source_file,
    src_sheet     VARCHAR(40),
    src_row       INT,
    PRIMARY KEY (council_code, year, release_id, version, method, measure)
);

-- Per-council size of the 2020/21 vintage break, for Forecasting
CREATE TABLE dw.seam_estimate (
    council_code        CHAR(9)      PRIMARY KEY REFERENCES dw.dim_council,
    rate_2021_original  NUMERIC(9,4),
    rate_2021_revised   NUMERIC(9,4),
    delta_pp            NUMERIC(9,4)
        GENERATED ALWAYS AS (rate_2021_revised - rate_2021_original) STORED
);

CREATE TABLE dw.fact_population (
    council_code  CHAR(9)      NOT NULL REFERENCES dw.dim_council,
    year          SMALLINT     NOT NULL REFERENCES dw.dim_year,
    population    INT          NOT NULL CHECK (population > 0),
    release_id    VARCHAR(20)  NOT NULL REFERENCES dw.dim_release,
    PRIMARY KEY (council_code, year)
);

-- Time-invariant: one SIMD edition per council
CREATE TABLE dw.fact_deprivation (
    council_code  CHAR(9)      NOT NULL REFERENCES dw.dim_council,
    simd_version  VARCHAR(8)   NOT NULL,
    dz_count      SMALLINT     NOT NULL,
    pop_total     INT          NOT NULL,
    pop_q1        INT          NOT NULL,
    pop_q2        INT          NOT NULL,
    pop_q3        INT          NOT NULL,
    pop_q4        INT          NOT NULL,
    pop_q5        INT          NOT NULL,
    share_q1      NUMERIC(7,5) GENERATED ALWAYS AS (pop_q1::NUMERIC / NULLIF(pop_total,0)) STORED,
    release_id    VARCHAR(20)  NOT NULL REFERENCES dw.dim_release,
    PRIMARY KEY (council_code, simd_version),
    CONSTRAINT ck_quintiles_sum CHECK (pop_q1+pop_q2+pop_q3+pop_q4+pop_q5 = pop_total)
);

CREATE TABLE dw.ref_ur6_class (
    ur_class      SMALLINT     PRIMARY KEY CHECK (ur_class BETWEEN 1 AND 6),
    ur_name       VARCHAR(40)  NOT NULL
);

CREATE TABLE dw.fact_rurality (
    council_code  CHAR(9)      NOT NULL REFERENCES dw.dim_council,
    ur_scheme     VARCHAR(12)  NOT NULL,          -- 'URC2022'
    ur_class      SMALLINT     NOT NULL REFERENCES dw.ref_ur6_class,
    share         NUMERIC(9,6) NOT NULL CHECK (share BETWEEN 0 AND 1),
    release_id    VARCHAR(20)  NOT NULL REFERENCES dw.dim_release,
    PRIMARY KEY (council_code, ur_scheme, ur_class)
);

CREATE TABLE dw.fact_land_area (
    council_code  CHAR(9)      NOT NULL REFERENCES dw.dim_council,
    source        VARCHAR(16)  NOT NULL CHECK (source IN ('nrs','sg_land_2014','boundary')),
    area_km2      NUMERIC(12,4) NOT NULL CHECK (area_km2 > 0),
    is_primary    BOOLEAN      NOT NULL DEFAULT false,
    release_id    VARCHAR(20)  NOT NULL REFERENCES dw.dim_release,
    PRIMARY KEY (council_code, source)
);
-- At most one primary area source per council
CREATE UNIQUE INDEX ux_land_area_primary ON dw.fact_land_area (council_code) WHERE is_primary;

-- LGBF waste indicators by council and year (year = first year of LGBF label)
CREATE TABLE dw.ref_lgbf_indicator (
    indicator_code  VARCHAR(10)  PRIMARY KEY,
    title           VARCHAR(200) NOT NULL,
    unit            VARCHAR(40),
    reporting_period VARCHAR(40),
    series_break    VARCHAR(500)
);

CREATE TABLE dw.fact_lgbf_waste (
    council_code    CHAR(9)      NOT NULL REFERENCES dw.dim_council,
    year            SMALLINT     NOT NULL REFERENCES dw.dim_year,
    indicator_code  VARCHAR(10)  NOT NULL REFERENCES dw.ref_lgbf_indicator,
    fin_year        CHAR(7)      NOT NULL,
    value_cash      NUMERIC,
    value_real      NUMERIC,                  -- 2024-25 prices for cost indicators
    numerator_cash  NUMERIC,
    denominator     NUMERIC,
    release_id      VARCHAR(20)  NOT NULL REFERENCES dw.dim_release,
    PRIMARY KEY (council_code, year, indicator_code)
);
