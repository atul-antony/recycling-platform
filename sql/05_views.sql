-- 05: hand-off views

-- Analysis-ready panel: one row per council per observed year
CREATE VIEW dw.v_council_year_panel AS
WITH rur AS (
    SELECT council_code,
           MAX(share) FILTER (WHERE ur_class = 1) AS ur1_large_urban,
           MAX(share) FILTER (WHERE ur_class = 2) AS ur2_other_urban,
           MAX(share) FILTER (WHERE ur_class = 3) AS ur3_accessible_small_towns,
           MAX(share) FILTER (WHERE ur_class = 4) AS ur4_remote_small_towns,
           MAX(share) FILTER (WHERE ur_class = 5) AS ur5_accessible_rural,
           MAX(share) FILTER (WHERE ur_class = 6) AS ur6_remote_rural
    FROM dw.fact_rurality
    WHERE ur_scheme = 'URC2022'
    GROUP BY council_code
)
SELECT w.council_code,
       c.council_name,
       w.year,
       w.period_code,
       y.compost_modelled,
       w.version_flag,
       w.release_id,
       w.generated_t,
       w.recycled_t,
       w.other_diversion_t,
       w.landfilled_t,
       w.recycling_rate_pub,
       w.recycling_rate_calc,
       w.carbon_tco2e,
       p.population,
       ROUND(w.generated_t * 1000 / NULLIF(p.population, 0), 1)  AS generated_kg_per_person,
       ROUND(w.recycled_t  * 1000 / NULLIF(p.population, 0), 1)  AS recycled_kg_per_person,
       d.share_q1                                                AS simd_q1_share,
       r.ur1_large_urban, r.ur2_other_urban, r.ur3_accessible_small_towns,
       r.ur4_remote_small_towns, r.ur5_accessible_rural, r.ur6_remote_rural,
       ROUND(p.population / NULLIF(a.area_km2, 0), 1)            AS density_per_km2,
       s.delta_pp                                                AS seam_delta_pp,
       lc.value_real                                             AS collection_cost_per_premise_real,
       ld.value_real                                             AS disposal_cost_per_premise_real,
       ls.value_cash                                             AS refuse_satisfaction_3yr
FROM dw.fact_household_waste w
JOIN dw.dim_council c       ON c.council_code = w.council_code
JOIN dw.dim_year y          ON y.year = w.year
LEFT JOIN dw.fact_population p  ON p.council_code = w.council_code AND p.year = w.year
LEFT JOIN dw.fact_deprivation d ON d.council_code = w.council_code AND d.simd_version = '2020v2'
LEFT JOIN rur r                 ON r.council_code = w.council_code
LEFT JOIN dw.fact_land_area a   ON a.council_code = w.council_code AND a.is_primary
LEFT JOIN dw.seam_estimate s    ON s.council_code = w.council_code
LEFT JOIN dw.fact_lgbf_waste lc ON lc.council_code = w.council_code AND lc.year = w.year AND lc.indicator_code = 'ENV01a'
LEFT JOIN dw.fact_lgbf_waste ld ON ld.council_code = w.council_code AND ld.year = w.year AND ld.indicator_code = 'ENV02a'
LEFT JOIN dw.fact_lgbf_waste ls ON ls.council_code = w.council_code AND ls.year = w.year AND ls.indicator_code = 'ENV07a';

-- Original vs revised (and old vs new method) recycling rates, for O5
CREATE VIEW dw.v_waste_versions_compare AS
SELECT o.council_code,
       o.year,
       o.release_id,
       o.method,
       o.value                AS rate_original,
       r.value                AS rate_revised,
       r.value - o.value      AS change_pp,
       ABS(r.value - o.value) > 0.5 AS moved_over_half_pp
FROM dw.waste_versions o
JOIN dw.waste_versions r
  ON r.council_code = o.council_code AND r.year = o.year
 AND r.release_id = o.release_id AND r.method = o.method
 AND r.measure = o.measure
WHERE o.measure = 'recycled_pct' AND o.version = 'original' AND r.version = 'revised';

-- Council sums by year, for checks against SEPA Scotland figures
CREATE VIEW dw.v_scotland_year AS
SELECT w.year,
       COUNT(*)                                    AS councils,
       SUM(w.generated_t)                          AS generated_t,
       SUM(w.recycled_t)                           AS recycled_t,
       ROUND(SUM(w.recycled_t) / NULLIF(SUM(w.generated_t),0) * 100, 2) AS recycling_rate_calc
FROM dw.fact_household_waste w
JOIN dw.dim_council c ON c.council_code = w.council_code AND c.is_council
GROUP BY w.year;
