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

-- O5: how far revisions and the 2022 method change move council figures.
-- Three comparisons, each a pair of values SEPA published for the same council-year:
--   R21  2021 original vs revised      (2022 data tables, Table 16)
--   M22  2022 old vs new method        (2022 data tables, Table 15; the new method counts
--                                       metals recovered from incinerator bottom ash as recycled)
--   R23  2023 original vs revised      (2024 release, 2023 revisions file)
-- rank 1 = highest recycling rate; rank_change > 0 = council moved up the table.
CREATE VIEW dw.v_o5_council AS
WITH cmp (comparison, year, release_id, version_before, method_before, version_after, method_after) AS (
    VALUES ('R21', 2021, 'SEPA_2023', 'original',        'n/a', 'revised',         'n/a'),
           ('M22', 2022, 'SEPA_2023', 'first_published', 'old', 'first_published', 'new'),
           ('R23', 2023, 'SEPA_2025', 'original',        'n/a', 'revised',         'n/a')
), v AS (
    SELECT k.comparison, k.year, w.council_code,
           MAX(w.value) FILTER (WHERE w.version = k.version_before AND w.method = k.method_before
                                  AND w.measure = 'recycled_pct') AS rate_before,
           MAX(w.value) FILTER (WHERE w.version = k.version_after  AND w.method = k.method_after
                                  AND w.measure = 'recycled_pct') AS rate_after,
           MAX(w.value) FILTER (WHERE w.version = k.version_before AND w.method = k.method_before
                                  AND w.measure = 'recycled_t')   AS recycled_t_before,
           MAX(w.value) FILTER (WHERE w.version = k.version_after  AND w.method = k.method_after
                                  AND w.measure = 'recycled_t')   AS recycled_t_after,
           MAX(w.value) FILTER (WHERE w.version = k.version_before AND w.method = k.method_before
                                  AND w.measure = 'generated_t')  AS generated_t_before,
           MAX(w.value) FILTER (WHERE w.version = k.version_after  AND w.method = k.method_after
                                  AND w.measure = 'generated_t')  AS generated_t_after
    FROM cmp k
    JOIN dw.waste_versions w ON w.year = k.year AND w.release_id = k.release_id
    JOIN dw.dim_council c    ON c.council_code = w.council_code AND c.is_council
    GROUP BY k.comparison, k.year, w.council_code
), r AS (
    SELECT v.*,
           RANK() OVER (PARTITION BY comparison ORDER BY rate_before DESC) AS rank_before,
           RANK() OVER (PARTITION BY comparison ORDER BY rate_after  DESC) AS rank_after
    FROM v
)
SELECT r.comparison,
       r.year,
       y.period_code,
       r.council_code,
       c.council_name,
       r.rate_before,
       r.rate_after,
       r.rate_after - r.rate_before                AS change_pp,
       r.rank_before,
       r.rank_after,
       r.rank_before - r.rank_after                AS rank_change,
       r.recycled_t_before,
       r.recycled_t_after,
       r.recycled_t_after - r.recycled_t_before    AS recycled_t_change,
       r.generated_t_before,
       r.generated_t_after,
       r.generated_t_after - r.generated_t_before  AS generated_t_change
FROM r
JOIN dw.dim_council c ON c.council_code = r.council_code
JOIN dw.dim_year y    ON y.year = r.year;

-- O5 summary: one row per comparison.
-- spearman_rho uses average ranks (ties shared), so it is Spearman's rho with tie correction.
CREATE VIEW dw.v_o5_summary AS
WITH a AS (
    SELECT o.*,
           (RANK() OVER (PARTITION BY comparison ORDER BY rate_before)
            + COUNT(*) OVER (PARTITION BY comparison) + 1
            - RANK() OVER (PARTITION BY comparison ORDER BY rate_before DESC)) / 2.0 AS avg_rank_before,
           (RANK() OVER (PARTITION BY comparison ORDER BY rate_after)
            + COUNT(*) OVER (PARTITION BY comparison) + 1
            - RANK() OVER (PARTITION BY comparison ORDER BY rate_after DESC)) / 2.0  AS avg_rank_after,
           ROW_NUMBER() OVER (PARTITION BY comparison
                              ORDER BY ABS(change_pp) DESC, council_code)              AS abs_order
    FROM dw.v_o5_council o
), nat AS (
    SELECT k.comparison,
           MAX(w.value) FILTER (WHERE w.version = k.vb AND w.method = k.mb
                                  AND w.measure = 'recycled_pct') AS scotland_rate_before,
           MAX(w.value) FILTER (WHERE w.version = k.va AND w.method = k.ma
                                  AND w.measure = 'recycled_pct') AS scotland_rate_after,
           -- from tonnes: the 2023 file gives Scotland's rate to 1 dp only.
           -- Table 15 has no old-method generated tonnes; the method does not change generated.
           MAX(w.value) FILTER (WHERE w.version = k.vb AND w.method = k.mb AND w.measure = 'recycled_t')
             / COALESCE(MAX(w.value) FILTER (WHERE w.version = k.vb AND w.method = k.mb AND w.measure = 'generated_t'),
                        MAX(w.value) FILTER (WHERE w.version = k.va AND w.method = k.ma AND w.measure = 'generated_t'))
             * 100 AS scotland_rate_calc_before,
           MAX(w.value) FILTER (WHERE w.version = k.va AND w.method = k.ma AND w.measure = 'recycled_t')
             / MAX(w.value) FILTER (WHERE w.version = k.va AND w.method = k.ma AND w.measure = 'generated_t')
             * 100 AS scotland_rate_calc_after
    FROM (VALUES ('R21', 2021, 'SEPA_2023', 'original',        'n/a', 'revised',         'n/a'),
                 ('M22', 2022, 'SEPA_2023', 'first_published', 'old', 'first_published', 'new'),
                 ('R23', 2023, 'SEPA_2025', 'original',        'n/a', 'revised',         'n/a'))
         AS k (comparison, year, release_id, vb, mb, va, ma)
    JOIN dw.waste_versions w ON w.year = k.year AND w.release_id = k.release_id
                            AND w.council_code = 'S92000003'
    GROUP BY k.comparison
)
SELECT a.comparison,
       MIN(a.year)                                                    AS year,
       MIN(a.period_code)                                             AS period_code,
       COUNT(*)                                                       AS councils,
       MAX(n.scotland_rate_before)                                    AS scotland_rate_before,
       MAX(n.scotland_rate_after)                                     AS scotland_rate_after,
       MAX(n.scotland_rate_after) - MAX(n.scotland_rate_before)       AS scotland_change_pp,
       MAX(n.scotland_rate_calc_before)                               AS scotland_rate_calc_before,
       MAX(n.scotland_rate_calc_after)                                AS scotland_rate_calc_after,
       MAX(n.scotland_rate_calc_after) - MAX(n.scotland_rate_calc_before) AS scotland_change_calc_pp,
       AVG(a.change_pp)                                               AS mean_change_pp,
       AVG(ABS(a.change_pp))                                          AS mean_abs_change_pp,
       PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY ABS(a.change_pp))  AS median_abs_change_pp,
       MAX(ABS(a.change_pp))                                          AS max_abs_change_pp,
       MAX(a.council_name) FILTER (WHERE a.abs_order = 1)             AS max_change_council,
       COUNT(*) FILTER (WHERE a.change_pp > 0.005)                    AS councils_up,
       COUNT(*) FILTER (WHERE a.change_pp < -0.005)                   AS councils_down,
       COUNT(*) FILTER (WHERE ABS(a.change_pp) > 0.5)                 AS councils_over_half_pp,
       COUNT(*) FILTER (WHERE ABS(a.change_pp) > 1)                   AS councils_over_1pp,
       COUNT(*) FILTER (WHERE a.rank_change <> 0)                     AS councils_rank_changed,
       MAX(ABS(a.rank_change))                                        AS max_abs_rank_change,
       CORR(a.avg_rank_before, a.avg_rank_after)                      AS spearman_rho
FROM a
JOIN nat n ON n.comparison = a.comparison
GROUP BY a.comparison;
