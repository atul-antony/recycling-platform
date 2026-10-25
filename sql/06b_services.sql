-- 06b: collection services and the RQ1 comparison (Drivers & Data Model role).
-- RQ1: do councils that collect general waste less often recycle more?
-- Descriptive evidence only: the table is a 2026 snapshot compiled by hand, and
-- it is NOT a predictor in the drivers regression (docs/collection_services_rq1.md).
-- dw.fact_collection_service is loaded from the staged file; dw.rq1_* are filled
-- by src/pipeline/services.py on every build. Power BI reads the bi views.

CREATE TABLE dw.fact_collection_service (
    council_code             CHAR(9)      PRIMARY KEY REFERENCES dw.dim_council,
    residual_weeks           SMALLINT     NOT NULL CHECK (residual_weeks IN (2, 3, 4)),
    residual_since           VARCHAR(10),
    residual_since_year      SMALLINT,
    residual_planned         VARCHAR(80),
    changed_since_2024       BOOLEAN      NOT NULL,   -- frequency changed in or after 2024
    has_start_date           BOOLEAN      NOT NULL,   -- the date the current frequency began is known
    in_rq1_comparison        BOOLEAN      NOT NULL,   -- not changed in or after 2024
    dry_recycling_containers SMALLINT,
    glass_kerbside           VARCHAR(10),
    food_waste               VARCHAR(10),
    food_with_garden         VARCHAR(10),
    containers               TEXT,
    residual_source          TEXT,
    residual_source_date     VARCHAR(10),
    containers_source        TEXT,
    confidence               VARCHAR(10)  NOT NULL CHECK (confidence IN ('high', 'medium', 'low')),
    notes                    TEXT,
    release_id               VARCHAR(20)  NOT NULL REFERENCES dw.dim_release,
    src_file_id              INT          NOT NULL REFERENCES stg.source_file,
    src_row                  INT          NOT NULL
);

CREATE TABLE dw.rq1_group (
    sample          VARCHAR(20)   NOT NULL,   -- unchanged (main) | all
    residual_weeks  SMALLINT      NOT NULL,
    n               SMALLINT      NOT NULL,
    median_rate     NUMERIC(10,6) NOT NULL,   -- 2024 household recycling rate, %
    mean_rate       NUMERIC(10,6) NOT NULL,
    min_rate        NUMERIC(10,6) NOT NULL,
    max_rate        NUMERIC(10,6) NOT NULL,
    PRIMARY KEY (sample, residual_weeks)
);

CREATE TABLE dw.rq1_correlation (
    sample          VARCHAR(20)   PRIMARY KEY,
    label           VARCHAR(120)  NOT NULL,
    n               SMALLINT      NOT NULL,
    spearman_rho    NUMERIC(10,6) NOT NULL,
    spearman_p      NUMERIC(10,6) NOT NULL,
    note            VARCHAR(300)
);

-- Power BI: one row per council for the council page (joins dim_council on council_code)
CREATE VIEW bi.collection_service AS
SELECT s.*, w.recycling_rate_calc AS recycling_rate_2024
FROM dw.fact_collection_service s
JOIN dw.fact_household_waste w ON w.council_code = s.council_code AND w.year = 2024;
CREATE VIEW bi.rq1_group       AS SELECT * FROM dw.rq1_group;
CREATE VIEW bi.rq1_correlation AS SELECT * FROM dw.rq1_correlation;
