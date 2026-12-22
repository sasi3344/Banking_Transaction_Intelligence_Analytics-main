"""
Data Cleaning, Validation & Quarantine Pipeline (Mission 01)
============================================================
Cleans, standardises, validates, and classifies all four banking datasets
WITHOUT silently deleting suspicious, invalid, or duplicate records.

Key design guarantees:
  - Preserves every rejected/duplicate record in `reports/quarantined_records.csv`
    with explicit reasons.
  - Evaluates negative transaction amounts for potential Refund/Reversal signals
    before classifying any negative amount as Invalid (`reports/negative_amount_review.csv`).
  - Retains transactions on Inactive/Blocked accounts in `cleaned_transactions.csv`
    (flagged `is_inactive_or_blocked_account`) so Detection Rule R06 catches them.
  - Classifies every transaction record into Valid, Incomplete, or Invalid.
  - Exports cleaned datasets to `cleaned_data/` and quality reports to `reports/`.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from config import (
    CLEANED_ACCOUNTS_CSV,
    CLEANED_BRANCHES_CSV,
    CLEANED_CUSTOMERS_CSV,
    CLEANED_TRANSACTIONS_CSV,
    DATA_QUALITY_REPORT_CSV,
    NEGATIVE_AMOUNT_REVIEW_CSV,
    PROCESSING_SUMMARY_CSV,
    QUARANTINED_RECORDS_CSV,
    RAW_ACCOUNTS_CSV,
    RAW_BRANCHES_CSV,
    RAW_CUSTOMERS_CSV,
    RAW_TRANSACTIONS_CSV,
    REFUND_KEYWORDS,
    VALID_ACCOUNT_STATUSES,
    VALID_ACCOUNT_TYPES,
    VALID_TRANSACTION_MODES,
    VALID_TRANSACTION_STATUSES,
    VALID_TRANSACTION_TYPES,
    get_logger,
)

logger = get_logger("data_cleaning")

DATE_FORMATS = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%Y/%m/%d",
    "%b %d, %Y",
    "%d %b %Y",
    "%m/%d/%Y",
)

TIME_FORMATS = ("%H:%M:%S", "%H:%M", "%I:%M:%S %p", "%I:%M %p")
PHONE_REGEX = re.compile(r"^\+91-[6-9]\d{9}$")


def parse_date_value(raw_val: object) -> Tuple[str | None, str]:
    """Parse raw date strings across multiple common formats into ISO YYYY-MM-DD."""
    if pd.isna(raw_val):
        return None, "missing"
    text = str(raw_val).strip()
    if not text:
        return None, "missing"
    for fmt in DATE_FORMATS:
        try:
            dt = datetime.strptime(text, fmt)
            flag = "iso_valid" if fmt == "%Y-%m-%d" else f"reformatted:{fmt}"
            return dt.strftime("%Y-%m-%d"), flag
        except ValueError:
            continue
    return None, "invalid_date"


def parse_time_value(raw_val: object) -> Tuple[str | None, str]:
    """Parse raw time strings into ISO HH:MM:SS."""
    if pd.isna(raw_val):
        return None, "missing"
    text = str(raw_val).strip()
    if not text:
        return None, "missing"
    for fmt in TIME_FORMATS:
        try:
            tm = datetime.strptime(text, fmt)
            flag = "valid" if fmt == "%H:%M:%S" else f"reformatted:{fmt}"
            return tm.strftime("%H:%M:%S"), flag
        except ValueError:
            continue
    return None, "invalid_time"


def clean_branches(df: pd.DataFrame) -> Tuple[pd.DataFrame, List[Dict]]:
    quarantined: List[Dict] = []
    out = df.copy()
    out["branch_id"] = out["branch_id"].astype(str).str.strip()
    out["branch_name"] = out["branch_name"].astype(str).str.strip()
    out["city"] = out["city"].astype(str).str.strip()
    out["state"] = out["state"].astype(str).str.strip()
    out["branch_manager"] = out["branch_manager"].apply(
        lambda x: "Unassigned" if pd.isna(x) or not str(x).strip() else str(x).strip()
    )

    # Track duplicate branch_ids
    dup_mask = out.duplicated(subset=["branch_id"], keep="first")
    for _, row in out[dup_mask].iterrows():
        quarantined.append(
            {
                "dataset": "branches",
                "record_id": row["branch_id"],
                "classification": "Invalid",
                "quarantine_reason": "Duplicate branch_id",
                "raw_details": f"branch_name={row['branch_name']}, city={row['city']}",
            }
        )
    cleaned = out[~dup_mask].copy().reset_index(drop=True)
    cleaned["data_quality_status"] = np.where(
        cleaned["branch_manager"] == "Unassigned", "Incomplete", "Valid"
    )
    logger.info(
        "Branches cleaned: raw=%d, cleaned=%d, quarantined=%d",
        len(df), len(cleaned), int(dup_mask.sum()),
    )
    return cleaned, quarantined


def clean_customers(df: pd.DataFrame) -> Tuple[pd.DataFrame, List[Dict]]:
    quarantined: List[Dict] = []
    out = df.copy()
    out["customer_id"] = out["customer_id"].astype(str).str.strip()
    out["customer_name"] = out["customer_name"].astype(str).str.strip()
    out["city"] = out["city"].astype(str).str.strip()
    out["state"] = out["state"].astype(str).str.strip()

    parsed_dates = out["registration_date"].apply(parse_date_value)
    out["registration_date"] = parsed_dates.apply(lambda x: x[0])

    # Track duplicate customer_ids
    dup_mask = out.duplicated(subset=["customer_id"], keep="first")
    for _, row in out[dup_mask].iterrows():
        quarantined.append(
            {
                "dataset": "customers",
                "record_id": row["customer_id"],
                "classification": "Invalid",
                "quarantine_reason": "Duplicate customer_id",
                "raw_details": f"customer_name={row['customer_name']}, city={row['city']}",
            }
        )
    cleaned = out[~dup_mask].copy().reset_index(drop=True)

    # Identify Incomplete vs Valid customer records (never drop for missing email/bad phone)
    statuses: List[str] = []
    notes: List[str] = []
    for idx, row in cleaned.iterrows():
        row_issues: List[str] = []
        if pd.isna(row["email"]) or not str(row["email"]).strip():
            cleaned.at[idx, "email"] = "missing@unknown.invalid"
            row_issues.append("missing_email")
        else:
            cleaned.at[idx, "email"] = str(row["email"]).strip().lower()

        phone = "" if pd.isna(row["phone_number"]) else str(row["phone_number"]).strip()
        if not PHONE_REGEX.match(phone):
            cleaned.at[idx, "phone_number"] = "UNVERIFIED"
            row_issues.append("invalid_phone_format")
        else:
            cleaned.at[idx, "phone_number"] = phone

        if pd.isna(row["registration_date"]):
            cleaned.at[idx, "registration_date"] = "1900-01-01"
            row_issues.append("invalid_registration_date")

        statuses.append("Incomplete" if row_issues else "Valid")
        notes.append("; ".join(row_issues) if row_issues else "OK")

    cleaned["data_quality_status"] = statuses
    cleaned["validation_notes"] = notes
    logger.info(
        "Customers cleaned: raw=%d, cleaned=%d, quarantined=%d, incomplete=%d",
        len(df), len(cleaned), int(dup_mask.sum()), statuses.count("Incomplete"),
    )
    return cleaned, quarantined


def clean_accounts(
    df: pd.DataFrame,
    valid_customer_ids: set,
    valid_branch_names: set,
) -> Tuple[pd.DataFrame, List[Dict]]:
    quarantined: List[Dict] = []
    out = df.copy()
    out["account_id"] = out["account_id"].astype(str).str.strip()
    out["customer_id"] = out["customer_id"].fillna("").astype(str).str.strip()
    out["account_type"] = out["account_type"].fillna("").astype(str).str.strip().str.title()
    out["branch_name"] = out["branch_name"].fillna("").astype(str).str.strip()
    out["account_status"] = out["account_status"].fillna("").astype(str).str.strip().str.title()

    parsed_dates = out["account_open_date"].apply(parse_date_value)
    out["account_open_date"] = parsed_dates.apply(lambda x: x[0])
    out["available_balance"] = pd.to_numeric(out["available_balance"], errors="coerce")

    keep_indices: List[int] = []
    seen_acc_ids: set = set()
    statuses: List[str] = []
    notes: List[str] = []

    for idx, row in out.iterrows():
        fatal_reasons: List[str] = []
        warn_reasons: List[str] = []

        acc_id = row["account_id"]
        if acc_id in seen_acc_ids:
            fatal_reasons.append("Duplicate account_id")
        if row["customer_id"] not in valid_customer_ids:
            fatal_reasons.append(f"Invalid customer_id reference ({row['customer_id']})")
        if row["account_type"] not in VALID_ACCOUNT_TYPES:
            fatal_reasons.append(f"Invalid account_type ({row['account_type']})")
        if row["account_status"] not in VALID_ACCOUNT_STATUSES:
            fatal_reasons.append(f"Invalid account_status ({row['account_status']})")
        if pd.isna(row["account_open_date"]):
            fatal_reasons.append("Invalid or missing account_open_date")

        if fatal_reasons:
            quarantined.append(
                {
                    "dataset": "accounts",
                    "record_id": acc_id,
                    "classification": "Invalid",
                    "quarantine_reason": "; ".join(fatal_reasons),
                    "raw_details": f"customer_id={row['customer_id']}, branch={row['branch_name']}",
                }
            )
            continue

        seen_acc_ids.add(acc_id)

        # Non-fatal validation checks (branch master mismatch, missing balance)
        if row["branch_name"] not in valid_branch_names:
            warn_reasons.append(f"unmatched_branch_name:{row['branch_name']}")
        if pd.isna(row["available_balance"]):
            out.at[idx, "available_balance"] = 0.0
            warn_reasons.append("missing_available_balance_imputed_0")

        keep_indices.append(idx)
        statuses.append("Incomplete" if warn_reasons else "Valid")
        notes.append("; ".join(warn_reasons) if warn_reasons else "OK")

    cleaned = out.loc[keep_indices].copy().reset_index(drop=True)
    cleaned["data_quality_status"] = statuses
    cleaned["validation_notes"] = notes
    logger.info(
        "Accounts cleaned: raw=%d, cleaned=%d, quarantined=%d, incomplete=%d",
        len(df), len(cleaned), len(quarantined), statuses.count("Incomplete"),
    )
    return cleaned, quarantined


def _build_prior_debit_lookup(df: pd.DataFrame) -> Dict[str, List[Tuple[float, str]]]:
    """Build mapping account_id -> [(amount, iso_date)] of positive Debits for refund matching."""
    lookup: Dict[str, List[Tuple[float, str]]] = {}
    num_amt = pd.to_numeric(df["transaction_amount"], errors="coerce")
    pos_debits = df[
        (num_amt > 0)
        & (df["transaction_type"].fillna("").astype(str).str.strip().str.title() == "Debit")
    ]
    for _, row in pos_debits.iterrows():
        acc = str(row["account_id"]).strip() if pd.notna(row["account_id"]) else ""
        dt_iso, _ = parse_date_value(row["transaction_date"])
        amt = float(pd.to_numeric(row["transaction_amount"], errors="coerce"))
        if acc and dt_iso and not np.isnan(amt):
            lookup.setdefault(acc, []).append((round(amt, 2), dt_iso))
    return lookup


def _evaluate_negative_amount(
    row: pd.Series,
    amt: float,
    parsed_date: str | None,
    debit_lookup: Dict[str, List[Tuple[float, str]]],
) -> Tuple[bool, str]:
    """
    Determine whether a negative transaction amount likely represents a legitimate
    Refund / Reversal or a genuinely Invalid corrupt entry.
    """
    merchant_lower = str(row["merchant_name"]).lower() if pd.notna(row["merchant_name"]) else ""
    acc_id = str(row["account_id"]).strip() if pd.notna(row["account_id"]) else ""
    t_type = str(row["transaction_type"]).strip().title() if pd.notna(row["transaction_type"]) else ""

    keyword_match = any(kw in merchant_lower for kw in REFUND_KEYWORDS)
    prior_match = False
    matched_date = None
    if acc_id in debit_lookup and parsed_date:
        target_amt = round(abs(amt), 2)
        cur_dt = datetime.strptime(parsed_date, "%Y-%m-%d")
        for deb_amt, deb_date_str in debit_lookup[acc_id]:
            if abs(deb_amt - target_amt) <= 0.01:
                deb_dt = datetime.strptime(deb_date_str, "%Y-%m-%d")
                delta_days = (cur_dt - deb_dt).days
                if 0 <= delta_days <= 30:
                    prior_match = True
                    matched_date = deb_date_str
                    break

    if keyword_match and prior_match:
        return True, f"Confirmed Refund/Reversal (keyword + matches prior Debit on {matched_date})"
    if keyword_match and t_type == "Credit":
        return True, "Likely Refund/Reversal (refund keyword + Credit type)"
    if prior_match and t_type == "Credit":
        return True, f"Likely Refund/Reversal (Credit matches prior Debit on {matched_date})"
    return False, "Unexplained negative amount (no refund keyword or matching prior Debit)"


def clean_transactions(
    df: pd.DataFrame,
    valid_accounts_df: pd.DataFrame,
) -> Tuple[pd.DataFrame, List[Dict], pd.DataFrame]:
    quarantined: List[Dict] = []
    negative_reviews: List[Dict] = []

    valid_account_ids = set(valid_accounts_df["account_id"].astype(str).str.strip())
    acc_status_map = dict(
        zip(
            valid_accounts_df["account_id"].astype(str).str.strip(),
            valid_accounts_df["account_status"].astype(str).str.strip(),
        )
    )

    # Sort deterministically so duplicate resolution is reproducible
    raw = df.copy()
    raw["_orig_row"] = np.arange(len(raw))
    raw["transaction_id_clean"] = raw["transaction_id"].fillna("").astype(str).str.strip()
    debit_lookup = _build_prior_debit_lookup(raw)

    # Mode canonicalization helper (preserve original casing for valid modes like UPI/ATM/NEFT/IMPS/Card)
    mode_map = {m.lower(): m for m in VALID_TRANSACTION_MODES}

    seen_txn_ids: Dict[str, Dict] = {}
    cleaned_rows: List[Dict] = []

    for _, row in raw.iterrows():
        txn_id = row["transaction_id_clean"]
        acc_raw = "" if pd.isna(row["account_id"]) else str(row["account_id"]).strip()
        raw_date = row["transaction_date"]
        raw_time = row["transaction_time"]
        raw_type = "" if pd.isna(row["transaction_type"]) else str(row["transaction_type"]).strip()
        raw_mode = "" if pd.isna(row["transaction_mode"]) else str(row["transaction_mode"]).strip()
        raw_status = "" if pd.isna(row["transaction_status"]) else str(row["transaction_status"]).strip()
        raw_amt = row["transaction_amount"]

        # 1. Duplicate transaction_id check
        if not txn_id:
            quarantined.append(
                {
                    "dataset": "transactions",
                    "record_id": f"ROW_{row['_orig_row']}",
                    "classification": "Invalid",
                    "quarantine_reason": "Missing transaction_id",
                    "raw_details": f"account_id={acc_raw}, amount={raw_amt}",
                }
            )
            continue

        if txn_id in seen_txn_ids:
            prev = seen_txn_ids[txn_id]
            is_exact = (
                str(prev["account_id"]) == acc_raw
                and str(prev["raw_amount"]) == str(raw_amt)
                and str(prev["raw_status"]) == raw_status
            )
            reason = (
                "Duplicate transaction_id (exact duplicate row)"
                if is_exact
                else "Duplicate transaction_id (conflicting payload - manual review)"
            )
            quarantined.append(
                {
                    "dataset": "transactions",
                    "record_id": txn_id,
                    "classification": "Duplicate",
                    "quarantine_reason": reason,
                    "raw_details": f"account_id={acc_raw}, date={raw_date}, amount={raw_amt}, status={raw_status}",
                }
            )
            continue

        # Parse date, time, amount
        date_iso, date_flag = parse_date_value(raw_date)
        time_iso, time_flag = parse_time_value(raw_time)
        amt_num = pd.to_numeric(raw_amt, errors="coerce")

        # Normalize domain strings
        norm_type = raw_type.title()
        norm_mode = mode_map.get(raw_mode.lower(), raw_mode)
        norm_status = raw_status.title()

        fatal_reasons: List[str] = []
        warn_reasons: List[str] = []
        is_refund = False
        orig_amt_value = None if pd.isna(amt_num) else float(amt_num)
        final_amt_value = orig_amt_value

        # 2. Referential check
        if not acc_raw:
            fatal_reasons.append("Missing account_id")
        elif acc_raw not in valid_account_ids:
            fatal_reasons.append(f"Invalid account_id reference ({acc_raw})")

        # 3. Date check
        if date_iso is None:
            fatal_reasons.append(f"Invalid or missing transaction_date ({raw_date})")
        elif date_flag != "iso_valid":
            warn_reasons.append(f"date_{date_flag}")

        # 4. Amount & negative refund/reversal check
        if pd.isna(amt_num):
            fatal_reasons.append(f"Missing or non-numeric transaction_amount ({raw_amt})")
        elif float(amt_num) == 0:
            fatal_reasons.append("Zero transaction_amount")
        elif float(amt_num) < 0:
            likely_refund, eval_reason = _evaluate_negative_amount(row, float(amt_num), date_iso, debit_lookup)
            negative_reviews.append(
                {
                    "transaction_id": txn_id,
                    "account_id": acc_raw,
                    "transaction_date": date_iso if date_iso else str(raw_date),
                    "transaction_type": raw_type,
                    "original_amount": float(amt_num),
                    "normalized_amount": abs(float(amt_num)) if likely_refund else np.nan,
                    "merchant_name": row["merchant_name"],
                    "refund_classification": "Refund/Reversal" if likely_refund else "Invalid Negative",
                    "action_taken": "Normalized to positive Credit with flag" if likely_refund else "Quarantined as Invalid",
                    "evidence": eval_reason,
                }
            )
            if likely_refund:
                is_refund = True
                final_amt_value = round(abs(float(amt_num)), 2)
                norm_type = "Credit"
                warn_reasons.append("negative_amount_normalized_as_refund_reversal")
            else:
                fatal_reasons.append(f"Invalid negative transaction_amount ({amt_num}): {eval_reason}")

        # 5. Domain checks
        if norm_type not in VALID_TRANSACTION_TYPES:
            fatal_reasons.append(f"Invalid transaction_type ({raw_type})")
        if norm_mode not in VALID_TRANSACTION_MODES:
            fatal_reasons.append(f"Invalid transaction_mode ({raw_mode})")
        if norm_status not in VALID_TRANSACTION_STATUSES:
            fatal_reasons.append(f"Invalid transaction_status ({raw_status})")

        # Record first seen key for dedup tracking
        seen_txn_ids[txn_id] = {
            "account_id": acc_raw,
            "raw_amount": raw_amt,
            "raw_status": raw_status,
        }

        if fatal_reasons:
            quarantined.append(
                {
                    "dataset": "transactions",
                    "record_id": txn_id,
                    "classification": "Invalid",
                    "quarantine_reason": "; ".join(fatal_reasons),
                    "raw_details": f"account_id={acc_raw}, date={raw_date}, type={raw_type}, mode={raw_mode}, amount={raw_amt}, status={raw_status}",
                }
            )
            continue

        # 6. Non-fatal missing field checks -> Incomplete (retained with explicit flags)
        if time_iso is None:
            time_iso = "00:00:00"
            warn_reasons.append("missing_or_invalid_time_imputed_00:00:00")
        elif time_flag != "valid":
            warn_reasons.append(f"time_{time_flag}")

        merchant = row["merchant_name"]
        if pd.isna(merchant) or not str(merchant).strip():
            merchant_clean = "Unknown Merchant"
            warn_reasons.append("missing_merchant_name")
        else:
            merchant_clean = str(merchant).strip()

        loc = row["transaction_location"]
        if pd.isna(loc) or not str(loc).strip():
            loc_clean = "Unknown"
            warn_reasons.append("missing_transaction_location")
        else:
            loc_clean = str(loc).strip()

        # 7. Inactive/Blocked account flag (RETAINED so Detection Rule R06 flags it!)
        acc_status = acc_status_map.get(acc_raw, "Active")
        is_inactive_blocked = acc_status in {"Inactive", "Blocked"}
        if is_inactive_blocked:
            warn_reasons.append(f"account_status_{acc_status}")

        # Determine final DQ classification
        has_incomplete_issue = any(
            r.startswith(("missing_", "date_reformatted", "time_reformatted")) for r in warn_reasons
        )
        dq_status = "Incomplete" if has_incomplete_issue else "Valid"

        cleaned_rows.append(
            {
                "transaction_id": txn_id,
                "account_id": acc_raw,
                "transaction_date": date_iso,
                "transaction_time": time_iso,
                "transaction_type": norm_type,
                "transaction_amount": round(float(final_amt_value), 2),
                "transaction_mode": norm_mode,
                "merchant_name": merchant_clean,
                "transaction_location": loc_clean,
                "transaction_status": norm_status,
                "original_amount": round(float(orig_amt_value), 2),
                "is_refund_reversal": is_refund,
                "is_inactive_or_blocked_account": is_inactive_blocked,
                "data_quality_status": dq_status,
                "validation_notes": "; ".join(warn_reasons) if warn_reasons else "OK",
            }
        )

    cleaned_df = pd.DataFrame(cleaned_rows)
    cleaned_df = cleaned_df.sort_values(
        ["transaction_date", "transaction_time", "transaction_id"]
    ).reset_index(drop=True)

    neg_review_df = pd.DataFrame(negative_reviews)
    logger.info(
        "Transactions cleaned: raw=%d, cleaned=%d, valid=%d, incomplete=%d, quarantined=%d, refunds=%d",
        len(df),
        len(cleaned_df),
        int((cleaned_df["data_quality_status"] == "Valid").sum()),
        int((cleaned_df["data_quality_status"] == "Incomplete").sum()),
        len(quarantined),
        int(cleaned_df["is_refund_reversal"].sum()),
    )
    return cleaned_df, quarantined, neg_review_df


def build_data_quality_report(
    raw_counts: Dict[str, int],
    cleaned_map: Dict[str, pd.DataFrame],
    quarantined_df: pd.DataFrame,
    neg_review_df: pd.DataFrame,
) -> pd.DataFrame:
    """Create detailed dataset-level data quality metrics table."""
    rows: List[Dict] = []

    for ds_name in ("branches", "customers", "accounts", "transactions"):
        cdf = cleaned_map[ds_name]
        qdf = quarantined_df[quarantined_df["dataset"] == ds_name] if len(quarantined_df) else pd.DataFrame()
        valid_cnt = int((cdf["data_quality_status"] == "Valid").sum())
        incomp_cnt = int((cdf["data_quality_status"] == "Incomplete").sum())
        invalid_cnt = int((qdf["classification"] == "Invalid").sum()) if len(qdf) else 0
        dup_cnt = int((qdf["classification"] == "Duplicate").sum()) if len(qdf) else 0
        raw_cnt = raw_counts[ds_name]

        rows.append(
            {
                "dataset": ds_name,
                "metric": "Record Classification Summary",
                "raw_records": raw_cnt,
                "cleaned_loaded_records": len(cdf),
                "valid_records": valid_cnt,
                "incomplete_records": incomp_cnt,
                "invalid_records": invalid_cnt,
                "duplicate_records": dup_cnt,
                "data_quality_pass_pct": round((valid_cnt / raw_cnt) * 100, 2) if raw_cnt else 0.0,
                "notes": f"Retained={len(cdf)} ({len(cdf)/raw_cnt*100:.2f}%); Quarantined={invalid_cnt+dup_cnt}",
            }
        )

    # Granular issue breakdown for transactions from quarantined_df
    if len(quarantined_df):
        txn_q = quarantined_df[quarantined_df["dataset"] == "transactions"]
        if len(txn_q):
            reason_bucket = {
                "Duplicate transaction_id": txn_q["quarantine_reason"].str.contains("Duplicate transaction_id", na=False).sum(),
                "Missing/Invalid account_id": txn_q["quarantine_reason"].str.contains("account_id", na=False).sum(),
                "Invalid transaction_date": txn_q["quarantine_reason"].str.contains("transaction_date", na=False).sum(),
                "Missing/Zero transaction_amount": txn_q["quarantine_reason"].str.contains("Missing or non-numeric transaction_amount|Zero transaction_amount", na=False).sum(),
                "Invalid negative amount": txn_q["quarantine_reason"].str.contains("Invalid negative", na=False).sum(),
                "Invalid transaction_type": txn_q["quarantine_reason"].str.contains("transaction_type", na=False).sum(),
                "Invalid transaction_mode": txn_q["quarantine_reason"].str.contains("transaction_mode", na=False).sum(),
                "Invalid transaction_status": txn_q["quarantine_reason"].str.contains("transaction_status", na=False).sum(),
            }
            for metric_name, cnt in reason_bucket.items():
                rows.append(
                    {
                        "dataset": "transactions",
                        "metric": f"Quarantine: {metric_name}",
                        "raw_records": raw_counts["transactions"],
                        "cleaned_loaded_records": 0,
                        "valid_records": 0,
                        "incomplete_records": 0,
                        "invalid_records": int(cnt),
                        "duplicate_records": int(cnt) if "Duplicate" in metric_name else 0,
                        "data_quality_pass_pct": 0.0,
                        "notes": "Quarantined in reports/quarantined_records.csv (not silently deleted)",
                    }
                )

    txn_clean = cleaned_map["transactions"]
    rows.append(
        {
            "dataset": "transactions",
            "metric": "Negative Amounts Classified as Refund/Reversal",
            "raw_records": len(neg_review_df),
            "cleaned_loaded_records": int(txn_clean["is_refund_reversal"].sum()),
            "valid_records": int(txn_clean["is_refund_reversal"].sum()),
            "incomplete_records": 0,
            "invalid_records": int((neg_review_df["refund_classification"] == "Invalid Negative").sum()) if len(neg_review_df) else 0,
            "duplicate_records": 0,
            "data_quality_pass_pct": 0.0,
            "notes": "Verified refunds normalized to positive Credit; see negative_amount_review.csv",
        }
    )
    rows.append(
        {
            "dataset": "transactions",
            "metric": "Transactions on Inactive/Blocked Accounts (Retained for R06)",
            "raw_records": int(txn_clean["is_inactive_or_blocked_account"].sum()),
            "cleaned_loaded_records": int(txn_clean["is_inactive_or_blocked_account"].sum()),
            "valid_records": int(txn_clean["is_inactive_or_blocked_account"].sum()),
            "incomplete_records": 0,
            "invalid_records": 0,
            "duplicate_records": 0,
            "data_quality_pass_pct": 100.0,
            "notes": "Retained intentionally so Detection Engine Rule R06 alerts on them",
        }
    )

    return pd.DataFrame(rows)


def run_cleaning_pipeline() -> Dict[str, pd.DataFrame]:
    """Execute end-to-end Mission 01 cleaning pipeline and export CSV artifacts."""
    logger.info("=== Starting Mission 01 Data Cleaning & Validation Pipeline ===")

    raw_branches = pd.read_csv(RAW_BRANCHES_CSV)
    raw_customers = pd.read_csv(RAW_CUSTOMERS_CSV)
    raw_accounts = pd.read_csv(RAW_ACCOUNTS_CSV)
    raw_transactions = pd.read_csv(
        RAW_TRANSACTIONS_CSV,
        dtype={"transaction_date": str, "transaction_time": str},
    )

    raw_counts = {
        "branches": len(raw_branches),
        "customers": len(raw_customers),
        "accounts": len(raw_accounts),
        "transactions": len(raw_transactions),
    }

    all_quarantined: List[Dict] = []

    cleaned_branches, q_br = clean_branches(raw_branches)
    all_quarantined.extend(q_br)

    cleaned_customers, q_cu = clean_customers(raw_customers)
    all_quarantined.extend(q_cu)

    valid_cust_ids = set(cleaned_customers["customer_id"].astype(str).str.strip())
    valid_branch_names = set(cleaned_branches["branch_name"].astype(str).str.strip())

    cleaned_accounts, q_ac = clean_accounts(raw_accounts, valid_cust_ids, valid_branch_names)
    all_quarantined.extend(q_ac)

    cleaned_transactions, q_tx, neg_review_df = clean_transactions(raw_transactions, cleaned_accounts)
    all_quarantined.extend(q_tx)

    quarantined_df = pd.DataFrame(all_quarantined)

    # Export cleaned CSVs
    cleaned_branches.to_csv(CLEANED_BRANCHES_CSV, index=False)
    cleaned_customers.to_csv(CLEANED_CUSTOMERS_CSV, index=False)
    cleaned_accounts.to_csv(CLEANED_ACCOUNTS_CSV, index=False)
    cleaned_transactions.to_csv(CLEANED_TRANSACTIONS_CSV, index=False)

    # Export audit/review CSVs
    quarantined_df.to_csv(QUARANTINED_RECORDS_CSV, index=False)
    neg_review_df.to_csv(NEGATIVE_AMOUNT_REVIEW_CSV, index=False)

    cleaned_map = {
        "branches": cleaned_branches,
        "customers": cleaned_customers,
        "accounts": cleaned_accounts,
        "transactions": cleaned_transactions,
    }

    dq_report = build_data_quality_report(raw_counts, cleaned_map, quarantined_df, neg_review_df)
    dq_report.to_csv(DATA_QUALITY_REPORT_CSV, index=False)

    # Processing summary
    run_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    proc_rows = []
    for ds_name in ("branches", "customers", "accounts", "transactions"):
        cdf = cleaned_map[ds_name]
        q_cnt = int((quarantined_df["dataset"] == ds_name).sum()) if len(quarantined_df) else 0
        proc_rows.append(
            {
                "run_timestamp": run_ts,
                "dataset": ds_name,
                "input_rows": raw_counts[ds_name],
                "valid_rows": int((cdf["data_quality_status"] == "Valid").sum()),
                "incomplete_rows": int((cdf["data_quality_status"] == "Incomplete").sum()),
                "quarantined_rows": q_cnt,
                "exported_rows": len(cdf),
                "reconciliation_check": "PASS" if (len(cdf) + q_cnt == raw_counts[ds_name]) else "FAIL",
            }
        )
    proc_summary_df = pd.DataFrame(proc_rows)
    proc_summary_df.to_csv(PROCESSING_SUMMARY_CSV, index=False)

    logger.info("=== Mission 01 Cleaning Pipeline Complete ===")
    print("\n=== DATA CLEANING & RECONCILIATION SUMMARY ===")
    print(proc_summary_df.to_string(index=False))
    return cleaned_map


if __name__ == "__main__":
    run_cleaning_pipeline()
