-- Banking Transaction Intelligence - Simple MySQL 8.0+ Schema
USE Banking_Transaction_System;

-- 1. Branches
CREATE TABLE IF NOT EXISTS Branches (
    branch_id      VARCHAR(20)  PRIMARY KEY,
    branch_name    VARCHAR(120) NOT NULL UNIQUE,
    city           VARCHAR(80)  NOT NULL,
    state          VARCHAR(80)  NOT NULL,
    branch_manager VARCHAR(120) NOT NULL,
    INDEX idx_branches_city (city)
);

-- 2. Customers
CREATE TABLE IF NOT EXISTS Customers (
    customer_id       VARCHAR(20)  PRIMARY KEY,
    customer_name     VARCHAR(120) NOT NULL,
    email             VARCHAR(160) NOT NULL,
    phone_number      VARCHAR(25)  NOT NULL,
    city              VARCHAR(80)  NOT NULL,
    state             VARCHAR(80)  NOT NULL,
    registration_date DATE         NOT NULL,
    INDEX idx_customers_city (city)
);

-- 3. Accounts
-- branch_name is indexed (not strict FK) so legacy branch labels can be audited with LEFT JOIN.
CREATE TABLE IF NOT EXISTS Accounts (
    account_id        VARCHAR(20)    PRIMARY KEY,
    customer_id       VARCHAR(20)    NOT NULL,
    account_type      VARCHAR(20)    NOT NULL CHECK (account_type IN ('Savings', 'Current')),
    branch_name       VARCHAR(120)   NOT NULL,
    account_open_date DATE           NOT NULL,
    account_status    VARCHAR(20)    NOT NULL CHECK (account_status IN ('Active', 'Inactive', 'Blocked')),
    available_balance DECIMAL(15, 2) NOT NULL DEFAULT 0.00,
    FOREIGN KEY (customer_id) REFERENCES Customers(customer_id),
    INDEX idx_accounts_customer (customer_id),
    INDEX idx_accounts_branch (branch_name),
    INDEX idx_accounts_status (account_status)
);

-- 4. Transactions
CREATE TABLE IF NOT EXISTS Transactions (
    transaction_id                 VARCHAR(25)    PRIMARY KEY,
    account_id                     VARCHAR(20)    NOT NULL,
    transaction_date               DATE           NOT NULL,
    transaction_time               TIME           NOT NULL,
    transaction_type               VARCHAR(15)    NOT NULL CHECK (transaction_type IN ('Credit', 'Debit')),
    transaction_amount             DECIMAL(15, 2) NOT NULL CHECK (transaction_amount > 0),
    transaction_mode               VARCHAR(15)    NOT NULL CHECK (transaction_mode IN ('UPI', 'ATM', 'NEFT', 'IMPS', 'Card')),
    merchant_name                  VARCHAR(160)   NOT NULL,
    transaction_location           VARCHAR(80)    NOT NULL,
    transaction_status             VARCHAR(15)    NOT NULL CHECK (transaction_status IN ('Success', 'Failed', 'Pending')),
    original_amount                DECIMAL(15, 2) NULL,
    is_refund_reversal             TINYINT(1)     NOT NULL DEFAULT 0,
    is_inactive_or_blocked_account TINYINT(1)     NOT NULL DEFAULT 0,
    data_quality_status            VARCHAR(20)    NOT NULL DEFAULT 'Valid',
    FOREIGN KEY (account_id) REFERENCES Accounts(account_id),
    INDEX idx_txn_account_dt (account_id, transaction_date, transaction_time),
    INDEX idx_txn_date (transaction_date),
    INDEX idx_txn_status (transaction_status),
    INDEX idx_txn_mode (transaction_mode)
);

-- 5. City Coordinates (used by Rule R04 impossible-travel distance check)
CREATE TABLE IF NOT EXISTS City_Coordinates (
    city      VARCHAR(80)  PRIMARY KEY,
    latitude  DECIMAL(9,6) NOT NULL,
    longitude DECIMAL(9,6) NOT NULL
);

INSERT INTO City_Coordinates (city, latitude, longitude) VALUES
('Mumbai', 19.076000, 72.877700),
('Delhi', 28.613900, 77.209000),
('Bengaluru', 12.971600, 77.594600),
('Hyderabad', 17.385000, 78.486700),
('Chennai', 13.082700, 80.270700),
('Kolkata', 22.572600, 88.363900),
('Pune', 18.520400, 73.856700),
('Ahmedabad', 23.022500, 72.571400),
('Jaipur', 26.912400, 75.787300),
('Surat', 21.170200, 72.831100),
('Lucknow', 26.846700, 80.946200),
('Kanpur', 26.449900, 80.331900),
('Nagpur', 21.145800, 79.088200),
('Indore', 22.719600, 75.857700),
('Bhopal', 23.259900, 77.412600),
('Visakhapatnam', 17.686800, 83.218500),
('Patna', 25.594100, 85.137600),
('Vadodara', 22.307200, 73.181200),
('Kochi', 9.931200, 76.267300),
('Coimbatore', 11.016800, 76.955800),
('Chandigarh', 30.733300, 76.779400),
('Guwahati', 26.144500, 91.736200),
('Bhubaneswar', 20.296100, 85.824500),
('Thiruvananthapuram', 8.524100, 76.936600),
('Noida', 28.535500, 77.391000),
('Gurugram', 28.459500, 77.026600),
('Mysuru', 12.295800, 76.639400),
('Madurai', 9.925200, 78.119800),
('Nashik', 19.997500, 73.789800),
('Rajkot', 22.303900, 70.802200),
('Vijayawada', 16.506200, 80.648000),
('Varanasi', 25.317600, 82.973900)
AS new_row
ON DUPLICATE KEY UPDATE
    latitude = new_row.latitude,
    longitude = new_row.longitude;
