-- Migration script to update order_issues table schema
-- This adds support for sellers and riders to report issues, not just buyers

-- Step 1: Backup existing data (optional, but recommended)
-- CREATE TABLE order_issues_backup AS SELECT * FROM order_issues;

-- Step 2: Drop the old table (if you want a clean migration)
-- WARNING: This will delete all existing data. Comment out if you want to preserve data.
-- DROP TABLE IF EXISTS order_issues;

-- Step 3: Create the new table with updated schema
-- If the table already exists, you'll need to drop it first or use ALTER TABLE statements

-- Option A: Drop and recreate (loses data)
DROP TABLE IF EXISTS order_issues;

CREATE TABLE IF NOT EXISTS order_issues (
    id INT AUTO_INCREMENT PRIMARY KEY,
    order_id INT NOT NULL,
    -- NEW: Who is reporting the issue?
    reporter_role ENUM('buyer', 'seller', 'rider', 'admin') NOT NULL,
    reporter_email VARCHAR(255) NOT NULL,
    -- NEW: Who the issue is against?
    reported_against_role ENUM('buyer', 'seller', 'rider', 'platform', 'other') NOT NULL DEFAULT 'seller',
    reported_against_email VARCHAR(255) NULL,
    -- Issue details
    issue_type VARCHAR(100) NOT NULL,
    issue_description TEXT NOT NULL,
    status ENUM('pending', 'in_progress', 'resolved', 'closed') DEFAULT 'pending',
    admin_response TEXT NULL,
    -- timestamps
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP NULL,
    
    -- Foreign key constraints
    FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
    
    -- Indexes for better performance
    INDEX idx_order_id (order_id),
    INDEX idx_reporter_role (reporter_role),
    INDEX idx_reporter_email (reporter_email),
    INDEX idx_reported_against_role (reported_against_role),
    INDEX idx_status (status),
    INDEX idx_created_at (created_at)
);

-- Option B: Alter existing table (preserves data but more complex)
-- Uncomment these if you want to preserve existing data:

/*
-- Add new columns
ALTER TABLE order_issues 
ADD COLUMN reporter_role ENUM('buyer', 'seller', 'rider', 'admin') NOT NULL DEFAULT 'buyer' AFTER order_id,
ADD COLUMN reporter_email VARCHAR(255) NOT NULL DEFAULT '' AFTER reporter_role,
ADD COLUMN reported_against_role ENUM('buyer', 'seller', 'rider', 'platform', 'other') NOT NULL DEFAULT 'seller' AFTER reporter_email,
ADD COLUMN reported_against_email VARCHAR(255) NULL AFTER reported_against_role;

-- Migrate existing data (assuming old schema had customer_email and seller_email)
UPDATE order_issues 
SET reporter_email = customer_email,
    reporter_role = 'buyer',
    reported_against_email = seller_email,
    reported_against_role = CASE 
        WHEN report_against = 'seller' THEN 'seller'
        WHEN report_against = 'delivery' THEN 'rider'
        WHEN report_against = 'platform' THEN 'platform'
        ELSE 'other'
    END
WHERE reporter_email = '';

-- Drop old columns
ALTER TABLE order_issues 
DROP COLUMN customer_email,
DROP COLUMN seller_email,
DROP COLUMN report_against;

-- Add indexes
CREATE INDEX idx_reporter_role ON order_issues(reporter_role);
CREATE INDEX idx_reporter_email ON order_issues(reporter_email);
CREATE INDEX idx_reported_against_role ON order_issues(reported_against_role);
*/

-- Common issue types for reference:
-- Buyer: 'damaged_product', 'wrong_item', 'missing_parts', 'quality_issue', 'size_issue', 'delivery_issue', 'seller_unresponsive', 'other'
-- Seller: 'payment_issue', 'delivery_delay', 'wrong_address', 'customer_unreachable', 'rider_issue', 'order_cancellation', 'fraudulent_order', 'other'
-- Rider: 'pickup_issue', 'address_issue', 'customer_unavailable', 'seller_unavailable', 'product_issue', 'other'
