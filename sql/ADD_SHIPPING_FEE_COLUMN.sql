-- Add shipping_fee column to orders table
-- This column stores the actual shipping fee charged for each order
-- Default is 50.00 but can be 0 if free shipping promotion is applied

ALTER TABLE orders 
ADD COLUMN shipping_fee DECIMAL(10,2) DEFAULT 50.00 AFTER payment_method;

-- Update existing orders to have the default shipping fee
UPDATE orders 
SET shipping_fee = 50.00 
WHERE shipping_fee IS NULL;
