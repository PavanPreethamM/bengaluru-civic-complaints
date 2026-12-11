-- Business questions answered on the cleaned BBMP grievance table `f`
-- (data/processed/grievances.parquet, 1.3M complaints, Feb 2020 - 6 Dec 2026).
-- Run all of them with:  python src/run_analysis.py
-- Each block starts with a "name" comment line holding its title, followed by one query.

-- name: 1. Headline KPIs
SELECT
  count(*)                                                                  AS complaints,
  sum((status_group = 'Open')::INT)                                         AS open_backlog,
  sum((status_group = 'Open' AND open_age_days > 90)::INT)                  AS open_over_90_days,
  round(100 * avg((status_group = 'Closed')::INT), 1)                       AS closed_pct,
  round(100 * avg(generic_closure::INT) FILTER (WHERE status_group = 'Closed'), 1) AS no_evidence_closure_pct,
  count(rating)                                                             AS rated,
  round(100 * avg((rating = 1)::INT) FILTER (WHERE rating IS NOT NULL), 1)  AS one_star_pct,
  round(avg(rating), 2)                                                     AS avg_rating
FROM f;

-- name: 2. Demand growth by year
SELECT year(filed_at) AS year, count(*) AS complaints,
       round(100.0 * count(*) / lag(count(*)) OVER (ORDER BY year(filed_at)) - 100, 1) AS yoy_growth_pct
FROM f GROUP BY 1 ORDER BY 1;

-- name: 3. Which services generate the most complaints and the most unhappy citizens
SELECT category, count(*) AS complaints,
       round(100.0 * count(*) / sum(count(*)) OVER (), 1)                        AS share_pct,
       count(rating)                                                             AS rated,
       round(100 * avg((rating = 1)::INT) FILTER (WHERE rating IS NOT NULL), 1)  AS one_star_pct,
       round(100 * avg((status_group = 'Open')::INT), 1)                         AS still_open_pct
FROM f GROUP BY 1 HAVING count(*) >= 5000 ORDER BY complaints DESC;

-- name: 4. Where the open backlog sits (sub-category) and how old it is
SELECT category, sub_category, count(*) AS complaints,
       sum((status_group = 'Open')::INT)                       AS open_n,
       round(100 * avg((status_group = 'Open')::INT), 1)       AS open_pct,
       round(median(open_age_days))                            AS median_open_age_days
FROM f GROUP BY 1, 2 ORDER BY open_n DESC LIMIT 12;

-- name: 5. Age of the open backlog
SELECT CASE WHEN open_age_days <= 7   THEN '1. 0-7 days'
            WHEN open_age_days <= 30  THEN '2. 8-30 days'
            WHEN open_age_days <= 90  THEN '3. 31-90 days'
            WHEN open_age_days <= 365 THEN '4. 91-365 days'
            ELSE '5. over 1 year' END AS age_bucket,
       count(*) AS open_complaints,
       round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS share_pct
FROM f WHERE status_group = 'Open' GROUP BY 1 ORDER BY 1;

-- name: 6. Closed, but with no evidence of work ("Attended", "Clear", "."): by service
SELECT category, count(*) AS closed,
       round(100 * avg(generic_closure::INT), 1) AS no_evidence_pct
FROM f WHERE status_group = 'Closed'
GROUP BY 1 HAVING count(*) >= 5000 ORDER BY no_evidence_pct DESC;

-- name: 7. Do no-evidence closures get worse ratings?
SELECT CASE WHEN generic_closure THEN 'No-evidence remark' ELSE 'Specific remark' END AS closure_remark,
       count(rating) AS rated, round(avg(rating), 2) AS avg_rating,
       round(100 * avg((rating = 1)::INT), 1) AS one_star_pct
FROM f WHERE status_group = 'Closed' AND rating IS NOT NULL GROUP BY 1;

-- name: 8. Monsoon effect: potholes and tree falls by month (2020-2025 full years)
SELECT month(filed_at) AS month_no, strftime(min(filed_at), '%b') AS month,
       count(*) FILTER (WHERE sub_category = 'potholes')                 AS potholes,
       count(*) FILTER (WHERE category = 'Trees (Forest Dept)')          AS tree_complaints,
       count(*) FILTER (WHERE category = 'Storm Water Drain')            AS storm_drain
FROM f WHERE year(filed_at) BETWEEN 2020 AND 2025 GROUP BY 1 ORDER BY 1;

-- name: 9. Channel performance
SELECT channel, count(*) AS complaints,
       round(100 * avg((status_group = 'Dismissed')::INT), 1)                    AS dismissed_pct,
       count(rating)                                                             AS rated,
       round(100 * avg((rating = 1)::INT) FILTER (WHERE rating IS NOT NULL), 1)  AS one_star_pct
FROM f GROUP BY 1 HAVING count(*) >= 10000 ORDER BY complaints DESC;

-- name: 10. Ward priority list (last 12 months, wards with 300+ complaints)
-- Score = 60% open backlog size + 40% open rate (percentile ranks, 0-100).
-- Last 12 months only, because ward boundaries and names changed in 2026.
WITH cur AS (
  SELECT zone, ward, count(*) AS complaints, sum((status_group = 'Open')::INT) AS open_n,
         avg((status_group = 'Open')::INT) AS open_rate
  FROM f WHERE filed_at >= TIMESTAMP '2025-12-07' AND ward NOT IN ('NON Ward', 'Unknown')
  GROUP BY 1, 2 HAVING count(*) >= 300)
SELECT zone, ward, complaints, open_n, round(100 * open_rate, 1) AS open_pct,
       round(100 * (0.6 * percent_rank() OVER (ORDER BY open_n)
                  + 0.4 * percent_rank() OVER (ORDER BY open_rate)), 0) AS priority_score
FROM cur
ORDER BY priority_score DESC LIMIT 15;

-- name: 11. Complaints that nobody owns (no ward mapping)
SELECT ward, count(*) AS complaints, sum((status_group = 'Open')::INT) AS open_n,
       round(100 * avg((status_group = 'Open')::INT), 1) AS open_pct
FROM f WHERE ward IN ('NON Ward', 'Unknown') GROUP BY 1;

-- name: 12. Workload by staff role (last 12 months)
SELECT staff_role, count(*) AS complaints, sum((status_group = 'Open')::INT) AS open_n,
       round(100 * avg((status_group = 'Open')::INT), 1) AS open_pct
FROM f WHERE filed_at >= TIMESTAMP '2025-12-07'
GROUP BY 1 ORDER BY complaints DESC LIMIT 10;
