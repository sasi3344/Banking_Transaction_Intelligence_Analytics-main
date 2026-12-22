"""
Shared configuration, paths, logging setup, domain constants, city coordinates,
and configurable thresholds for the Banking Transaction Intelligence System.

All file paths are resolved relative to the project root so the project runs
portably on Windows, macOS, or Linux without hardcoded absolute paths.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Dict, Tuple

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    # python-dotenv is optional; system environment variables still work.
    pass

# ------------------------------------------------------------------------------
# Project paths (relative to repository root)
# ------------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
CLEANED_DATA_DIR = PROJECT_ROOT / "cleaned_data"
REPORTS_DIR = PROJECT_ROOT / "reports"
DASHBOARD_DIR = PROJECT_ROOT / "dashboard"
DASHBOARD_DATA_DIR = DASHBOARD_DIR / "dashboard_data"
SQL_DIR = PROJECT_ROOT / "sql"
LOG_DIR = PROJECT_ROOT / "logs"

for _dir in (DATA_DIR, CLEANED_DATA_DIR, REPORTS_DIR, DASHBOARD_DATA_DIR, LOG_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

# Raw input files
RAW_CUSTOMERS_CSV = DATA_DIR / "customers.csv"
RAW_ACCOUNTS_CSV = DATA_DIR / "accounts.csv"
RAW_TRANSACTIONS_CSV = DATA_DIR / "transactions.csv"
RAW_BRANCHES_CSV = DATA_DIR / "branches.csv"

# Cleaned output files
CLEANED_CUSTOMERS_CSV = CLEANED_DATA_DIR / "cleaned_customers.csv"
CLEANED_ACCOUNTS_CSV = CLEANED_DATA_DIR / "cleaned_accounts.csv"
CLEANED_TRANSACTIONS_CSV = CLEANED_DATA_DIR / "cleaned_transactions.csv"
CLEANED_BRANCHES_CSV = CLEANED_DATA_DIR / "cleaned_branches.csv"

# Report output files
DATA_QUALITY_REPORT_CSV = REPORTS_DIR / "data_quality_report.csv"
PROCESSING_SUMMARY_CSV = REPORTS_DIR / "processing_summary.csv"
QUARANTINED_RECORDS_CSV = REPORTS_DIR / "quarantined_records.csv"
NEGATIVE_AMOUNT_REVIEW_CSV = REPORTS_DIR / "negative_amount_review.csv"
SUSPICIOUS_ACTIVITY_REPORT_CSV = REPORTS_DIR / "suspicious_activity_report.csv"
RISK_CLASSIFICATION_REPORT_CSV = REPORTS_DIR / "risk_classification_report.csv"
TRANSACTION_INVESTIGATION_REPORT_CSV = REPORTS_DIR / "transaction_investigation_report.csv"

# ------------------------------------------------------------------------------
# Reproducibility & dataset sizes
# ------------------------------------------------------------------------------
RANDOM_SEED = 42
NUM_BRANCHES = 32
NUM_CUSTOMERS = 1200
NUM_ACCOUNTS = 1800
BASE_TRANSACTIONS = 26500

# 12-month transaction window ending November 2026
TXN_START_DATE = "2025-12-01"
TXN_END_DATE = "2026-11-30"

# ------------------------------------------------------------------------------
# Valid domain values
# ------------------------------------------------------------------------------
VALID_ACCOUNT_TYPES = {"Savings", "Current"}
VALID_ACCOUNT_STATUSES = {"Active", "Inactive", "Blocked"}
VALID_TRANSACTION_TYPES = {"Credit", "Debit"}
VALID_TRANSACTION_MODES = {"UPI", "ATM", "NEFT", "IMPS", "Card"}
VALID_TRANSACTION_STATUSES = {"Success", "Failed", "Pending"}

# Refund / reversal keywords used when evaluating negative transaction amounts
REFUND_KEYWORDS = (
    "refund", "reversal", "chargeback", "cashback", "rev ", "returned",
    "failed txn rev", "dispute credit"
)

# ------------------------------------------------------------------------------
# Suspicious Activity Detection Thresholds (env-overridable)
# ------------------------------------------------------------------------------
def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    return float(raw) if raw not in (None, "") else default


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    return int(raw) if raw not in (None, "") else default


R01_HIGH_VALUE_THRESHOLD = _env_float("R01_HIGH_VALUE_THRESHOLD", 100000.0)
R01_VERY_HIGH_VALUE_THRESHOLD = _env_float("R01_VERY_HIGH_VALUE_THRESHOLD", 500000.0)

R02_RAPID_WINDOW_MINUTES = _env_int("R02_RAPID_WINDOW_MINUTES", 10)
R02_MIN_TXNS_IN_WINDOW = _env_int("R02_MIN_TXNS_IN_WINDOW", 2)

R03_MAX_DAILY_TXNS = _env_int("R03_MAX_DAILY_TXNS", 10)

R04_MIN_DISTANCE_KM = _env_float("R04_MIN_DISTANCE_KM", 500.0)
R04_MAX_TIME_DIFF_MINUTES = _env_int("R04_MAX_TIME_DIFF_MINUTES", 180)
R04_MIN_IMPLIED_SPEED_KMPH = _env_float("R04_MIN_IMPLIED_SPEED_KMPH", 250.0)

R05_MIN_FAILED_BEFORE_SUCCESS = _env_int("R05_MIN_FAILED_BEFORE_SUCCESS", 3)
R05_WINDOW_MINUTES = _env_int("R05_WINDOW_MINUTES", 120)

R06_FLAGGED_ACCOUNT_STATUSES = {"Inactive", "Blocked"}

R07_DEVIATION_MULTIPLIER = _env_float("R07_DEVIATION_MULTIPLIER", 4.5)
R07_VERY_HIGH_MULTIPLIER = _env_float("R07_VERY_HIGH_MULTIPLIER", 8.0)
R07_MIN_HISTORICAL_TXNS = _env_int("R07_MIN_HISTORICAL_TXNS", 5)
R07_MIN_AMOUNT_FOR_ALERT = _env_float("R07_MIN_AMOUNT_FOR_ALERT", 25000.0)

# Risk scoring thresholds
RISK_HIGH_SCORE_THRESHOLD = _env_int("RISK_HIGH_SCORE_THRESHOLD", 5)
RISK_MEDIUM_SCORE_THRESHOLD = _env_int("RISK_MEDIUM_SCORE_THRESHOLD", 3)

# ------------------------------------------------------------------------------
# Indian City Coordinates (Latitude, Longitude) for R04 Haversine distance
# ------------------------------------------------------------------------------
CITY_COORDINATES: Dict[str, Tuple[float, float]] = {
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Bengaluru": (12.9716, 77.5946),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Kolkata": (22.5726, 88.3639),
    "Pune": (18.5204, 73.8567),
    "Ahmedabad": (23.0225, 72.5714),
    "Jaipur": (26.9124, 75.7873),
    "Surat": (21.1702, 72.8311),
    "Lucknow": (26.8467, 80.9462),
    "Kanpur": (26.4499, 80.3319),
    "Nagpur": (21.1458, 79.0882),
    "Indore": (22.7196, 75.8577),
    "Bhopal": (23.2599, 77.4126),
    "Visakhapatnam": (17.6868, 83.2185),
    "Patna": (25.5941, 85.1376),
    "Vadodara": (22.3072, 73.1812),
    "Kochi": (9.9312, 76.2673),
    "Coimbatore": (11.0168, 76.9558),
    "Chandigarh": (30.7333, 76.7794),
    "Guwahati": (26.1445, 91.7362),
    "Bhubaneswar": (20.2961, 85.8245),
    "Thiruvananthapuram": (8.5241, 76.9366),
    "Noida": (28.5355, 77.3910),
    "Gurugram": (28.4595, 77.0266),
    "Mysuru": (12.2958, 76.6394),
    "Madurai": (9.9252, 78.1198),
    "Nashik": (19.9975, 73.7898),
    "Rajkot": (22.3039, 70.8022),
    "Vijayawada": (16.5062, 80.6480),
    "Varanasi": (25.3176, 82.9739),
}

CITY_TO_STATE: Dict[str, str] = {
    "Mumbai": "Maharashtra",
    "Delhi": "Delhi",
    "Bengaluru": "Karnataka",
    "Hyderabad": "Telangana",
    "Chennai": "Tamil Nadu",
    "Kolkata": "West Bengal",
    "Pune": "Maharashtra",
    "Ahmedabad": "Gujarat",
    "Jaipur": "Rajasthan",
    "Surat": "Gujarat",
    "Lucknow": "Uttar Pradesh",
    "Kanpur": "Uttar Pradesh",
    "Nagpur": "Maharashtra",
    "Indore": "Madhya Pradesh",
    "Bhopal": "Madhya Pradesh",
    "Visakhapatnam": "Andhra Pradesh",
    "Patna": "Bihar",
    "Vadodara": "Gujarat",
    "Kochi": "Kerala",
    "Coimbatore": "Tamil Nadu",
    "Chandigarh": "Chandigarh",
    "Guwahati": "Assam",
    "Bhubaneswar": "Odisha",
    "Thiruvananthapuram": "Kerala",
    "Noida": "Uttar Pradesh",
    "Gurugram": "Haryana",
    "Mysuru": "Karnataka",
    "Madurai": "Tamil Nadu",
    "Nashik": "Maharashtra",
    "Rajkot": "Gujarat",
    "Vijayawada": "Andhra Pradesh",
    "Varanasi": "Uttar Pradesh",
}

# ------------------------------------------------------------------------------
# Database connection settings (environment variables ONLY, never hardcoded)
# ------------------------------------------------------------------------------
MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "Banking_Transaction_System")
ENABLE_SQLITE_FALLBACK = os.getenv("ENABLE_SQLITE_FALLBACK", "true").lower() == "true"
SQLITE_FALLBACK_PATH = PROJECT_ROOT / os.getenv(
    "SQLITE_FALLBACK_PATH", "reports/banking_verification.sqlite"
)


def get_logger(name: str, log_filename: str = "pipeline.log") -> logging.Logger:
    """Create or retrieve a configured logger writing to console and logs/."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    file_handler = logging.FileHandler(LOG_DIR / log_filename, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    logger.propagate = False
    return logger
