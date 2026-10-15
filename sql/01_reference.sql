-- 01: reference tables and dimensions (dw)

CREATE TABLE dw.dim_council (
    council_code      CHAR(9)      PRIMARY KEY,
    council_name      VARCHAR(60)  NOT NULL UNIQUE,
    is_council        BOOLEAN      NOT NULL,          -- false for Scotland (S92000003)
    former_code       CHAR(9),
    code_change_ref   VARCHAR(40),
    boundary_hectares NUMERIC(12,2),
    CONSTRAINT ck_council_code CHECK (council_code ~ '^S(12|92)[0-9]{6}$')
);

CREATE TABLE dw.council_code_map (
    source_code   CHAR(9)      PRIMARY KEY,
    council_code  CHAR(9)      NOT NULL REFERENCES dw.dim_council,
    note          VARCHAR(200)
);

-- Every spelling seen in any source resolves to one code. Names are only
-- matched in staging; curated joins use codes.
CREATE TABLE dw.council_name_map (
    name_variant  VARCHAR(80)  PRIMARY KEY,
    council_code  CHAR(9)      NOT NULL REFERENCES dw.dim_council,
    source        VARCHAR(80)
);

CREATE TABLE dw.ref_definition_period (
    period_code   CHAR(2)      PRIMARY KEY,
    first_year    SMALLINT     NOT NULL,
    last_year     SMALLINT,
    description   VARCHAR(200) NOT NULL
);

CREATE TABLE dw.dim_year (
    year              SMALLINT  PRIMARY KEY,
    period_code       CHAR(2)   NOT NULL REFERENCES dw.ref_definition_period,
    compost_modelled  BOOLEAN   NOT NULL,
    is_observed       BOOLEAN   NOT NULL,
    is_forecast       BOOLEAN   NOT NULL,
    CONSTRAINT ck_year_range CHECK (year BETWEEN 2011 AND 2030)
);

CREATE TABLE dw.dim_release (
    release_id    VARCHAR(20)  PRIMARY KEY,
    publisher     VARCHAR(80)  NOT NULL,
    title         VARCHAR(200) NOT NULL,
    published     VARCHAR(10),                 -- ISO date or year where known
    years_covered VARCHAR(20),
    citation      VARCHAR(60)
);

CREATE TABLE dw.ref_reason_code (
    reason_code   VARCHAR(12)  PRIMARY KEY,
    description   VARCHAR(200) NOT NULL
);

CREATE TABLE dw.ref_known_exception (
    council_code  CHAR(9)      NOT NULL REFERENCES dw.dim_council,
    year_from     SMALLINT     NOT NULL,
    year_to       SMALLINT     NOT NULL,
    release_id    VARCHAR(20)  NOT NULL REFERENCES dw.dim_release,
    rule_id       VARCHAR(6)   NOT NULL,
    approx_diff_t VARCHAR(20),
    note          VARCHAR(200),
    PRIMARY KEY (council_code, year_from, release_id, rule_id)
);
