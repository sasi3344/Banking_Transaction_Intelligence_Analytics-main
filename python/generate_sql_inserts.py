"""Generate Workbench-friendly batched pure-SQL INSERT files (no LOCAL INFILE needed).

Reads cleaned_data/cleaned_*.csv and writes:
  - sql/load_data_inserts/01_load_branches_customers_accounts.sql  (3,032 rows)
  - sql/load_data_inserts/02_load_transactions_part1.sql          (10,000 rows)
  - sql/load_data_inserts/03_load_transactions_part2.sql          (10,000 rows)
  - sql/load_data_inserts/04_load_transactions_part3.sql           (7,905 rows)
"""

from __future__ import annotations

from pathlib import Path
from typing import List

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
CLEAN_DIR = BASE_DIR / "cleaned_data"
OUT_DIR = BASE_DIR / "sql" / "load_data_inserts"

BATCH_SIZE = 500


def sql_str(value: object) -> str:
    if pd.isna(value):
        return "NULL"
    text = str(value).replace("\\", "\\\\").replace("'", "''")
    return f"'{text}'"


def sql_num(value: object, decimals: int = 2) -> str:
    if pd.isna(value):
        return "NULL"
    return f"{float(value):.{decimals}f}"


def sql_bool(value: object) -> str:
    if pd.isna(value):
        return "0"
    if isinstance(value, bool):
        return "1" if value else "0"
    return "1" if str(value).strip().lower() in ("true", "1", "yes") else "0"


def batched_inserts(table: str, cols: List[str], rows: List[str], batch_size: int = BATCH_SIZE) -> List[str]:
    col_str = ", ".join(cols)
    stmts: List[str] = []
    for i in range(0, len(rows), batch_size):
        chunk = rows[i : i + batch_size]
        stmts.append(f"INSERT IGNORE INTO {table} ({col_str}) VALUES\n" + ",\n".join(chunk) + ";")
    return stmts


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    branches = pd.read_csv(CLEAN_DIR / "cleaned_branches.csv")
    customers = pd.read_csv(CLEAN_DIR / "cleaned_customers.csv")
    accounts = pd.read_csv(CLEAN_DIR / "cleaned_accounts.csv")
    txns = pd.read_csv(CLEAN_DIR / "cleaned_transactions.csv")

    # 1. Master tables (Branches + Customers + Accounts)
    master_lines: List[str] = [
        "-- Day 02 Data Load (Part 1/4): Branches, Customers, and Accounts",
        "-- Safe to re-run (uses INSERT IGNORE).",
        "USE Banking_Transaction_System;",
        "",
    ]

    br_rows = [
        f"({sql_str(r.branch_id)}, {sql_str(r.branch_name)}, {sql_str(r.city)}, "
        f"{sql_str(r.state)}, {sql_str(r.branch_manager)})"
        for r in branches.itertuples(index=False)
    ]
    master_lines.extend(
        batched_inserts("Branches", ["branch_id", "branch_name", "city", "state", "branch_manager"], br_rows)
    )
    master_lines.append("")

    cust_rows = [
        f"({sql_str(r.customer_id)}, {sql_str(r.customer_name)}, {sql_str(r.email)}, "
        f"{sql_str(r.phone_number)}, {sql_str(r.city)}, {sql_str(r.state)}, {sql_str(r.registration_date)})"
        for r in customers.itertuples(index=False)
    ]
    master_lines.extend(
        batched_inserts(
            "Customers",
            ["customer_id", "customer_name", "email", "phone_number", "city", "state", "registration_date"],
            cust_rows,
        )
    )
    master_lines.append("")

    acct_rows = [
        f"({sql_str(r.account_id)}, {sql_str(r.customer_id)}, {sql_str(r.account_type)}, "
        f"{sql_str(r.branch_name)}, {sql_str(r.account_open_date)}, {sql_str(r.account_status)}, "
        f"{sql_num(r.available_balance, 2)})"
        for r in accounts.itertuples(index=False)
    ]
    master_lines.extend(
        batched_inserts(
            "Accounts",
            [
                "account_id", "customer_id", "account_type", "branch_name",
                "account_open_date", "account_status", "available_balance",
            ],
            acct_rows,
        )
    )

    p1 = OUT_DIR / "01_load_branches_customers_accounts.sql"
    p1.write_text("\n".join(master_lines) + "\n", encoding="utf-8")
    print(f"Wrote {p1.name}: {len(br_rows)} branches, {len(cust_rows)} customers, {len(acct_rows)} accounts ({p1.stat().st_size:,} bytes)")

    # 2. Transactions split into chunks of 10,000 rows for smooth Workbench execution
    txn_cols = [
        "transaction_id", "account_id", "transaction_date", "transaction_time",
        "transaction_type", "transaction_amount", "transaction_mode", "merchant_name",
        "transaction_location", "transaction_status", "original_amount",
        "is_refund_reversal", "is_inactive_or_blocked_account", "data_quality_status",
    ]
    txn_rows = [
        f"({sql_str(r.transaction_id)}, {sql_str(r.account_id)}, {sql_str(r.transaction_date)}, "
        f"{sql_str(r.transaction_time)}, {sql_str(r.transaction_type)}, {sql_num(r.transaction_amount, 2)}, "
        f"{sql_str(r.transaction_mode)}, {sql_str(r.merchant_name)}, {sql_str(r.transaction_location)}, "
        f"{sql_str(r.transaction_status)}, {sql_num(r.original_amount, 2)}, "
        f"{sql_bool(r.is_refund_reversal)}, {sql_bool(r.is_inactive_or_blocked_account)}, "
        f"{sql_str(r.data_quality_status)})"
        for r in txns.itertuples(index=False)
    ]

    chunk_size = 10000
    part_num = 2
    for start in range(0, len(txn_rows), chunk_size):
        chunk = txn_rows[start : start + chunk_size]
        lines: List[str] = [
            f"-- Day 02 Data Load (Part {part_num}/4): Transactions rows {start + 1}..{start + len(chunk)}",
            "-- Safe to re-run (uses INSERT IGNORE).",
            "USE Banking_Transaction_System;",
            "",
        ]
        lines.extend(batched_inserts("Transactions", txn_cols, chunk))
        out_file = OUT_DIR / f"0{part_num}_load_transactions_part{part_num - 1}.sql"
        out_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Wrote {out_file.name}: {len(chunk)} transactions ({out_file.stat().st_size:,} bytes)")
        part_num += 1

    print("\nAll Workbench SQL insert files generated cleanly.")


if __name__ == "__main__":
    main()
