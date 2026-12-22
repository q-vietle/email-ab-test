-- The funnel keeps every assigned customer in the denominator.
SELECT arm, count(*) AS customers, sum(visit) AS visited, sum(conversion) AS ordered, sum(spend) AS revenue,
       avg(visit) AS visit_rate, avg(conversion) AS order_rate, avg(spend) AS revenue_per_customer,
       sum(conversion) / sum(visit) AS orders_per_visit, sum(spend) / sum(conversion) AS revenue_per_order
FROM customers GROUP BY arm ORDER BY arm;
