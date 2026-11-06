-- 07b: facilities context for the dashboard (built after 07_model.sql, which holds bi.fact_waste).
-- Descriptive only; not a predictor in the drivers regression (docs/facilities_capacity.md).
-- Conditions agreed with Raj, 6 Nov 2026: 2025 shown as provisional (is_provisional) and
-- licensed capacity labelled as assumed tonnes (capacity_unit, *_assumed_t columns).

-- One row per council per year, 2015-2025: site counts and landfill capacity beside population
-- and the recycling rate, with counts per 100,000 people. Rate = recycled / generated (0-100).
CREATE VIEW bi.facility_dashboard AS
SELECT f.council_code, f.year, f.is_provisional,
       w.population,
       ROUND(100.0 * w.recycled_t / NULLIF(w.generated_t, 0), 1)                          AS recycling_rate_pct,
       f.operational_licences, f.civic_amenity_sites, f.transfer_station_sites,
       f.composting_sites, f.anaerobic_digestion_sites, f.incineration_sites, f.metal_recycler_sites,
       ROUND(100000.0 * f.operational_licences / w.population, 2)                          AS operational_licences_per_100k,
       ROUND(100000.0 * f.civic_amenity_sites / w.population, 2)                           AS civic_amenity_sites_per_100k,
       ROUND(100000.0 * (f.composting_sites + f.anaerobic_digestion_sites) / w.population, 2) AS composting_ad_sites_per_100k,
       f.annual_capacity_assumed_t, f.civic_amenity_capacity_assumed_t, f.capacity_unit,
       l.operational_landfills, l.operational_non_hazardous, l.operational_inert,
       l.annual_capacity_t AS landfill_annual_capacity_t,
       l.remaining_capacity_t, l.waste_accepted_t, l.landfills_reporting_waste
FROM bi.facility_council_year f
JOIN bi.landfill_council_year l USING (council_code, year)
JOIN bi.fact_waste w USING (council_code, year);

-- Scotland totals per year for the landfill trend chart (operational landfills only).
CREATE VIEW bi.landfill_national_year AS
SELECT l.year, l.is_provisional,
       SUM(l.operational_landfills)::int  AS operational_landfills,
       SUM(l.annual_capacity_t)           AS landfill_annual_capacity_t,
       SUM(l.remaining_capacity_t)        AS remaining_capacity_t,
       SUM(f.operational_licences)::int   AS operational_licences,
       SUM(f.civic_amenity_sites)::int    AS civic_amenity_sites
FROM bi.landfill_council_year l
JOIN bi.facility_council_year f USING (council_code, year)
GROUP BY l.year, l.is_provisional;
