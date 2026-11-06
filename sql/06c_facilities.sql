-- 06c: waste sites and capacity (SEPA Waste Capacity Maps, downloaded November 2026).
-- Descriptive context about waste infrastructure by council, 2015-2025. It is NOT a
-- predictor in the drivers regression (docs/facilities_capacity.md). The dw tables hold
-- the published rows as loaded (no operator names or addresses; src_row leads back to the
-- file); the bi views give one row per council per year for Power BI and the CSV exports.
-- Capacities are permitted tonnes, not throughput. Nothing here is corrected or estimated.

CREATE TABLE dw.fact_licensed_site (
    src_file_id         INT           NOT NULL REFERENCES stg.source_file,
    src_row             INT           NOT NULL,
    year                SMALLINT      NOT NULL REFERENCES dw.dim_year,
    permit_number       VARCHAR(30)   NOT NULL,
    council_code        CHAR(9)       NOT NULL REFERENCES dw.dim_council,
    activity            TEXT          NOT NULL,       -- as published, activities separated by ' / '
    waste_type          VARCHAR(200),
    status              VARCHAR(20)   NOT NULL CHECK (status IN ('Operational', 'Not operational', 'Not applicable')),
    annual_capacity_t   NUMERIC(16,3),
    inputs_t            NUMERIC(16,3),
    outputs_t           NUMERIC(16,3),
    latitude            NUMERIC(14,7),
    longitude           NUMERIC(14,7),
    coords_status       VARCHAR(10)   NOT NULL CHECK (coords_status IN ('ok', 'missing', 'invalid')),
    civic_amenity       BOOLEAN       NOT NULL,
    transfer_station    BOOLEAN       NOT NULL,
    composting          BOOLEAN       NOT NULL,
    anaerobic_digestion BOOLEAN       NOT NULL,
    incineration        BOOLEAN       NOT NULL,
    landfill            BOOLEAN       NOT NULL,
    metal_recycler      BOOLEAN       NOT NULL,
    other_treatment     BOOLEAN       NOT NULL,
    release_id          VARCHAR(20)   NOT NULL REFERENCES dw.dim_release,
    PRIMARY KEY (src_file_id, src_row)
);
CREATE INDEX ON dw.fact_licensed_site (council_code, year);

CREATE TABLE dw.fact_landfill_site (
    src_file_id          INT           NOT NULL REFERENCES stg.source_file,
    src_row              INT           NOT NULL,
    year                 SMALLINT      NOT NULL REFERENCES dw.dim_year,
    permit_number        VARCHAR(30)   NOT NULL,
    council_code         CHAR(9)       NOT NULL REFERENCES dw.dim_council,
    status               VARCHAR(30)   NOT NULL CHECK (status IN ('Operational', 'Not operational', 'Not authorised by SEPA')),
    landfill_type        VARCHAR(30)   NOT NULL,
    annual_capacity_t    NUMERIC(16,3),
    lifetime_capacity_t  NUMERIC(16,3),
    remaining_capacity_t NUMERIC(16,3),
    waste_accepted_t     NUMERIC(16,3),
    ceasing_date         DATE,
    latitude             NUMERIC(14,7),
    longitude            NUMERIC(14,7),
    coords_status        VARCHAR(10)   NOT NULL CHECK (coords_status IN ('ok', 'missing', 'invalid')),
    release_id           VARCHAR(20)   NOT NULL REFERENCES dw.dim_release,
    PRIMARY KEY (src_file_id, src_row)
);
CREATE INDEX ON dw.fact_landfill_site (council_code, year);

-- One row per council per year (32 x 11). Councils with no sites show zeros, not gaps.
-- Counts are of operational licences (distinct permits). A permit with several activities is
-- counted under each activity, so the activity columns do not add up to operational_licences.
CREATE VIEW bi.facility_council_year AS
WITH yrs AS (SELECT DISTINCT year FROM dw.fact_licensed_site)
SELECT c.council_code, y.year,
       COUNT(DISTINCT s.permit_number) FILTER (WHERE s.status = 'Operational')                          AS operational_licences,
       COUNT(DISTINCT s.permit_number) FILTER (WHERE s.status = 'Operational' AND s.civic_amenity)       AS civic_amenity_sites,
       COUNT(DISTINCT s.permit_number) FILTER (WHERE s.status = 'Operational' AND s.transfer_station)    AS transfer_station_sites,
       COUNT(DISTINCT s.permit_number) FILTER (WHERE s.status = 'Operational' AND s.composting)          AS composting_sites,
       COUNT(DISTINCT s.permit_number) FILTER (WHERE s.status = 'Operational' AND s.anaerobic_digestion) AS anaerobic_digestion_sites,
       COUNT(DISTINCT s.permit_number) FILTER (WHERE s.status = 'Operational' AND s.incineration)        AS incineration_sites,
       COUNT(DISTINCT s.permit_number) FILTER (WHERE s.status = 'Operational' AND s.landfill)            AS landfill_licences,
       COUNT(DISTINCT s.permit_number) FILTER (WHERE s.status = 'Operational' AND s.metal_recycler)      AS metal_recycler_sites,
       COALESCE(SUM(s.annual_capacity_t) FILTER (WHERE s.status = 'Operational'), 0)                     AS annual_capacity_assumed_t,
       COALESCE(SUM(s.annual_capacity_t) FILTER (WHERE s.status = 'Operational' AND s.civic_amenity), 0) AS civic_amenity_capacity_assumed_t,
       COALESCE(SUM(s.inputs_t) FILTER (WHERE s.status = 'Operational'), 0)                              AS inputs_t_reported,
       COUNT(s.inputs_t) FILTER (WHERE s.status = 'Operational')                                         AS licences_reporting_inputs,
       y.year > 2024                                                                                      AS is_provisional,
       'assumed tonnes (unit not stated by SEPA)'::text                                                   AS capacity_unit
FROM dw.dim_council c
CROSS JOIN yrs y
LEFT JOIN dw.fact_licensed_site s ON s.council_code = c.council_code AND s.year = y.year
WHERE c.is_council
GROUP BY c.council_code, y.year;

-- One row per council per year. Operational landfills only; remaining capacity is as at 31 December.
CREATE VIEW bi.landfill_council_year AS
WITH yrs AS (SELECT DISTINCT year FROM dw.fact_landfill_site)
SELECT c.council_code, y.year,
       COUNT(l.permit_number) FILTER (WHERE l.status = 'Operational')                                   AS operational_landfills,
       COUNT(l.permit_number) FILTER (WHERE l.status = 'Operational' AND l.landfill_type = 'Non-Hazardous') AS operational_non_hazardous,
       COUNT(l.permit_number) FILTER (WHERE l.status = 'Operational' AND l.landfill_type = 'Inert')     AS operational_inert,
       COALESCE(SUM(l.annual_capacity_t)    FILTER (WHERE l.status = 'Operational'), 0)                 AS annual_capacity_t,
       COALESCE(SUM(l.remaining_capacity_t) FILTER (WHERE l.status = 'Operational'), 0)                 AS remaining_capacity_t,
       COALESCE(SUM(l.waste_accepted_t)     FILTER (WHERE l.status = 'Operational'), 0)                 AS waste_accepted_t,
       COUNT(l.waste_accepted_t) FILTER (WHERE l.status = 'Operational')                                AS landfills_reporting_waste,
       y.year > 2024                                                                                    AS is_provisional
FROM dw.dim_council c
CROSS JOIN yrs y
LEFT JOIN dw.fact_landfill_site l ON l.council_code = c.council_code AND l.year = y.year
WHERE c.is_council
GROUP BY c.council_code, y.year;
