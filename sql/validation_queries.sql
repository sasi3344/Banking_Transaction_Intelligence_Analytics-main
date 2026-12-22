-- Banking Transaction Intelligence - Simple Validation Queries
USE Banking_Transaction_System;

-- 1. Row counts in every table
SELECT 'Branches' AS table_name, COUNT(*) AS row_count FROM Branches
UNION ALL SELECT 'Customers', COUNT(*) FROM Customers
UNION ALL SELECT 'Accounts', COUNT(*) FROM Accounts
UNION ALL SELECT 'Transactions', COUNT(*) FROM Transactions
UNION ALL SELECT 'City_Coordinates', COUNT(*) FROM City_Coordinates;

-- 2. Duplicate transaction check (expect 0 rows)
SELECT transaction_id, COUNT(*) AS cnt
FROM Transactions
GROUP BY transaction_id
HAVING COUNT(*) > 1;

-- 3. Orphan foreign key check (expect 0)
SELECT COUNT(*) AS orphan_accounts
FROM Accounts a
LEFT JOIN Customers c ON a.customer_id = c.customer_id
WHERE c.customer_id IS NULL;

SELECT COUNT(*) AS orphan_transactions
FROM Transactions t
LEFT JOIN Accounts a ON t.account_id = a.account_id
WHERE a.account_id IS NULL;

-- 4. Legacy / unmatched branch labels (informational)
SELECT a.branch_name, COUNT(*) AS account_count
FROM Accounts a
LEFT JOIN Branches b ON a.branch_name = b.branch_name
WHERE b.branch_name IS NULL
GROUP BY a.branch_name;

-- 5. Invalid transaction values check (expect 0 rows)
SELECT *
FROM Transactions
WHERE transaction_amount <= 0
   OR transaction_type NOT IN ('Credit', 'Debit')
   OR transaction_mode NOT IN ('UPI', 'ATM', 'NEFT', 'IMPS', 'Card')
   OR transaction_status NOT IN ('Success', 'Failed', 'Pending');

-- 6. Audit flags summary
SELECT
    SUM(is_refund_reversal) AS refund_reversals,
    SUM(is_inactive_or_blocked_account) AS inactive_blocked_txns,
    SUM(data_quality_status = 'Incomplete') AS incomplete_txns
FROM Transactions;

-- 7. Dashboard reconciliation totals
SELECT
    COUNT(*) AS total_txns,
    ROUND(SUM(CASE WHEN transaction_type = 'Debit' THEN transaction_amount ELSE 0 END), 2) AS total_debit,
    ROUND(SUM(CASE WHEN transaction_type = 'Credit' THEN transaction_amount ELSE 0 END), 2) AS total_credit,
    SUM(transaction_status = 'Failed') AS failed_txns,
    SUM(transaction_status = 'Pending') AS pending_txns,
    MIN(transaction_date) AS min_date,
    MAX(transaction_date) AS max_date
FROM Transactions;
