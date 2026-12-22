# Banking Transaction Intelligence System (Model Hackathon — Day 02)

End-to-end transaction monitoring and suspicious activity investigation system built with **Python**, **Pandas**, **MySQL (`26.7.0` / 8.0+)**, and **Power BI Desktop**.

> **Important:** A flagged transaction is an **alert for analyst investigation**, not proof of confirmed fraud.

---

## Verified Execution Screenshots

### Power BI Executive Monitoring Dashboard (`dashboard/Banking_Monitoring_Dashboard.pbix`)
- **Total Transactions:** `27,905` | **Debit:** `258.17M` | **Credit:** `158.44M` | **Failed:** `2,029`
- **Suspicious Transactions:** `1,770` (`Low Risk: 1,122 / 63.39%`, `Medium Risk: 620 / 35.03%`, `High Risk: 28 / 1.58%`)
- **Rule Alerts:** `1,886` (`R07: 1,000`, `R03: 308`, `R02: 263`, `R01: 129`, `R06: 102`, `R04: 56`, `R05: 28`)
- **Top Payment Mode:** `UPI` (`11,481`)

![Power BI Banking Monitoring Dashboard](reports/screenshots/13_powerbi_dashboard.png)

### MySQL Verification (`validation_queries.sql` & `detection_rules.sql`)
Loaded all **`30,937` cleaned rows** into `Banking_Transaction_System` (`32` branches, `1,200` customers, `1,800` accounts, `27,905` transactions, `32` `City_Coordinates`) and verified `R01 = 129` alerts matching Python identically.

![MySQL Validation Row Counts](reports/screenshots/10_validation_loaded_counts.jpg)
![MySQL Detection Rule R01 Output](reports/screenshots/12_detection_rules_r01_results.jpg)

---

## Project Structure

```text
Banking_Transaction_Intelligence/
├── data/                            # Raw synthetic datasets (branches, customers, accounts, transactions)
├── cleaned_data/                    # Validated & cleaned CSV outputs
├── python/                          # Exploration, cleaning, ETL, detection engine & SQL insert generator
│   ├── generate_datasets.py
│   ├── data_exploration.py
│   ├── data_cleaning.py
│   ├── etl_pipeline.py
│   ├── suspicious_detection.py
│   ├── generate_reports.py
│   ├── generate_sql_inserts.py
│   └── run_pipeline.py
├── sql/                             # Simplified MySQL 8.0+ scripts
│   ├── create_database.sql
│   ├── create_tables.sql
│   ├── validation_queries.sql
│   ├── investigation_queries.sql    # Q01–Q15 (month_year fix for MySQL reserved keyword)
│   ├── detection_rules.sql          # R01–R07 + unified risk scoring
│   └── load_data_inserts/           # 4 Workbench-friendly batched INSERT IGNORE files
├── dashboard/
│   ├── Banking_Monitoring_Dashboard.pbix
│   ├── dashboard_data/              # 7 Star Schema CSVs for Power BI
│   ├── powerbi_measures.dax         # Fixed DAX measure library
│   └── dashboard_requirements.md
├── reports/
│   ├── processing_summary.csv
│   ├── data_quality_report.csv
│   ├── quarantined_records.csv
│   ├── negative_amount_review.csv
│   ├── suspicious_activity_report.csv
│   ├── risk_classification_report.csv
│   ├── transaction_investigation_report.csv
│   └── screenshots/                 # 13 MySQL Workbench & Power BI execution screenshots
├── documentation/
│   ├── README.md                    # Detailed mission & setup guide
│   ├── project_architecture.md      # System & Star Schema architecture diagrams
│   ├── project_documentation.md     # Full technical report & Live Incident playbooks
│   ├── investigation_answers.md     # Answers to investigation questions 46–55
│   └── execution_steps.md
├── .env.example
├── .gitignore
└── requirements.txt
```

---

## Quick Run Order

### Python Pipeline
```powershell
pip install -r requirements.txt
python python/run_pipeline.py
```

### MySQL (`Banking_Transaction_System` — Workbench)
1. `sql/create_database.sql`
2. `sql/create_tables.sql`
3. `sql/load_data_inserts/01_load_branches_customers_accounts.sql` through `04_load_transactions_part3.sql`
4. `sql/validation_queries.sql`
5. `sql/investigation_queries.sql` (`Q01`–`Q15`)
6. `sql/detection_rules.sql` (`R01`–`R07` + unified scoring)

---

## Key Documentation Links
- [Full Project Report & Live Incidents](documentation/project_documentation.md)
- [Architecture Diagram](documentation/project_architecture.md)
- [Detailed Setup README](documentation/README.md)
- [Investigation Q&A (Questions 46–55)](documentation/investigation_answers.md)
- [Data Quality & Processing Summary](reports/processing_summary.csv)
- [All 13 Execution Screenshots](reports/screenshots/)
