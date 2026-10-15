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
