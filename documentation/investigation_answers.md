# Investigation Questions & Technical Answers

This document provides concise, engineering-grade answers to all ten Banking Transaction Intelligence investigation questions.

---

## 1. How can duplicate transactions be identified without deleting legitimate transactions?

- **Use composite identity & payload comparison**, not just amount/date matching (two legitimate ₹500 coffees at the same merchant 2 minutes apart are NOT duplicates).
- **Stage 1 — Exact Duplicate Key Detection:** Flag repeated `transaction_id` values with identical `(account_id, transaction_date, transaction_time, transaction_amount, transaction_mode, merchant_name)`.
  ```sql
  SELECT transaction_id, COUNT(*) AS cnt,
         COUNT(DISTINCT CONCAT_WS('|', account_id, transaction_amount, transaction_status)) AS payload_variants
  FROM Transactions_Staging
  GROUP BY transaction_id
  HAVING COUNT(*) > 1;
  ```
- **Stage 2 — Quarantine Instead of Deleting:** Keep the canonical first occurrence in production (`cleaned_transactions.csv` / `Transactions`) and move repeated rows into `reports/quarantined_records.csv` tagged as:
  - `Duplicate transaction_id (exact duplicate row)` — safe replay duplicate.
  - `Duplicate transaction_id (conflicting payload - manual review)` — requires upstream core-banking reconciliation before discarding!
- **Stage 3 — Prevent Re-ingestion:** Enforce `PRIMARY KEY (transaction_id)` in MySQL and use idempotent `INSERT ... ON DUPLICATE KEY UPDATE` (or merge) in ETL.

---

## 2. How can refunds or reversals be distinguished from invalid negative transactions?

Never blindly drop all rows with `transaction_amount < 0`. Evaluate each negative record using corroborating evidence (implemented in `python/data_cleaning.py` → `negative_amount_review.csv`):

1. **Merchant / Narrative Keywords:** Keywords such as `refund`, `reversal`, `chargeback`, `cashback`, `dispute credit`, `returned`.
2. **Transaction Type Check:** Legitimate refunds/reversals normally post as `Credit` (or explicitly labeled reversal), not corrupt `Debit` terminal reads.
3. **Prior Debit Matching:** Match `ABS(negative_amount)` against an earlier positive `Debit` on the **same `account_id`** within a 0–30 day window.
4. **Handling Decision:**
   - **Refund/Reversal:** Preserve original signed value in `original_amount`, set `is_refund_reversal = TRUE`, normalize `transaction_amount = ABS(amount)` as `Credit` so database `CHECK (transaction_amount > 0)` remains valid while analytics stay transparent.
   - **Unexplained Negative:** Quarantine as `Invalid Negative` for upstream POS/ATM investigation.

---

## 3. How can SQL window functions identify multiple transactions within a short interval?

Use `LAG()` (or `LEAD()`) partitioned by `account_id` and ordered chronologically by `(transaction_date, transaction_time, transaction_id)` to fetch the immediately preceding timestamp without expensive self-joins:

```sql
WITH sequenced AS (
    SELECT
        transaction_id,
        account_id,
        transaction_amount,
        TIMESTAMP(transaction_date, transaction_time) AS txn_dt,
        LAG(TIMESTAMP(transaction_date, transaction_time))
            OVER (PARTITION BY account_id ORDER BY transaction_date, transaction_time, transaction_id) AS prev_dt
    FROM Transactions
)
SELECT *, TIMESTAMPDIFF(SECOND, prev_dt, txn_dt) / 60.0 AS gap_minutes
FROM sequenced
WHERE prev_dt IS NOT NULL
  AND TIMESTAMPDIFF(SECOND, prev_dt, txn_dt) <= 600;  -- 10-minute window
```

This runs in $O(N \log N)$ per partition using the composite index `idx_txn_account_dt (account_id, transaction_date, transaction_time)`.

---

## 4. How can the average transaction amount be calculated for each account?

- **Aggregate level (one row per account):**
  ```sql
  SELECT account_id,
         COUNT(*) AS txn_count,
         ROUND(AVG(transaction_amount), 2) AS avg_txn_amount,
         ROUND(AVG(CASE WHEN transaction_type = 'Debit' THEN transaction_amount END), 2) AS avg_debit_amount
  FROM Transactions
  GROUP BY account_id;
  ```
- **Row-level baseline WITHOUT self-contamination (preferred for anomaly detection R07):**
  ```sql
  AVG(transaction_amount) OVER (
      PARTITION BY account_id
      ORDER BY transaction_date, transaction_time, transaction_id
      ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
  ) AS prior_debit_avg
  ```
  Using `1 PRECEDING` excludes the current transaction (and future rows), preventing a massive fraudulent spike from inflating its own baseline!

---

## 5. How can historical transaction patterns identify unusual behaviour?

- Establish each account's **normal behavioural profile** across key dimensions:
  - Monetary magnitude (prior mean, median, standard deviation, max debit).
  - Velocity & cadence (transactions per hour/day).
  - Geography (home city vs usual merchant cities).
  - Channel mix (UPI/Card/NEFT/IMPS/ATM preferences).
  - Failure rate (normal vs burst failures).
- Flag **deviations relative to the account's own history** (personalized thresholding), not only static global thresholds. For example, a ₹50,000 NEFT is normal for a Current business account averaging ₹1,20,000, yet highly anomalous for a Savings account whose prior 12 debits average ₹3,000 (16.7× baseline — Rule **R07**).

---

## 6. How can repeated failed transactions followed by success be identified?

Order each account's events chronologically and look back at preceding statuses within a short window (e.g., 120 minutes). This pattern often indicates card testing, PIN guessing, credential stuffing, or OTP retry abuse.

- **In SQL (MySQL 8):** Use `LAG(transaction_status, 1)`, `LAG(transaction_status, 2)`, `LAG(transaction_status, 3)` and `LAG(txn_dt, 3)` partitioned by `account_id`, flagging any row where current status is `'Success'`, the prior 3 statuses are `'Failed'`, and `TIMESTAMPDIFF(MINUTE, dt3, txn_dt) <= 120` (see `sql/detection_rules.sql` Rule **R05**).
- **In Python:** Maintain a sliding per-account queue of recent `Failed` timestamps, evicting entries older than `R05_WINDOW_MINUTES`, firing an alert if `len(recent_fails) >= 3` when a `Success` arrives, then resetting the queue.

---

## 7. How can inactive account transactions be prevented from being treated as normal?

1. **Preserve, Never Drop during Cleaning:** Do not filter out Inactive/Blocked account transactions in ETL before monitoring — silently dropping them creates a blind spot.
2. **Tag Early in ETL:** Join `Transactions` to `Accounts` during cleaning (`is_inactive_or_blocked_account = TRUE`) so downstream analysts immediately see account-status context.
3. **Dedicated Detection Rule (R06):** Score `Blocked` account activity higher (3 pts) than `Inactive` (2 pts), automatically escalating any Blocked + High-Value or Blocked + Rapid combo to **High Risk**.
4. **Operational Controls:** Upstream authorization switches should hard-block `Blocked` accounts and require step-up KYC/MFA reactivation for `Inactive` accounts.

---

## 8. What is the difference between suspicious activity and confirmed fraud?

| Aspect | Suspicious Activity (Alert) | Confirmed Fraud |
|---|---|---|
| **Definition** | Statistical or rule-based deviation from expected behaviour | Verified unauthorized, deceptive, or illegal financial activity |
| **Evidence Level** | Automated indicator (may include false positives) | Confirmed via human investigation, customer outreach, device/IP logs, or merchant evidence |
| **Example** | Card used in Delhi 45 min after Mumbai (R04) or ₹1,50,000 electronics purchase (R01) | Customer confirms card was stolen; merchant/ATM CCTV verifies unauthorized actor |
| **Action** | Triage into P1/P2/P3 queue, temporary hold or step-up alert | Block account, file regulatory SAR/STR, initiate chargeback/recovery & law-enforcement workflow |

Treating every alert as confirmed fraud causes severe customer friction, account lockouts, and legal/compliance errors.

---

## 9. How can an ETL pipeline handle millions of transaction records?

1. **Chunked / Streaming Ingestion:** Process CSV/Parquet in chunks (`pd.read_csv(..., chunksize=100_000)`), or transition to **Apache Spark / PySpark / Polars / DuckDB** for distributed or vectorized processing.
2. **Incremental Processing & Watermarks:** Process only new/changed partitions (`WHERE transaction_date >= :last_watermark`) rather than reprocessing full history daily.
3. **Bulk Database Loading:** Replace row-by-row inserts with `LOAD DATA INFILE` into staging tables, then merge/upsert into indexed production tables (batch sizes 10k–50k).
4. **Partitioning & Indexing:** Partition `Transactions` by month (`PARTITION BY RANGE (YEAR(transaction_date)*100 + MONTH(transaction_date))`) and maintain composite indexes on `(account_id, transaction_date, transaction_time)`.
5. **Pre-aggregated Serving Layer:** Maintain daily/monthly summary tables or materialized views for BI dashboards instead of scanning raw tens-of-millions rows on every visual refresh.
6. **Observability & Retries:** Add structured logging, checkpointing, dead-letter queues (quarantine table), and automated SLA/row-count alerts.

---

## 10. How can the accuracy of the final monitoring report be validated?

1. **Record-Count Reconciliation:** Verify `input_rows == exported_rows + quarantined_rows` in `processing_summary.csv`, and confirm `COUNT(*)` matches across cleaned CSVs, MySQL tables, and Power BI `fact_transactions`.
2. **Financial Total Tie-Out:** Compare `SUM(Debit)` and `SUM(Credit)` across SQL (`sql/validation_queries.sql` Query #7), Python report (`transaction_investigation_report.csv`), and Power BI KPI cards (`Total Debit Amount`, `Total Credit Amount`).
3. **Constraint & Referential Checks:** Verify 0 duplicate PKs, 0 orphan FK rows, and 0 invalid domain values.
4. **Rule Parity Testing (Python vs SQL):** Compare alert counts per rule (`R01`–`R07`) between `suspicious_detection.py` and `sql/detection_rules.sql`.
5. **Synthetic Ground-Truth & False-Positive Sampling:** Confirm injected test scenarios trigger their expected rules (recall check), and manually review a stratified sample of High/Medium/Low Risk alerts with compliance analysts to tune thresholds and measure precision.
