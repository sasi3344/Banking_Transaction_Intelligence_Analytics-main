-- =============================================================================
-- Banking Transaction Intelligence System
-- Script: sql/detection_rules.sql
-- Engine: MySQL 8.0+
-- Purpose: Mission 04 - SQL implementation of all 7 suspicious activity
--          detection rules (R01 - R07) plus unified multi-rule risk scoring.
-- NOTE: Flagged alerts require analyst review and are NOT confirmed fraud.
-- =============================================================================

USE `Banking_Transaction_System`;

-- -----------------------------------------------------------------------------
-- R01: HIGH-VALUE TRANSACTIONS (> INR 100,000 configurable threshold)
-- -----------------------------------------------------------------------------
SELECT
    transaction_id,
    account_id,
    transaction_amount,
    'R01' AS detection_rule,
    CASE WHEN transaction_amount >= 500000 THEN 'Medium Risk' ELSE 'Low Risk' END AS rule_risk_level,
    CONCAT('Amount INR ', FORMAT(transaction_amount, 2), ' exceeds threshold INR 100,000.00') AS reason_for_flagging,
    transaction_date,
    transaction_time
FROM Transactions
WHERE transaction_amount > 100000.00
ORDER BY transaction_amount DESC;

-- -----------------------------------------------------------------------------
-- R02: RAPID TRANSACTIONS (multiple transactions within 10 minutes)
-- -----------------------------------------------------------------------------
WITH ordered_txns AS (
    SELECT
        transaction_id,
        account_id,
        transaction_amount,
        transaction_date,
        transaction_time,
        TIMESTAMP(transaction_date, transaction_time) AS txn_dt,
        LAG(TIMESTAMP(transaction_date, transaction_time))
            OVER (PARTITION BY account_id ORDER BY transaction_date, transaction_time, transaction_id) AS prev_dt
    FROM Transactions
)
SELECT
    transaction_id,
    account_id,
    transaction_amount,
    'R02' AS detection_rule,
    'Low Risk' AS rule_risk_level,
    CONCAT('Executed ', TIMESTAMPDIFF(MINUTE, prev_dt, txn_dt), ' min after previous txn (<= 10 min window)') AS reason_for_flagging,
    transaction_date,
    transaction_time
FROM ordered_txns
WHERE prev_dt IS NOT NULL
  AND TIMESTAMPDIFF(SECOND, prev_dt, txn_dt) <= 600
ORDER BY account_id, transaction_date, transaction_time;

-- -----------------------------------------------------------------------------
-- R03: HIGH TRANSACTION FREQUENCY (> 10 transactions on same account in 1 day)
-- -----------------------------------------------------------------------------
WITH daily_freq AS (
    SELECT
        transaction_id,
        account_id,
        transaction_amount,
        transaction_date,
        transaction_time,
        COUNT(*) OVER (PARTITION BY account_id, transaction_date) AS daily_txn_count
    FROM Transactions
)
SELECT
    transaction_id,
    account_id,
    transaction_amount,
    'R03' AS detection_rule,
    -- score 2 when >= 15, else 1 (escalates to Medium/High when combined with other rules)
    'Low Risk' AS rule_risk_level,
    CONCAT('Account performed ', daily_txn_count, ' txns on ', transaction_date, ' (> 10/day threshold)') AS reason_for_flagging,
    transaction_date,
    transaction_time
FROM daily_freq
WHERE daily_txn_count > 10
ORDER BY daily_txn_count DESC, account_id, transaction_date, transaction_time;

-- -----------------------------------------------------------------------------
-- R04: DISTANT LOCATION TRANSACTIONS (Impossible Travel via Haversine Formula)
-- Thresholds: >= 500 km separation, <= 180 min gap, implied speed >= 250 km/h
-- -----------------------------------------------------------------------------
WITH sequenced AS (
    SELECT
        t.transaction_id,
        t.account_id,
        t.transaction_amount,
        t.transaction_date,
        t.transaction_time,
        t.transaction_location AS curr_city,
        TIMESTAMP(t.transaction_date, t.transaction_time) AS curr_dt,
        LAG(t.transaction_location)
            OVER (PARTITION BY t.account_id ORDER BY t.transaction_date, t.transaction_time, t.transaction_id) AS prev_city,
        LAG(TIMESTAMP(t.transaction_date, t.transaction_time))
            OVER (PARTITION BY t.account_id ORDER BY t.transaction_date, t.transaction_time, t.transaction_id) AS prev_dt
    FROM Transactions t
),
with_distance AS (
    SELECT
        s.*,
        TIMESTAMPDIFF(SECOND, s.prev_dt, s.curr_dt) / 60.0 AS gap_minutes,
        6371.0 * 2.0 * ASIN(
            SQRT(
                POW(SIN(RADIANS(c2.latitude - c1.latitude) / 2.0), 2)
                + COS(RADIANS(c1.latitude)) * COS(RADIANS(c2.latitude))
                * POW(SIN(RADIANS(c2.longitude - c1.longitude) / 2.0), 2)
            )
        ) AS distance_km
    FROM sequenced s
    INNER JOIN City_Coordinates c1 ON s.prev_city = c1.city
    INNER JOIN City_Coordinates c2 ON s.curr_city = c2.city
    WHERE s.prev_city IS NOT NULL
      AND s.prev_city <> s.curr_city
      AND TIMESTAMPDIFF(SECOND, s.prev_dt, s.curr_dt) BETWEEN 1 AND 10800
)
SELECT
    transaction_id,
    account_id,
    transaction_amount,
    'R04' AS detection_rule,
    'Medium Risk' AS rule_risk_level,
    CONCAT(
        'Travelled ', ROUND(distance_km, 0), ' km from ', prev_city, ' to ', curr_city,
        ' in ', ROUND(gap_minutes, 1), ' min (~', ROUND(distance_km / (gap_minutes / 60.0), 0), ' km/h)'
    ) AS reason_for_flagging,
    transaction_date,
    transaction_time
FROM with_distance
WHERE distance_km >= 500
  AND (distance_km / (gap_minutes / 60.0)) >= 250
ORDER BY distance_km DESC, gap_minutes ASC;

-- -----------------------------------------------------------------------------
-- R05: REPEATED FAILED TRANSACTIONS FOLLOWED BY SUCCESS
-- (>= 3 consecutive Failed txns within 120 min prior to a Success txn)
-- -----------------------------------------------------------------------------
WITH ordered AS (
    SELECT
        transaction_id,
        account_id,
        transaction_amount,
        transaction_date,
        transaction_time,
        transaction_status,
        TIMESTAMP(transaction_date, transaction_time) AS txn_dt,
        LAG(transaction_status, 1) OVER (PARTITION BY account_id ORDER BY transaction_date, transaction_time, transaction_id) AS prev_st_1,
        LAG(transaction_status, 2) OVER (PARTITION BY account_id ORDER BY transaction_date, transaction_time, transaction_id) AS prev_st_2,
        LAG(transaction_status, 3) OVER (PARTITION BY account_id ORDER BY transaction_date, transaction_time, transaction_id) AS prev_st_3,
        LAG(TIMESTAMP(transaction_date, transaction_time), 3)
            OVER (PARTITION BY account_id ORDER BY transaction_date, transaction_time, transaction_id) AS prev_dt_3
    FROM Transactions
)
SELECT
    transaction_id,
    account_id,
    transaction_amount,
    'R05' AS detection_rule,
    'Low Risk' AS rule_risk_level,
    CONCAT(
        'At least 3 consecutive Failed txns preceded Success within ',
        TIMESTAMPDIFF(MINUTE, prev_dt_3, txn_dt), ' min'
    ) AS reason_for_flagging,
    transaction_date,
    transaction_time
FROM ordered
WHERE transaction_status = 'Success'
  AND prev_st_1 = 'Failed'
  AND prev_st_2 = 'Failed'
  AND prev_st_3 = 'Failed'
  AND TIMESTAMPDIFF(MINUTE, prev_dt_3, txn_dt) <= 120
ORDER BY account_id, transaction_date, transaction_time;

-- -----------------------------------------------------------------------------
-- R06: INACTIVE OR BLOCKED ACCOUNT TRANSACTIONS
-- -----------------------------------------------------------------------------
SELECT
    t.transaction_id,
    t.account_id,
    t.transaction_amount,
    'R06' AS detection_rule,
    CASE WHEN a.account_status = 'Blocked' THEN 'Medium Risk' ELSE 'Low Risk' END AS rule_risk_level,
    CONCAT('Transaction posted/attempted on ', a.account_status, ' account') AS reason_for_flagging,
    t.transaction_date,
    t.transaction_time
FROM Transactions t
INNER JOIN Accounts a
    ON t.account_id = a.account_id
WHERE a.account_status IN ('Inactive', 'Blocked')
ORDER BY a.account_status DESC, t.transaction_amount DESC;

-- -----------------------------------------------------------------------------
-- R07: UNUSUALLY HIGH DEBIT ACTIVITY VS HISTORICAL BASELINE
-- Uses STRICTLY PRIOR Debit transactions (ROWS BETWEEN UNBOUNDED PRECEDING
-- AND 1 PRECEDING) so the current transaction NEVER contaminates its baseline!
-- -----------------------------------------------------------------------------
WITH debit_baseline AS (
    SELECT
        transaction_id,
        account_id,
        transaction_amount,
        transaction_date,
        transaction_time,
        COUNT(*) OVER (
            PARTITION BY account_id
            ORDER BY transaction_date, transaction_time, transaction_id
            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ) AS prior_debit_count,
        AVG(transaction_amount) OVER (
            PARTITION BY account_id
            ORDER BY transaction_date, transaction_time, transaction_id
            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ) AS prior_debit_avg
    FROM Transactions
    WHERE transaction_type = 'Debit'
)
SELECT
    transaction_id,
    account_id,
    transaction_amount,
    'R07' AS detection_rule,
    CASE WHEN transaction_amount >= prior_debit_avg * 8.0 THEN 'Medium Risk' ELSE 'Low Risk' END AS rule_risk_level,
    CONCAT(
        'Debit INR ', FORMAT(transaction_amount, 2), ' is ',
        ROUND(transaction_amount / prior_debit_avg, 2), 'x prior avg INR ',
        FORMAT(prior_debit_avg, 2), ' (n=', prior_debit_count, ' prior debits)'
    ) AS reason_for_flagging,
    transaction_date,
    transaction_time
FROM debit_baseline
WHERE prior_debit_count >= 5
  AND prior_debit_avg > 0
  AND transaction_amount >= 25000.00
  AND transaction_amount >= prior_debit_avg * 4.5
ORDER BY (transaction_amount / prior_debit_avg) DESC;

-- -----------------------------------------------------------------------------
-- UNIFIED MULTI-RULE ALERT ENGINE & RISK CLASSIFICATION
-- Aggregates all 7 rules per transaction_id and classifies Low/Medium/High Risk.
-- -----------------------------------------------------------------------------
WITH all_alerts AS (
    -- R01
    SELECT
        transaction_id, account_id, transaction_amount, transaction_date, transaction_time,
        'R01' AS detection_rule,
        CASE WHEN transaction_amount >= 500000 THEN 3 ELSE 2 END AS rule_score
    FROM Transactions
    WHERE transaction_amount > 100000.00

    UNION ALL

    -- R02
    SELECT
        transaction_id, account_id, transaction_amount, transaction_date, transaction_time,
        'R02', 1
    FROM (
        SELECT transaction_id, account_id, transaction_amount, transaction_date, transaction_time,
               TIMESTAMP(transaction_date, transaction_time) AS txn_dt,
               LAG(TIMESTAMP(transaction_date, transaction_time))
                   OVER (PARTITION BY account_id ORDER BY transaction_date, transaction_time, transaction_id) AS prev_dt
        FROM Transactions
    ) r2
    WHERE prev_dt IS NOT NULL AND TIMESTAMPDIFF(SECOND, prev_dt, txn_dt) <= 600

    UNION ALL

    -- R03
    SELECT
        transaction_id, account_id, transaction_amount, transaction_date, transaction_time,
        'R03', CASE WHEN daily_cnt >= 15 THEN 2 ELSE 1 END
    FROM (
        SELECT transaction_id, account_id, transaction_amount, transaction_date, transaction_time,
               COUNT(*) OVER (PARTITION BY account_id, transaction_date) AS daily_cnt
        FROM Transactions
    ) r3
    WHERE daily_cnt > 10

    UNION ALL

    -- R04
    SELECT
        s.transaction_id, s.account_id, s.transaction_amount, s.transaction_date, s.transaction_time,
        'R04', 3
    FROM (
        SELECT t.transaction_id, t.account_id, t.transaction_amount, t.transaction_date, t.transaction_time,
               t.transaction_location AS curr_city,
               TIMESTAMP(t.transaction_date, t.transaction_time) AS curr_dt,
               LAG(t.transaction_location) OVER (PARTITION BY t.account_id ORDER BY t.transaction_date, t.transaction_time, t.transaction_id) AS prev_city,
               LAG(TIMESTAMP(t.transaction_date, t.transaction_time)) OVER (PARTITION BY t.account_id ORDER BY t.transaction_date, t.transaction_time, t.transaction_id) AS prev_dt
        FROM Transactions t
    ) s
    INNER JOIN City_Coordinates c1 ON s.prev_city = c1.city
    INNER JOIN City_Coordinates c2 ON s.curr_city = c2.city
    WHERE s.prev_city IS NOT NULL
      AND s.prev_city <> s.curr_city
      AND TIMESTAMPDIFF(SECOND, s.prev_dt, s.curr_dt) BETWEEN 1 AND 10800
      AND (6371.0 * 2.0 * ASIN(SQRT(
            POW(SIN(RADIANS(c2.latitude - c1.latitude) / 2.0), 2)
            + COS(RADIANS(c1.latitude)) * COS(RADIANS(c2.latitude))
            * POW(SIN(RADIANS(c2.longitude - c1.longitude) / 2.0), 2)
          ))) >= 500
      AND (
            (6371.0 * 2.0 * ASIN(SQRT(
                POW(SIN(RADIANS(c2.latitude - c1.latitude) / 2.0), 2)
                + COS(RADIANS(c1.latitude)) * COS(RADIANS(c2.latitude))
                * POW(SIN(RADIANS(c2.longitude - c1.longitude) / 2.0), 2)
            ))) / (TIMESTAMPDIFF(SECOND, s.prev_dt, s.curr_dt) / 3600.0)
          ) >= 250

    UNION ALL

    -- R05
    SELECT
        transaction_id, account_id, transaction_amount, transaction_date, transaction_time,
        'R05', 2
    FROM (
        SELECT transaction_id, account_id, transaction_amount, transaction_date, transaction_time, transaction_status,
               TIMESTAMP(transaction_date, transaction_time) AS txn_dt,
               LAG(transaction_status, 1) OVER (PARTITION BY account_id ORDER BY transaction_date, transaction_time, transaction_id) AS st1,
               LAG(transaction_status, 2) OVER (PARTITION BY account_id ORDER BY transaction_date, transaction_time, transaction_id) AS st2,
               LAG(transaction_status, 3) OVER (PARTITION BY account_id ORDER BY transaction_date, transaction_time, transaction_id) AS st3,
               LAG(TIMESTAMP(transaction_date, transaction_time), 3) OVER (PARTITION BY account_id ORDER BY transaction_date, transaction_time, transaction_id) AS dt3
        FROM Transactions
    ) r5
    WHERE transaction_status = 'Success' AND st1 = 'Failed' AND st2 = 'Failed' AND st3 = 'Failed'
      AND TIMESTAMPDIFF(MINUTE, dt3, txn_dt) <= 120

    UNION ALL

    -- R06
    SELECT
        t.transaction_id, t.account_id, t.transaction_amount, t.transaction_date, t.transaction_time,
        'R06', CASE WHEN a.account_status = 'Blocked' THEN 3 ELSE 2 END
    FROM Transactions t
    INNER JOIN Accounts a ON t.account_id = a.account_id
    WHERE a.account_status IN ('Inactive', 'Blocked')

    UNION ALL

    -- R07
    SELECT
        transaction_id, account_id, transaction_amount, transaction_date, transaction_time,
        'R07', CASE WHEN transaction_amount >= prior_avg * 8.0 THEN 3 ELSE 2 END
    FROM (
        SELECT transaction_id, account_id, transaction_amount, transaction_date, transaction_time,
               COUNT(*) OVER (PARTITION BY account_id ORDER BY transaction_date, transaction_time, transaction_id
                              ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS prior_cnt,
               AVG(transaction_amount) OVER (PARTITION BY account_id ORDER BY transaction_date, transaction_time, transaction_id
                              ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS prior_avg
        FROM Transactions
        WHERE transaction_type = 'Debit'
    ) r7
    WHERE prior_cnt >= 5 AND prior_avg > 0 AND transaction_amount >= 25000.00
      AND transaction_amount >= prior_avg * 4.5
)
SELECT
    transaction_id,
    account_id,
    MAX(transaction_amount)                              AS transaction_amount,
    MIN(transaction_date)                                AS transaction_date,
    MIN(transaction_time)                                AS transaction_time,
    GROUP_CONCAT(DISTINCT detection_rule ORDER BY detection_rule SEPARATOR ', ') AS triggered_rules,
    COUNT(DISTINCT detection_rule)                       AS rules_triggered_count,
    SUM(rule_score)                                      AS total_risk_score,
    CASE
        WHEN SUM(rule_score) >= 5 OR COUNT(DISTINCT detection_rule) >= 3 THEN 'High Risk'
        WHEN SUM(rule_score) >= 3 OR COUNT(DISTINCT detection_rule) = 2  THEN 'Medium Risk'
        ELSE 'Low Risk'
    END                                                  AS risk_category
FROM all_alerts
GROUP BY transaction_id, account_id
ORDER BY total_risk_score DESC, rules_triggered_count DESC, transaction_amount DESC;
