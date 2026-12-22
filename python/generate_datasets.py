"""
Synthetic Banking Dataset Generator
====================================
Generates four realistic, reproducible Indian banking CSV datasets in `data/`:
  1. branches.csv      (>= 30 branches)
  2. customers.csv     (>= 1,000 customers)
  3. accounts.csv      (>= 1,500 accounts)
  4. transactions.csv  (>= 25,000 transactions)

IMPORTANT: 100% synthetic data. No real PII or actual banking credentials.
Deliberately injects data-quality issues AND suspicious patterns covering all
seven detection rules (R01 - R07) plus multi-rule combinations.
"""

from __future__ import annotations

import math
import random
from datetime import date, datetime, timedelta
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from config import (
    BASE_TRANSACTIONS,
    CITY_COORDINATES,
    CITY_TO_STATE,
    NUM_ACCOUNTS,
    NUM_BRANCHES,
    NUM_CUSTOMERS,
    RANDOM_SEED,
    RAW_ACCOUNTS_CSV,
    RAW_BRANCHES_CSV,
    RAW_CUSTOMERS_CSV,
    RAW_TRANSACTIONS_CSV,
    TXN_END_DATE,
    TXN_START_DATE,
    get_logger,
)

logger = get_logger("generate_datasets")

# ------------------------------------------------------------------------------
# Realistic Indian reference pools (synthetic)
# ------------------------------------------------------------------------------
FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Ayaan",
    "Krishna", "Ishaan", "Rohan", "Karthik", "Siddharth", "Pranav", "Vikram",
    "Nikhil", "Rahul", "Amit", "Suresh", "Rajesh", "Ananya", "Diya", "Aadhya",
    "Saanvi", "Pari", "Anvi", "Myra", "Kavya", "Priya", "Neha", "Pooja",
    "Sneha", "Meera", "Lakshmi", "Divya", "Shruti", "Ritu", "Swati", "Deepika",
    "Harsh", "Varun", "Manish", "Gaurav", "Kunal", "Tanvi", "Ishita", "Nandini",
    "Sandeep", "Ashwin", "Bhavna", "Rekha", "Ramesh", "Mahesh", "Sunita",
    "Geeta", "Sonia", "Kiran", "Devika", "Raghav", "Yash",
]

LAST_NAMES = [
    "Sharma", "Verma", "Patel", "Reddy", "Nair", "Iyer", "Rao", "Gupta",
    "Singh", "Kumar", "Mehta", "Joshi", "Desai", "Kulkarni", "Menon", "Pillai",
    "Bhat", "Shetty", "Chatterjee", "Banerjee", "Mukherjee", "Bose", "Ghosh",
    "Malhotra", "Kapoor", "Khanna", "Agarwal", "Jain", "Shah", "Chopra",
    "Srivastava", "Mishra", "Pandey", "Tiwari", "Naidu", "Chowdhury", "Das",
    "Gowda", "Hegde", "Bhattacharya", "Subramanian", "Krishnan", "Rajan",
    "Thakur", "Chauhan", "Saxena", "Bansal", "Mittal", "Arora", "Sethi",
]

EMAIL_DOMAINS = ["gmail.com", "outlook.in", "yahoo.in", "rediffmail.com", "example.in"]

BRANCH_SUFFIXES = [
    "Main Branch", "Fort Branch", "MG Road Branch", "Civil Lines Branch",
    "Tech Park Branch", "Central Avenue Branch", "Commercial Hub Branch",
    "Park Street Branch", "Ring Road Branch", "Station Road Branch",
]

MERCHANTS_DEBIT = {
    "UPI": [
        "Swiggy Foods", "Zomato Dining", "BigBasket Grocery", "Blinkit Express",
        "Uber India", "Ola Cabs", "Apollo Pharmacy", "Reliance Fresh",
        "BookMyShow", "JioMart", "Chai Point", "Urban Company",
        "Zepto Instant", "Tata 1mg", "Local Kirana Store",
    ],
    "Card": [
        "Amazon India", "Flipkart Retail", "Reliance Digital", "Croma Electronics",
        "Myntra Fashion", "MakeMyTrip", "Tata Cliq", "Indian Oil Fuel",
        "HPCL Petrol Pump", "Shoppers Stop", "Nykaa Beauty", "IKEA India",
        "Taj Hotels", "IndiGo Airlines", "Decathlon Sports",
    ],
    "ATM": [
        "HDFC ATM Terminal", "SBI ATM Cash", "ICICI ATM Withdrawal",
        "Axis Bank ATM", "Kotak ATM Point", "PNB Cash Dispenser",
    ],
    "NEFT": [
        "Rent Transfer", "LIC Insurance Premium", "HDFC Home Loan EMI",
        "Mutual Fund SIP", "School Tuition Fee", "Electricity Board Bill",
        "Society Maintenance", "Car Loan EMI", "Vendor Invoice Settlement",
    ],
    "IMPS": [
        "Instant Family Transfer", "Supplier Payment", "Freelance Payout",
        "Brokerage Margin Transfer", "Credit Card Bill Pay", "Emergency Remittance",
    ],
}

MERCHANTS_CREDIT = {
    "NEFT": [
        "Salary Credit - Corp Payroll", "Dividend Credit", "IT Tax Refund",
        "Client Invoice Receipt", "Fixed Deposit Maturity", "Pension Credit",
    ],
    "IMPS": [
        "Peer Transfer Received", "Reimbursement Credit", "Bonus Payout",
        "Rent Received", "Settlement Credit",
    ],
    "UPI": [
        "Friend Split Received", "Cashback Reward", "Merchant Settlement",
        "Family Transfer In", "Freelance Receipt",
    ],
    "Card": [
        "Merchant Cashback", "Reward Points Redemption",
    ],
    "ATM": [
        "Cash Deposit Machine",
    ],
}

REFUND_MERCHANTS = [
    "Amazon India Refund", "Flipkart Order Reversal", "Swiggy Failed Txn Rev",
    "MakeMyTrip Cancellation Refund", "Zomato Chargeback", "Myntra Returned Order",
    "Reliance Digital Refund", "Card Dispute Credit Reversal",
]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometers between two latitude/longitude points."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def random_date(rng: random.Random, start: date, end: date) -> date:
    delta = (end - start).days
    return start + timedelta(days=rng.randint(0, delta))


def random_time_str(rng: random.Random, peak_weighted: bool = True) -> str:
    if peak_weighted:
        hour_weights = [
            1, 1, 1, 1, 1, 2, 3, 5, 7, 9, 10, 10,
            9, 8, 8, 8, 9, 10, 11, 10, 8, 6, 4, 2,
        ]
        hour = rng.choices(range(24), weights=hour_weights, k=1)[0]
    else:
        hour = rng.randint(0, 23)
    return f"{hour:02d}:{rng.randint(0, 59):02d}:{rng.randint(0, 59):02d}"


def make_full_name(rng: random.Random) -> str:
    return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"


# ------------------------------------------------------------------------------
# 1. Generate Branches
# ------------------------------------------------------------------------------
def generate_branches(rng: random.Random) -> pd.DataFrame:
    cities = list(CITY_COORDINATES.keys())[:NUM_BRANCHES]
    rows: List[Dict] = []

    for i, city in enumerate(cities, start=1):
        suffix = BRANCH_SUFFIXES[(i - 1) % len(BRANCH_SUFFIXES)]
        branch_name = f"{city} {suffix}"
        # Introduce minor realistic DQ test issues on a couple of non-critical fields
        if i == 14:
            branch_name = f"  {branch_name}  "  # whitespace DQ issue
        manager = None if i == 22 else make_full_name(rng)  # missing manager DQ issue
        rows.append(
            {
                "branch_id": f"BR{i:03d}",
                "branch_name": branch_name,
                "city": city,
                "state": CITY_TO_STATE[city],
                "branch_manager": manager,
            }
        )

    # Intentional duplicate branch test record (exact/trailing-id DQ validation)
    rows.append(
        {
            "branch_id": "BR005",
            "branch_name": rows[4]["branch_name"],
            "city": rows[4]["city"],
            "state": rows[4]["state"],
            "branch_manager": rows[4]["branch_manager"],
        }
    )

    df = pd.DataFrame(rows)
    logger.info("Generated branches dataset: %d rows", len(df))
    return df


# ------------------------------------------------------------------------------
# 2. Generate Customers
# ------------------------------------------------------------------------------
def generate_customers(rng: random.Random, cities: List[str]) -> pd.DataFrame:
    start_reg = date(2020, 1, 1)
    end_reg = date(2025, 11, 15)
    rows: List[Dict] = []

    for i in range(1, NUM_CUSTOMERS + 1):
        name = make_full_name(rng)
        city = rng.choice(cities)
        state = CITY_TO_STATE[city]
        first_part = name.lower().replace(" ", ".")
        email = f"{first_part}.{i}@{rng.choice(EMAIL_DOMAINS)}"
        phone = f"+91-{rng.choice(['6', '7', '8', '9'])}{rng.randint(100000000, 999999999)}"
        reg_date = random_date(rng, start_reg, end_reg).isoformat()

        # Deliberate subtle DQ issues on small subset
        if i in (120, 480, 905):
            email = None
        if i in (250, 777):
            phone = "INVALID_PHONE"
        if i == 333:
            name = f"  {name}  "

        rows.append(
            {
                "customer_id": f"CUST{i:04d}",
                "customer_name": name,
                "email": email,
                "phone_number": phone,
                "city": city,
                "state": state,
                "registration_date": reg_date,
            }
        )

    # 3 duplicate customer records for DQ testing
    for idx in (10, 215, 840):
        rows.append(dict(rows[idx]))

    df = pd.DataFrame(rows)
    logger.info("Generated customers dataset: %d rows", len(df))
    return df


# ------------------------------------------------------------------------------
# 3. Generate Accounts
# ------------------------------------------------------------------------------
def generate_accounts(
    rng: random.Random,
    np_rng: np.random.Generator,
    customers_df: pd.DataFrame,
    clean_branch_names: List[str],
) -> pd.DataFrame:
    unique_customers = customers_df.drop_duplicates(subset=["customer_id"]).reset_index(drop=True)
    cust_reg_map = dict(
        zip(unique_customers["customer_id"], unique_customers["registration_date"])
    )
    cust_ids = unique_customers["customer_id"].tolist()

    # Ensure every customer has at least 1 account, remaining randomly assigned
    assigned_custs = cust_ids.copy()
    while len(assigned_custs) < NUM_ACCOUNTS:
        assigned_custs.append(rng.choice(cust_ids))
    rng.shuffle(assigned_custs)

    rows: List[Dict] = []
    for i, cust_id in enumerate(assigned_custs, start=1):
        reg_dt = date.fromisoformat(cust_reg_map[cust_id])
        open_dt = random_date(rng, reg_dt, date(2025, 11, 25))
        acc_type = rng.choices(["Savings", "Current"], weights=[0.72, 0.28], k=1)[0]

        # Account statuses: 88% Active, 7% Inactive, 5% Blocked
        acc_status = rng.choices(
            ["Active", "Inactive", "Blocked"], weights=[0.88, 0.07, 0.05], k=1
        )[0]
        branch_name = rng.choice(clean_branch_names)

        if acc_type == "Savings":
            balance = round(float(np_rng.uniform(5000, 850000)), 2)
        else:
            balance = round(float(np_rng.uniform(25000, 4500000)), 2)

        # Intentional minor DQ issues on branch references / balances
        if i in (55, 190, 412, 760, 1020, 1288, 1510, 1699):
            branch_name = rng.choice(["Legacy Annex Branch", "Closed Old Branch"])
        elif i in (88, 305, 640, 1111):
            branch_name = f"  {branch_name} "
        if i in (142, 608, 1344):
            balance = None

        rows.append(
            {
                "account_id": f"ACC{i:05d}",
                "customer_id": cust_id,
                "account_type": acc_type,
                "branch_name": branch_name,
                "account_open_date": open_dt.isoformat(),
                "account_status": acc_status,
                "available_balance": balance,
            }
        )

    df = pd.DataFrame(rows)
    logger.info("Generated accounts dataset: %d rows", len(df))
    return df


# ------------------------------------------------------------------------------
# 4. Generate Transactions (Baseline + DQ Issues + R01-R07 Patterns)
# ------------------------------------------------------------------------------
def generate_transactions(
    rng: random.Random,
    np_rng: np.random.Generator,
    accounts_df: pd.DataFrame,
    customers_df: pd.DataFrame,
) -> pd.DataFrame:
    cities = list(CITY_COORDINATES.keys())
    cust_city = dict(
        zip(
            customers_df.drop_duplicates("customer_id")["customer_id"],
            customers_df.drop_duplicates("customer_id")["city"],
        )
    )
    active_accs = accounts_df[accounts_df["account_status"] == "Active"]["account_id"].tolist()
    inactive_accs = accounts_df[accounts_df["account_status"] == "Inactive"]["account_id"].tolist()
    blocked_accs = accounts_df[accounts_df["account_status"] == "Blocked"]["account_id"].tolist()
    acc_to_cust = dict(zip(accounts_df["account_id"], accounts_df["customer_id"]))

    # Reserve 32 active accounts with ZERO transactions for SQL Investigation Query #9
    zero_txn_accounts = set(active_accs[:32])
    active_pool = active_accs[32:]

    # Reserve specific active accounts for clean R07 historical debit spike injection
    r07_target_accounts = active_pool[:32]
    # Reserve specific active accounts for R01-R05 injections
    r01_pool = active_pool[32:125]
    r02_pool = active_pool[125:165]
    r03_pool = active_pool[165:190]
    r04_pool = active_pool[190:220]
    r05_pool = active_pool[220:255]
    normal_pool = active_pool[255:]

    start_dt = date.fromisoformat(TXN_START_DATE)
    end_dt = date.fromisoformat(TXN_END_DATE)

    rows: List[Dict] = []
    txn_counter = 1

    def next_txn_id() -> str:
        nonlocal txn_counter
        tid = f"TXN{txn_counter:06d}"
        txn_counter += 1
        return tid

    def home_city(acc_id: str) -> str:
        cid = acc_to_cust.get(acc_id)
        return cust_city.get(cid, rng.choice(cities))

    # --- A. Generate normal baseline transactions ---
    prior_debit_samples: List[Dict] = []  # saved to synthesize realistic refund pairs
    for _ in range(BASE_TRANSACTIONS):
        acc_id = rng.choice(normal_pool)
        t_date = random_date(rng, start_dt, end_dt)
        t_time = random_time_str(rng, peak_weighted=True)
        t_type = rng.choices(["Debit", "Credit"], weights=[0.67, 0.33], k=1)[0]
        t_mode = rng.choices(
            ["UPI", "Card", "NEFT", "IMPS", "ATM"],
            weights=[0.42, 0.22, 0.14, 0.12, 0.10],
            k=1,
        )[0]
        t_status = rng.choices(
            ["Success", "Failed", "Pending"], weights=[0.90, 0.07, 0.03], k=1
        )[0]

        if t_type == "Debit":
            # Realistic INR amounts by mode
            if t_mode == "UPI":
                amount = round(float(np_rng.lognormal(mean=6.5, sigma=0.95)), 2)
                amount = min(max(amount, 45.0), 45000.0)
            elif t_mode == "ATM":
                amount = float(rng.choice([1000, 2000, 3000, 4000, 5000, 8000, 10000, 15000, 20000]))
            elif t_mode == "Card":
                amount = round(float(np_rng.lognormal(mean=7.4, sigma=0.9)), 2)
                amount = min(max(amount, 150.0), 75000.0)
            elif t_mode == "NEFT":
                amount = round(float(np_rng.uniform(2500, 82000)), 2)
            else:
                amount = round(float(np_rng.uniform(800, 55000)), 2)
            merchant = rng.choice(MERCHANTS_DEBIT[t_mode])
        else:
            if t_mode == "NEFT":
                amount = round(float(np_rng.uniform(15000, 92000)), 2)
            elif t_mode == "IMPS":
                amount = round(float(np_rng.uniform(1000, 45000)), 2)
            else:
                amount = round(float(np_rng.uniform(100, 18000)), 2)
            merchant = rng.choice(MERCHANTS_CREDIT[t_mode])

        # Mostly home city (92%) with occasional normal travel
        loc = home_city(acc_id) if rng.random() < 0.92 else rng.choice(cities)

        rec = {
            "transaction_id": next_txn_id(),
            "account_id": acc_id,
            "transaction_date": t_date.isoformat(),
            "transaction_time": t_time,
            "transaction_type": t_type,
            "transaction_amount": amount,
            "transaction_mode": t_mode,
            "merchant_name": merchant,
            "transaction_location": loc,
            "transaction_status": t_status,
        }
        rows.append(rec)

        if t_type == "Debit" and t_status == "Success" and t_mode in ("Card", "UPI") and len(prior_debit_samples) < 30:
            if t_date <= end_dt - timedelta(days=10):
                prior_debit_samples.append(rec)

    # --- B. Inject R07: Controlled historical debit baseline + sharp spikes ---
    for acc_id in r07_target_accounts:
        h_city = home_city(acc_id)
        base_amt = rng.uniform(1800, 6500)
        # 12 normal low/steady historical debits between Dec 2025 and Sep 2026
        for k in range(12):
            d = start_dt + timedelta(days=rng.randint(1, 290))
            rows.append(
                {
                    "transaction_id": next_txn_id(),
                    "account_id": acc_id,
                    "transaction_date": d.isoformat(),
                    "transaction_time": random_time_str(rng),
                    "transaction_type": "Debit",
                    "transaction_amount": round(base_amt * rng.uniform(0.7, 1.3), 2),
                    "transaction_mode": rng.choice(["UPI", "Card", "IMPS"]),
                    "merchant_name": rng.choice(MERCHANTS_DEBIT["UPI"]),
                    "transaction_location": h_city,
                    "transaction_status": "Success",
                }
            )
        # 2 sharp spike debits (5x to 14x historical baseline) in Oct-Nov 2026
        for spike_idx in range(2):
            multiplier = rng.uniform(5.0, 14.0) if spike_idx == 0 else rng.uniform(4.2, 9.5)
            spike_amt = round(base_amt * multiplier, 2)
            spike_amt = max(spike_amt, 18000.0)
            # Make ~8 of these also exceed ₹100,000 for multi-rule R01+R07 synergy
            if spike_idx == 0 and acc_id in r07_target_accounts[:8]:
                spike_amt = round(rng.uniform(115000, 290000), 2)
            d = date(2026, 10, 5) + timedelta(days=rng.randint(0, 50))
            rows.append(
                {
                    "transaction_id": next_txn_id(),
                    "account_id": acc_id,
                    "transaction_date": d.isoformat(),
                    "transaction_time": random_time_str(rng),
                    "transaction_type": "Debit",
                    "transaction_amount": spike_amt,
                    "transaction_mode": rng.choice(["NEFT", "IMPS", "Card"]),
                    "merchant_name": "High-Value Electronics Purchase",
                    "transaction_location": h_city,
                    "transaction_status": "Success",
                }
            )

    # --- C. Inject R01: High-Value Transactions (> ₹100,000) ---
    for i, acc_id in enumerate(r01_pool):
        t_date = random_date(rng, start_dt, end_dt)
        amt = (
            round(rng.uniform(520000, 1850000), 2)
            if i % 5 == 0
            else round(rng.uniform(105000, 480000), 2)
        )
        t_type = rng.choices(["Debit", "Credit"], weights=[0.75, 0.25], k=1)[0]
        t_mode = rng.choice(["NEFT", "IMPS", "Card"])
        rows.append(
            {
                "transaction_id": next_txn_id(),
                "account_id": acc_id,
                "transaction_date": t_date.isoformat(),
                "transaction_time": random_time_str(rng),
                "transaction_type": t_type,
                "transaction_amount": amt,
                "transaction_mode": t_mode,
                "merchant_name": "Luxury Jewellers" if t_type == "Debit" else "Real Estate Proceeds",
                "transaction_location": home_city(acc_id),
                "transaction_status": "Success",
            }
        )

    # --- D. Inject R02: Rapid Transactions (within 10 minutes) ---
    for acc_id in r02_pool[:35]:
        base_dt = datetime.combine(
            random_date(rng, start_dt, end_dt),
            datetime.min.time(),
        ) + timedelta(hours=rng.randint(8, 21), minutes=rng.randint(0, 40))
        burst_size = rng.randint(3, 5)
        h_city = home_city(acc_id)
        for k in range(burst_size):
            event_dt = base_dt + timedelta(minutes=k * rng.randint(1, 3), seconds=rng.randint(5, 45))
            amt = round(rng.uniform(1200, 28000), 2)
            # Combine a few rapid bursts with high-value amounts for multi-rule risk
            if k == burst_size - 1 and acc_id in r02_pool[:6]:
                amt = round(rng.uniform(110000, 240000), 2)
            rows.append(
                {
                    "transaction_id": next_txn_id(),
                    "account_id": acc_id,
                    "transaction_date": event_dt.date().isoformat(),
                    "transaction_time": event_dt.time().strftime("%H:%M:%S"),
                    "transaction_type": "Debit",
                    "transaction_amount": amt,
                    "transaction_mode": rng.choice(["UPI", "Card", "IMPS"]),
                    "merchant_name": rng.choice(MERCHANTS_DEBIT["UPI"]),
                    "transaction_location": h_city,
                    "transaction_status": "Success",
                }
            )

    # --- E. Inject R03: High Daily Transaction Frequency (> 10 per day) ---
    for acc_id in r03_pool[:22]:
        busy_day = random_date(rng, start_dt, end_dt)
        h_city = home_city(acc_id)
        count = rng.randint(12, 17)
        for k in range(count):
            event_dt = datetime.combine(busy_day, datetime.min.time()) + timedelta(
                hours=8, minutes=k * rng.randint(25, 45)
            )
            rows.append(
                {
                    "transaction_id": next_txn_id(),
                    "account_id": acc_id,
                    "transaction_date": event_dt.date().isoformat(),
                    "transaction_time": event_dt.time().strftime("%H:%M:%S"),
                    "transaction_type": rng.choices(["Debit", "Credit"], weights=[0.8, 0.2], k=1)[0],
                    "transaction_amount": round(rng.uniform(500, 12500), 2),
                    "transaction_mode": rng.choice(["UPI", "Card", "IMPS"]),
                    "merchant_name": rng.choice(MERCHANTS_DEBIT["Card"]),
                    "transaction_location": h_city,
                    "transaction_status": "Success",
                }
            )

    # --- F. Inject R04: Distant Location Impossible Travel ---
    distant_pairs = [
        ("Mumbai", "Delhi"), ("Chennai", "Delhi"), ("Bengaluru", "Kolkata"),
        ("Kochi", "Jaipur"), ("Hyderabad", "Chandigarh"), ("Pune", "Guwahati"),
        ("Ahmedabad", "Visakhapatnam"), ("Thiruvananthapuram", "Lucknow"),
    ]
    for i, acc_id in enumerate(r04_pool[:26]):
        city_a, city_b = distant_pairs[i % len(distant_pairs)]
        base_dt = datetime.combine(
            random_date(rng, start_dt, end_dt),
            datetime.min.time(),
        ) + timedelta(hours=rng.randint(9, 19), minutes=rng.randint(0, 30))
        gap_mins = rng.randint(18, 85)
        second_dt = base_dt + timedelta(minutes=gap_mins)
        amt_b = round(rng.uniform(15000, 68000), 2)
        if i < 6:
            amt_b = round(rng.uniform(120000, 360000), 2)  # multi-rule R01+R04
        for idx, (ev_dt, city, amt) in enumerate(
            [(base_dt, city_a, round(rng.uniform(1200, 14000), 2)), (second_dt, city_b, amt_b)]
        ):
            rows.append(
                {
                    "transaction_id": next_txn_id(),
                    "account_id": acc_id,
                    "transaction_date": ev_dt.date().isoformat(),
                    "transaction_time": ev_dt.time().strftime("%H:%M:%S"),
                    "transaction_type": "Debit",
                    "transaction_amount": amt,
                    "transaction_mode": "Card" if idx == 1 else "ATM",
                    "merchant_name": rng.choice(MERCHANTS_DEBIT["Card"]),
                    "transaction_location": city,
                    "transaction_status": "Success",
                }
            )

    # --- G. Inject R05: Repeated Failed Transactions followed by Success ---
    for i, acc_id in enumerate(r05_pool[:28]):
        base_dt = datetime.combine(
            random_date(rng, start_dt, end_dt),
            datetime.min.time(),
        ) + timedelta(hours=rng.randint(9, 20), minutes=rng.randint(0, 20))
        h_city = home_city(acc_id)
        num_fails = rng.randint(3, 5)
        for k in range(num_fails):
            ev_dt = base_dt + timedelta(minutes=k * rng.randint(4, 10))
            rows.append(
                {
                    "transaction_id": next_txn_id(),
                    "account_id": acc_id,
                    "transaction_date": ev_dt.date().isoformat(),
                    "transaction_time": ev_dt.time().strftime("%H:%M:%S"),
                    "transaction_type": "Debit",
                    "transaction_amount": round(rng.uniform(8000, 42000), 2),
                    "transaction_mode": rng.choice(["Card", "UPI"]),
                    "merchant_name": "Online Gaming Portal",
                    "transaction_location": h_city,
                    "transaction_status": "Failed",
                }
            )
        succ_dt = base_dt + timedelta(minutes=num_fails * 10 + rng.randint(3, 12))
        succ_amt = (
            round(rng.uniform(115000, 210000), 2)
            if i < 6
            else round(rng.uniform(12000, 55000), 2)
        )
        rows.append(
            {
                "transaction_id": next_txn_id(),
                "account_id": acc_id,
                "transaction_date": succ_dt.date().isoformat(),
                "transaction_time": succ_dt.time().strftime("%H:%M:%S"),
                "transaction_type": "Debit",
                "transaction_amount": succ_amt,
                "transaction_mode": "Card",
                "merchant_name": "Online Gaming Portal",
                "transaction_location": h_city,
                "transaction_status": "Success",
            }
        )

    # --- H. Inject R06: Transactions on Inactive or Blocked Accounts ---
    selected_inactive = inactive_accs[:35]
    selected_blocked = blocked_accs[:25]
    for acc_id in selected_inactive + selected_blocked:
        is_blocked = acc_id in selected_blocked
        n_txns = 2 if is_blocked else rng.randint(1, 2)
        base_dt = datetime.combine(
            random_date(rng, start_dt, end_dt),
            datetime.min.time(),
        ) + timedelta(hours=rng.randint(8, 20))
        for k in range(n_txns):
            ev_dt = base_dt + timedelta(minutes=k * 6 if is_blocked and k > 0 else k * 240)
            amt = round(rng.uniform(1800, 88000), 2)
            # Some blocked high-value combos for High Risk multi-rule alerts
            if is_blocked and k == 0 and acc_id in selected_blocked[:10]:
                amt = round(rng.uniform(125000, 420000), 2)
            rows.append(
                {
                    "transaction_id": next_txn_id(),
                    "account_id": acc_id,
                    "transaction_date": ev_dt.date().isoformat(),
                    "transaction_time": ev_dt.time().strftime("%H:%M:%S"),
                    "transaction_type": "Debit",
                    "transaction_amount": amt,
                    "transaction_mode": rng.choice(["ATM", "Card", "IMPS", "UPI"]),
                    "merchant_name": "Unusual Merchant Terminal",
                    "transaction_location": home_city(acc_id),
                    "transaction_status": "Success" if not (is_blocked and k == 1) else "Pending",
                }
            )

    # --- I. Inject Extreme Multi-Rule Combo Cases (R01 + R02 + R04 + R06) ---
    for acc_id in selected_blocked[25:30]:
        c1, c2 = "Mumbai", "Delhi"
        t0 = datetime(2026, 11, rng.randint(5, 25), 14, 10, 0)
        t1 = t0 + timedelta(minutes=7)
        rows.append(
            {
                "transaction_id": next_txn_id(),
                "account_id": acc_id,
                "transaction_date": t0.date().isoformat(),
                "transaction_time": t0.time().strftime("%H:%M:%S"),
                "transaction_type": "Debit",
                "transaction_amount": round(rng.uniform(220000, 620000), 2),
                "transaction_mode": "Card",
                "merchant_name": "High Risk Overseas Merchant",
                "transaction_location": c1,
                "transaction_status": "Success",
            }
        )
        rows.append(
            {
                "transaction_id": next_txn_id(),
                "account_id": acc_id,
                "transaction_date": t1.date().isoformat(),
                "transaction_time": t1.time().strftime("%H:%M:%S"),
                "transaction_type": "Debit",
                "transaction_amount": round(rng.uniform(310000, 780000), 2),
                "transaction_mode": "Card",
                "merchant_name": "High Risk Overseas Merchant",
                "transaction_location": c2,
                "transaction_status": "Success",
            }
        )

    # --- J. Inject Deliberate Data Quality Issues ---
    # J1. Negative amounts: 26 Refunds/Reversals + 12 Invalid negatives
    for ref_src in prior_debit_samples[:26]:
        src_dt = date.fromisoformat(ref_src["transaction_date"])
        ref_dt = src_dt + timedelta(days=rng.randint(1, 8))
        rows.append(
            {
                "transaction_id": next_txn_id(),
                "account_id": ref_src["account_id"],
                "transaction_date": ref_dt.isoformat(),
                "transaction_time": random_time_str(rng),
                "transaction_type": "Credit",
                "transaction_amount": -abs(ref_src["transaction_amount"]),
                "transaction_mode": ref_src["transaction_mode"],
                "merchant_name": rng.choice(REFUND_MERCHANTS),
                "transaction_location": ref_src["transaction_location"],
                "transaction_status": "Success",
            }
        )
    for _ in range(12):
        rows.append(
            {
                "transaction_id": next_txn_id(),
                "account_id": rng.choice(normal_pool),
                "transaction_date": random_date(rng, start_dt, end_dt).isoformat(),
                "transaction_time": random_time_str(rng),
                "transaction_type": "Debit",
                "transaction_amount": -round(rng.uniform(500, 9500), 2),
                "transaction_mode": rng.choice(["ATM", "Card", "UPI"]),
                "merchant_name": "Corrupt POS Entry",
                "transaction_location": rng.choice(cities),
                "transaction_status": "Success",
            }
        )

    # J2. Missing & invalid account references
    for i in range(35):
        bad_acc = None if i < 15 else rng.choice(["ACC99991", "ACC99992", "ACC88888", "UNKNOWN"])
        rows.append(
            {
                "transaction_id": next_txn_id(),
                "account_id": bad_acc,
                "transaction_date": random_date(rng, start_dt, end_dt).isoformat(),
                "transaction_time": random_time_str(rng),
                "transaction_type": rng.choice(["Debit", "Credit"]),
                "transaction_amount": round(rng.uniform(500, 22000), 2),
                "transaction_mode": rng.choice(["UPI", "Card", "NEFT"]),
                "merchant_name": rng.choice(MERCHANTS_DEBIT["UPI"]),
                "transaction_location": rng.choice(cities),
                "transaction_status": "Success",
            }
        )

    # J3. Incorrect date formats (parseable non-ISO + truly invalid dates)
    for i in range(45):
        d = random_date(rng, start_dt, end_dt)
        if i < 14:
            bad_date = d.strftime("%d/%m/%Y")
        elif i < 28:
            bad_date = d.strftime("%d-%m-%Y")
        elif i < 38:
            bad_date = d.strftime("%Y/%m/%d")
        elif i < 40:
            bad_date = d.strftime("%b %d, %Y")
        else:
            bad_date = rng.choice(["2026-13-45", "invalid_date", "32/01/2026", None])
        rows.append(
            {
                "transaction_id": next_txn_id(),
                "account_id": rng.choice(normal_pool),
                "transaction_date": bad_date,
                "transaction_time": random_time_str(rng),
                "transaction_type": rng.choice(["Debit", "Credit"]),
                "transaction_amount": round(rng.uniform(300, 15000), 2),
                "transaction_mode": rng.choice(["UPI", "Card", "IMPS"]),
                "merchant_name": rng.choice(MERCHANTS_DEBIT["Card"]),
                "transaction_location": rng.choice(cities),
                "transaction_status": "Success",
            }
        )

    # J4. Invalid transaction_type, transaction_mode, transaction_status
    for _ in range(25):
        rows.append(
            {
                "transaction_id": next_txn_id(),
                "account_id": rng.choice(normal_pool),
                "transaction_date": random_date(rng, start_dt, end_dt).isoformat(),
                "transaction_time": random_time_str(rng),
                "transaction_type": rng.choice(["Transfer", "DR", "CR", "Unknown", "RefundType"]),
                "transaction_amount": round(rng.uniform(400, 18000), 2),
                "transaction_mode": rng.choice(["UPI", "Card", "NEFT"]),
                "merchant_name": rng.choice(MERCHANTS_DEBIT["UPI"]),
                "transaction_location": rng.choice(cities),
                "transaction_status": "Success",
            }
        )
    for _ in range(15):
        rows.append(
            {
                "transaction_id": next_txn_id(),
                "account_id": rng.choice(normal_pool),
                "transaction_date": random_date(rng, start_dt, end_dt).isoformat(),
                "transaction_time": random_time_str(rng),
                "transaction_type": "Debit",
                "transaction_amount": round(rng.uniform(400, 18000), 2),
                "transaction_mode": rng.choice(["Crypto", "Cash", "Wire", "Cheque"]),
                "merchant_name": "Non-Standard Mode Merchant",
                "transaction_location": rng.choice(cities),
                "transaction_status": "Success",
            }
        )
    for _ in range(15):
        rows.append(
            {
                "transaction_id": next_txn_id(),
                "account_id": rng.choice(normal_pool),
                "transaction_date": random_date(rng, start_dt, end_dt).isoformat(),
                "transaction_time": random_time_str(rng),
                "transaction_type": "Debit",
                "transaction_amount": round(rng.uniform(400, 18000), 2),
                "transaction_mode": "UPI",
                "merchant_name": "Gateway Timeout Merchant",
                "transaction_location": rng.choice(cities),
                "transaction_status": rng.choice(["Cancelled", "Hold", "Error", "Reversed"]),
            }
        )

    # J5. Missing non-fatal and fatal values
    for i in range(60):
        rec = {
            "transaction_id": next_txn_id(),
            "account_id": rng.choice(normal_pool),
            "transaction_date": random_date(rng, start_dt, end_dt).isoformat(),
            "transaction_time": random_time_str(rng),
            "transaction_type": rng.choice(["Debit", "Credit"]),
            "transaction_amount": round(rng.uniform(200, 12000), 2),
            "transaction_mode": rng.choice(["UPI", "Card", "NEFT", "IMPS"]),
            "merchant_name": rng.choice(MERCHANTS_DEBIT["UPI"]),
            "transaction_location": rng.choice(cities),
            "transaction_status": "Success",
        }
        if i < 18:
            rec["merchant_name"] = None
        elif i < 34:
            rec["transaction_location"] = None
        elif i < 46:
            rec["transaction_time"] = None
        else:
            rec["transaction_amount"] = None  # fatal missing amount
        rows.append(rec)

    # J6. Duplicate transaction_ids (30 exact duplicates + 15 conflicting duplicates)
    sample_indices = rng.sample(range(min(5000, len(rows))), 45)
    for idx_pos, row_idx in enumerate(sample_indices):
        dup = dict(rows[row_idx])
        if idx_pos >= 30:
            # Same transaction_id but conflicting amount/status (data collision scenario)
            dup["transaction_amount"] = round(float(dup["transaction_amount"]) + 100.0, 2)
            dup["transaction_status"] = "Pending"
        rows.append(dup)

    # Double-check zero_txn_accounts truly have 0 transactions
    df = pd.DataFrame(rows)
    df = df[~df["account_id"].isin(zero_txn_accounts)].reset_index(drop=True)

    # Shuffle rows so cleaning & SQL ordering truly handle unsorted raw feeds
    df = df.sample(frac=1.0, random_state=RANDOM_SEED).reset_index(drop=True)
    logger.info(
        "Generated transactions dataset: %d rows (reserved %d zero-txn accounts)",
        len(df),
        len(zero_txn_accounts),
    )
    return df


def main() -> None:
    rng = random.Random(RANDOM_SEED)
    np_rng = np.random.default_rng(RANDOM_SEED)

    logger.info("Starting synthetic banking dataset generation (seed=%d)...", RANDOM_SEED)

    branches_df = generate_branches(rng)
    clean_branch_names = branches_df["branch_name"].str.strip().drop_duplicates().tolist()
    cities = branches_df["city"].drop_duplicates().tolist()

    customers_df = generate_customers(rng, cities)
    accounts_df = generate_accounts(rng, np_rng, customers_df, clean_branch_names)
    transactions_df = generate_transactions(rng, np_rng, accounts_df, customers_df)

    branches_df.to_csv(RAW_BRANCHES_CSV, index=False)
    customers_df.to_csv(RAW_CUSTOMERS_CSV, index=False)
    accounts_df.to_csv(RAW_ACCOUNTS_CSV, index=False)
    transactions_df.to_csv(RAW_TRANSACTIONS_CSV, index=False)

    logger.info("Saved all 4 raw CSV datasets into %s", RAW_BRANCHES_CSV.parent)
    print("\n=== DATASET GENERATION COMPLETE ===")
    print(f"branches.csv     : {len(branches_df):,} rows -> {RAW_BRANCHES_CSV.name}")
    print(f"customers.csv    : {len(customers_df):,} rows -> {RAW_CUSTOMERS_CSV.name}")
    print(f"accounts.csv     : {len(accounts_df):,} rows -> {RAW_ACCOUNTS_CSV.name}")
    print(f"transactions.csv : {len(transactions_df):,} rows -> {RAW_TRANSACTIONS_CSV.name}")


if __name__ == "__main__":
    main()
