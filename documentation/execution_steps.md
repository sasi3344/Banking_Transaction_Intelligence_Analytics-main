# Execution Steps – Banking Transaction Intelligence System

This guide explains how to run the entire project from scratch on Windows, macOS, or Linux.

---

## 1. Prerequisites
- **Python 3.10+**
- **MySQL 8.0+** (for Mission 02 & Mission 03 live execution; offline SQLite verification fallback runs automatically if MySQL is unavailable)
- **Power BI Desktop** (Windows, free — for building the `.pbix` from exported data)

---

## 2. Environment Setup

Open a terminal inside `Banking_Transaction_Intelligence/`:

```bash
# Create virtual environment
python -m venv .venv

# Activate virtual environment
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

# Install required packages
pip install -r requirements.txt
```

---

## 3. Configure MySQL Environment Variables (Never Hardcode Passwords)

Copy `.env.example` to `.env`:

```powershell
# Windows PowerShell
Copy-Item .env.example .env
```

Edit `.env` with your local MySQL 8 credentials:

```env
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=<your_mysql_password>
MYSQL_DATABASE=Banking_Transaction_System
ENABLE_SQLITE_FALLBACK=true
```

---

## 4. Run the Complete Python Pipeline

### Option A: Single Command (Recommended for Demo)
```bash
python python/run_pipeline.py
```

### Option B: Stage-by-Stage Execution
```bash
# 1. Generate synthetic datasets (data/*.csv)
python python/generate_datasets.py

# 2. Explore raw data structure & anomalies
python python/data_exploration.py

# 3. Clean, validate, detect refunds & quarantine bad records
python python/data_cleaning.py

# 4. Load cleaned datasets into MySQL (or SQLite fallback if MySQL offline)
python python/etl_pipeline.py

# 5. Execute 7 suspicious detection rules & classify risk
python python/suspicious_detection.py

# 6. Build investigation report & Power BI star-schema exports
python python/generate_reports.py
```

---

## 5. Manual MySQL 8 Execution Steps (If Running SQL Scripts Directly)

Run these commands from the project root once MySQL 8 is running:

```bash
# 1. Create database
mysql -u root -p < sql/create_database.sql

# 2. Create tables, constraints, indexes, and city coordinates
mysql -u root -p Banking_Transaction_System < sql/create_tables.sql

# 3. Load cleaned CSVs idempotently via Python ETL (with .env configured)
python python/etl_pipeline.py

# 4. Verify loaded counts, PK/FK integrity, domains & KPI baseline
mysql -u root -p Banking_Transaction_System < sql/validation_queries.sql

# 5. Run all 15 investigation queries
mysql -u root -p Banking_Transaction_System < sql/investigation_queries.sql

# 6. Run all 7 suspicious detection rules & unified risk scoring in SQL
mysql -u root -p Banking_Transaction_System < sql/detection_rules.sql
```

> **Note:** On MySQL Workbench, open each `.sql` file in `sql/` and click **Execute All (⚡)**.

---

## 6. Build the Power BI Dashboard (Manual Step)

1. Open **Power BI Desktop**.
2. Import all CSVs from `dashboard/dashboard_data/`:
   - `dim_date.csv`, `dim_branches.csv`, `dim_customers.csv`, `dim_accounts.csv`
   - `fact_transactions.csv`, `fact_suspicious_alerts.csv`
3. Configure relationships per `dashboard/dashboard_requirements.md`.
4. Mark `dim_date` as a **Date Table** (`dim_date[date]`).
5. Paste measures from `dashboard/powerbi_measures.dax` into a `_Measures` table.
6. Build KPI cards, all 8 visuals, and 4 slicers per layout specifications.
7. Cross-check totals against `sql/validation_queries.sql` Query #7 and `dashboard/dashboard_data/agg_monthly_summary.csv`.
8. Save as `dashboard/Banking_Transaction_Intelligence.pbix`.

---

## 7. Verify Expected Outputs

Check that all key files exist and are non-empty:
- `data/`: 4 raw CSV files
- `cleaned_data/`: 4 cleaned CSV files
- `reports/`: `data_quality_report.csv`, `processing_summary.csv`, `quarantined_records.csv`, `negative_amount_review.csv`, `suspicious_activity_report.csv`, `risk_classification_report.csv`, `transaction_investigation_report.csv`
- `dashboard/dashboard_data/`: 7 star-schema CSV files
- `logs/pipeline.log`: full audit trail of execution
