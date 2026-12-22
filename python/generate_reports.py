"""
Report Generator & Power BI Dashboard Data Exporter (Missions 04 & 05)
======================================================================
Generates:
  1. reports/transaction_investigation_report.csv (enriched analyst triage table)
  2. dashboard/dashboard_data/*.csv (clean star-schema tables for Power BI)
  3. Runs local SQL verification of key investigation queries against the loaded
     SQLite mirror (when MySQL is unavailable) and logs real sample outputs.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Dict

import pandas as pd

from config import (
    CLEANED_ACCOUNTS_CSV,
    CLEANED_BRANCHES_CSV,
    CLEANED_CUSTOMERS_CSV,
    CLEANED_TRANSACTIONS_CSV,
    DASHBOARD_DATA_DIR,
    REPORTS_DIR,
    RISK_CLASSIFICATION_REPORT_CSV,
    SQLITE_FALLBACK_PATH,
    SUSPICIOUS_ACTIVITY_REPORT_CSV,
    TRANSACTION_INVESTIGATION_REPORT_CSV,
    get_logger,
)

logger = get_logger("generate_reports")


def build_investigation_report(
    transactions_df: pd.DataFrame,
    accounts_df: pd.DataFrame,
    customers_df: pd.DataFrame,
    branches_df: pd.DataFrame,
    risk_df: pd.DataFrame,
) -> pd.DataFrame:
    """Build unified analyst investigation report merging transaction, account, customer, branch & risk info."""
    branch_lookup = branches_df[["branch_name", "branch_id", "city", "state", "branch_manager"]].rename(
        columns={"city": "branch_city", "state": "branch_state"}
    )
    cust_lookup = customers_df[["customer_id", "customer_name", "city", "state"]].rename(
        columns={"city": "customer_city", "state": "customer_state"}
    )
    acc_enriched = (
        accounts_df[["account_id", "customer_id", "account_type", "branch_name", "account_status", "available_balance"]]
        .merge(cust_lookup, on="customer_id", how="left")
        .merge(branch_lookup, on="branch_name", how="left")
    )
    acc_enriched["branch_id"] = acc_enriched["branch_id"].fillna("UNMATCHED")

    inv = transactions_df.merge(acc_enriched, on="account_id", how="left")

    if len(risk_df):
        inv = inv.merge(
            risk_df[
                [
                    "transaction_id",
                    "triggered_rules",
                    "rules_triggered_count",
                    "total_risk_score",
                    "risk_category",
                    "combined_reasons",
                ]
            ],
            on="transaction_id",
            how="left",
        )
    else:
        inv["triggered_rules"] = "None"
        inv["rules_triggered_count"] = 0
        inv["total_risk_score"] = 0
        inv["risk_category"] = "Normal"
        inv["combined_reasons"] = "No rule triggered"

    inv["triggered_rules"] = inv["triggered_rules"].fillna("None")
    inv["rules_triggered_count"] = inv["rules_triggered_count"].fillna(0).astype(int)
    inv["total_risk_score"] = inv["total_risk_score"].fillna(0).astype(int)
    inv["risk_category"] = inv["risk_category"].fillna("Normal")
    inv["is_suspicious"] = inv["rules_triggered_count"] > 0
    inv["combined_reasons"] = inv["combined_reasons"].fillna("No rule triggered")

    inv["investigation_priority"] = inv["risk_category"].map(
        {
            "High Risk": "P1 - Immediate Review (SLA 4h)",
            "Medium Risk": "P2 - Priority Review (SLA 24h)",
            "Low Risk": "P3 - Routine Monitoring (SLA 72h)",
            "Normal": "No Alert",
        }
    )

    cols = [
        "transaction_id", "account_id", "customer_id", "customer_name",
        "branch_id", "branch_name", "account_type", "account_status",
        "transaction_date", "transaction_time", "transaction_type",
        "transaction_amount", "transaction_mode", "merchant_name",
        "transaction_location", "transaction_status", "is_refund_reversal",
        "is_suspicious", "triggered_rules", "rules_triggered_count",
        "total_risk_score", "risk_category", "investigation_priority",
        "combined_reasons", "data_quality_status",
    ]
    inv = inv[cols]
    inv.to_csv(TRANSACTION_INVESTIGATION_REPORT_CSV, index=False)
    logger.info("Exported transaction investigation report: %d rows", len(inv))
    return inv


def export_powerbi_star_schema(
    inv_df: pd.DataFrame,
    accounts_df: pd.DataFrame,
    customers_df: pd.DataFrame,
    branches_df: pd.DataFrame,
    susp_df: pd.DataFrame,
) -> None:
    """Export clean star-schema CSV tables optimized for Power BI Desktop import."""
    # Dim_Date
    dt_series = pd.to_datetime(inv_df["transaction_date"])
    full_dates = pd.date_range(dt_series.min(), dt_series.max(), freq="D")
    dim_date = pd.DataFrame(
        {
            "date": full_dates.strftime("%Y-%m-%d"),
            "date_key": full_dates.strftime("%Y%m%d").astype(int),
            "year": full_dates.year,
            "quarter": "Q" + full_dates.quarter.astype(str),
            "month_number": full_dates.month,
            "month_name": full_dates.strftime("%b"),
            "year_month": full_dates.strftime("%Y-%m"),
            "day": full_dates.day,
            "day_of_week": full_dates.strftime("%A"),
            "is_weekend": (full_dates.day_of_week >= 5).astype(int),
        }
    )
    dim_date.to_csv(DASHBOARD_DATA_DIR / "dim_date.csv", index=False)

    # Dim_Branches (include UNMATCHED placeholder so referential joins never lose rows)
    dim_branches = branches_df[["branch_id", "branch_name", "city", "state", "branch_manager"]].copy()
    unmatched_row = pd.DataFrame(
        [
            {
                "branch_id": "UNMATCHED",
                "branch_name": "Unmatched / Legacy Branch",
                "city": "Unknown",
                "state": "Unknown",
                "branch_manager": "Unassigned",
            }
        ]
    )
    dim_branches = pd.concat([dim_branches, unmatched_row], ignore_index=True)
    dim_branches.to_csv(DASHBOARD_DATA_DIR / "dim_branches.csv", index=False)

    # Dim_Customers
    dim_customers = customers_df[
        ["customer_id", "customer_name", "city", "state", "registration_date"]
    ].copy()
    dim_customers.to_csv(DASHBOARD_DATA_DIR / "dim_customers.csv", index=False)

    # Dim_Accounts
    valid_branch_names = set(branches_df["branch_name"])
    dim_accounts = accounts_df[
        ["account_id", "customer_id", "account_type", "branch_name", "account_open_date", "account_status", "available_balance"]
    ].copy()
    dim_accounts["branch_name_clean"] = dim_accounts["branch_name"].where(
        dim_accounts["branch_name"].isin(valid_branch_names),
        "Unmatched / Legacy Branch",
    )
    br_map = dict(zip(dim_branches["branch_name"], dim_branches["branch_id"]))
    dim_accounts["branch_id"] = dim_accounts["branch_name_clean"].map(br_map).fillna("UNMATCHED")
    dim_accounts.to_csv(DASHBOARD_DATA_DIR / "dim_accounts.csv", index=False)

    # Fact_Transactions
    fact_tx = inv_df[
        [
            "transaction_id", "account_id", "customer_id", "branch_id",
            "transaction_date", "transaction_time", "transaction_type",
            "transaction_amount", "transaction_mode", "merchant_name",
            "transaction_location", "transaction_status", "is_refund_reversal",
            "is_suspicious", "rules_triggered_count", "total_risk_score", "risk_category",
        ]
    ].copy()
    fact_tx["date_key"] = pd.to_datetime(fact_tx["transaction_date"]).dt.strftime("%Y%m%d").astype(int)
    fact_tx["debit_amount"] = fact_tx["transaction_amount"].where(fact_tx["transaction_type"] == "Debit", 0.0)
    fact_tx["credit_amount"] = fact_tx["transaction_amount"].where(fact_tx["transaction_type"] == "Credit", 0.0)
    fact_tx.to_csv(DASHBOARD_DATA_DIR / "fact_transactions.csv", index=False)

    # Fact_Suspicious_Alerts (rule-level grain for "Suspicious Transactions by Detection Rule")
    if len(susp_df):
        fact_alerts = susp_df.merge(
            inv_df[["transaction_id", "branch_id", "transaction_mode"]],
            on="transaction_id",
            how="left",
            suffixes=("", "_inv"),
        )
        if "transaction_mode_inv" in fact_alerts.columns:
            fact_alerts["transaction_mode"] = fact_alerts["transaction_mode"].fillna(fact_alerts["transaction_mode_inv"])
            fact_alerts = fact_alerts.drop(columns=["transaction_mode_inv"])
        fact_alerts["date_key"] = pd.to_datetime(fact_alerts["transaction_date"]).dt.strftime("%Y%m%d").astype(int)
        keep_alert_cols = [
            "transaction_id", "account_id", "branch_id", "date_key",
            "transaction_date", "transaction_time", "transaction_amount",
            "transaction_mode", "detection_rule", "rule_name",
            "rule_score", "risk_category", "reason_for_flagging",
        ]
        fact_alerts[[c for c in keep_alert_cols if c in fact_alerts.columns]].to_csv(
            DASHBOARD_DATA_DIR / "fact_suspicious_alerts.csv", index=False
        )

    # Pre-aggregated monthly summary for quick validation & executive card checks
    inv_df_tmp = inv_df.copy()
    inv_df_tmp["year_month"] = pd.to_datetime(inv_df_tmp["transaction_date"]).dt.strftime("%Y-%m")
    monthly = (
        inv_df_tmp.groupby("year_month")
        .agg(
            total_transactions=("transaction_id", "count"),
            debit_amount=("transaction_amount", lambda s: round(s[inv_df_tmp.loc[s.index, "transaction_type"] == "Debit"].sum(), 2)),
            credit_amount=("transaction_amount", lambda s: round(s[inv_df_tmp.loc[s.index, "transaction_type"] == "Credit"].sum(), 2)),
            failed_transactions=("transaction_status", lambda s: int((s == "Failed").sum())),
            suspicious_transactions=("is_suspicious", "sum"),
            high_risk_transactions=("risk_category", lambda s: int((s == "High Risk").sum())),
        )
        .reset_index()
    )
    monthly.to_csv(DASHBOARD_DATA_DIR / "agg_monthly_summary.csv", index=False)
    logger.info("Exported Power BI star-schema datasets into %s", DASHBOARD_DATA_DIR)


def verify_sql_investigation_outputs() -> Dict[str, pd.DataFrame]:
    """
    Execute SQLite-compatible equivalents of the 15 investigation queries against
    the loaded SQLite verification mirror and save sample outputs to JSON for docs.
    """
    if not SQLITE_FALLBACK_PATH.exists():
        logger.info("SQLite verification DB not present; skipping offline SQL snapshot.")
        return {}

    conn = sqlite3.connect(SQLITE_FALLBACK_PATH)
    queries = {
        "Q01_txns_per_account": """
            SELECT account_id, COUNT(*) AS total_transactions,
                   ROUND(SUM(transaction_amount), 2) AS total_volume
            FROM Transactions GROUP BY account_id
            ORDER BY total_transactions DESC LIMIT 10
        """,
        "Q02_top10_accounts": """
            SELECT a.account_id, c.customer_name, a.account_type, COUNT(t.transaction_id) AS txn_count
            FROM Accounts a
            JOIN Customers c ON a.customer_id = c.customer_id
            JOIN Transactions t ON a.account_id = t.account_id
            GROUP BY a.account_id, c.customer_name, a.account_type
            ORDER BY txn_count DESC LIMIT 10
        """,
        "Q03_debit_per_customer": """
            SELECT c.customer_id, c.customer_name, ROUND(SUM(t.transaction_amount), 2) AS total_debit
            FROM Customers c
            JOIN Accounts a ON c.customer_id = a.customer_id
            JOIN Transactions t ON a.account_id = t.account_id
            WHERE t.transaction_type = 'Debit'
            GROUP BY c.customer_id, c.customer_name
            ORDER BY total_debit DESC LIMIT 10
        """,
        "Q04_credit_per_customer": """
            SELECT c.customer_id, c.customer_name, ROUND(SUM(t.transaction_amount), 2) AS total_credit
            FROM Customers c
            JOIN Accounts a ON c.customer_id = a.customer_id
            JOIN Transactions t ON a.account_id = t.account_id
            WHERE t.transaction_type = 'Credit'
            GROUP BY c.customer_id, c.customer_name
            ORDER BY total_credit DESC LIMIT 10
        """,
        "Q05_activity_by_mode": """
            SELECT transaction_mode, COUNT(*) AS txn_count,
                   ROUND(SUM(transaction_amount), 2) AS total_amount,
                   ROUND(AVG(transaction_amount), 2) AS avg_amount
            FROM Transactions GROUP BY transaction_mode ORDER BY txn_count DESC
        """,
        "Q06_branch_activity": """
            SELECT COALESCE(b.branch_name, 'Unmatched: ' || a.branch_name) AS branch_name,
                   COUNT(t.transaction_id) AS txn_count,
                   ROUND(SUM(t.transaction_amount), 2) AS total_amount
            FROM Accounts a
            LEFT JOIN Branches b ON a.branch_name = b.branch_name
            LEFT JOIN Transactions t ON a.account_id = t.account_id
            GROUP BY 1 ORDER BY txn_count DESC LIMIT 10
        """,
        "Q07_failed_by_account": """
            SELECT account_id, COUNT(*) AS failed_count,
                   ROUND(SUM(transaction_amount), 2) AS failed_amount
            FROM Transactions WHERE transaction_status = 'Failed'
            GROUP BY account_id ORDER BY failed_count DESC LIMIT 10
        """,
        "Q08_high_daily_debit": """
            WITH daily AS (
                SELECT account_id, transaction_date, SUM(transaction_amount) AS daily_debit
                FROM Transactions WHERE transaction_type = 'Debit'
                GROUP BY account_id, transaction_date
            )
            SELECT account_id, transaction_date, ROUND(daily_debit, 2) AS daily_debit
            FROM daily WHERE daily_debit > 100000
            ORDER BY daily_debit DESC LIMIT 10
        """,
        "Q09_zero_txn_accounts": """
            SELECT COUNT(*) AS zero_txn_account_count
            FROM Accounts a
            LEFT JOIN Transactions t ON a.account_id = t.account_id
            WHERE t.transaction_id IS NULL
        """,
        "Q10_daily_trends_recent": """
            SELECT transaction_date, COUNT(*) AS txn_count,
                   ROUND(SUM(transaction_amount), 2) AS total_amount
            FROM Transactions GROUP BY transaction_date
            ORDER BY transaction_date DESC LIMIT 10
        """,
        "Q11_monthly_trends": """
            SELECT SUBSTR(transaction_date, 1, 7) AS year_month,
                   COUNT(*) AS txn_count,
                   ROUND(SUM(CASE WHEN transaction_type='Debit' THEN transaction_amount ELSE 0 END), 2) AS debit_total,
                   ROUND(SUM(CASE WHEN transaction_type='Credit' THEN transaction_amount ELSE 0 END), 2) AS credit_total
            FROM Transactions GROUP BY 1 ORDER BY 1
        """,
        "Q12_top_customers": """
            SELECT c.customer_id, c.customer_name, COUNT(t.transaction_id) AS txn_count,
                   ROUND(SUM(t.transaction_amount), 2) AS total_volume
            FROM Customers c
            JOIN Accounts a ON c.customer_id = a.customer_id
            JOIN Transactions t ON a.account_id = t.account_id
            GROUP BY c.customer_id, c.customer_name
            ORDER BY txn_count DESC LIMIT 10
        """,
        "Q13_multi_location_accounts": """
            SELECT account_id, COUNT(DISTINCT transaction_location) AS distinct_cities,
                   COUNT(*) AS total_txns
            FROM Transactions GROUP BY account_id
            HAVING COUNT(DISTINCT transaction_location) >= 4
            ORDER BY distinct_cities DESC, total_txns DESC LIMIT 10
        """,
        "Q14_repeated_failed": """
            SELECT account_id, COUNT(*) AS failed_count
            FROM Transactions WHERE transaction_status = 'Failed'
            GROUP BY account_id HAVING COUNT(*) >= 3
            ORDER BY failed_count DESC LIMIT 10
        """,
        "Q15_mom_growth_accounts": """
            WITH monthly AS (
                SELECT account_id, SUBSTR(transaction_date, 1, 7) AS ym, COUNT(*) AS cnt
                FROM Transactions GROUP BY account_id, ym
            ), lagged AS (
                SELECT account_id, ym, cnt,
                       LAG(cnt) OVER (PARTITION BY account_id ORDER BY ym) AS prev_cnt
                FROM monthly
            )
            SELECT account_id, ym, cnt, prev_cnt, (cnt - prev_cnt) AS mom_increase
            FROM lagged WHERE prev_cnt IS NOT NULL AND cnt > prev_cnt
            ORDER BY mom_increase DESC LIMIT 10
        """,
    }

    results: Dict[str, pd.DataFrame] = {}
    json_dump: Dict[str, list] = {}
    for key, q in queries.items():
        res_df = pd.read_sql_query(q, conn)
        results[key] = res_df
        json_dump[key] = res_df.to_dict(orient="records")

    conn.close()
    snapshot_path = REPORTS_DIR / "sql_verification_outputs.json"
    snapshot_path.write_text(json.dumps(json_dump, indent=2), encoding="utf-8")
    logger.info("Saved verified SQL investigation outputs to %s", snapshot_path)
    return results


def run_report_generation() -> None:
    logger.info("=== Generating Investigation Reports & Power BI Data Exports ===")
    transactions_df = pd.read_csv(CLEANED_TRANSACTIONS_CSV)
    accounts_df = pd.read_csv(CLEANED_ACCOUNTS_CSV)
    customers_df = pd.read_csv(CLEANED_CUSTOMERS_CSV)
    branches_df = pd.read_csv(CLEANED_BRANCHES_CSV)
    susp_df = pd.read_csv(SUSPICIOUS_ACTIVITY_REPORT_CSV)
    risk_df = pd.read_csv(RISK_CLASSIFICATION_REPORT_CSV)

    inv_df = build_investigation_report(transactions_df, accounts_df, customers_df, branches_df, risk_df)
    export_powerbi_star_schema(inv_df, accounts_df, customers_df, branches_df, susp_df)
    verify_sql_investigation_outputs()

    print("\n=== REPORTS & POWER BI EXPORTS COMPLETE ===")
    print(f"transaction_investigation_report.csv : {len(inv_df):,} rows")
    print(f"Power BI dashboard_data CSVs         : {len(list(DASHBOARD_DATA_DIR.glob('*.csv')))} files")


if __name__ == "__main__":
    run_report_generation()
