-- Locate Mate — Personal Asset Tracker
-- MySQL 8+ / 9+ Schema Reference

CREATE DATABASE IF NOT EXISTS locate_mate
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE locate_mate;

CREATE TABLE IF NOT EXISTS locations (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    type VARCHAR(30) NOT NULL,
    description VARCHAR(500),
    parent_id BIGINT NULL,
    created_at DATETIME NOT NULL,
    CONSTRAINT fk_locations_parent
        FOREIGN KEY (parent_id) REFERENCES locations (id)
        ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS assets (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    category VARCHAR(30) NOT NULL,
    serial_or_doc_number VARCHAR(120),
    status VARCHAR(30) NOT NULL,
    location_id BIGINT NULL,
    purchase_or_issue_date DATE NULL,
    expiry_date DATE NULL,
    estimated_value DECIMAL(12, 2) NULL,
    tags VARCHAR(300),
    notes TEXT,
    borrower_name VARCHAR(120),
    borrower_contact VARCHAR(120),
    lent_date DATE NULL,
    expected_return_date DATE NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    CONSTRAINT fk_assets_location
        FOREIGN KEY (location_id) REFERENCES locations (id)
        ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS location_history (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    asset_id BIGINT NOT NULL,
    event_type VARCHAR(30) NOT NULL,
    from_location_path VARCHAR(500),
    to_location_path VARCHAR(500),
    previous_status VARCHAR(30),
    new_status VARCHAR(30),
    actor_or_borrower VARCHAR(120),
    note VARCHAR(500),
    logged_at DATETIME NOT NULL,
    CONSTRAINT fk_history_asset
        FOREIGN KEY (asset_id) REFERENCES assets (id)
        ON DELETE CASCADE
);

CREATE INDEX idx_assets_status ON assets (status);
CREATE INDEX idx_assets_category ON assets (category);
CREATE INDEX idx_assets_expiry ON assets (expiry_date);
CREATE INDEX idx_history_asset_logged ON location_history (asset_id, logged_at DESC);
