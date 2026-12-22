-- Group size, orders and lift over the no-email group, for each customer trait, trait value and arm.
-- UNPIVOT turns the yes/no traits into rows, so a customer is counted once under every trait.
WITH flags AS (
  SELECT arm, visit, conversion, spend,
         new_customer                           AS "new customer",
         bought_mens                            AS "bought men's items",
         bought_womens                          AS "bought women's items",
         recency <= 6                           AS "bought in the last six months",
         history > median(history) OVER ()      AS "spent more than the median",
         area = 'Urban'                         AS "urban",
         area = 'Suburban'                      AS "suburban",
         area = 'Rural'                         AS "rural",
         channel = 'Web'                        AS "web only",
         channel = 'Phone'                      AS "phone only",
         channel = 'Multichannel'               AS "web and phone"
  FROM customers
), long AS (
  UNPIVOT flags ON COLUMNS(* EXCLUDE (arm, visit, conversion, spend)) INTO NAME trait VALUE has_trait
), counts AS (
  SELECT trait, has_trait, arm, count(*) AS customers, sum(visit)::INTEGER AS visited,
         sum(conversion)::INTEGER AS ordered, sum(spend) AS revenue, sum(conversion) / count(*) AS order_rate
  FROM long GROUP BY trait, has_trait, arm
)
SELECT *, customers / sum(customers) OVER side AS share_of_side,
       order_rate - max(order_rate) FILTER (WHERE arm = 'No E-Mail') OVER side AS lift
FROM counts
WINDOW side AS (PARTITION BY trait, has_trait)
ORDER BY trait, has_trait, arm;
