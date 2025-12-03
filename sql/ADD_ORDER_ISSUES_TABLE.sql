-- Create order_issues table to store issue reports from buyers, sellers, and riders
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

-- Common issue types for reference:
-- Buyer: 'damaged_product', 'wrong_item', 'missing_parts', 'quality_issue', 'size_issue', 'delivery_issue', 'seller_unresponsive', 'other'
-- Seller: 'payment_issue', 'delivery_delay', 'wrong_address', 'customer_unreachable', 'rider_issue', 'order_cancellation', 'fraudulent_order', 'other'
-- Rider: 'pickup_issue', 'address_issue', 'customer_unavailable', 'seller_unavailable', 'product_issue', 'other'
