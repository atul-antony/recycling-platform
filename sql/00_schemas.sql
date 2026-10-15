-- Scottish Council Recycling Analytics Platform
-- 00: schemas. Raw files stay on disk; the database holds staging (stg),
-- curated (dw) and audit layers.
DROP SCHEMA IF EXISTS dw CASCADE;
DROP SCHEMA IF EXISTS stg CASCADE;
DROP SCHEMA IF EXISTS audit CASCADE;

CREATE SCHEMA stg;
CREATE SCHEMA dw;
CREATE SCHEMA audit;

COMMENT ON SCHEMA stg   IS 'One tidy, typed table per source file; keeps source sheet and row';
COMMENT ON SCHEMA dw    IS 'Curated conformed dimensions and facts, keyed on council code and year';
COMMENT ON SCHEMA audit IS 'Load runs, checksums, validation results, exceptions, data dictionary';
