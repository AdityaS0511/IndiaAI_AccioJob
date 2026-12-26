-- Raw -> clean. Order of steps matters: fix time and city first, then de-duplicate.
CREATE TABLE std AS
SELECT * EXCLUDE (city, created_at),
  CASE lower(trim(city))
    WHEN 'bombay' THEN 'Mumbai' WHEN 'mumbai' THEN 'Mumbai'
    WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru' WHEN 'bengaluru' THEN 'Bengaluru'
    WHEN 'gurgaon' THEN 'Gurugram' WHEN 'gurugram' THEN 'Gurugram'
    WHEN 'hyd' THEN 'Hyderabad' WHEN 'hyderabad' THEN 'Hyderabad' END AS city,
  -- legacy_pos stamps UTC (suffix Z); app stamps IST
  CAST(replace(replace(created_at,'T',' '),'Z','') AS TIMESTAMP)
    + CASE WHEN created_at LIKE '%Z' THEN INTERVAL '330 minutes' ELSE INTERVAL '0 minutes' END AS ts
FROM raw;

CREATE TABLE dedup AS
SELECT * FROM std
QUALIFY row_number() OVER (PARTITION BY order_id, status ORDER BY source_system) = 1;

CREATE TABLE valid AS SELECT * FROM dedup WHERE NOT is_test;

-- One row per delivered order. Refunds (order_id || '-R') are attached to the original order.
CREATE TABLE base AS
SELECT o.order_id, o.customer_id, o.store_id, o.city, o.ts, o.gmv, o.discount, o.delivery_fee,
       o.promised_minutes, o.delivered_minutes, o.promo_code,
       coalesce(-r.gmv, 0) AS refund
FROM valid o
LEFT JOIN valid r ON r.status = 'REFUNDED' AND r.order_id = o.order_id || '-R'
WHERE o.status = 'DELIVERED';

-- Night store cost: every night-enabled store, every night since launch, even with no orders
CREATE TABLE store_night AS
SELECT s.store_id, s.city, CAST(d.d AS DATE) AS night_date, count(b.order_id) AS n
FROM stores s
CROSS JOIN range(TIMESTAMP '2026-09-28', TIMESTAMP '2026-11-23', INTERVAL '1 day') d(d)
LEFT JOIN base b ON b.store_id = s.store_id AND CAST(b.ts AS DATE) = CAST(d.d AS DATE) AND hour(b.ts) < 4
WHERE s.night_enabled
GROUP BY ALL;

CREATE TABLE orders_clean AS
SELECT b.*,
  hour(b.ts) AS hr,
  hour(b.ts) < 4 AS night,
  b.ts >= TIMESTAMP '2026-09-28' AS since_launch,
  CAST(floor(date_diff('day', DATE '2026-08-03', CAST(b.ts AS DATE)) / 7) AS INT) + 1 AS week,
  e.experiment_group AS grp,
  b.delivered_minutes <= b.promised_minutes AS on_time,
  0.22 * (b.gmv - b.discount) + b.delivery_fee AS net_revenue,
  c.rider_cost_per_order AS rider_cost,
  7.0 AS packaging_cost,
  coalesce(2300.0 / sn.n, 0) AS store_cost
FROM base b
JOIN rider_cost c ON c.hour = hour(b.ts)
LEFT JOIN experiment e USING (customer_id)
LEFT JOIN store_night sn ON hour(b.ts) < 4 AND sn.store_id = b.store_id AND sn.night_date = CAST(b.ts AS DATE);

ALTER TABLE orders_clean ADD COLUMN margin DOUBLE;
UPDATE orders_clean SET margin = net_revenue - rider_cost - packaging_cost - store_cost;
