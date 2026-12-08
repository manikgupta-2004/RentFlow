# Schema

Answer each of these, in your own words.

- **Table by table: what columns and types does each one have?**
  *(Defined in `backend/sql/schema.sql`)*
  1. **`users`**
     - `id` `INT UNSIGNED AUTO_INCREMENT PK`
     - `name` `VARCHAR(100) NOT NULL`
     - `email` `VARCHAR(255) NOT NULL UNIQUE`
     - `password_hash` `VARCHAR(255) NOT NULL` (bcrypt hash, never plaintext)
     - `role` `ENUM('manager', 'contractor') NOT NULL`
     - `owner_id` `INT UNSIGNED NULL FK -> users.id` (workspace root owner; self-referencing for owners, inherited by contractors/co-managers)
     - `is_active` `TINYINT(1) NOT NULL DEFAULT 1`
     - `created_at` `DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP`
     - `updated_at` `DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP`
  2. **`units`**
     - `id` `INT UNSIGNED AUTO_INCREMENT PK`
     - `owner_id` `INT UNSIGNED NOT NULL FK -> users.id`
     - `unit_number` `VARCHAR(50) NOT NULL` (`UNIQUE KEY uq_units_owner_number (owner_id, unit_number)`)
     - `address` `VARCHAR(255) NOT NULL`
     - `monthly_rent` `DECIMAL(10, 2) NOT NULL` (`CHECK (monthly_rent > 0)`)
     - `tenant_name` `VARCHAR(120) NOT NULL`
     - `is_archived` `TINYINT(1) NOT NULL DEFAULT 0`
     - `archived_at` `DATETIME NULL`
     - `created_at` `DATETIME`, `updated_at` `DATETIME`
  3. **`rent_payments`**
     - `id` `INT UNSIGNED AUTO_INCREMENT PK`
     - `unit_id` `INT UNSIGNED NOT NULL FK -> units.id`
     - `billing_month` `DATE NOT NULL` (normalized to `YYYY-MM-01`)
     - `expected_rent` `DECIMAL(10, 2) NOT NULL` (`CHECK > 0`)
     - `amount_paid` `DECIMAL(10, 2) NOT NULL` (`CHECK > 0`)
     - `classification` `ENUM('matched', 'underpaid', 'overpaid') NOT NULL`
     - `payment_date` `DATE NOT NULL`
     - `recorded_by` `INT UNSIGNED NOT NULL FK -> users.id`
     - `notes` `VARCHAR(255) NULL`
     - `created_at` `DATETIME`
     - `UNIQUE KEY uq_rent_unit_month (unit_id, billing_month)`
  4. **`maintenance_requests`**
     - `id` `INT UNSIGNED AUTO_INCREMENT PK`
     - `unit_id` `INT UNSIGNED NOT NULL FK -> units.id`
     - `description` `TEXT NOT NULL`
     - `priority` `ENUM('low', 'medium', 'high', 'urgent') NOT NULL DEFAULT 'medium'`
     - `status` `ENUM('Reported', 'Triaged', 'Scheduled', 'Resolved') NOT NULL DEFAULT 'Reported'`
     - `created_by` `INT UNSIGNED NOT NULL FK -> users.id`
     - `resolved_at` `DATETIME NULL`
     - `created_at` `DATETIME`, `updated_at` `DATETIME`
  5. **`request_assignments`**
     - `request_id` `INT UNSIGNED NOT NULL FK -> maintenance_requests.id`
     - `contractor_id` `INT UNSIGNED NOT NULL FK -> users.id`
     - `assigned_by` `INT UNSIGNED NOT NULL FK -> users.id`
     - `assigned_at` `DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP`
     - Composite `PRIMARY KEY (request_id, contractor_id)`
  6. **`maintenance_history`**
     - `id` `BIGINT UNSIGNED AUTO_INCREMENT PK`
     - `request_id` `INT UNSIGNED NOT NULL FK -> maintenance_requests.id`
     - `event_type` `ENUM('created', 'edited', 'status_changed', 'contractor_assigned', 'contractor_unassigned', 'note') NOT NULL`
     - `previous_status` `VARCHAR(20) NULL`
     - `new_status` `VARCHAR(20) NULL`
     - `actor_id` `INT UNSIGNED NOT NULL FK -> users.id`
     - `target_user_id` `INT UNSIGNED NULL FK -> users.id`
     - `note` `TEXT NULL`
     - `created_at` `DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP`
  7. **`rent_alert_dismissals`**
     - `id` `INT UNSIGNED AUTO_INCREMENT PK`
     - `unit_id` `INT UNSIGNED NOT NULL FK -> units.id`
     - `billing_month` `DATE NOT NULL` (normalized `YYYY-MM-01`)
     - `dismissed_by` `INT UNSIGNED NOT NULL FK -> users.id`
     - `dismissed_at` `DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP`
     - `UNIQUE KEY uq_dismissal_unit_month (unit_id, billing_month)`

- **Which relationships are one-to-many, and which are many-to-many?**
  - **One-to-many:**
    - `users (1) -> (N) users` (owner workspace to contractors / co-managers via `owner_id`)
    - `users (1) -> (N) units` (owner workspace to units via `owner_id`)
    - `units (1) -> (N) rent_payments`
    - `units (1) -> (N) maintenance_requests`
    - `units (1) -> (N) rent_alert_dismissals`
    - `users (1) -> (N) maintenance_requests` (creator)
    - `users (1) -> (N) rent_payments` (manager who recorded payment)
    - `maintenance_requests (1) -> (N) maintenance_history`
  - **Many-to-many:**
    - `maintenance_requests (M) <-> (N) users` (contractors) via `request_assignments`, allowing multiple contractors per request and multiple requests per contractor.

- **Which constraints are enforced by the database, and which by application code — and why did you draw the line there?**
  - **Enforced by MySQL:** Primary keys, foreign keys (`ON DELETE RESTRICT` on units/users/history so archived units or users cannot break historical audit trails), `UNIQUE` constraints (`users.email`, `(owner_id, unit_number)` on `units`, `(unit_id, billing_month)` on `rent_payments` and `rent_alert_dismissals`), `ENUM` value domains, positive monetary `CHECK` constraints, and `BEFORE UPDATE` / `BEFORE DELETE` triggers on `maintenance_history` to guarantee append-only immutability.
  - **Enforced by Flask application code:** Role-based permissions (e.g., ensuring `contractor_id` in `request_assignments` actually has `role = 'contractor'`, blocking contractors from rent/unit/assignment routes), the maintenance state-machine transitions (`Reported -> Triaged -> Scheduled -> Resolved`, `Resolved -> Triaged`, and requiring `>= 1` assigned contractor before `Scheduled`), and date-based grace-period alert calculations. Putting role checks and state transitions in Flask keeps error messages explicit and avoids brittle procedural SQL logic.

- **What did you deliberately denormalise?**
  - **`rent_payments.expected_rent` and `rent_payments.classification`:** Stored on each payment row at recording time instead of always recomputing from `units.monthly_rent`. If a unit's monthly rent increases in a future lease, past months' payment classifications (`matched`/`underpaid`/`overpaid`) must remain historically accurate.
  - **`maintenance_requests.resolved_at`:** Stored directly on `maintenance_requests` (and cleared if reopened) even though resolution timestamps also exist in `maintenance_history`. This makes the dashboard's "resolved this week" and "resolved per week over the last 8 weeks" queries simple `GROUP BY` aggregations without scanning the full audit log.

- **What would break first if this had 100x the data?**
  - **Description `LIKE '%term%'` search on `maintenance_requests`:** Leading-wildcard `LIKE` cannot use a standard B-tree index and will degrade into full table scans as rows grow; switching to MySQL `FULLTEXT` search (or a dedicated search index) would be needed.
  - **Single-row / per-unit bulk rent lookups & dashboard aggregations:** At 100x units and payments, monthly rent-roll exports and overdue-alert queries joining `units`, `rent_payments`, and `rent_alert_dismissals` will benefit from composite covering indexes `(is_archived, id)` and pre-aggregated monthly summaries, and pagination using `OFFSET` on deep pages will slow down compared to keyset pagination.
