-- ============================================================================
-- ShopNow - Phase 3 Non-Destructive MVP Completion Migration
-- Safe to run on an existing database: NO DROP statements, preserves all data.
-- Run: mysql -u <user> -p <database> < database/migration_phase3.sql
-- ============================================================================

-- 1. Checkout idempotency table (prevents duplicate orders on retries/double-clicks)
CREATE TABLE IF NOT EXISTS checkout_requests (
    request_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    idempotency_key VARCHAR(64) NOT NULL,
    request_fingerprint VARCHAR(64) NOT NULL,
    order_id INT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE,
    CONSTRAINT unique_user_checkout_key UNIQUE (user_id, idempotency_key),
    INDEX idx_cr_order (order_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 2. Durable email outbox with deduplication & retry tracking
CREATE TABLE IF NOT EXISTS email_outbox (
    outbox_id INT AUTO_INCREMENT PRIMARY KEY,
    email_type VARCHAR(50) NOT NULL,
    recipient_email VARCHAR(150) NOT NULL,
    subject VARCHAR(255) NOT NULL,
    body_text TEXT NOT NULL,
    body_html MEDIUMTEXT NOT NULL,
    dedup_key VARCHAR(120) NULL UNIQUE,
    status ENUM('pending', 'sent', 'failed') DEFAULT 'pending',
    attempts INT DEFAULT 0,
    max_attempts INT DEFAULT 5,
    last_error VARCHAR(255) NULL,
    next_retry_at DATETIME NULL,
    sent_at DATETIME NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_outbox_status_retry (status, next_retry_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 3. Admin audit log (excludes passwords, tokens, and reset links)
CREATE TABLE IF NOT EXISTS admin_audit_log (
    audit_id INT AUTO_INCREMENT PRIMARY KEY,
    admin_id INT NULL,
    admin_username VARCHAR(50) NOT NULL,
    action VARCHAR(80) NOT NULL,
    target_type VARCHAR(50) NOT NULL,
    target_id VARCHAR(64) NULL,
    details VARCHAR(255) NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_audit_admin (admin_id),
    INDEX idx_audit_target (target_type, target_id),
    INDEX idx_audit_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 4. Additive columns (safe idempotent checks via information_schema)
SET @db := DATABASE();

-- categories.slug
SET @sql := IF(
    (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = @db AND table_name = 'categories' AND column_name = 'slug') = 0,
    'ALTER TABLE categories ADD COLUMN slug VARCHAR(120) NULL UNIQUE',
    'SELECT 1'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- products.sku
SET @sql := IF(
    (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = @db AND table_name = 'products' AND column_name = 'sku') = 0,
    'ALTER TABLE products ADD COLUMN sku VARCHAR(64) NULL UNIQUE',
    'SELECT 1'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- orders snapshot & payment_status columns
SET @sql := IF(
    (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = @db AND table_name = 'orders' AND column_name = 'customer_name') = 0,
    'ALTER TABLE orders ADD COLUMN customer_name VARCHAR(100) NULL',
    'SELECT 1'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := IF(
    (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = @db AND table_name = 'orders' AND column_name = 'customer_email') = 0,
    'ALTER TABLE orders ADD COLUMN customer_email VARCHAR(100) NULL',
    'SELECT 1'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := IF(
    (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = @db AND table_name = 'orders' AND column_name = 'customer_phone') = 0,
    'ALTER TABLE orders ADD COLUMN customer_phone VARCHAR(20) NULL',
    'SELECT 1'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := IF(
    (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = @db AND table_name = 'orders' AND column_name = 'subtotal') = 0,
    'ALTER TABLE orders ADD COLUMN subtotal DECIMAL(10, 2) NULL',
    'SELECT 1'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := IF(
    (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = @db AND table_name = 'orders' AND column_name = 'shipping_fee') = 0,
    'ALTER TABLE orders ADD COLUMN shipping_fee DECIMAL(10, 2) NULL',
    'SELECT 1'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := IF(
    (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = @db AND table_name = 'orders' AND column_name = 'payment_status') = 0,
    'ALTER TABLE orders ADD COLUMN payment_status ENUM(''Unpaid'', ''Paid'', ''Refunded'') DEFAULT ''Unpaid''',
    'SELECT 1'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- order_items snapshot columns
SET @sql := IF(
    (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = @db AND table_name = 'order_items' AND column_name = 'product_name') = 0,
    'ALTER TABLE order_items ADD COLUMN product_name VARCHAR(150) NULL',
    'SELECT 1'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := IF(
    (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = @db AND table_name = 'order_items' AND column_name = 'product_sku') = 0,
    'ALTER TABLE order_items ADD COLUMN product_sku VARCHAR(64) NULL',
    'SELECT 1'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := IF(
    (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = @db AND table_name = 'order_items' AND column_name = 'original_price') = 0,
    'ALTER TABLE order_items ADD COLUMN original_price DECIMAL(10, 2) NULL',
    'SELECT 1'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := IF(
    (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = @db AND table_name = 'order_items' AND column_name = 'discount') = 0,
    'ALTER TABLE order_items ADD COLUMN discount INT DEFAULT 0',
    'SELECT 1'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql := IF(
    (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = @db AND table_name = 'order_items' AND column_name = 'line_total') = 0,
    'ALTER TABLE order_items ADD COLUMN line_total DECIMAL(10, 2) NULL',
    'SELECT 1'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;
