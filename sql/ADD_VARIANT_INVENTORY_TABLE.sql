-- Create variant_inventory table for tracking stock per color and size combination
CREATE TABLE IF NOT EXISTS `variant_inventory` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `product_id` INT NOT NULL,
  `color` VARCHAR(100) NOT NULL,
  `size` VARCHAR(50) NOT NULL,
  `stock_quantity` INT NOT NULL DEFAULT 0,
  `low_stock_threshold` INT DEFAULT 5,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  
  FOREIGN KEY (`product_id`) REFERENCES `products`(`id`) ON DELETE CASCADE,
  UNIQUE KEY `unique_variant` (`product_id`, `color`, `size`),
  INDEX `idx_product_id` (`product_id`),
  INDEX `idx_stock` (`stock_quantity`),
  INDEX `idx_color` (`color`),
  INDEX `idx_size` (`size`)
);
