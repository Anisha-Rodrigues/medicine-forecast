-- Medelex Pharmacy Demand Forecasting & Inventory Schema (MySQL 8+)
CREATE DATABASE IF NOT EXISTS pharmacy_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE pharmacy_db;

CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(64) NOT NULL UNIQUE,
    full_name VARCHAR(120) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'staff',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL UNIQUE,
    contact_person VARCHAR(120),
    phone VARCHAR(40),
    email VARCHAR(120),
    address TEXT,
    lead_time_days INT NOT NULL DEFAULT 3,
    accepts_expired_returns BOOLEAN NOT NULL DEFAULT TRUE,
    return_window_days INT NOT NULL DEFAULT 30,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS medicines (
    medicine_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(180) NOT NULL UNIQUE,
    category VARCHAR(80) NOT NULL DEFAULT 'general',
    atc_code VARCHAR(20),
    unit VARCHAR(32) NOT NULL DEFAULT 'pack',
    lead_time_days INT NOT NULL DEFAULT 3,
    shelf_life_days INT NOT NULL DEFAULT 730,
    cold_chain TINYINT NOT NULL DEFAULT 0,
    return_eligible BOOLEAN NOT NULL DEFAULT TRUE,
    cost_price DOUBLE NOT NULL DEFAULT 50.0,
    selling_price DOUBLE NOT NULL DEFAULT 75.0,
    supplier_id INT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX ix_medicines_atc (atc_code),
    CONSTRAINT fk_med_supplier FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS medicine_batches (
    batch_id INT AUTO_INCREMENT PRIMARY KEY,
    medicine_id INT NOT NULL,
    supplier_id INT NULL,
    batch_no VARCHAR(64) NOT NULL,
    quantity INT NOT NULL DEFAULT 0,
    cost_price DOUBLE NOT NULL DEFAULT 50.0,
    expiry_date DATE NOT NULL,
    received_date DATE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_batch_qty_nonneg CHECK (quantity >= 0),
    INDEX ix_batches_med_expiry (medicine_id, expiry_date),
    CONSTRAINT fk_batch_med FOREIGN KEY (medicine_id) REFERENCES medicines(medicine_id) ON DELETE CASCADE,
    CONSTRAINT fk_batch_supplier FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS purchases (
    purchase_id INT AUTO_INCREMENT PRIMARY KEY,
    supplier_id INT NULL,
    medicine_id INT NOT NULL,
    batch_id INT NULL,
    batch_no VARCHAR(64) NOT NULL,
    quantity INT NOT NULL,
    unit_cost DOUBLE NOT NULL,
    expiry_date DATE NOT NULL,
    purchase_date DATE NOT NULL,
    notes TEXT,
    created_by INT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX ix_purchases_date (purchase_date),
    CONSTRAINT fk_purchase_supplier FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id) ON DELETE SET NULL,
    CONSTRAINT fk_purchase_med FOREIGN KEY (medicine_id) REFERENCES medicines(medicine_id) ON DELETE CASCADE,
    CONSTRAINT fk_purchase_batch FOREIGN KEY (batch_id) REFERENCES medicine_batches(batch_id) ON DELETE SET NULL,
    CONSTRAINT fk_purchase_user FOREIGN KEY (created_by) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS sales (
    sale_id INT AUTO_INCREMENT PRIMARY KEY,
    date DATE NOT NULL,
    medicine_id INT NOT NULL,
    units_sold DOUBLE NOT NULL,
    stockout TINYINT NOT NULL DEFAULT 0,
    unit_price DOUBLE NOT NULL DEFAULT 0.0,
    total_amount DOUBLE NOT NULL DEFAULT 0.0,
    recorded_by INT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_sales_units_nonneg CHECK (units_sold >= 0),
    INDEX ix_sales_date_med (date, medicine_id),
    CONSTRAINT fk_sales_med FOREIGN KEY (medicine_id) REFERENCES medicines(medicine_id) ON DELETE CASCADE,
    CONSTRAINT fk_sales_user FOREIGN KEY (recorded_by) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS sale_allocations (
    allocation_id INT AUTO_INCREMENT PRIMARY KEY,
    sale_id INT NOT NULL,
    batch_id INT NOT NULL,
    quantity_taken INT NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_alloc_sale FOREIGN KEY (sale_id) REFERENCES sales(sale_id) ON DELETE CASCADE,
    CONSTRAINT fk_alloc_batch FOREIGN KEY (batch_id) REFERENCES medicine_batches(batch_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS expiry_actions (
    action_id INT AUTO_INCREMENT PRIMARY KEY,
    batch_id INT NOT NULL,
    medicine_id INT NOT NULL,
    action_type VARCHAR(20) NOT NULL,
    quantity INT NOT NULL,
    unit_cost DOUBLE NOT NULL,
    total_value DOUBLE NOT NULL,
    action_date DATE NOT NULL,
    notes TEXT,
    performed_by INT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX ix_expiry_action_date (action_date),
    CONSTRAINT fk_ea_batch FOREIGN KEY (batch_id) REFERENCES medicine_batches(batch_id) ON DELETE CASCADE,
    CONSTRAINT fk_ea_med FOREIGN KEY (medicine_id) REFERENCES medicines(medicine_id) ON DELETE CASCADE,
    CONSTRAINT fk_ea_user FOREIGN KEY (performed_by) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS demand_forecasts (
    forecast_id INT AUTO_INCREMENT PRIMARY KEY,
    medicine_id INT NOT NULL,
    forecast_date DATE NOT NULL,
    predicted_units DOUBLE NOT NULL,
    lower DOUBLE NOT NULL,
    upper DOUBLE NOT NULL,
    actual_units DOUBLE NULL,
    model_name VARCHAR(64) NOT NULL,
    model_version VARCHAR(64) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_forecast_med_date (medicine_id, forecast_date),
    INDEX ix_forecasts_med_date (medicine_id, forecast_date),
    CONSTRAINT fk_fc_med FOREIGN KEY (medicine_id) REFERENCES medicines(medicine_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reorder_recommendations (
    recommendation_id INT AUTO_INCREMENT PRIMARY KEY,
    medicine_id INT NOT NULL,
    avg_daily_demand DOUBLE NOT NULL,
    reorder_point DOUBLE NOT NULL,
    safety_stock DOUBLE NOT NULL,
    stock_position DOUBLE NOT NULL,
    reorder_needed BOOLEAN NOT NULL,
    suggested_order_qty INT NOT NULL,
    capped_by_shelf_life BOOLEAN NOT NULL DEFAULT FALSE,
    days_of_cover DOUBLE NULL,
    model_name VARCHAR(64) NOT NULL,
    model_version VARCHAR(64) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    decided_by INT NULL,
    decided_at DATETIME NULL,
    sent_to_staff BOOLEAN NOT NULL DEFAULT FALSE,
    sent_by INT NULL,
    sent_at DATETIME NULL,
    staff_acknowledged BOOLEAN NOT NULL DEFAULT FALSE,
    acknowledged_by INT NULL,
    acknowledged_at DATETIME NULL,
    staff_note TEXT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_rec_med FOREIGN KEY (medicine_id) REFERENCES medicines(medicine_id) ON DELETE CASCADE,
    CONSTRAINT fk_rec_user FOREIGN KEY (decided_by) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS return_requests (
    return_id INT AUTO_INCREMENT PRIMARY KEY,
    batch_id INT NOT NULL,
    medicine_id INT NOT NULL,
    supplier_id INT NULL,
    quantity INT NOT NULL,
    unit_cost DOUBLE NOT NULL,
    total_value DOUBLE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'requested',
    notes TEXT NULL,
    requested_by INT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_ret_batch FOREIGN KEY (batch_id) REFERENCES medicine_batches(batch_id) ON DELETE CASCADE,
    CONSTRAINT fk_ret_med FOREIGN KEY (medicine_id) REFERENCES medicines(medicine_id) ON DELETE CASCADE,
    CONSTRAINT fk_ret_sup FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id) ON DELETE SET NULL,
    CONSTRAINT fk_ret_user FOREIGN KEY (requested_by) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS model_metrics (
    metric_id INT AUTO_INCREMENT PRIMARY KEY,
    scope VARCHAR(40) NOT NULL,
    split VARCHAR(30) NOT NULL,
    model VARCHAR(40) NOT NULL,
    n_series INT NOT NULL,
    mae DOUBLE NOT NULL,
    rmse DOUBLE NOT NULL,
    wape DOUBLE NOT NULL,
    bias DOUBLE NOT NULL,
    wape_7d DOUBLE NOT NULL,
    model_version VARCHAR(64) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
