-- Add report_against column to existing order_issues table
-- Run this if the table already exists without the report_against column

ALTER TABLE order_issues 
ADD COLUMN report_against ENUM('seller', 'delivery', 'product', 'platform', 'other') NOT NULL DEFAULT 'seller' 
AFTER seller_email;

-- Add index for the new column
ALTER TABLE order_issues 
ADD INDEX idx_report_against (report_against);