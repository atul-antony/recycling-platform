-- 02: staging tables (stg). One per source layout. Values as published,
-- typed, with source lineage. Names are kept as published; council_code is
-- resolved through dw.council_name_map at load time.

CREATE TABLE stg.source_file (
    src_file_id   SERIAL       PRIMARY KEY,
    source_id     VARCHAR(40)  NOT NULL UNIQUE,      -- key in config/sources.yaml
    file_path     VARCHAR(300) NOT NULL,
    release_id    VARCHAR(20)  NOT NULL REFERENCES dw.dim_release,
    sha256        CHAR(64)     NOT NULL
);

-- P1 statistics.gov.scot household waste, long form, 2011-2021
CREATE TABLE stg.sepa_sgov (
    src_file_id      INT          NOT NULL REFERENCES stg.source_file,
    src_row          INT          NOT NULL,
    feature_code     CHAR(9)      NOT NULL,
    feature_name     VARCHAR(80)  NOT NULL,
    year             SMALLINT     NOT NULL,
    measurement      VARCHAR(10)  NOT NULL,           -- Count | Ratio
    units            VARCHAR(12)  NOT NULL,           -- Tonnes | Percentage
    waste_management VARCHAR(30)  NOT NULL,           -- Waste Generated | Recycled | Other Diversion | Landfilled
    waste_category   VARCHAR(120)  NOT NULL,
    value            NUMERIC,
    PRIMARY KEY (src_file_id, src_row)
);

-- P2 Table 1 (2022) and P4 (2024): one row per council per data year
CREATE TABLE stg.sepa_summary (
    src_file_id        INT          NOT NULL REFERENCES stg.source_file,
    src_sheet          VARCHAR(40)  NOT NULL,
    src_row            INT          NOT NULL,
    data_year          SMALLINT     NOT NULL,
    council_name       VARCHAR(80)  NOT NULL,
    council_code       CHAR(9)      REFERENCES dw.dim_council,
    generated_t        NUMERIC,
    recycled_t         NUMERIC,
    recycled_pct       NUMERIC,
    other_diversion_t  NUMERIC,
    other_diversion_pct NUMERIC,
    landfilled_t       NUMERIC,
    landfilled_pct     NUMERIC,
    carbon_tco2e       NUMERIC,
    PRIMARY KEY (src_file_id, src_sheet, src_row)
);

-- P2 Tables 15/16, P3 2023 revisions, P4 '2023 Recycled (%)' column:
-- every original/revised and old/new-method value in long form
CREATE TABLE stg.sepa_revision (
    src_file_id   INT          NOT NULL REFERENCES stg.source_file,
    src_sheet     VARCHAR(40)  NOT NULL,
    src_row       INT          NOT NULL,
    data_year     SMALLINT     NOT NULL,
    council_name  VARCHAR(80)  NOT NULL,
    council_code  CHAR(9)      REFERENCES dw.dim_council,
    measure       VARCHAR(30)  NOT NULL,   -- generated_t, recycled_t, recycled_pct, ...
    version       VARCHAR(16)  NOT NULL,   -- original | revised | restated
    method        VARCHAR(4)   NOT NULL DEFAULT 'n/a',  -- old | new | n/a
    value         NUMERIC,
    PRIMARY KEY (src_file_id, src_sheet, src_row, measure, version, method)
);

-- P6 NRS time series Table 3, long form
CREATE TABLE stg.nrs_population (
    src_file_id   INT          NOT NULL REFERENCES stg.source_file,
    src_row       INT          NOT NULL,
    area_type     VARCHAR(20)  NOT NULL,
    area_code     CHAR(9)      NOT NULL,
    area_name     VARCHAR(80)  NOT NULL,
    sex           VARCHAR(10)  NOT NULL,
    year          SMALLINT     NOT NULL,
    population    INT,
    PRIMARY KEY (src_file_id, src_row, year)
);

-- NRS mid-2025 Table 4: land area and density
CREATE TABLE stg.nrs_area (
    src_file_id   INT          NOT NULL REFERENCES stg.source_file,
    src_row       INT          NOT NULL,
    area_type     VARCHAR(20)  NOT NULL,
    area_code     CHAR(9)      NOT NULL,
    area_name     VARCHAR(80)  NOT NULL,
    population    INT,
    area_km2      NUMERIC(12,4),
    density       NUMERIC(12,4),
    PRIMARY KEY (src_file_id, src_row)
);

-- P7 SIMD 2020v2 data zone lookup
CREATE TABLE stg.simd_dz (
    src_file_id   INT          NOT NULL REFERENCES stg.source_file,
    src_row       INT          NOT NULL,
    dz_code       CHAR(9)      NOT NULL UNIQUE,
    la_code       CHAR(9)      NOT NULL,
    population    INT          NOT NULL,
    simd_rank     INT          NOT NULL,
    simd_decile   SMALLINT     NOT NULL,
    simd_quintile SMALLINT     NOT NULL CHECK (simd_quintile BETWEEN 1 AND 5),
    ur_class      SMALLINT,
    PRIMARY KEY (src_file_id, src_row)
);

-- P10 2011 data zone lookup (cross-check of DZ -> council)
CREATE TABLE stg.dz2011_lookup (
    src_file_id   INT          NOT NULL REFERENCES stg.source_file,
    src_row       INT          NOT NULL,
    dz_code       CHAR(9)      NOT NULL UNIQUE,
    la_code       CHAR(9)      NOT NULL,
    PRIMARY KEY (src_file_id, src_row)
);

-- P9 URC 2022 CA6FOLD: share of council population in each 6-fold class
CREATE TABLE stg.urc2022_ca6 (
    src_file_id   INT          NOT NULL REFERENCES stg.source_file,
    src_row       INT          NOT NULL,
    ca_code       CHAR(9)      NOT NULL,
    ca_name       VARCHAR(80)  NOT NULL,
    ur_class      SMALLINT     NOT NULL CHECK (ur_class BETWEEN 1 AND 6),
    share         NUMERIC(9,6) NOT NULL,              -- 0-1 as published
    PRIMARY KEY (src_file_id, src_row, ur_class)
);

-- P8 URC 2020 data zone lookup (cross-check only)
CREATE TABLE stg.urc2020_dz (
    src_file_id   INT          NOT NULL REFERENCES stg.source_file,
    src_row       INT          NOT NULL,
    dz_code       CHAR(9)      NOT NULL UNIQUE,
    ur6fold       SMALLINT     NOT NULL,
    PRIMARY KEY (src_file_id, src_row)
);

-- P11 land area (2014, hectares)
CREATE TABLE stg.land_area (
    src_file_id    INT          NOT NULL REFERENCES stg.source_file,
    src_row        INT          NOT NULL,
    geography_code CHAR(9)      NOT NULL,
    geography_name VARCHAR(80),
    geography_type VARCHAR(60)  NOT NULL,
    year           SMALLINT     NOT NULL,
    hectares       NUMERIC(14,2),
    PRIMARY KEY (src_file_id, src_row)
);

-- P12 council boundary properties (geometry not loaded)
CREATE TABLE stg.boundary_props (
    src_file_id   INT          NOT NULL REFERENCES stg.source_file,
    src_row       INT          NOT NULL,
    code          CHAR(9)      NOT NULL UNIQUE,
    name          VARCHAR(80)  NOT NULL,
    hectares      NUMERIC(14,2),
    PRIMARY KEY (src_file_id, src_row)
);

-- P5 SEPA 2024 per-person table (validation only)
CREATE TABLE stg.sepa_per_person (
    src_file_id         INT          NOT NULL REFERENCES stg.source_file,
    src_row             INT          NOT NULL,
    council_name        VARCHAR(80)  NOT NULL,
    council_code        CHAR(9)      REFERENCES dw.dim_council,
    generated_tpp       NUMERIC,
    recycled_tpp        NUMERIC,
    other_diversion_tpp NUMERIC,
    landfilled_tpp      NUMERIC,
    carbon_tpp          NUMERIC,
    PRIMARY KEY (src_file_id, src_row)
);

-- P13 LGBF waste indicators (cash and real terms joined)
CREATE TABLE stg.lgbf (
    src_file_id         INT          NOT NULL REFERENCES stg.source_file,
    src_row             INT          NOT NULL,           -- row in the cash table
    indicator_code      VARCHAR(10)  NOT NULL,
    la_name             VARCHAR(80)  NOT NULL,
    council_code        CHAR(9)      REFERENCES dw.dim_council,
    fin_year            CHAR(7)      NOT NULL,           -- e.g. 2024-25
    year                SMALLINT     NOT NULL,           -- first calendar year of the label
    value_cash          NUMERIC,
    numerator_cash      NUMERIC,
    denominator         NUMERIC,
    value_real          NUMERIC,
    numerator_real      NUMERIC,
    scotland_value_cash NUMERIC,
    PRIMARY KEY (src_file_id, src_row)
);

-- P15 collection services (hand-compiled snapshot, October 2026; RQ1 context)
CREATE TABLE stg.collection_service (
    src_file_id              INT          NOT NULL REFERENCES stg.source_file,
    src_row                  INT          NOT NULL,
    council_code             CHAR(9)      NOT NULL REFERENCES dw.dim_council,
    council_name             VARCHAR(80)  NOT NULL,
    residual_weeks           SMALLINT     NOT NULL,
    residual_since           VARCHAR(10),
    residual_planned         VARCHAR(80),
    dry_recycling_containers SMALLINT,
    glass_kerbside           VARCHAR(10),
    food_waste               VARCHAR(10),
    food_with_garden         VARCHAR(10),
    containers               TEXT,
    residual_source          TEXT,
    residual_source_date     VARCHAR(10),
    containers_source        TEXT,
    confidence               VARCHAR(10)  NOT NULL,
    notes                    TEXT,
    PRIMARY KEY (src_file_id, src_row)
);

-- P17 SEPA Waste Capacity Maps: licensed waste sites (downloaded November 2026)
CREATE TABLE stg.sepa_site_licensed (
    src_file_id           INT           NOT NULL REFERENCES stg.source_file,
    src_row               INT           NOT NULL,      -- record number in the file, header = 1
    year                  SMALLINT      NOT NULL,
    permit_number         VARCHAR(30)   NOT NULL,
    operator_organisation VARCHAR(200),
    site_name_address     TEXT,
    local_authority       VARCHAR(60)   NOT NULL,      -- as published; 'Scotland' = mobile plant
    annual_capacity_t     NUMERIC(16,3),
    waste_type            VARCHAR(200),
    inputs_t              NUMERIC(16,3),               -- Table B
    outputs_t             NUMERIC(16,3),               -- Table D
    status                VARCHAR(20)   NOT NULL,
    activity              TEXT          NOT NULL,
    longitude             NUMERIC(14,7),
    latitude              NUMERIC(14,7),
    PRIMARY KEY (src_file_id, src_row)
);

-- P18 SEPA Waste Capacity Maps: landfill table (downloaded November 2026)
CREATE TABLE stg.sepa_site_landfill (
    src_file_id              INT           NOT NULL REFERENCES stg.source_file,
    src_row                  INT           NOT NULL,
    year                     SMALLINT      NOT NULL,
    permit_number            VARCHAR(30)   NOT NULL,
    operator_organisation    VARCHAR(200),
    site_name_address        TEXT,
    status                   VARCHAR(30)   NOT NULL,
    landfill_type            VARCHAR(30)   NOT NULL,
    local_authority          VARCHAR(60)   NOT NULL,
    annual_capacity_t        NUMERIC(16,3),
    lifetime_capacity_t      NUMERIC(16,3),
    ceasing_date             DATE,
    remaining_capacity_t     NUMERIC(16,3),           -- 'as at 31 December'
    waste_accepted_t         NUMERIC(16,3),
    annual_capacity_alt_t    NUMERIC(16,3),           -- SEPA repeats two columns; kept for rule V25
    remaining_capacity_alt_t NUMERIC(16,3),
    longitude                NUMERIC(14,7),
    latitude                 NUMERIC(14,7),
    PRIMARY KEY (src_file_id, src_row)
);
