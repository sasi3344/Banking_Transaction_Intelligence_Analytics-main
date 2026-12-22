# Project Architecture – Banking Transaction Intelligence System

## 1. End-to-End Pipeline Architecture

```mermaid
flowchart LR
    A["Synthetic Data Generator<br/>(generate_datasets.py)"] --> B["Raw Landing Zone<br/>(data/*.csv)"]
    B --> C["Data Exploration<br/>(data_exploration.py)"]
    C --> D["Data Cleaning & Validation<br/>(data_cleaning.py)"]
    D --> E["Cleaned Zone<br/>(cleaned_data/*.csv)"]
    D --> Q["Quarantine & Audit Reports<br/>(quarantined_records.csv,<br/>negative_amount_review.csv,<br/>data_quality_report.csv)"]
    E --> F["ETL Loader<br/>(etl_pipeline.py<br/>SQLAlchemy + PyMySQL)"]
    F --> G[("MySQL 8 Database<br/>Banking_Transaction_System")]
    G --> H["SQL Investigation &<br/>Detection Scripts<br/>(investigation_queries.sql,<br/>detection_rules.sql)"]
    E --> I["Python Detection Engine<br/>(suspicious_detection.py<br/>R01 - R07 + Risk Scoring)"]
    I --> J["Reports & Risk Outputs<br/>(suspicious_activity_report.csv,<br/>risk_classification_report.csv,<br/>transaction_investigation_report.csv)"]
    J --> K["Power BI Star Schema<br/>(dashboard/dashboard_data/*.csv)"]
    K --> L["Power BI Desktop Dashboard<br/>(powerbi_measures.dax)"]
```

---

## 2. Relational Database Schema (MySQL 8 – OLTP / Investigation Store)

```mermaid
erDiagram
    CUSTOMERS ||--o{ ACCOUNTS : "owns (1:N)"
    BRANCHES ||--o{ ACCOUNTS : "serves (logical join)"
    ACCOUNTS ||--o{ TRANSACTIONS : "executes (1:N)"
    CITY_COORDINATES ||--o{ TRANSACTIONS : "distance lookup (R04)"

    BRANCHES {
        varchar branch_id PK
        varchar branch_name UK
        varchar city
        varchar state
        varchar branch_manager
    }
    CUSTOMERS {
        varchar customer_id PK
        varchar customer_name
        varchar email
        varchar phone_number
        varchar city
        varchar state
        date registration_date
    }
    ACCOUNTS {
        varchar account_id PK
        varchar customer_id FK
        varchar account_type
        varchar branch_name
        date account_open_date
        varchar account_status
        decimal available_balance
    }
    TRANSACTIONS {
        varchar transaction_id PK
        varchar account_id FK
        date transaction_date
        time transaction_time
        varchar transaction_type
        decimal transaction_amount
        varchar transaction_mode
        varchar merchant_name
        varchar transaction_location
        varchar transaction_status
        decimal original_amount
        tinyint is_refund_reversal
        tinyint is_inactive_or_blocked_account
        varchar data_quality_status
    }
    CITY_COORDINATES {
        varchar city PK
        decimal latitude
        decimal longitude
    }
```

> **Design Decision – Branch FK:** Accounts with legacy/unmatched branch names (`Legacy Annex Branch`, `Closed Old Branch`) are intentionally present for DQ validation testing. Rather than rejecting legitimate customer financial transactions over a branch-label typo, `Accounts.branch_name` is indexed and joined via `LEFT JOIN` to `Branches`. An optional strict FK is documented inside `sql/create_tables.sql` once master-data mapping is complete.

---

## 3. Power BI Analytical Star Schema

```mermaid
flowchart TD
    D1["dim_date<br/>(date_key PK)"] --> F1["fact_transactions<br/>(1 row / cleaned txn)"]
    D2["dim_branches<br/>(branch_id PK)"] --> F1
    D3["dim_accounts<br/>(account_id PK)"] --> F1
    D4["dim_customers<br/>(customer_id PK)"] --> D3
    D1 --> F2["fact_suspicious_alerts<br/>(1 row / txn x rule)"]
    D2 --> F2
```

- **Why two fact tables?**
  - `fact_transactions` supports accurate, non-double-counted KPIs (`Total Transaction Count`, `Total Debit Amount`, `High-Risk Transaction Count`).
  - `fact_suspicious_alerts` supports rule-level breakdown (`Suspicious Transactions by Detection Rule`) where a single transaction can trigger multiple rules simultaneously.

---

## 4. Suspicious Activity Detection Architecture (R01–R07)

| Rule ID | Rule Name | Default Threshold | Score |
|---|---|---|---|
| **R01** | High-Value Transaction | `amount > ₹100,000` (`≥ ₹500,000` higher score) | 2 (or 3) |
| **R02** | Rapid Transactions | `gap ≤ 10 min` on same account | 1 (or 2 if burst ≥ 4) |
| **R03** | High Daily Frequency | `> 10 txns/day` on same account | 1 (or 2 if ≥ 15/day) |
| **R04** | Distant Location (Impossible Travel) | `≥ 500 km`, `≤ 180 min`, `≥ 250 km/h` (Haversine) | 3 |
| **R05** | Repeated Failed → Success | `≥ 3 Failed` within `120 min` before `Success` | 2 |
| **R06** | Inactive / Blocked Account | Account status in `{'Inactive', 'Blocked'}` | 2 (Inactive) / 3 (Blocked) |
| **R07** | Unusual Debit vs Historical Baseline | `≥ 4.5x` prior Debit avg (`n ≥ 5`, `amt ≥ ₹25,000`, current excluded) | 2 (or 3 if ≥ 8.0x) |

### Composite Risk Classification (per `transaction_id`)
- **High Risk:** `total_risk_score ≥ 5` **OR** `rules_triggered_count ≥ 3`
- **Medium Risk:** `total_risk_score ≥ 3` **OR** `rules_triggered_count == 2`
- **Low Risk:** `total_risk_score < 3`

---

## 5. Key Engineering Principles
1. **Zero Silent Deletions:** Every quarantined duplicate/invalid record is logged with explicit rationale.
2. **Refund Intelligence:** Negative amounts are inspected against refund keywords + prior Debit matching before quarantine.
3. **Zero Baseline Contamination:** R07 strictly uses prior chronological transactions (`ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING` in SQL / `cumsum - current` in Python).
4. **Reproducibility:** Fixed `RANDOM_SEED = 42` ensures deterministic regeneration.
5. **Security:** Database credentials loaded strictly via environment variables (`.env` / OS env); never hardcoded.
6. **Idempotency:** MySQL loader uses `INSERT ... ON DUPLICATE KEY UPDATE` so restarts never create duplicate rows.
