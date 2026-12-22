-- Banking Transaction Intelligence - Simple Investigation Queries (Q01 - Q15)
-- Compatible with MySQL 8.0+ (uses month_year instead of reserved word year_month)
USE Banking_Transaction_System;

-- Q01: Total transactions by each account
SELECT
    a.account_id,
    a.account_type,
    a.account_status,
    COUNT(t.transaction_id) AS total_transactions,
    ROUND(COALESCE(SUM(t.transaction_amount), 0), 2) AS total_amount
FROM Accounts a
LEFT JOIN Transactions t ON a.account_id = t.account_id
GROUP BY a.account_id, a.account_type, a.account_status
ORDER BY total_transactions DESC;

-- Q02: Top 10 accounts by transaction count
SELECT
    a.account_id,
    c.customer_name,
    a.branch_name,
    COUNT(t.transaction_id) AS txn_count,
    ROUND(SUM(t.transaction_amount), 2) AS total_volume
FROM Accounts a
JOIN Customers c ON a.customer_id = c.customer_id
JOIN Transactions t ON a.account_id = t.account_id
GROUP BY a.account_id, c.customer_name, a.branch_name
ORDER BY txn_count DESC, total_volume DESC
LIMIT 10;

-- Q03: Total debit amount for each customer
SELECT
    c.customer_id,
    c.customer_name,
    COUNT(t.transaction_id) AS debit_count,
    ROUND(SUM(t.transaction_amount), 2) AS total_debit
FROM Customers c
JOIN Accounts a ON c.customer_id = a.customer_id
JOIN Transactions t ON a.account_id = t.account_id
WHERE t.transaction_type = 'Debit'
GROUP BY c.customer_id, c.customer_name
ORDER BY total_debit DESC;

-- Q04: Total credit amount for each customer
SELECT
    c.customer_id,
    c.customer_name,
    COUNT(t.transaction_id) AS credit_count,
    ROUND(SUM(t.transaction_amount), 2) AS total_credit
FROM Customers c
JOIN Accounts a ON c.customer_id = a.customer_id
JOIN Transactions t ON a.account_id = t.account_id
WHERE t.transaction_type = 'Credit'
GROUP BY c.customer_id, c.customer_name
ORDER BY total_credit DESC;

-- Q05: Transaction activity by payment mode
SELECT
    transaction_mode,
    COUNT(*) AS txn_count,
    ROUND(SUM(transaction_amount), 2) AS total_amount,
    ROUND(AVG(transaction_amount), 2) AS avg_amount,
    SUM(transaction_status = 'Failed') AS failed_count
FROM Transactions
GROUP BY transaction_mode
ORDER BY txn_count DESC;

-- Q06: Branch-wise transaction activity (LEFT JOIN keeps legacy branches)
SELECT
    COALESCE(b.branch_name, CONCAT('Unmatched: ', a.branch_name)) AS branch_name,
    COALESCE(b.city, 'Unknown') AS city,
    COUNT(DISTINCT a.account_id) AS account_count,
    COUNT(t.transaction_id) AS txn_count,
    ROUND(COALESCE(SUM(t.transaction_amount), 0), 2) AS total_volume
FROM Accounts a
LEFT JOIN Branches b ON a.branch_name = b.branch_name
LEFT JOIN Transactions t ON a.account_id = t.account_id
GROUP BY
    COALESCE(b.branch_name, CONCAT('Unmatched: ', a.branch_name)),
    COALESCE(b.city, 'Unknown')
ORDER BY txn_count DESC;

-- Q07: Failed transactions by account
SELECT
    t.account_id,
    c.customer_name,
    COUNT(*) AS failed_count,
    ROUND(SUM(t.transaction_amount), 2) AS failed_amount
FROM Transactions t
JOIN Accounts a ON t.account_id = a.account_id
JOIN Customers c ON a.customer_id = c.customer_id
WHERE t.transaction_status = 'Failed'
GROUP BY t.account_id, c.customer_name
ORDER BY failed_count DESC;

-- Q08: Accounts with unusually high daily debit amounts (> 100,000)
SELECT
    account_id,
    transaction_date,
    COUNT(*) AS debit_count,
    ROUND(SUM(transaction_amount), 2) AS daily_debit_total
FROM Transactions
WHERE transaction_type = 'Debit'
GROUP BY account_id, transaction_date
HAVING SUM(transaction_amount) > 100000
ORDER BY daily_debit_total DESC;

-- Q09: Accounts without any transactions
SELECT
    a.account_id,
    c.customer_name,
    a.account_type,
    a.account_status
FROM Accounts a
JOIN Customers c ON a.customer_id = c.customer_id
LEFT JOIN Transactions t ON a.account_id = t.account_id
WHERE t.transaction_id IS NULL;

-- Q10: Daily transaction trends
SELECT
    transaction_date,
    COUNT(*) AS txn_count,
    ROUND(SUM(transaction_amount), 2) AS total_amount,
    SUM(transaction_status = 'Failed') AS failed_count
FROM Transactions
GROUP BY transaction_date
ORDER BY transaction_date;

-- Q11: Monthly transaction trends
SELECT
    DATE_FORMAT(transaction_date, '%Y-%m') AS month_year,
    COUNT(*) AS txn_count,
    ROUND(SUM(CASE WHEN transaction_type = 'Debit' THEN transaction_amount ELSE 0 END), 2) AS debit_amount,
    ROUND(SUM(CASE WHEN transaction_type = 'Credit' THEN transaction_amount ELSE 0 END), 2) AS credit_amount,
    SUM(transaction_status = 'Failed') AS failed_count
FROM Transactions
GROUP BY month_year
ORDER BY month_year;

-- Q12: Customers with highest transaction activity (Top 20)
SELECT
    c.customer_id,
    c.customer_name,
    c.city,
    COUNT(t.transaction_id) AS txn_count,
    ROUND(SUM(t.transaction_amount), 2) AS total_volume
FROM Customers c
JOIN Accounts a ON c.customer_id = a.customer_id
JOIN Transactions t ON a.account_id = t.account_id
GROUP BY c.customer_id, c.customer_name, c.city
ORDER BY txn_count DESC, total_volume DESC
LIMIT 20;

-- Q13: Transactions performed in different locations (>= 3 cities)
SELECT
    t.account_id,
    c.city AS home_city,
    COUNT(DISTINCT t.transaction_location) AS distinct_locations,
    GROUP_CONCAT(DISTINCT t.transaction_location ORDER BY t.transaction_location SEPARATOR ', ') AS cities
FROM Transactions t
JOIN Accounts a ON t.account_id = a.account_id
JOIN Customers c ON a.customer_id = c.customer_id
GROUP BY t.account_id, c.city
HAVING COUNT(DISTINCT t.transaction_location) >= 3
ORDER BY distinct_locations DESC;

-- Q14: Accounts with repeated failed transactions (>= 3 failed)
SELECT
    t.account_id,
    c.customer_name,
    COUNT(*) AS failed_attempts,
    ROUND(SUM(t.transaction_amount), 2) AS failed_amount
FROM Transactions t
JOIN Accounts a ON t.account_id = a.account_id
JOIN Customers c ON a.customer_id = c.customer_id
WHERE t.transaction_status = 'Failed'
GROUP BY t.account_id, c.customer_name
HAVING COUNT(*) >= 3
ORDER BY failed_attempts DESC;

-- Q15: Accounts with increased transaction count vs previous month (window function)
WITH monthly_acc AS (
    SELECT
        account_id,
        DATE_FORMAT(transaction_date, '%Y-%m') AS month_year,
        COUNT(*) AS txn_count
    FROM Transactions
    GROUP BY account_id, month_year
)
SELECT
    account_id,
    month_year,
    prev_count,
    txn_count,
    (txn_count - prev_count) AS count_increase
FROM (
    SELECT
        account_id,
        month_year,
        txn_count,
        LAG(txn_count) OVER (PARTITION BY account_id ORDER BY month_year) AS prev_count
    FROM monthly_acc
) t
WHERE prev_count IS NOT NULL
  AND txn_count > prev_count
ORDER BY count_increase DESC;
