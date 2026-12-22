# Banking Transaction Intelligence System

**Transaction Monitoring & Suspicious Activity Investigation System**  
*End-to-End Data Engineering Hackathon Project*

---

## 1. Project Overview
This project implements a complete, reproducible banking transaction monitoring pipeline that generates synthetic Indian banking datasets, cleans and validates records with full quarantine auditing, loads clean data into MySQL 8 (with an automatic offline SQLite verification fallback), runs 15 SQL investigation queries, detects suspicious activity across seven rules (`R01`–`R07`), classifies composite risk into **Low / Medium / High Risk**, produces analyst investigation reports, and exports a star-schema package ready for Power BI Desktop.

> **Synthetic Data Notice:** All customer, account, branch, and transaction records are 100% synthetically generated using Python (`RANDOM_SEED = 42`). No real PII or actual banking credentials are used.  
> **Compliance Notice:** Flagged alerts represent suspicious indicators requiring human investigation — an alert is **not** confirmed fraud.

---

## 2. Business Problem & Objectives
Banks process millions of multi-channel transactions (UPI, Card, NEFT, IMPS, ATM) daily. Raw transaction feeds contain duplicates, formatting inconsistencies, missing references, and potential reversals alongside genuine fraud signatures such as impossible travel, velocity bursts, card-testing failures, and dormant-account activity.

**Objectives:**
- Build a reusable, auditable Python/Pandas cleaning pipeline with **zero silent deletions**.
- Design a normalized MySQL 8 relational database enforcing PK, FK, UNIQUE, NOT NULL, and CHECK constraints.
- Provide 15 analytical SQL investigation queries using joins, CTEs, aggregates, and window functions.
- Implement seven configurable suspicious activity detection rules in **both Python and SQL**.
- Classify alerts into Low, Medium, and High Risk (supporting multi-rule hits per transaction).
- Deliver star-schema exports, DAX measures, and build guides for an interactive Power BI dashboard.

---

## 3. Technology Stack
- **Data Engineering & Detection:** Python 3.10+, Pandas, NumPy, SQLAlchemy, PyMySQL, python-dotenv
- **Relational Database:** MySQL 8.0+ (with SQLite 3 offline verification mirror)
- **Analytics & Investigation:** SQL (CTEs, Window Functions, Haversine geospatial math)
- **Business Intelligence:** Power BI Desktop, DAX

---

## 4. Datasets Generated (`data/`)
| File | Rows Generated | Description |
|---|---:|---|
| `branches.csv` | 33 | 32 Indian banking branches + 1 intentional duplicate DQ test row; includes whitespace & missing manager anomalies |
| `customers.csv` | 1,203 | 1,200 Indian customers (realistic names, cities, states, synthetic emails, `+91` phones) + 3 duplicates, missing emails, invalid phones |
| `accounts.csv` | 1,800 | Savings (72%) & Current (28%); Active (88%), Inactive (7%), Blocked (5%); includes 8 legacy/unmatched branch names & 3 missing balances |
| `transactions.csv` | 28,071 | 12-month window (`2025-12-01` to `2026-11-30`) across UPI, Card, NEFT, IMPS, ATM; deliberate DQ issues (45 duplicate IDs, 35 missing/bad account refs, 45 non-ISO/invalid dates, 38 negative amounts split into 26 refunds & 12 invalid, invalid types/modes/statuses) + injected patterns for R01–R07 |

---

## 5. Architecture & Workflow
```
Synthetic Data Generation (generate_datasets.py)
  → Raw CSV Ingestion & Exploration (data_exploration.py)
  → Cleaning, Validation, Refund Review & Quarantine (data_cleaning.py)
  → ETL Pipeline / Idempotent Load (etl_pipeline.py → MySQL 8 / SQLite mirror)
  → SQL Investigation (sql/investigation_queries.sql)
  → Suspicious Activity Detection R01–R07 (suspicious_detection.py & detection_rules.sql)
  → Composite Risk Classification (Low / Medium / High Risk)
  → Analyst Investigation Reports (reports/*.csv)
  → Power BI Star Schema & DAX Measures (dashboard/)
```
See [`project_architecture.md`](project_architecture.md) for Mermaid ER and data-flow diagrams.

---

## 6. Folder Structure
```text
Banking_Transaction_Intelligence/
├── data/                       # Raw synthetic CSVs (customers, accounts, transactions, branches)
├── cleaned_data/               # Validated & standardised CSVs ready for DB loading
├── python/
│   ├── config.py               # Relative paths, logging, seed, city coords, thresholds, env DB config
│   ├── generate_datasets.py    # Synthetic dataset generator
│   ├── data_exploration.py     # Profiling, missing values, duplicates & integrity checks
│   ├── data_cleaning.py        # Cleaning, refund vs invalid triage, quarantine & DQ reports
│   ├── etl_pipeline.py         # SQLAlchemy/PyMySQL idempotent loader + SQLite fallback
│   ├── suspicious_detection.py # R01–R07 engine + multi-rule risk scoring
│   ├── generate_reports.py     # Investigation report + Power BI star-schema exports
│   └── run_pipeline.py         # Single-command end-to-end runner
├── sql/
│   ├── create_database.sql     # Creates Banking_Transaction_System
│   ├── create_tables.sql       # Normalized tables, constraints, indexes, City_Coordinates
│   ├── investigation_queries.sql # 15 investigation SQL queries
│   ├── detection_rules.sql     # R01–R07 + unified risk scoring in MySQL 8 SQL
│   └── validation_queries.sql  # Post-load reconciliation & DQ checks
├── reports/                    # DQ, processing, quarantine, refund, alert, risk & investigation CSVs
├── dashboard/
│   ├── dashboard_requirements.md
│   ├── powerbi_measures.dax
│   └── dashboard_data/         # 7 star-schema CSVs for Power BI
├── documentation/
│   ├── README.md
│   ├── project_documentation.md # Verified metrics, SQL sample outputs & 7 Live Incident Playbooks
│   ├── execution_steps.md
│   ├── investigation_answers.md # Answers to all 10 investigation questions
│   └── project_architecture.md
├── logs/pipeline.log
├── .env.example
└── requirements.txt
```

---

## 7. Quick Start

```bash
# 1. Install dependencies
python -m venv .venv
.venv\Scripts\Activate.ps1      # Windows PowerShell
pip install -r requirements.txt

# 2. Optional: configure MySQL credentials (never hardcode passwords)
Copy-Item .env.example .env

# 3. Run the complete pipeline end-to-end
python python/run_pipeline.py
```

For stage-by-stage commands and MySQL Workbench instructions, see [`execution_steps.md`](execution_steps.md).

---

## 8. Suspicious Activity Detection Rules (`R01`–`R07`)
- **R01 – High-Value Transaction:** Amount > ₹100,000 (score 2; ≥ ₹500,000 score 3) → **129 alerts**
- **R02 – Rapid Transactions:** Multiple transactions on same account within 10 minutes → **263 alerts**
- **R03 – High Daily Frequency:** > 10 transactions on same account in one day → **308 alerts**
- **R04 – Distant Location (Impossible Travel):** ≥ 500 km, ≤ 180 min, implied speed ≥ 250 km/h (Haversine) → **56 alerts**
- **R05 – Repeated Failed → Success:** ≥ 3 consecutive Failed attempts within 120 min followed by Success → **28 alerts**
- **R06 – Inactive / Blocked Accounts:** Transactions posted on Inactive (score 2) or Blocked (score 3) accounts → **102 alerts**
- **R07 – Unusual Debit Activity:** Debit ≥ 4.5× prior Debit average (min 5 prior debits, ≥ ₹25,000, current excluded) → **1,000 alerts**

**Composite Risk Tiers (per `transaction_id`):**
- **High Risk (`28`):** `total_risk_score ≥ 5` OR `rules_triggered_count ≥ 3`
- **Medium Risk (`620`):** `total_risk_score ≥ 3` OR `rules_triggered_count == 2`
- **Low Risk (`1,122`):** `total_risk_score < 3`

---

## 9. Power BI Dashboard
Import all CSVs from `dashboard/dashboard_data/`, establish relationships as documented in [`dashboard/dashboard_requirements.md`](../dashboard/dashboard_requirements.md), paste [`dashboard/powerbi_measures.dax`](../dashboard/powerbi_measures.dax) into a `_Measures` table, and create the 6 KPI cards, 8 required visuals, and 4 interactive slicers (`Transaction Date`, `Branch`, `Transaction Mode`, `Risk Category`).

---

## 10. Verified Outputs
- **Cleaned Data:** 32 branches, 1,200 customers, 1,800 accounts, **27,905 transactions** (100% reconciliation PASS)
- **Quarantined Records:** 1 branch, 3 customers, 166 transactions (45 duplicates + 121 invalid)
- **Refund Review:** 26 verified Refund/Reversal negative amounts normalized, 12 invalid negatives quarantined
- **Detection Reports:** 1,886 rule-level alerts across 1,770 unique transactions (112 multi-rule hits)
- **Exact Parity:** SQL and Power BI star-schema match on total count (`27,905`), Debit (`₹258,173,703.62`), Credit (`₹158,442,864.56`), and Failed count (`2,029`).

---

## 11. Project Limitations & Manual Steps
- **MySQL 8 Execution:** No local MySQL server/credentials were available in this build environment, so Python loaded an identical constraint-enforced SQLite verification database (`reports/banking_verification.sqlite`) and verified SQL queries & rule parity offline. To run against live MySQL 8, install/start MySQL 8, populate `.env`, execute `sql/create_database.sql` and `sql/create_tables.sql`, and re-run `python python/etl_pipeline.py`.
- **Power BI `.pbix` File:** Automated `.pbix` creation is not supported in a headless CLI environment; all star-schema data, DAX measures, relationships, and layout guides are ready for manual assembly in Power BI Desktop (no fake `.pbix` generated).
- **Rule-Based Limits:** Static thresholds generate false positives on legitimate bursts/big purchases and are designed to complement, not replace, ML anomaly models and human KYC/AML analysts.
