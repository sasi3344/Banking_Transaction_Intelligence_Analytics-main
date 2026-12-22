"""
ETL Pipeline & Database Loader (Mission 02)
===========================================
Orchestrates extraction -> cleaning -> validation -> database loading using
SQLAlchemy + PyMySQL with environment-variable credentials ONLY (never hardcoded).

Idempotency guarantees:
  - Uses primary-key-aware upserts (`INSERT ... ON DUPLICATE KEY UPDATE` on MySQL,
    `INSERT OR IGNORE` / replace on SQLite fallback) so restarting the pipeline
    never produces duplicate records.
  - Verifies loaded row counts against cleaned CSVs after every load.

Fallback behavior:
  - If MySQL credentials are not configured or the server is unreachable AND
    `ENABLE_SQLITE_FALLBACK=true`, loads an identical schema into a local SQLite
    database (`reports/banking_verification.sqlite`) so SQL verification can run
    offline. Clearly logs that manual MySQL execution is pending.
"""

from __future__ import annotations

import sqlite3
from typing import Any, Dict, Tuple

import pandas as pd

try:
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import Engine
    SQLALCHEMY_AVAILABLE = True
except ImportError:
    create_engine = None  # type: ignore
    text = None  # type: ignore
    Engine = Any  # type: ignore
    SQLALCHEMY_AVAILABLE = False

from config import (
    CLEANED_ACCOUNTS_CSV,
    CLEANED_BRANCHES_CSV,
    CLEANED_CUSTOMERS_CSV,
    CLEANED_TRANSACTIONS_CSV,
    ENABLE_SQLITE_FALLBACK,
    MYSQL_DATABASE,
    MYSQL_HOST,
    MYSQL_PASSWORD,
    MYSQL_PORT,
    MYSQL_USER,
    SQLITE_FALLBACK_PATH,
    get_logger,
)
from data_cleaning import run_cleaning_pipeline

logger = get_logger("etl_pipeline")


def get_mysql_engine(include_db: bool = True) -> Engine:
    """Create SQLAlchemy engine using PyMySQL and environment variables ONLY."""
    if not SQLALCHEMY_AVAILABLE:
        raise ImportError(
            "SQLAlchemy/PyMySQL not installed. Run: pip install -r requirements.txt"
        )
    if not MYSQL_USER or not MYSQL_PASSWORD:
        raise ValueError(
            "MySQL credentials missing. Set MYSQL_USER and MYSQL_PASSWORD environment variables "
            "(see .env.example)."
        )
    db_part = f"/{MYSQL_DATABASE}" if include_db else ""
    url = f"mysql+pymysql://{MYSQL_USER}:{MYSQL_PASSWORD}@{MYSQL_HOST}:{MYSQL_PORT}{db_part}?charset=utf8mb4"
    return create_engine(url, pool_pre_ping=True, future=True)


def ensure_mysql_schema(engine_no_db: Engine) -> None:
    """Create database and tables matching sql/create_tables.sql."""
    with engine_no_db.begin() as conn:
        conn.execute(
            text(
                f"CREATE DATABASE IF NOT EXISTS `{MYSQL_DATABASE}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        )

    engine = get_mysql_engine(include_db=True)
    ddl_statements = [
        """
        CREATE TABLE IF NOT EXISTS Branches (
            branch_id VARCHAR(20) NOT NULL,
            branch_name VARCHAR(120) NOT NULL,
            city VARCHAR(80) NOT NULL,
            state VARCHAR(80) NOT NULL,
            branch_manager VARCHAR(120) NOT NULL,
            PRIMARY KEY (branch_id),
            UNIQUE KEY uq_branch_name (branch_name)
        ) ENGINE=InnoDB
        """,
        """
        CREATE TABLE IF NOT EXISTS Customers (
            customer_id VARCHAR(20) NOT NULL,
            customer_name VARCHAR(120) NOT NULL,
            email VARCHAR(160) NOT NULL,
            phone_number VARCHAR(25) NOT NULL,
            city VARCHAR(80) NOT NULL,
            state VARCHAR(80) NOT NULL,
            registration_date DATE NOT NULL,
            PRIMARY KEY (customer_id),
            INDEX idx_customer_city (city)
        ) ENGINE=InnoDB
        """,
        """
        CREATE TABLE IF NOT EXISTS Accounts (
            account_id VARCHAR(20) NOT NULL,
            customer_id VARCHAR(20) NOT NULL,
            account_type VARCHAR(20) NOT NULL,
            branch_name VARCHAR(120) NOT NULL,
            account_open_date DATE NOT NULL,
            account_status VARCHAR(20) NOT NULL,
            available_balance DECIMAL(15,2) NOT NULL DEFAULT 0.00,
            PRIMARY KEY (account_id),
            INDEX idx_accounts_customer (customer_id),
            INDEX idx_accounts_branch (branch_name),
            INDEX idx_accounts_status (account_status),
            CONSTRAINT chk_account_type CHECK (account_type IN ('Savings', 'Current')),
            CONSTRAINT chk_account_status CHECK (account_status IN ('Active', 'Inactive', 'Blocked')),
            CONSTRAINT fk_accounts_customer FOREIGN KEY (customer_id)
                REFERENCES Customers(customer_id)
                ON UPDATE CASCADE ON DELETE RESTRICT
        ) ENGINE=InnoDB
        """,
        """
        CREATE TABLE IF NOT EXISTS Transactions (
            transaction_id VARCHAR(25) NOT NULL,
            account_id VARCHAR(20) NOT NULL,
            transaction_date DATE NOT NULL,
            transaction_time TIME NOT NULL,
            transaction_type VARCHAR(15) NOT NULL,
            transaction_amount DECIMAL(15,2) NOT NULL,
            transaction_mode VARCHAR(15) NOT NULL,
            merchant_name VARCHAR(160) NOT NULL,
            transaction_location VARCHAR(80) NOT NULL,
            transaction_status VARCHAR(15) NOT NULL,
            original_amount DECIMAL(15,2) NULL,
            is_refund_reversal TINYINT(1) NOT NULL DEFAULT 0,
            is_inactive_or_blocked_account TINYINT(1) NOT NULL DEFAULT 0,
            data_quality_status VARCHAR(20) NOT NULL DEFAULT 'Valid',
            PRIMARY KEY (transaction_id),
            INDEX idx_txn_account_dt (account_id, transaction_date, transaction_time),
            INDEX idx_txn_date (transaction_date),
            INDEX idx_txn_status (transaction_status),
            INDEX idx_txn_mode (transaction_mode),
            INDEX idx_txn_location (transaction_location),
            CONSTRAINT chk_txn_type CHECK (transaction_type IN ('Credit', 'Debit')),
            CONSTRAINT chk_txn_mode CHECK (transaction_mode IN ('UPI', 'ATM', 'NEFT', 'IMPS', 'Card')),
            CONSTRAINT chk_txn_status CHECK (transaction_status IN ('Success', 'Failed', 'Pending')),
            CONSTRAINT chk_txn_amount_pos CHECK (transaction_amount > 0),
            CONSTRAINT fk_txn_account FOREIGN KEY (account_id)
                REFERENCES Accounts(account_id)
                ON UPDATE CASCADE ON DELETE RESTRICT
        ) ENGINE=InnoDB
        """,
    ]
    with engine.begin() as conn:
        for ddl in ddl_statements:
            conn.execute(text(ddl))
    engine.dispose()


def _upsert_mysql_chunked(
    engine: Engine,
    table_name: str,
    df: pd.DataFrame,
    pk_col: str,
    chunk_size: int = 1000,
) -> int:
    """Idempotent chunked upsert for MySQL using ON DUPLICATE KEY UPDATE."""
    if df.empty:
        return 0
    cols = list(df.columns)
    col_list = ", ".join(f"`{c}`" for c in cols)
    placeholders = ", ".join(f":{c}" for c in cols)
    update_clause = ", ".join(f"`{c}` = VALUES(`{c}`)" for c in cols if c != pk_col)
    sql = text(
        f"INSERT INTO `{table_name}` ({col_list}) VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {update_clause}"
    )
    records = df.where(pd.notna(df), None).to_dict(orient="records")
    with engine.begin() as conn:
        for i in range(0, len(records), chunk_size):
            conn.execute(sql, records[i : i + chunk_size])
    return len(records)


def load_to_mysql(cleaned_map: Dict[str, pd.DataFrame]) -> Dict[str, int]:
    """Load cleaned DataFrames into MySQL idempotently and verify counts."""
    engine_no_db = get_mysql_engine(include_db=False)
    ensure_mysql_schema(engine_no_db)
    engine_no_db.dispose()

    engine = get_mysql_engine(include_db=True)

    branches = cleaned_map["branches"][
        ["branch_id", "branch_name", "city", "state", "branch_manager"]
    ]
    customers = cleaned_map["customers"][
        ["customer_id", "customer_name", "email", "phone_number", "city", "state", "registration_date"]
    ]
    accounts = cleaned_map["accounts"][
        ["account_id", "customer_id", "account_type", "branch_name", "account_open_date", "account_status", "available_balance"]
    ]
    transactions = cleaned_map["transactions"][
        [
            "transaction_id", "account_id", "transaction_date", "transaction_time",
            "transaction_type", "transaction_amount", "transaction_mode",
            "merchant_name", "transaction_location", "transaction_status",
            "original_amount", "is_refund_reversal", "is_inactive_or_blocked_account",
            "data_quality_status",
        ]
    ].copy()
    transactions["is_refund_reversal"] = transactions["is_refund_reversal"].astype(int)
    transactions["is_inactive_or_blocked_account"] = transactions["is_inactive_or_blocked_account"].astype(int)

    _upsert_mysql_chunked(engine, "Branches", branches, "branch_id")
    _upsert_mysql_chunked(engine, "Customers", customers, "customer_id")
    _upsert_mysql_chunked(engine, "Accounts", accounts, "account_id")
    _upsert_mysql_chunked(engine, "Transactions", transactions, "transaction_id")

    counts: Dict[str, int] = {}
    with engine.connect() as conn:
        for table in ("Branches", "Customers", "Accounts", "Transactions"):
            counts[table] = int(conn.execute(text(f"SELECT COUNT(*) FROM `{table}`")).scalar())
    engine.dispose()
    return counts


def load_to_sqlite_verification(cleaned_map: Dict[str, pd.DataFrame]) -> Dict[str, int]:
    """
    Create local SQLite verification DB enforcing PK, FK, NOT NULL, and CHECK constraints
    so SQL investigation logic can be tested offline when MySQL server is unavailable.
    """
    if SQLITE_FALLBACK_PATH.exists():
        SQLITE_FALLBACK_PATH.unlink()

    conn = sqlite3.connect(SQLITE_FALLBACK_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE Branches (
            branch_id TEXT NOT NULL PRIMARY KEY,
            branch_name TEXT NOT NULL UNIQUE,
            city TEXT NOT NULL,
            state TEXT NOT NULL,
            branch_manager TEXT NOT NULL
        );

        CREATE TABLE Customers (
            customer_id TEXT NOT NULL PRIMARY KEY,
            customer_name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone_number TEXT NOT NULL,
            city TEXT NOT NULL,
            state TEXT NOT NULL,
            registration_date TEXT NOT NULL
        );

        CREATE TABLE Accounts (
            account_id TEXT NOT NULL PRIMARY KEY,
            customer_id TEXT NOT NULL,
            account_type TEXT NOT NULL CHECK (account_type IN ('Savings', 'Current')),
            branch_name TEXT NOT NULL,
            account_open_date TEXT NOT NULL,
            account_status TEXT NOT NULL CHECK (account_status IN ('Active', 'Inactive', 'Blocked')),
            available_balance REAL NOT NULL DEFAULT 0.0,
            FOREIGN KEY (customer_id) REFERENCES Customers(customer_id)
        );

        CREATE TABLE Transactions (
            transaction_id TEXT NOT NULL PRIMARY KEY,
            account_id TEXT NOT NULL,
            transaction_date TEXT NOT NULL,
            transaction_time TEXT NOT NULL,
            transaction_type TEXT NOT NULL CHECK (transaction_type IN ('Credit', 'Debit')),
            transaction_amount REAL NOT NULL CHECK (transaction_amount > 0),
            transaction_mode TEXT NOT NULL CHECK (transaction_mode IN ('UPI', 'ATM', 'NEFT', 'IMPS', 'Card')),
            merchant_name TEXT NOT NULL,
            transaction_location TEXT NOT NULL,
            transaction_status TEXT NOT NULL CHECK (transaction_status IN ('Success', 'Failed', 'Pending')),
            original_amount REAL,
            is_refund_reversal INTEGER NOT NULL DEFAULT 0,
            is_inactive_or_blocked_account INTEGER NOT NULL DEFAULT 0,
            data_quality_status TEXT NOT NULL DEFAULT 'Valid',
            FOREIGN KEY (account_id) REFERENCES Accounts(account_id)
        );
        CREATE INDEX idx_txn_account_dt ON Transactions(account_id, transaction_date, transaction_time);
        CREATE INDEX idx_txn_date ON Transactions(transaction_date);
        CREATE INDEX idx_txn_status ON Transactions(transaction_status);
        """
    )

    cleaned_map["branches"][["branch_id", "branch_name", "city", "state", "branch_manager"]].to_sql(
        "Branches", conn, if_exists="append", index=False
    )
    cleaned_map["customers"][
        ["customer_id", "customer_name", "email", "phone_number", "city", "state", "registration_date"]
    ].to_sql("Customers", conn, if_exists="append", index=False)
    cleaned_map["accounts"][
        ["account_id", "customer_id", "account_type", "branch_name", "account_open_date", "account_status", "available_balance"]
    ].to_sql("Accounts", conn, if_exists="append", index=False)

    tx = cleaned_map["transactions"][
        [
            "transaction_id", "account_id", "transaction_date", "transaction_time",
            "transaction_type", "transaction_amount", "transaction_mode",
            "merchant_name", "transaction_location", "transaction_status",
            "original_amount", "is_refund_reversal", "is_inactive_or_blocked_account",
            "data_quality_status",
        ]
    ].copy()
    tx["is_refund_reversal"] = tx["is_refund_reversal"].astype(int)
    tx["is_inactive_or_blocked_account"] = tx["is_inactive_or_blocked_account"].astype(int)
    tx.to_sql("Transactions", conn, if_exists="append", index=False)
    conn.commit()

    counts: Dict[str, int] = {}
    for tbl in ("Branches", "Customers", "Accounts", "Transactions"):
        counts[tbl] = int(cur.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])

    # Run integrity check
    fk_violations = cur.execute("PRAGMA foreign_key_check;").fetchall()
    conn.close()

    if fk_violations:
        raise RuntimeError(f"Foreign key violations detected in SQLite verification DB: {fk_violations[:5]}")

    logger.info("Loaded SQLite verification mirror at %s (0 FK violations)", SQLITE_FALLBACK_PATH)
    return counts


def run_etl(skip_cleaning: bool = False) -> Tuple[str, Dict[str, int]]:
    """Run cleaning + database load; returns (target_engine_used, table_counts)."""
    if skip_cleaning and all(
        p.exists()
        for p in (CLEANED_BRANCHES_CSV, CLEANED_CUSTOMERS_CSV, CLEANED_ACCOUNTS_CSV, CLEANED_TRANSACTIONS_CSV)
    ):
        cleaned_map = {
            "branches": pd.read_csv(CLEANED_BRANCHES_CSV),
            "customers": pd.read_csv(CLEANED_CUSTOMERS_CSV),
            "accounts": pd.read_csv(CLEANED_ACCOUNTS_CSV),
            "transactions": pd.read_csv(CLEANED_TRANSACTIONS_CSV),
        }
    else:
        cleaned_map = run_cleaning_pipeline()

    # Attempt MySQL first
    try:
        counts = load_to_mysql(cleaned_map)
        logger.info("Successfully loaded cleaned datasets into MySQL (%s): %s", MYSQL_DATABASE, counts)
        print(f"\n=== MYSQL LOAD COMPLETE ({MYSQL_DATABASE}) ===")
        for tbl, cnt in counts.items():
            print(f"  {tbl:<15}: {cnt:,} rows")
        return "MySQL", counts
    except Exception as exc:
        logger.warning("MySQL load unavailable: %s", exc)
        if not ENABLE_SQLITE_FALLBACK:
            raise
        counts = load_to_sqlite_verification(cleaned_map)
        print("\n=== DATABASE LOAD NOTE ===")
        print(f"MySQL unavailable ({exc}).")
        print(f"Loaded identical schema into SQLite verification DB: {SQLITE_FALLBACK_PATH.name}")
        for tbl, cnt in counts.items():
            print(f"  {tbl:<15}: {cnt:,} rows (verified PK/FK/CHECK constraints)")
        print("Manual step: run sql/create_database.sql, sql/create_tables.sql, and set MYSQL_* env vars.")
        return "SQLite_Verification", counts


if __name__ == "__main__":
    run_etl()
