-- Q1: Delivered orders after cleaning (16 weeks)
SELECT count(*) AS delivered_orders FROM orders_clean;
-- Q2: Net GMV (GMV - refunds) by city since launch, ranked
SELECT city, round(sum(gmv - refund), 2) AS net_gmv FROM orders_clean WHERE since_launch GROUP BY city ORDER BY net_gmv DESC;
-- Q3: Night share of orders since launch (%)
SELECT round(100.0 * avg(night::INT), 2) AS night_share_pct FROM orders_clean WHERE since_launch;
-- Q4: AOV (GMV), night vs day, since launch
SELECT CASE WHEN night THEN 'night' ELSE 'day' END AS period, round(avg(gmv), 2) AS aov FROM orders_clean WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
-- Q5: On-time %, night vs day, since launch
SELECT CASE WHEN night THEN 'night' ELSE 'day' END AS period, round(100.0 * avg(on_time::INT), 2) AS on_time_pct FROM orders_clean WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
-- Q6: Contribution margin per order, night vs day, since launch (empty store-nights included)
SELECT period, round((m - empty_cost) / n, 2) AS cm_per_order FROM (
  SELECT CASE WHEN night THEN 'night' ELSE 'day' END AS period, sum(margin) AS m, count(*) AS n,
         CASE WHEN bool_and(night) THEN (SELECT 2300.0 * count(*) FROM store_night WHERE n = 0) ELSE 0 END AS empty_cost
  FROM orders_clean WHERE since_launch GROUP BY 1) ORDER BY 1 DESC;
-- Q7: City with the most negative margin per night order
WITH o AS (SELECT city, sum(margin) AS m, count(*) AS n FROM orders_clean WHERE since_launch AND night GROUP BY city),
     z AS (SELECT city, 2300.0 * count(*) FILTER (WHERE n = 0) AS empty_cost FROM store_night GROUP BY city)
SELECT city, round((m - empty_cost) / n, 2) AS night_cm_per_order FROM o JOIN z USING (city) ORDER BY 2;
-- Q8: Night repeat rate (% of night customers with 2+ night orders)
SELECT round(100.0 * avg((n >= 2)::INT), 2) AS night_repeat_pct FROM (SELECT customer_id, count(*) AS n FROM orders_clean WHERE since_launch AND night GROUP BY customer_id);
-- Q9: Refund rate (% of GMV), night vs day, since launch
SELECT CASE WHEN night THEN 'night' ELSE 'day' END AS period, round(100.0 * sum(refund) / sum(gmv), 3) AS refund_rate_pct FROM orders_clean WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
-- Q10: Duplicate order rows removed
SELECT (SELECT count(*) FROM std) - (SELECT count(*) FROM dedup) AS duplicates_removed;
-- Q11: Raw rows with UTC timestamps
SELECT count(*) AS utc_rows FROM raw WHERE created_at LIKE '%Z';
-- Q12: Experiment, night orders per assigned user since launch, and % lift
WITH a AS (SELECT experiment_group AS grp, count(*) AS users FROM experiment GROUP BY 1),
     n AS (SELECT grp, count(*) AS orders FROM orders_clean WHERE since_launch AND night GROUP BY 1),
     x AS (SELECT grp, orders * 1.0 / users AS per_user FROM a JOIN n USING (grp))
SELECT round(max(per_user) FILTER (WHERE grp='free_delivery'), 4) AS free_delivery,
       round(max(per_user) FILTER (WHERE grp='control'), 4) AS control,
       round(100 * (max(per_user) FILTER (WHERE grp='free_delivery') / max(per_user) FILTER (WHERE grp='control') - 1), 2) AS lift_pct
FROM x;
