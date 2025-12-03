-- Add shipping_fee column to orders table
-- Default value is 50 (standard shipping fee)
-- Will be 0 when free shipping promotion is applied

ALTER TABLE `orders` 
ADD COLUMN `shipping_fee` DECIMAL(10,2) NOT NULL DEFAULT 50.00 
AFTER `product_id`;

-- Add index for better query performance
CREATE INDEX `idx_shipping_fee` ON `orders`(`shipping_fee`);
