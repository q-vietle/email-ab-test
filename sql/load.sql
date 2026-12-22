-- One row per customer. The file has no customer ID, so the row number is the ID.
CREATE OR REPLACE TABLE customers AS
SELECT row_number() OVER () AS customer_id,
       segment AS arm, recency, history, history_segment,
       mens = 1 AS bought_mens, womens = 1 AS bought_womens,
       CASE WHEN mens = 1 AND womens = 1 THEN 'both' WHEN mens = 1 THEN 'mens only'
            WHEN womens = 1 THEN 'womens only' ELSE 'neither' END AS past_category,
       replace(zip_code, 'Surburban', 'Suburban') AS area, newbie = 1 AS new_customer, channel,
       visit, conversion, spend
FROM read_csv(getvariable('path'), header = true);

-- Each query must return zero rows.
CREATE OR REPLACE TABLE problems AS
SELECT 'order without a visit' AS rule, customer_id FROM customers WHERE conversion = 1 AND visit = 0
UNION ALL SELECT 'spend without an order', customer_id FROM customers WHERE spend > 0 AND conversion = 0
UNION ALL SELECT 'order without spend', customer_id FROM customers WHERE conversion = 1 AND spend <= 0
UNION ALL SELECT 'no past purchase category', customer_id FROM customers WHERE past_category = 'neither'
UNION ALL SELECT 'missing value', customer_id FROM customers
  WHERE arm IS NULL OR recency IS NULL OR history IS NULL OR channel IS NULL OR area IS NULL OR visit IS NULL OR spend IS NULL;
