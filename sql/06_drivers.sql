-- 06: drivers analysis (Drivers & Data Model role, objective O5 of Raj Kumar's
-- specification). Which council characteristics are associated with higher or
-- lower recycling rates: 32 councils; associations, not causes.
-- Filled by src/pipeline/drivers.py on every build; Power BI reads the bi views.

CREATE TABLE dw.driver_model (
    model_id        VARCHAR(20)   PRIMARY KEY,
    label           VARCHAR(60)   NOT NULL,
    formula         VARCHAR(120)  NOT NULL,
    outcome         VARCHAR(60)   NOT NULL,
    outcome_year    SMALLINT      NOT NULL,
    sample          VARCHAR(20)   NOT NULL,
    n               SMALLINT      NOT NULL,
    r2              NUMERIC(10,6) NOT NULL,
    adj_r2          NUMERIC(10,6) NOT NULL,
    is_main         BOOLEAN       NOT NULL,
    max_vif         NUMERIC(10,4) NOT NULL,
    shapiro_p       NUMERIC(10,6) NOT NULL,
    breusch_pagan_p NUMERIC(10,6) NOT NULL,
    sort_order      SMALLINT      NOT NULL,
    note            VARCHAR(400)
);

CREATE TABLE dw.driver_coef (
    model_id        VARCHAR(20)   NOT NULL REFERENCES dw.driver_model,
    term            VARCHAR(30)   NOT NULL,
    term_label      VARCHAR(80)   NOT NULL,
    estimate        NUMERIC(14,6) NOT NULL,
    std_error       NUMERIC(14,6) NOT NULL,
    ci95_low        NUMERIC(14,6) NOT NULL,
    ci95_high       NUMERIC(14,6) NOT NULL,
    p_value         NUMERIC(10,6) NOT NULL,
    hc3_ci95_low    NUMERIC(14,6) NOT NULL,
    hc3_ci95_high   NUMERIC(14,6) NOT NULL,
    hc3_p_value     NUMERIC(10,6) NOT NULL,
    std_beta        NUMERIC(10,6),
    vif             NUMERIC(10,4),
    sort_order      SMALLINT      NOT NULL,
    PRIMARY KEY (model_id, term)
);

CREATE TABLE dw.driver_council (
    council_code    CHAR(9)       PRIMARY KEY REFERENCES dw.dim_council,
    outcome_rate    NUMERIC(10,6) NOT NULL,
    fitted_main     NUMERIC(10,6) NOT NULL,
    residual_main   NUMERIC(10,6) NOT NULL,
    std_resid_main  NUMERIC(10,6) NOT NULL,
    vs_expected     VARCHAR(20)   NOT NULL,
    cooks_d_main    NUMERIC(10,6) NOT NULL
);

CREATE TABLE dw.driver_loo (
    dropped_council CHAR(9)       NOT NULL REFERENCES dw.dim_council,
    term            VARCHAR(30)   NOT NULL,
    estimate        NUMERIC(14,6) NOT NULL,
    change_vs_full  NUMERIC(14,6) NOT NULL,
    sign_flipped    BOOLEAN       NOT NULL,
    PRIMARY KEY (dropped_council, term)
);

CREATE TABLE dw.driver_correlation (
    sample          VARCHAR(20)   NOT NULL,
    predictor       VARCHAR(30)   NOT NULL,
    predictor_label VARCHAR(80)   NOT NULL,
    n               SMALLINT      NOT NULL,
    pearson_r       NUMERIC(10,6) NOT NULL,
    spearman_rho    NUMERIC(10,6) NOT NULL,
    spearman_p      NUMERIC(10,6) NOT NULL,
    sort_order      SMALLINT      NOT NULL,
    PRIMARY KEY (sample, predictor)
);

-- Power BI tables for the Drivers page. Not part of the star schema:
-- driver_council and driver_loo join dim_council on council_code.
CREATE VIEW bi.driver_model       AS SELECT * FROM dw.driver_model;
CREATE VIEW bi.driver_coef        AS SELECT * FROM dw.driver_coef;
CREATE VIEW bi.driver_correlation AS SELECT * FROM dw.driver_correlation;
CREATE VIEW bi.driver_council     AS SELECT * FROM dw.driver_council;
CREATE VIEW bi.driver_loo         AS SELECT * FROM dw.driver_loo;
