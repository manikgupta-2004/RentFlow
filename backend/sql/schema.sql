-- RentFlow Relational Database Schema (MySQL 8.0+)
-- Covers Goals 1 through 10 with strict foreign keys, indexes, and immutability guards.

CREATE DATABASE IF NOT EXISTS rentflow
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE rentflow;

-- 1. Users (Goal 1: Accounts and roles + multi-owner workspace scoping)
CREATE TABLE IF NOT EXISTS users (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  name VARCHAR(100) NOT NULL,
  email VARCHAR(255) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('manager', 'contractor') NOT NULL,
  owner_id INT UNSIGNED NULL DEFAULT NULL,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_users_email (email),
  INDEX idx_users_role (role),
  INDEX idx_users_owner (owner_id),
  CONSTRAINT fk_users_owner FOREIGN KEY (owner_id) REFERENCES users (id) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Rental Units (Goal 2: Units & archiving, isolated per owner workspace)
CREATE TABLE IF NOT EXISTS units (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  owner_id INT UNSIGNED NOT NULL,
  unit_number VARCHAR(50) NOT NULL,
  address VARCHAR(255) NOT NULL,
  monthly_rent DECIMAL(10, 2) NOT NULL,
  tenant_name VARCHAR(120) NOT NULL,
  is_archived TINYINT(1) NOT NULL DEFAULT 0,
  archived_at DATETIME NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_units_owner_number (owner_id, unit_number),
  INDEX idx_units_owner_archived (owner_id, is_archived),
  CONSTRAINT fk_units_owner FOREIGN KEY (owner_id) REFERENCES users (id) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT chk_units_monthly_rent CHECK (monthly_rent > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Rent Payments (Goals 2 & 7: Monthly rent tracking & bulk payments)
-- billing_month is always normalized to the 1st of the month (YYYY-MM-01).
CREATE TABLE IF NOT EXISTS rent_payments (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  unit_id INT UNSIGNED NOT NULL,
  billing_month DATE NOT NULL,
  expected_rent DECIMAL(10, 2) NOT NULL,
  amount_paid DECIMAL(10, 2) NOT NULL,
  classification ENUM('matched', 'underpaid', 'overpaid') NOT NULL,
  payment_date DATE NOT NULL,
  recorded_by INT UNSIGNED NOT NULL,
  notes VARCHAR(255) NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_rent_unit_month (unit_id, billing_month),
  INDEX idx_rent_month (billing_month),
  INDEX idx_rent_classification (classification),
  CONSTRAINT fk_rent_unit FOREIGN KEY (unit_id) REFERENCES units (id) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_rent_recorded_by FOREIGN KEY (recorded_by) REFERENCES users (id) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT chk_rent_amount_positive CHECK (amount_paid > 0),
  CONSTRAINT chk_rent_expected_positive CHECK (expected_rent > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Maintenance Requests (Goals 3, 4, 6, 8)
CREATE TABLE IF NOT EXISTS maintenance_requests (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  unit_id INT UNSIGNED NOT NULL,
  description TEXT NOT NULL,
  priority ENUM('low', 'medium', 'high', 'urgent') NOT NULL DEFAULT 'medium',
  status ENUM('Reported', 'Triaged', 'Scheduled', 'Resolved') NOT NULL DEFAULT 'Reported',
  created_by INT UNSIGNED NOT NULL,
  resolved_at DATETIME NULL DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  INDEX idx_mr_unit (unit_id),
  INDEX idx_mr_status (status),
  INDEX idx_mr_priority (priority),
  INDEX idx_mr_created (created_at),
  INDEX idx_mr_resolved (resolved_at),
  CONSTRAINT fk_mr_unit FOREIGN KEY (unit_id) REFERENCES units (id) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_mr_created_by FOREIGN KEY (created_by) REFERENCES users (id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. Request Assignments (Goal 5: Many-to-many between requests & contractors)
CREATE TABLE IF NOT EXISTS request_assignments (
  request_id INT UNSIGNED NOT NULL,
  contractor_id INT UNSIGNED NOT NULL,
  assigned_by INT UNSIGNED NOT NULL,
  assigned_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (request_id, contractor_id),
  INDEX idx_ra_contractor (contractor_id),
  CONSTRAINT fk_ra_request FOREIGN KEY (request_id) REFERENCES maintenance_requests (id) ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_ra_contractor FOREIGN KEY (contractor_id) REFERENCES users (id) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_ra_assigned_by FOREIGN KEY (assigned_by) REFERENCES users (id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. Maintenance History (Goal 9: Append-only immutable audit timeline)
CREATE TABLE IF NOT EXISTS maintenance_history (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  request_id INT UNSIGNED NOT NULL,
  event_type ENUM(
    'created',
    'edited',
    'status_changed',
    'contractor_assigned',
    'contractor_unassigned',
    'note'
  ) NOT NULL,
  previous_status VARCHAR(20) NULL DEFAULT NULL,
  new_status VARCHAR(20) NULL DEFAULT NULL,
  actor_id INT UNSIGNED NOT NULL,
  target_user_id INT UNSIGNED NULL DEFAULT NULL,
  note TEXT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  INDEX idx_mh_request_created (request_id, created_at),
  CONSTRAINT fk_mh_request FOREIGN KEY (request_id) REFERENCES maintenance_requests (id) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_mh_actor FOREIGN KEY (actor_id) REFERENCES users (id) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_mh_target_user FOREIGN KEY (target_user_id) REFERENCES users (id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 7. Rent Alert Dismissals (Goal 10: Month-specific alert suppression)
CREATE TABLE IF NOT EXISTS rent_alert_dismissals (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  unit_id INT UNSIGNED NOT NULL,
  billing_month DATE NOT NULL,
  dismissed_by INT UNSIGNED NOT NULL,
  dismissed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_dismissal_unit_month (unit_id, billing_month),
  INDEX idx_rad_month (billing_month),
  CONSTRAINT fk_rad_unit FOREIGN KEY (unit_id) REFERENCES units (id) ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_rad_dismissed_by FOREIGN KEY (dismissed_by) REFERENCES users (id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Database-level immutability guards for maintenance_history (Goal 9)
DROP TRIGGER IF EXISTS trg_maintenance_history_no_update;
DROP TRIGGER IF EXISTS trg_maintenance_history_no_delete;

DELIMITER $$
CREATE TRIGGER trg_maintenance_history_no_update
BEFORE UPDATE ON maintenance_history
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000'
    SET MESSAGE_TEXT = 'maintenance_history is append-only and cannot be modified';
END$$

CREATE TRIGGER trg_maintenance_history_no_delete
BEFORE DELETE ON maintenance_history
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000'
    SET MESSAGE_TEXT = 'maintenance_history is append-only and cannot be deleted';
END$$
DELIMITER ;
