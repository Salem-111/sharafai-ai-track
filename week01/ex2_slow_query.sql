-- Exercise 2 — SQL optimization
-- Tables:
--   customers(id INT PRIMARY KEY, name VARCHAR(100), city VARCHAR(50))
--   orders(id INT PRIMARY KEY, customer_id INT, total DECIMAL(10,2), created_at DATETIME)
-- orders has ~5,000,000 rows. This query is slow:

SELECT *
FROM orders
WHERE YEAR(created_at) = 2025
  AND customer_id IN (SELECT id FROM customers WHERE city = 'Damascus')
ORDER BY total DESC;

-- Goal: a faster query + the indexes it needs + a short explanation of why it is faster.

# ========================== The answer ==========================
-- 1. faster query:
SELECT o.id, o.customer_id, o.total, o.created_at
FROM orders AS o
JOIN customers AS c ON c.id = o.customer_id
WHERE c.city = 'Damascus'
  AND o.created_at >= '2025-01-01'
  AND o.created_at <  '2026-01-01'
ORDER BY o.total DESC;

-- 2. The indexes it needs:
CREATE INDEX idx_customers_city
    ON customers (city);

CREATE INDEX idx_orders_customer_date_total
    ON orders (customer_id, created_at, total)
    ALGORITHM = INPLACE LOCK = NONE;

--3. short explanation of why it is faster:
  -- I. Date range instead of YEAR(): Applying a function to a column prevents a range seek on a regular index, whereas >= and < allow it.
  -- II. Explicit columns with a covering index: MySQL can read all the required data from the index alone, without looking up the table rows.
  -- III. JOIN with appropriate indexes: MySQL can start with the customers in Damascus and then fetch only their orders, instead of scanning all 5 million. MySQL 8 may automatically convert the IN subquery into a join, so the main performance gain comes from the indexes rather than from rewriting the query alone.
