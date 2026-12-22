"""
Suspicious Activity Detection Engine (Mission 04)
=================================================
Implements all seven configurable fraud/anomaly detection rules:
  R01 - High-Value Transaction (> ₹100,000 configurable threshold)
  R02 - Rapid Transactions (multiple transactions within 10 minutes)
  R03 - High Transaction Frequency (> 10 transactions on the same account in 1 day)
  R04 - Distant Location Transactions (Haversine impossible travel check)
  R05 - Repeated Failed Transactions followed by a Successful transaction
  R06 - Inactive or Blocked Account Transactions
  R07 - Unusually High Debit Activity vs Prior Historical Baseline
        (strictly excludes current transaction from its baseline calculation)

IMPORTANT: Alerts indicate suspicious activity requiring human analyst review.
An alert is NOT confirmed fraud.
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from config import (
    CITY_COORDINATES,
    CLEANED_ACCOUNTS_CSV,
    CLEANED_TRANSACTIONS_CSV,
    R01_HIGH_VALUE_THRESHOLD,
    R01_VERY_HIGH_VALUE_THRESHOLD,
    R02_RAPID_WINDOW_MINUTES,
    R03_MAX_DAILY_TXNS,
    R04_MAX_TIME_DIFF_MINUTES,
    R04_MIN_DISTANCE_KM,
    R04_MIN_IMPLIED_SPEED_KMPH,
    R05_MIN_FAILED_BEFORE_SUCCESS,
    R05_WINDOW_MINUTES,
    R06_FLAGGED_ACCOUNT_STATUSES,
    R07_DEVIATION_MULTIPLIER,
    R07_MIN_AMOUNT_FOR_ALERT,
    R07_MIN_HISTORICAL_TXNS,
    R07_VERY_HIGH_MULTIPLIER,
    RISK_CLASSIFICATION_REPORT_CSV,
    RISK_HIGH_SCORE_THRESHOLD,
    RISK_MEDIUM_SCORE_THRESHOLD,
    SUSPICIOUS_ACTIVITY_REPORT_CSV,
    get_logger,
)

logger = get_logger("suspicious_detection")


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in km between two lat/lon coordinates."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _make_alert(
    row: pd.Series,
    rule_id: str,
    rule_name: str,
    score: int,
    reason: str,
) -> Dict:
    return {
        "transaction_id": row["transaction_id"],
        "account_id": row["account_id"],
        "transaction_amount": round(float(row["transaction_amount"]), 2),
        "transaction_type": row["transaction_type"],
        "transaction_mode": row["transaction_mode"],
        "transaction_status": row["transaction_status"],
        "transaction_location": row["transaction_location"],
        "detection_rule": rule_id,
        "rule_name": rule_name,
        "rule_score": int(score),
        "reason_for_flagging": reason,
        "transaction_date": row["transaction_date"],
        "transaction_time": row["transaction_time"],
    }


def _score_to_risk_category(score: int, rules_count: int = 1) -> str:
    """Map aggregate rule score and rule count into Low / Medium / High Risk."""
    if score >= RISK_HIGH_SCORE_THRESHOLD or rules_count >= 3:
        return "High Risk"
    if score >= RISK_MEDIUM_SCORE_THRESHOLD or rules_count == 2:
        return "Medium Risk"
    return "Low Risk"


def detect_r01_high_value(df: pd.DataFrame) -> List[Dict]:
    """R01: Flag transactions exceeding the configurable high-value threshold."""
    alerts: List[Dict] = []
    flagged = df[df["transaction_amount"] > R01_HIGH_VALUE_THRESHOLD]
    for _, row in flagged.iterrows():
        amt = float(row["transaction_amount"])
        score = 3 if amt >= R01_VERY_HIGH_VALUE_THRESHOLD else 2
        tier = "very high-value" if amt >= R01_VERY_HIGH_VALUE_THRESHOLD else "high-value"
        alerts.append(
            _make_alert(
                row,
                "R01",
                "High-Value Transaction",
                score,
                f"Amount INR {amt:,.2f} exceeds {tier} threshold INR {R01_HIGH_VALUE_THRESHOLD:,.2f}",
            )
        )
    logger.info("R01 High-Value alerts: %d", len(alerts))
    return alerts


def detect_r02_rapid_transactions(df: pd.DataFrame) -> List[Dict]:
    """R02: Multiple transactions from the same account within R02_RAPID_WINDOW_MINUTES."""
    alerts: List[Dict] = []
    work = df.sort_values(["account_id", "txn_datetime", "transaction_id"]).copy()
    work["prev_dt"] = work.groupby("account_id")["txn_datetime"].shift(1)
    work["next_dt"] = work.groupby("account_id")["txn_datetime"].shift(-1)
    work["diff_prev_min"] = (work["txn_datetime"] - work["prev_dt"]).dt.total_seconds() / 60.0
    work["diff_next_min"] = (work["next_dt"] - work["txn_datetime"]).dt.total_seconds() / 60.0

    # Identify transactions falling within rapid window of previous transaction
    rapid_mask = work["diff_prev_min"].notna() & (work["diff_prev_min"] <= R02_RAPID_WINDOW_MINUTES)

    # Estimate burst size per account using rolling cluster id
    work["new_cluster"] = (
        work["diff_prev_min"].isna() | (work["diff_prev_min"] > R02_RAPID_WINDOW_MINUTES)
    ).astype(int)
    work["cluster_id"] = work.groupby("account_id")["new_cluster"].cumsum()
    cluster_sizes = work.groupby(["account_id", "cluster_id"])["transaction_id"].transform("count")
    work["burst_size"] = cluster_sizes

    for _, row in work[rapid_mask].iterrows():
        gap = float(row["diff_prev_min"])
        burst = int(row["burst_size"])
        score = 2 if burst >= 4 else 1
        alerts.append(
            _make_alert(
                row,
                "R02",
                "Rapid Transactions",
                score,
                f"Executed {gap:.1f} min after previous txn (burst size={burst}, window<={R02_RAPID_WINDOW_MINUTES} min)",
            )
        )
    logger.info("R02 Rapid Transaction alerts: %d", len(alerts))
    return alerts


def detect_r03_high_daily_frequency(df: pd.DataFrame) -> List[Dict]:
    """R03: Flag accounts performing more than R03_MAX_DAILY_TXNS transactions in one day."""
    alerts: List[Dict] = []
    daily_counts = (
        df.groupby(["account_id", "transaction_date"])["transaction_id"]
        .transform("count")
    )
    flagged = df[daily_counts > R03_MAX_DAILY_TXNS].copy()
    flagged["daily_count"] = daily_counts[daily_counts > R03_MAX_DAILY_TXNS]

    for _, row in flagged.iterrows():
        dc = int(row["daily_count"])
        score = 2 if dc >= 15 else 1
        alerts.append(
            _make_alert(
                row,
                "R03",
                "High Daily Frequency",
                score,
                f"Account executed {dc} transactions on {row['transaction_date']} (threshold > {R03_MAX_DAILY_TXNS}/day)",
            )
        )
    logger.info("R03 High Daily Frequency alerts: %d", len(alerts))
    return alerts


def detect_r04_distant_location(df: pd.DataFrame) -> List[Dict]:
    """
    R04: Distant location transactions within short time interval using Haversine distance.
    Thresholds (configurable in config.py):
      - Minimum city separation : >= 500 km
      - Maximum time interval   : <= 180 minutes (3 hours)
      - Minimum implied speed   : >= 250 km/h (exceeds practical ground travel)
    """
    alerts: List[Dict] = []
    work = df.sort_values(["account_id", "txn_datetime", "transaction_id"]).copy()
    work["prev_loc"] = work.groupby("account_id")["transaction_location"].shift(1)
    work["prev_dt"] = work.groupby("account_id")["txn_datetime"].shift(1)
    work["gap_min"] = (work["txn_datetime"] - work["prev_dt"]).dt.total_seconds() / 60.0

    candidates = work[
        work["prev_loc"].notna()
        & (work["prev_loc"] != work["transaction_location"])
        & work["gap_min"].notna()
        & (work["gap_min"] > 0)
        & (work["gap_min"] <= R04_MAX_TIME_DIFF_MINUTES)
    ]

    for _, row in candidates.iterrows():
        c1 = str(row["prev_loc"]).strip()
        c2 = str(row["transaction_location"]).strip()
        if c1 not in CITY_COORDINATES or c2 not in CITY_COORDINATES:
            continue
        lat1, lon1 = CITY_COORDINATES[c1]
        lat2, lon2 = CITY_COORDINATES[c2]
        dist_km = haversine_km(lat1, lon1, lat2, lon2)
        gap_min = float(row["gap_min"])
        speed_kmph = dist_km / (gap_min / 60.0) if gap_min > 0 else 0.0

        if dist_km >= R04_MIN_DISTANCE_KM and speed_kmph >= R04_MIN_IMPLIED_SPEED_KMPH:
            alerts.append(
                _make_alert(
                    row,
                    "R04",
                    "Distant Location (Impossible Travel)",
                    3,
                    f"Travelled {dist_km:,.0f} km from {c1} to {c2} in {gap_min:.1f} min (~{speed_kmph:,.0f} km/h implied)",
                )
            )
    logger.info("R04 Distant Location alerts: %d", len(alerts))
    return alerts


def detect_r05_repeated_failed_then_success(df: pd.DataFrame) -> List[Dict]:
    """
    R05: Repeated Failed transactions (>= R05_MIN_FAILED_BEFORE_SUCCESS) followed
    chronologically by a Success transaction within R05_WINDOW_MINUTES on the same account.
    """
    alerts: List[Dict] = []
    work = df.sort_values(["account_id", "txn_datetime", "transaction_id"])

    for acc_id, grp in work.groupby("account_id", sort=False):
        recent_fails: List[pd.Timestamp] = []
        for _, row in grp.iterrows():
            cur_dt = row["txn_datetime"]
            status = row["transaction_status"]
            # Evict stale failed attempts outside lookback window
            cutoff = cur_dt - pd.Timedelta(minutes=R05_WINDOW_MINUTES)
            recent_fails = [t for t in recent_fails if t >= cutoff]

            if status == "Failed":
                recent_fails.append(cur_dt)
            elif status == "Success":
                if len(recent_fails) >= R05_MIN_FAILED_BEFORE_SUCCESS:
                    fail_cnt = len(recent_fails)
                    span_min = (cur_dt - recent_fails[0]).total_seconds() / 60.0
                    alerts.append(
                        _make_alert(
                            row,
                            "R05",
                            "Repeated Failed Then Success",
                            2,
                            f"{fail_cnt} Failed attempts within {span_min:.1f} min preceded this Success txn",
                        )
                    )
                # Reset sequence after a successful attempt
                recent_fails = []

    logger.info("R05 Repeated Failed Then Success alerts: %d", len(alerts))
    return alerts


def detect_r06_inactive_or_blocked(df: pd.DataFrame, accounts_df: pd.DataFrame) -> List[Dict]:
    """R06: Transactions executed on Inactive or Blocked accounts."""
    alerts: List[Dict] = []
    status_map = dict(zip(accounts_df["account_id"], accounts_df["account_status"]))
    work = df.copy()
    work["acc_status"] = work["account_id"].map(status_map)
    flagged = work[work["acc_status"].isin(R06_FLAGGED_ACCOUNT_STATUSES)]

    for _, row in flagged.iterrows():
        acc_status = row["acc_status"]
        score = 3 if acc_status == "Blocked" else 2
        alerts.append(
            _make_alert(
                row,
                "R06",
                "Inactive/Blocked Account Activity",
                score,
                f"Transaction attempted/posted on {acc_status} account ({row['account_id']})",
            )
        )
    logger.info("R06 Inactive/Blocked Account alerts: %d", len(alerts))
    return alerts


def detect_r07_unusual_debit_activity(df: pd.DataFrame) -> List[Dict]:
    """
    R07: Compare each Debit transaction against the account's PRIOR historical
    Debit average (strictly excluding the current transaction itself and all
    future transactions to avoid baseline contamination / data leakage).
    """
    alerts: List[Dict] = []
    debits = (
        df[df["transaction_type"] == "Debit"]
        .sort_values(["account_id", "txn_datetime", "transaction_id"])
        .copy()
    )

    # Strictly prior cumulative count, sum, and average (excludes current row!)
    grp = debits.groupby("account_id")["transaction_amount"]
    debits["prior_count"] = grp.cumcount()
    debits["prior_sum"] = grp.cumsum() - debits["transaction_amount"]
    debits["prior_avg"] = np.where(
        debits["prior_count"] > 0,
        debits["prior_sum"] / debits["prior_count"],
        np.nan,
    )

    mask = (
        (debits["prior_count"] >= R07_MIN_HISTORICAL_TXNS)
        & (debits["prior_avg"] > 0)
        & (debits["transaction_amount"] >= R07_MIN_AMOUNT_FOR_ALERT)
        & (debits["transaction_amount"] >= debits["prior_avg"] * R07_DEVIATION_MULTIPLIER)
    )

    for _, row in debits[mask].iterrows():
        amt = float(row["transaction_amount"])
        prior_avg = float(row["prior_avg"])
        ratio = amt / prior_avg
        score = 3 if ratio >= R07_VERY_HIGH_MULTIPLIER else 2
        alerts.append(
            _make_alert(
                row,
                "R07",
                "Unusually High Debit Activity",
                score,
                f"Debit INR {amt:,.2f} is {ratio:.2f}x prior avg INR {prior_avg:,.2f} (n={int(row['prior_count'])} prior debits, current excluded)",
            )
        )
    logger.info("R07 Unusual Debit Activity alerts: %d", len(alerts))
    return alerts


def run_suspicious_detection(
    transactions_df: pd.DataFrame | None = None,
    accounts_df: pd.DataFrame | None = None,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Execute all 7 suspicious detection rules, support multi-rule hits per txn,
    classify Low/Medium/High Risk, and export CSV reports.
    """
    logger.info("=== Starting Mission 04 Suspicious Activity Detection Engine ===")

    if transactions_df is None:
        transactions_df = pd.read_csv(CLEANED_TRANSACTIONS_CSV)
    if accounts_df is None:
        accounts_df = pd.read_csv(CLEANED_ACCOUNTS_CSV)

    tx = transactions_df.copy()
    tx["transaction_amount"] = pd.to_numeric(tx["transaction_amount"], errors="coerce")
    tx["txn_datetime"] = pd.to_datetime(
        tx["transaction_date"].astype(str) + " " + tx["transaction_time"].astype(str),
        errors="coerce",
    )

    all_alerts: List[Dict] = []
    all_alerts.extend(detect_r01_high_value(tx))
    all_alerts.extend(detect_r02_rapid_transactions(tx))
    all_alerts.extend(detect_r03_high_daily_frequency(tx))
    all_alerts.extend(detect_r04_distant_location(tx))
    all_alerts.extend(detect_r05_repeated_failed_then_success(tx))
    all_alerts.extend(detect_r06_inactive_or_blocked(tx, accounts_df))
    all_alerts.extend(detect_r07_unusual_debit_activity(tx))

    if not all_alerts:
        empty_cols = [
            "transaction_id", "account_id", "transaction_amount", "detection_rule",
            "risk_category", "reason_for_flagging", "transaction_date", "transaction_time",
        ]
        susp_df = pd.DataFrame(columns=empty_cols)
        risk_df = pd.DataFrame()
        susp_df.to_csv(SUSPICIOUS_ACTIVITY_REPORT_CSV, index=False)
        risk_df.to_csv(RISK_CLASSIFICATION_REPORT_CSV, index=False)
        return susp_df, risk_df

    susp_df = pd.DataFrame(all_alerts)

    # Aggregate total risk score and rule count PER transaction_id for multi-rule risk scoring
    txn_risk_agg = (
        susp_df.groupby("transaction_id")
        .agg(
            account_id=("account_id", "first"),
            transaction_amount=("transaction_amount", "first"),
            transaction_type=("transaction_type", "first"),
            transaction_mode=("transaction_mode", "first"),
            transaction_status=("transaction_status", "first"),
            transaction_location=("transaction_location", "first"),
            transaction_date=("transaction_date", "first"),
            transaction_time=("transaction_time", "first"),
            triggered_rules=("detection_rule", lambda s: ", ".join(sorted(set(s)))),
            rules_triggered_count=("detection_rule", "nunique"),
            total_risk_score=("rule_score", "sum"),
            combined_reasons=("reason_for_flagging", lambda s: " | ".join(s)),
        )
        .reset_index()
    )

    txn_risk_agg["risk_category"] = txn_risk_agg.apply(
        lambda r: _score_to_risk_category(int(r["total_risk_score"]), int(r["rules_triggered_count"])),
        axis=1,
    )
    txn_risk_agg["alert_disposition"] = "Pending Analyst Review (Not Confirmed Fraud)"

    # Propagate transaction-level composite risk_category back onto rule-level report
    risk_map = dict(zip(txn_risk_agg["transaction_id"], txn_risk_agg["risk_category"]))
    score_map = dict(zip(txn_risk_agg["transaction_id"], txn_risk_agg["total_risk_score"]))
    count_map = dict(zip(txn_risk_agg["transaction_id"], txn_risk_agg["rules_triggered_count"]))

    susp_df["rule_risk_category"] = susp_df["rule_score"].apply(lambda s: _score_to_risk_category(int(s), 1))
    susp_df["risk_category"] = susp_df["transaction_id"].map(risk_map)
    susp_df["total_risk_score"] = susp_df["transaction_id"].map(score_map)
    susp_df["rules_triggered_count"] = susp_df["transaction_id"].map(count_map)

    # Sort nicely for analyst triage (High Risk first, highest score first)
    risk_order = {"High Risk": 0, "Medium Risk": 1, "Low Risk": 2}
    susp_df["_ro"] = susp_df["risk_category"].map(risk_order)
    susp_df = (
        susp_df.sort_values(["_ro", "total_risk_score", "transaction_amount"], ascending=[True, False, False])
        .drop(columns=["_ro"])
        .reset_index(drop=True)
    )

    # Enforce required output column ordering up front
    front_cols = [
        "transaction_id",
        "account_id",
        "transaction_amount",
        "detection_rule",
        "risk_category",
        "reason_for_flagging",
        "transaction_date",
        "transaction_time",
    ]
    extra_cols = [c for c in susp_df.columns if c not in front_cols]
    susp_df = susp_df[front_cols + extra_cols]

    txn_risk_agg["_ro"] = txn_risk_agg["risk_category"].map(risk_order)
    risk_df = (
        txn_risk_agg.sort_values(["_ro", "total_risk_score", "transaction_amount"], ascending=[True, False, False])
        .drop(columns=["_ro"])
        .reset_index(drop=True)
    )

    susp_df.to_csv(SUSPICIOUS_ACTIVITY_REPORT_CSV, index=False)
    risk_df.to_csv(RISK_CLASSIFICATION_REPORT_CSV, index=False)

    logger.info(
        "Detection complete: %d rule alerts across %d unique transactions",
        len(susp_df),
        len(risk_df),
    )

    print("\n=== SUSPICIOUS ACTIVITY DETECTION SUMMARY ===")
    print(f"Total rule-level alerts       : {len(susp_df):,}")
    print(f"Unique flagged transactions   : {len(risk_df):,}")
    print(f"Multi-rule flagged txns       : {int((risk_df['rules_triggered_count'] >= 2).sum()):,}")
    print("\nAlerts by Detection Rule:")
    print(susp_df["detection_rule"].value_counts().sort_index().to_string())
    print("\nUnique Flagged Transactions by Risk Category:")
    print(risk_df["risk_category"].value_counts().to_string())
    return susp_df, risk_df


if __name__ == "__main__":
    run_suspicious_detection()
