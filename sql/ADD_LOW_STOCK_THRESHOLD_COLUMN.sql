-- Add low_stock_threshold column to products table
-- This column will store the minimum stock level that triggers low stock alerts

USE `mstyle`;

-- Add the low_stock_threshold column after quantity
ALTER TABLE `products` 
ADD COLUMN `low_stock_threshold` INT DEFAULT 5 AFTER `quantity`;

-- Add an index for better query performance when checking low stock products
ALTER TABLE `products` 
ADD INDEX `idx_low_stock` (`quantity`, `low_stock_threshold`);

-- Optional: Update existing products to have a default threshold of 5
UPDATE `products` 
SET `low_stock_threshold` = 5 
WHERE `low_stock_threshold` IS NULL;
