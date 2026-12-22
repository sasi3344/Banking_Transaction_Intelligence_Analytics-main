"""
Data Exploration Module (Mission 01 - Step 1)
=============================================
Imports all four raw banking datasets and produces a comprehensive diagnostic
summary covering shape, columns, data types, missing values, duplicates,
referential integrity, domain values, negative amounts, date format anomalies,
and transactions linked to Inactive or Blocked accounts.
"""

from __future__ import annotations

from typing import Dict, Any

import pandas as pd

from config import (
    RAW_ACCOUNTS_CSV,
    RAW_BRANCHES_CSV,
    RAW_CUSTOMERS_CSV,
    RAW_TRANSACTIONS_CSV,
    VALID_ACCOUNT_STATUSES,
    VALID_ACCOUNT_TYPES,
    VALID_TRANSACTION_MODES,
    VALID_TRANSACTION_STATUSES,
    VALID_TRANSACTION_TYPES,
    get_logger,
)

logger = get_logger("data_exploration")


def load_raw_datasets() -> Dict[str, pd.DataFrame]:
    """Load all four raw CSV datasets as DataFrames preserving raw strings."""
    datasets = {
        "branches": pd.read_csv(RAW_BRANCHES_CSV),
        "customers": pd.read_csv(RAW_CUSTOMERS_CSV),
        "accounts": pd.read_csv(RAW_ACCOUNTS_CSV),
        "transactions": pd.read_csv(RAW_TRANSACTIONS_CSV, dtype={"transaction_date": str, "transaction_time": str}),
    }
    for name, df in datasets.items():
        logger.info("Loaded raw %s: shape=%s", name, df.shape)
    return datasets


def profile_dataframe(name: str, df: pd.DataFrame) -> Dict[str, Any]:
    """Return structural statistics for a single DataFrame."""
    return {
        "dataset": name,
        "rows": int(df.shape[0]),
        "columns": int(df.shape[1]),
        "column_names": list(df.columns),
        "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
        "missing_values": df.isna().sum().to_dict(),
        "total_missing_cells": int(df.isna().sum().sum()),
        "exact_duplicate_rows": int(df.duplicated().sum()),
    }


def explore_datasets(datasets: Dict[str, pd.DataFrame] | None = None, print_report: bool = True) -> Dict[str, Any]:
    """Run full exploratory profiling and referential/domain integrity checks."""
    if datasets is None:
        datasets = load_raw_datasets()

    branches = datasets["branches"]
    customers = datasets["customers"]
    accounts = datasets["accounts"]
    transactions = datasets["transactions"]

    profiles = {name: profile_dataframe(name, df) for name, df in datasets.items()}

    # Primary key duplicate checks
    dup_branch_ids = int(branches.duplicated(subset=["branch_id"]).sum())
    dup_customer_ids = int(customers.duplicated(subset=["customer_id"]).sum())
    dup_account_ids = int(accounts.duplicated(subset=["account_id"]).sum())
    dup_txn_ids = int(transactions.duplicated(subset=["transaction_id"]).sum())

    # Referential integrity checks
    valid_customers = set(customers["customer_id"].dropna().astype(str).str.strip())
    valid_accounts = set(accounts["account_id"].dropna().astype(str).str.strip())
    valid_branches = set(branches["branch_name"].dropna().astype(str).str.strip())

    orphan_acc_customers = int(
        (~accounts["customer_id"].fillna("").astype(str).str.strip().isin(valid_customers)).sum()
    )
    orphan_acc_branches = int(
        (~accounts["branch_name"].fillna("").astype(str).str.strip().isin(valid_branches)).sum()
    )
    missing_txn_acc_ref = int(transactions["account_id"].isna().sum())
    invalid_txn_acc_ref = int(
        (
            transactions["account_id"].notna()
            & ~transactions["account_id"].fillna("").astype(str).str.strip().isin(valid_accounts)
        ).sum()
    )

    # Transaction anomalies
    amt_numeric = pd.to_numeric(transactions["transaction_amount"], errors="coerce")
    negative_amounts = int((amt_numeric < 0).sum())
    zero_amounts = int((amt_numeric == 0).sum())
    non_numeric_amounts = int((transactions["transaction_amount"].notna() & amt_numeric.isna()).sum())

    invalid_txn_types = int(
        (~transactions["transaction_type"].fillna("").astype(str).str.strip().isin(VALID_TRANSACTION_TYPES)).sum()
    )
    invalid_txn_modes = int(
        (~transactions["transaction_mode"].fillna("").astype(str).str.strip().isin(VALID_TRANSACTION_MODES)).sum()
    )
    invalid_txn_statuses = int(
        (~transactions["transaction_status"].fillna("").astype(str).str.strip().isin(VALID_TRANSACTION_STATUSES)).sum()
    )
    invalid_acc_types = int(
        (~accounts["account_type"].fillna("").astype(str).str.strip().isin(VALID_ACCOUNT_TYPES)).sum()
    )
    invalid_acc_statuses = int(
        (~accounts["account_status"].fillna("").astype(str).str.strip().isin(VALID_ACCOUNT_STATUSES)).sum()
    )

    # ISO date format check
    iso_date_mask = transactions["transaction_date"].fillna("").astype(str).str.match(r"^\d{4}-\d{2}-\d{2}$")
    non_iso_dates = int((~iso_date_mask).sum())

    # Transactions belonging to Inactive or Blocked accounts
    acc_status_map = dict(
        zip(
            accounts["account_id"].astype(str).str.strip(),
            accounts["account_status"].astype(str).str.strip(),
        )
    )
    txn_acc_statuses = transactions["account_id"].fillna("").astype(str).str.strip().map(acc_status_map)
    inactive_account_txns = int((txn_acc_statuses == "Inactive").sum())
    blocked_account_txns = int((txn_acc_statuses == "Blocked").sum())

    # Zero-transaction accounts
    txn_accounts = set(transactions["account_id"].dropna().astype(str).str.strip())
    zero_txn_accounts = int((~accounts["account_id"].astype(str).str.strip().isin(txn_accounts)).sum())

    summary = {
        "profiles": profiles,
        "duplicate_ids": {
            "branches": dup_branch_ids,
            "customers": dup_customer_ids,
            "accounts": dup_account_ids,
            "transactions": dup_txn_ids,
        },
        "referential_issues": {
            "accounts_missing_customer_ref": orphan_acc_customers,
            "accounts_unmatched_branch_name": orphan_acc_branches,
            "transactions_null_account_id": missing_txn_acc_ref,
            "transactions_nonexistent_account_id": invalid_txn_acc_ref,
        },
        "transaction_anomalies": {
            "negative_amounts": negative_amounts,
            "zero_amounts": zero_amounts,
            "non_numeric_amounts": non_numeric_amounts,
            "non_iso_date_values": non_iso_dates,
            "invalid_transaction_types": invalid_txn_types,
            "invalid_transaction_modes": invalid_txn_modes,
            "invalid_transaction_statuses": invalid_txn_statuses,
            "inactive_account_txns": inactive_account_txns,
            "blocked_account_txns": blocked_account_txns,
        },
        "account_anomalies": {
            "invalid_account_types": invalid_acc_types,
            "invalid_account_statuses": invalid_acc_statuses,
            "accounts_with_zero_transactions": zero_txn_accounts,
        },
    }

    if print_report:
        print("=" * 72)
        print("BANKING TRANSACTION INTELLIGENCE - RAW DATA EXPLORATION REPORT")
        print("=" * 72)
        for name, prof in profiles.items():
            print(f"\n--- {name.upper()} ---")
            print(f"Shape            : {prof['rows']:,} rows x {prof['columns']} columns")
            print(f"Exact Duplicates : {prof['exact_duplicate_rows']:,}")
            print(f"Missing Cells    : {prof['total_missing_cells']:,}")
            print("Columns & Types  :")
            for col in prof["column_names"]:
                miss = prof["missing_values"][col]
                print(f"  - {col:<22} | {prof['dtypes'][col]:<10} | missing={miss}")

        print("\n--- PRIMARY KEY DUPLICATES ---")
        for k, v in summary["duplicate_ids"].items():
            print(f"  {k:<15}: {v:,}")

        print("\n--- REFERENTIAL INTEGRITY CHECKS ---")
        for k, v in summary["referential_issues"].items():
            print(f"  {k:<38}: {v:,}")

        print("\n--- TRANSACTION ANOMALY CHECKS ---")
        for k, v in summary["transaction_anomalies"].items():
            print(f"  {k:<30}: {v:,}")

        print("\n--- ACCOUNT ANOMALY CHECKS ---")
        for k, v in summary["account_anomalies"].items():
            print(f"  {k:<34}: {v:,}")

        print("\n--- TRANSACTION STATUS BREAKDOWN (RAW) ---")
        print(transactions["transaction_status"].value_counts(dropna=False).to_string())
        print("\n--- TRANSACTION MODE BREAKDOWN (RAW) ---")
        print(transactions["transaction_mode"].value_counts(dropna=False).to_string())
        print("=" * 72)

    return summary


if __name__ == "__main__":
    explore_datasets(print_report=True)
