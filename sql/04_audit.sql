-- 04: audit schema

CREATE TABLE audit.load_run (
    run_id        SERIAL       PRIMARY KEY,
    started_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    finished_at   TIMESTAMPTZ,
    git_commit    VARCHAR(40),
    environment   VARCHAR(200),                       -- python + package versions
    status        VARCHAR(10)  NOT NULL DEFAULT 'running'
        CHECK (status IN ('running','ok','stopped','error'))
);

CREATE TABLE audit.source_check (
    run_id        INT          NOT NULL REFERENCES audit.load_run,
    source_id     VARCHAR(40)  NOT NULL,
    file_path     VARCHAR(300) NOT NULL,
    expected_sha  CHAR(64)     NOT NULL,
    observed_sha  CHAR(64),
    ok            BOOLEAN      NOT NULL,
    PRIMARY KEY (run_id, source_id)
);

CREATE TABLE audit.validation_result (
    run_id        INT          NOT NULL REFERENCES audit.load_run,
    rule_id       VARCHAR(6)   NOT NULL,
    table_name    VARCHAR(60)  NOT NULL,
    severity      VARCHAR(4)   NOT NULL CHECK (severity IN ('stop','log')),
    passed        BOOLEAN      NOT NULL,
    rows_failed   INT          NOT NULL DEFAULT 0,
    detail        VARCHAR(500),
    checked_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, rule_id, table_name)
);

CREATE TABLE audit.exception (
    exception_id  SERIAL       PRIMARY KEY,
    run_id        INT          NOT NULL REFERENCES audit.load_run,
    rule_id       VARCHAR(6)   NOT NULL,
    council_code  CHAR(9),
    year          SMALLINT,
    release_id    VARCHAR(20),
    expected      NUMERIC(16,4),
    observed      NUMERIC(16,4),
    diff          NUMERIC(16,4),
    known         BOOLEAN      NOT NULL DEFAULT false,  -- matches dw.ref_known_exception
    note          VARCHAR(300)
);

CREATE TABLE audit.table_checksum (
    run_id        INT          NOT NULL REFERENCES audit.load_run,
    table_name    VARCHAR(60)  NOT NULL,
    row_count     INT          NOT NULL,
    sha256        CHAR(64)     NOT NULL,
    PRIMARY KEY (run_id, table_name)
);

CREATE TABLE audit.data_dictionary (
    table_name    VARCHAR(60)  NOT NULL,
    column_name   VARCHAR(60)  NOT NULL,
    data_type     VARCHAR(40)  NOT NULL,
    unit          VARCHAR(80),
    definition    VARCHAR(500) NOT NULL,
    source        VARCHAR(200),
    transformation VARCHAR(500),
    nullable      BOOLEAN      NOT NULL,
    PRIMARY KEY (table_name, column_name)
);

-- Lineage (O6, rule V27): one row per object at each pipeline stage, written by
-- src/pipeline/lineage.py on every successful build. raw -> staging -> curated
-- -> view / model; reference and input rows are hand-maintained and hand-in files.
CREATE TABLE audit.lineage (
    run_id        INT          NOT NULL REFERENCES audit.load_run,
    stage         VARCHAR(10)  NOT NULL
        CHECK (stage IN ('raw','reference','input','staging','curated','view','model')),
    object_name   VARCHAR(80)  NOT NULL,      -- schema.table, raw:<source_id> or a repository path
    object_type   VARCHAR(5)   NOT NULL CHECK (object_type IN ('file','table','view')),
    built_by      TEXT         NOT NULL,      -- parser, Python function or SQL file
    inputs        TEXT,                       -- direct inputs, comma-separated lineage object names
    raw_sources   TEXT,                       -- Raw Data files (source_id) and hand-in files it goes back to, every step followed
    row_count     INT,
    sha256        CHAR(64),                   -- rows in byte order as text; for files, the file
    PRIMARY KEY (run_id, object_name)
);

-- Row-level trace of the main fact table: every council-year back to the
-- published file, sheet and row(s) it was taken from.
CREATE VIEW audit.v_lineage_council_year AS
SELECT f.council_code,
       c.council_name,
       f.year,
       f.release_id,
       f.version_flag,
       sf.source_id,
       sf.file_path,
       sf.sha256                                   AS file_sha256,
       f.src_sheet,
       f.src_row,
       COALESCE(sg.n_rows, 1)::INT                 AS source_rows,
       -- the 2023 revisions and 2024 summary files have one worksheet ("Sheet1"); the pipeline
       -- records their title (cell A1) as src_sheet, so the locator names both
       CASE WHEN f.src_row IS NULL
            THEN sg.n_rows || ' CSV lines for ' || f.council_code || ' in ' || f.year
                 || ' (tonnage and rate rows, between lines ' || sg.first_row || ' and ' || sg.last_row
                 || '); the tonnes are sums over them'
            WHEN f.src_sheet IN ('2023-hh-revisions', 'summary-table')
            THEN 'worksheet "Sheet1" (titled "' || f.src_sheet || '"), row ' || f.src_row
            ELSE 'worksheet "' || f.src_sheet || '", row ' || f.src_row
       END                                         AS locator,
       f.generated_t,
       f.recycled_t,
       f.recycling_rate_pub
FROM dw.fact_household_waste f
JOIN dw.dim_council c ON c.council_code = f.council_code
JOIN stg.source_file sf ON sf.src_file_id = f.src_file_id
LEFT JOIN LATERAL (
    SELECT COUNT(*) AS n_rows, MIN(s.src_row) AS first_row, MAX(s.src_row) AS last_row
    FROM stg.sepa_sgov s
    WHERE f.src_row IS NULL
      AND s.src_file_id = f.src_file_id AND s.feature_code = f.council_code AND s.year = f.year
      AND ((s.measurement = 'Count' AND s.units = 'Tonnes')
           OR (s.measurement = 'Ratio' AND s.waste_category = 'Total Waste'))
) sg ON f.src_row IS NULL;
