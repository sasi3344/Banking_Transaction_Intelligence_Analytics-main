# Power BI Dashboard Requirements & Build Guide

## Dashboard Title
**BANKING TRANSACTION INTELLIGENCE DASHBOARD**

> **Note on `.pbix` Artifact:** Automated Power BI Desktop binary generation (`.pbix`) is not available in this CLI environment. Per project guidelines, no fake `.pbix` file was created. Everything needed to build the interactive `.pbix` cleanly in ~10 minutes is ready inside `dashboard/dashboard_data/` and `dashboard/powerbi_measures.dax`.

---

## 1. Star-Schema Data Sources (`dashboard/dashboard_data/`)

| Table Name | Type | Grain | Primary Key / Key Columns |
|---|---|---|---|
| `fact_transactions.csv` | Fact | 1 row per cleaned transaction | `transaction_id`, `account_id`, `customer_id`, `branch_id`, `date_key` |
| `fact_suspicious_alerts.csv` | Fact | 1 row per `transaction_id × detection_rule` | `transaction_id`, `account_id`, `branch_id`, `date_key`, `detection_rule` |
| `dim_date.csv` | Dimension | 1 row per calendar day | `date_key` (PK), `date` |
| `dim_branches.csv` | Dimension | 1 row per branch (+ `UNMATCHED` row) | `branch_id` (PK) |
| `dim_customers.csv` | Dimension | 1 row per customer | `customer_id` (PK) |
| `dim_accounts.csv` | Dimension | 1 row per account | `account_id` (PK), `customer_id`, `branch_id` |
| `agg_monthly_summary.csv` | QA / Ref | 1 row per `year_month` | Reconciliation cross-check table |

---

## 2. Data Model Relationships (Model View)

Configure these **One-to-Many (1:*) Single-Direction** relationships:

1. `dim_date[date_key]` (**1**) → `fact_transactions[date_key]` (**\***) — Active
2. `dim_date[date_key]` (**1**) → `fact_suspicious_alerts[date_key]` (**\***) — Active
3. `dim_branches[branch_id]` (**1**) → `fact_transactions[branch_id]` (**\***) — Active
4. `dim_branches[branch_id]` (**1**) → `fact_suspicious_alerts[branch_id]` (**\***) — Active
5. `dim_accounts[account_id]` (**1**) → `fact_transactions[account_id]` (**\***) — Active
6. `dim_customers[customer_id]` (**1**) → `dim_accounts[customer_id]` (**\***) — Active (or inactive direct to `fact_transactions[customer_id]` if slicing by customer attributes directly)

Mark `dim_date` as a **Date Table** using column `dim_date[date]`.
Hide foreign key columns (`date_key`, `branch_id`, `customer_id` on fact tables) from Report View for clean UX.

---

## 3. KPI Cards (Top Ribbon)

| # | KPI Label | DAX Measure (`powerbi_measures.dax`) | Format |
|---|---|---|---|
| 1 | Total Transaction Count | `[Total Transaction Count]` | `#,0` |
| 2 | Total Debit Amount | `[Total Debit Amount]` | `₹#,0.00` |
| 3 | Total Credit Amount | `[Total Credit Amount]` | `₹#,0.00` |
| 4 | Failed Transaction Count | `[Failed Transaction Count]` | `#,0` |
| 5 | Suspicious Transaction Count | `[Suspicious Transaction Count]` | `#,0` |
| 6 | High-Risk Transaction Count | `[High-Risk Transaction Count]` | `#,0` |

---

## 4. Required Visualisations

| # | Visual Title | Visual Type | Axis / Legend | Values / Tooltips |
|---|---|---|---|---|
| 1 | Daily Transaction Trends | Line Chart | X: `dim_date[date]` | Y: `[Total Transaction Count]`, Tooltips: `[Total Debit Amount]`, `[Total Credit Amount]`, `[Failed Transaction Count]` |
| 2 | Monthly Transaction Trends | Line Chart | X: `dim_date[year_month]` (sorted by `year_month`) | Y: `[Total Debit Amount]`, `[Total Credit Amount]` |
| 3 | Top 10 Active Accounts | Clustered Bar Chart | Y: `fact_transactions[account_id]` (Top N = 10 by `[Total Transaction Count]`) | X: `[Total Transaction Count]`, Tooltips: `[Total Transaction Volume]`, `[Suspicious Transaction Count]` |
| 4 | Transaction Mode Analysis | Donut Chart | Legend: `fact_transactions[transaction_mode]` | Values: `[Total Transaction Count]`, Tooltip: `[Total Transaction Volume]`, `[Failed Transaction Rate %]` |
| 5 | Failed Transactions | Clustered Column Chart | X: `dim_date[year_month]` (or `transaction_mode`) | Y: `[Failed Transaction Count]`, Tooltip: `[Failed Transaction Rate %]` |
| 6 | Risk Category Distribution | Donut Chart | Legend: `fact_transactions[risk_category]` (Filter out `Normal` or toggle) | Values: `[Suspicious Transaction Count]`, Tooltip: `[Suspicious Exposure Amount]` |
| 7 | Branch-Wise Transaction Activity | Clustered Bar Chart | Y: `dim_branches[branch_name]` | X: `[Total Transaction Volume]` (or `[Total Transaction Count]`), Tooltip: `[Failed Transaction Count]` |
| 8 | Suspicious Transactions by Detection Rule | Clustered Bar Chart | Y: `fact_suspicious_alerts[detection_rule]` + `rule_name` | X: `[Total Rule Alerts]`, Color: `fact_suspicious_alerts[risk_category]` |

---

## 5. Interactive Slicers (Right or Top Filter Panel)

1. **Transaction Date** — `dim_date[date]` (Between / Date Range slider)
2. **Branch** — `dim_branches[branch_name]` (Dropdown with Search enabled)
3. **Transaction Mode** — `fact_transactions[transaction_mode]` (Tile or Dropdown multi-select)
4. **Risk Category** — `fact_transactions[risk_category]` (Tile slicer: `High Risk`, `Medium Risk`, `Low Risk`, `Normal`)

---

## 6. Recommended Multi-Page Layout (16:9 Canvas — 1280 × 720)

### Page 1: Executive Overview
```
+-----------------------------------------------------------------------------+
|  BANKING TRANSACTION INTELLIGENCE DASHBOARD           [Slicer Toggle Icon]  |
+------------+------------+------------+------------+------------+------------+
| Total Txns | Debit Amt  | Credit Amt | Failed Txn | Suspicious | High Risk  |
+--------------------------------------+--------------------------------------+
|  [Slicers: Date | Branch | Mode | Risk Category]                            |
+--------------------------------------+--------------------------------------+
| Daily Transaction Trends (Line)      | Monthly Debit vs Credit (Line)       |
+--------------------------------------+--------------------------------------+
| Transaction Mode Analysis (Donut)    | Failed Transactions (Column)         |
+--------------------------------------+--------------------------------------+
```

### Page 2: Fraud & Suspicious Activity Investigation
```
+-----------------------------------------------------------------------------+
|  SUSPICIOUS ACTIVITY & RISK MONITORING                                      |
+------------------+------------------+------------------+--------------------+
| Total Rule Alert | Flagged Accounts | High-Risk Amt    | Multi-Rule Alerts  |
+------------------+------------------+------------------+--------------------+
| Suspicious by Detection Rule (Bar)   | Risk Category Distribution (Donut)   |
+--------------------------------------+--------------------------------------+
| Top 10 Active Accounts (Bar)         | Branch-Wise Activity (Bar)           |
+--------------------------------------+--------------------------------------+
| Detailed Alert Triage Table (txn_id, account_id, rules, risk, reason)       |
+-----------------------------------------------------------------------------+
```

### Suggested Color Palette (Executive Banking Theme)
- Primary Navy: `#0F2A4A`
- Secondary Slate Blue: `#2E6DA4`
- Credit / Healthy Teal: `#149B8E`
- Debit / Neutral Steel: `#4F6D8A`
- Low Risk Amber-Yellow: `#F0AD4E`
- Medium Risk Orange: `#E67E22`
- High Risk Crimson: `#C0392B`
- Canvas Background: `#F5F7FA`

---

## 7. Step-by-Step Build Instructions in Power BI Desktop

1. Open **Power BI Desktop** → **Get Data** → **Text/CSV**.
2. Import all 7 CSVs from `Banking_Transaction_Intelligence/dashboard/dashboard_data/`.
   - Confirm data types: `date` as **Date**, `date_key` as **Whole Number**, amounts as **Decimal Number**, boolean flags as **True/False**.
3. Switch to **Model View** and verify/create the 6 relationships in Section 2.
4. Select `dim_date` → **Table Tools** → **Mark as date table** → pick `date`.
5. Create a blank **Measures** table (`Home → Enter Data → "_Measures"`) and paste every measure from `dashboard/powerbi_measures.dax`.
6. Build Page 1 and Page 2 visuals following Sections 3–6, applying the banking palette and enabling **Drill-Through** on `account_id` / `transaction_id` for analyst investigation.
7. Cross-check KPI cards against `sql/validation_queries.sql` Query #7 and `agg_monthly_summary.csv`.
8. Save as `dashboard/Banking_Transaction_Intelligence.pbix`.

> **Important Compliance Disclaimer:** Alerts displayed in this dashboard indicate suspicious activity patterns for human analyst review — they are **not** confirmed fraud.
