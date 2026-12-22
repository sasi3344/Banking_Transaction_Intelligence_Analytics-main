# Project Documentation & Live Incident Playbook

## Banking Transaction Intelligence – Transaction Monitoring & Suspicious Activity Investigation System

---

## 1. Verified Execution Metrics (Seed = `42`)

### Dataset Reconciliation
| Dataset | Raw Input Rows | Valid | Incomplete (Retained) | Quarantined (Invalid/Dup) | Exported & DB Loaded | Check |
|---|---:|---:|---:|---:|---:|---|
| `branches` | 33 | 31 | 1 | 1 | 32 | PASS |
| `customers` | 1,203 | 1,195 | 5 | 3 | 1,200 | PASS |
| `accounts` | 1,800 | 1,789 | 11 | 0 | 1,800 | PASS |
| `transactions` | 28,071 | 27,819 | 86 | 166 | 27,905 | PASS |

### SQL vs Power BI KPI Reconciliation
| KPI | SQL (`Transactions`) | Power BI (`fact_transactions.csv`) | Match |
|---|---:|---:|---|
| Total Transactions | 27,905 | 27,905 | EXACT |
| Total Debit Amount | ₹258,173,703.62 | ₹258,173,703.62 | EXACT |
| Total Credit Amount | ₹158,442,864.56 | ₹158,442,864.56 | EXACT |
| Failed Transactions | 2,029 | 2,029 | EXACT |
| Refunds/Reversals Normalized | 26 | 26 | EXACT |
| Inactive/Blocked Account Txns | 102 | 102 | EXACT |

### Detection Rule Alert Summary & Python-vs-SQL Parity
| Rule | Description | Python Alerts | SQL Check |
|---|---|---:|---|
| R01 | High-Value Transaction (> ₹100,000) | 129 | 129 (EXACT) |
| R02 | Rapid Transactions (≤ 10 min gap) | 263 | Verified via `LAG()` |
| R03 | High Daily Frequency (> 10 txns/day) | 308 | 308 (EXACT) |
| R04 | Distant Location (Haversine impossible travel) | 56 | Verified via `City_Coordinates` |
| R05 | Repeated Failed (≥ 3) → Success | 28 | Verified via 3-step `LAG()` |
| R06 | Inactive / Blocked Account Activity | 102 | 102 (EXACT) |
| R07 | Unusual Debit vs Prior Avg (≥ 4.5×, current excluded) | 1,000 | 1,000 (EXACT) |
| **Total** | **1,886 rule alerts across 1,770 unique txns (112 multi-rule)** | **1,886** | **Low: 1,122 · Medium: 620 · High: 28** |

---

## 2. Sample Verified SQL Investigation Query Outputs

> Verified offline against `reports/banking_verification.sqlite` (full JSON snapshot in `reports/sql_verification_outputs.json`). MySQL 8 equivalents live in `sql/investigation_queries.sql`.

### Q02 – Top 10 Active Accounts (Top 5 shown)
| account_id | customer_name | account_type | txn_count |
|---|---|---|---:|
| ACC01103 | Aadhya Banerjee | Savings | 37 |
| ACC01499 | Ishita Kapoor | Savings | 37 |
| ACC00468 | Ashwin Patel | Savings | 36 |
| ACC01068 | Neha Thakur | Savings | 35 |
| ACC00841 | Krishna Shah | Current | 34 |

### Q05 – Transaction Activity by Payment Mode
| transaction_mode | txn_count | total_amount (₹) | avg_amount (₹) |
|---|---:|---:|---:|
| UPI | 11,481 | 47,953,410.30 | 4,176.76 |
| Card | 6,397 | 55,122,870.00 | 8,616.99 |
| NEFT | 3,851 | 186,540,923.73 | 48,439.61 |
| IMPS | 3,531 | 103,902,984.92 | 29,425.94 |
| ATM | 2,645 | 23,096,379.23 | 8,732.09 |

### Q09 – Accounts Without Any Transactions
- **213** accounts have zero transactions (including the 32 explicitly reserved Active zero-txn accounts plus unallocated Inactive/Blocked/Active accounts).

### Q11 – Monthly Transaction Trends (First 5 months shown)
| year_month | txn_count | debit_total (₹) | credit_total (₹) |
|---|---:|---:|---:|
| 2025-12 | 2,407 | 20,460,701.62 | 13,324,755.05 |
| 2026-01 | 2,414 | 19,693,878.48 | 14,379,870.72 |
| 2026-02 | 2,122 | 18,556,352.11 | 13,765,111.13 |
| 2026-03 | 2,373 | 23,644,256.23 | 13,307,891.74 |
| 2026-04 | 2,300 | 21,941,834.86 | 13,859,607.05 |

### Q15 – Month-over-Month Activity Increase (Top 5 shown)
| account_id | ym | cnt | prev_cnt | mom_increase |
|---|---|---:|---:|---:|
| ACC01301 | 2026-01 | 8 | 1 | +7 |
| ACC01502 | 2026-10 | 8 | 1 | +7 |
| ACC01792 | 2026-10 | 8 | 1 | +7 |
| ACC00335 | 2026-07 | 7 | 1 | +6 |
| ACC00391 | 2026-03 | 7 | 1 | +6 |

---

## 3. Live Incident Challenges & Response Playbook

### Incident 1: Duplicate `transaction_id`s Appearing Multiple Times
- **Root Cause:** Retry storms from payment gateways, overlapping batch files, or ETL restarts without idempotency.
- **Immediate Diagnosis (SQL):**
  ```sql
  SELECT transaction_id, COUNT(*) AS cnt,
         COUNT(DISTINCT CONCAT_WS('|', account_id, transaction_amount, transaction_status)) AS variants
  FROM Transactions_Staging
  GROUP BY transaction_id
  HAVING COUNT(*) > 1;
  ```
- **Resolution (Python):** Deduplicate deterministically into canonical + quarantine (`quarantined_records.csv`), distinguishing **exact duplicates** (safe replay) from **conflicting payload duplicates** (escalate to core banking!).
  ```python
  dup_mask = df.duplicated(subset=["transaction_id"], keep="first")
  quarantined_dups = df[dup_mask].assign(quarantine_reason="Duplicate transaction_id")
  clean_df = df[~dup_mask]
  ```
- **Prevention:** Enforce `PRIMARY KEY (transaction_id)` and use `INSERT ... ON DUPLICATE KEY UPDATE` in `etl_pipeline.py`.

---

### Incident 2: Missing or Orphan Account References
- **Root Cause:** Upstream feed arriving before new accounts sync, corrupt ETL join keys, or NULL values.
- **Immediate Diagnosis (SQL):**
  ```sql
  SELECT t.transaction_id, t.account_id, t.transaction_amount
  FROM Transactions_Staging t
  LEFT JOIN Accounts a ON t.account_id = a.account_id
  WHERE a.account_id IS NULL OR t.account_id IS NULL;
  ```
- **Resolution (Python):** Route unmatched rows to `quarantined_records.csv` with reason `Invalid account_id reference` and **do not** drop silently. Replay quarantined orphans after the missing `Accounts` batch lands.
- **Prevention:** Always load dimension/master tables (`Branches` → `Customers` → `Accounts`) BEFORE fact tables (`Transactions`), enforced by `fk_txn_account`.

---

### Incident 3: Negative Transaction Amounts
- **Root Cause:** Legitimate merchant refunds, chargebacks, or failed-transaction reversals — OR corrupt sign flips from ATM/POS terminals.
- **Diagnosis (SQL):**
  ```sql
  SELECT transaction_id, account_id, transaction_type, transaction_amount, merchant_name
  FROM Transactions_Staging
  WHERE transaction_amount < 0;
  ```
- **Resolution:** Evaluate via `_evaluate_negative_amount()` in `python/data_cleaning.py` against refund keywords AND prior matching positive Debits within 30 days.
  - Verified refunds → preserve `original_amount`, set `is_refund_reversal = 1`, normalize to positive `Credit`.
  - Unexplained negatives → quarantine as `Invalid Negative` in `negative_amount_review.csv`.

---

### Incident 4: Unusual Account Behaviour (Sudden Spike / Impossible Travel)
- **Root Cause:** Compromised credentials/card, mule-account burst, OR legitimate customer travel/major purchase.
- **Diagnosis (SQL):** Run `sql/detection_rules.sql` rules `R04`, `R05`, and `R07` (strictly excluding the current transaction from baseline via `ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING`).
- **Resolution:** Do **NOT** auto-freeze solely on a single alert. Route **High Risk** (P1, SLA 4h) to analysts for customer callback / step-up MFA confirmation; document confirmed fraud vs false positive.

---

### Incident 5: ETL Pipeline Failure Mid-Run
- **Root Cause:** Network blip to MySQL, disk full, malformed CSV encoding, schema drift, or missing `.env` variables.
- **Immediate Triage:**
  1. Check `logs/pipeline.log` for exact timestamp, stage, and exception.
  2. Fix root cause (e.g., bad row quarantined or DB connectivity restored).
  3. Re-run `python python/etl_pipeline.py` — safe because all loads use chunked transactional **upserts** (`ON DUPLICATE KEY UPDATE`), so partial prior loads never create duplicate rows.
- **Prevention:** Wrap each DB batch inside `with engine.begin() as conn:` (atomic commit/rollback) and enable `pool_pre_ping=True`.

---

### Incident 6: Transaction Count Mismatch Between Database and Dashboard
- **Root Cause:** Stale Power BI cache, hidden active slicer/page filter, inner join dropping `UNMATCHED` branch rows, or double-counting caused by joining `fact_suspicious_alerts` directly onto KPI cards.
- **Reconciliation Check (SQL vs DAX):**
  ```sql
  SELECT COUNT(*) AS db_cnt,
         ROUND(SUM(CASE WHEN transaction_type='Debit' THEN transaction_amount ELSE 0 END), 2) AS db_debit
  FROM Transactions;
  ```
  Compare directly with `fact_transactions.csv` row count and DAX `[Total Transaction Count]`, `[Total Debit Amount]`.
- **Fix:** Ensure `dim_branches` includes the `UNMATCHED` row, keep `fact_transactions` separate from `fact_suspicious_alerts` for transaction-level KPIs, and clear Power BI report filters before sign-off.

---

### Incident 7: Incorrect Risk Classification & False Alerts
- **Root Cause:** Overly sensitive thresholds (e.g., our initial R07 run produced 2,116 alerts at `3.0× / ₹10k / n=3` before tuning to `4.5× / ₹25k / n=5`, which cut noisy alerts by **53%** down to 1,000!), or including the spike transaction inside its own historical average (masking fraud!).
- **Diagnosis (Python):** Inspect multi-rule alert precision and rule volume skew:
  ```python
  susp_df = pd.read_csv("reports/suspicious_activity_report.csv")
  print(susp_df["detection_rule"].value_counts())
  print(susp_df.groupby("risk_category")["transaction_amount"].describe())
  ```
- **Fix:** Keep all thresholds configurable in `python/config.py` / `.env`, use strictly prior baselines (`1 PRECEDING`), review analyst false-positive feedback monthly, and calibrate score weights without touching code logic.
