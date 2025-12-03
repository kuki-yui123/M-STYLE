
CREATE DATABASE `mstyle`;

USE `mstyle`;

/*Table structure for table `archive` */

CREATE TABLE `archive` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `first_name` varchar(50) NOT NULL,
  `last_name` varchar(50) NOT NULL,
  `password` varchar(50) NOT NULL,
  `email` varchar(50) NOT NULL,
  `phone_number` varchar(20) DEFAULT NULL,
  `address` text DEFAULT NULL,
  `user_type` varchar(50) NOT NULL,
  `valid_id_path` VARCHAR(500),
  `dti_path` VARCHAR(500),
  `bir_path` VARCHAR(500),
  `business_permit_path` VARCHAR(500)
);

/*Table structure for table `cart` */

CREATE TABLE `cart` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` varchar(255) NOT NULL,
  `price` varchar(50) NOT NULL,
  `quantity` varchar(50) NOT NULL,
  `variations` varchar(50) NOT NULL,
  `image` varchar(50) NOT NULL,
  `size` varchar(50) NOT NULL,
  `email` varchar(50) NOT NULL,
  `seller_email` varchar(50) NOT NULL,
  `product_id` int(50) NOT NULL,
  FOREIGN KEY (`product_id`) REFERENCES `products`(`id`) ON DELETE CASCADE
);

/*Table structure for table `checkout` */

CREATE TABLE `checkout` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` varchar(255) NOT NULL,
  `price` decimal(10,2) NOT NULL,
  `quantity` int(11) NOT NULL,
  `variations` varchar(255) DEFAULT NULL,
  `image` varchar(255) DEFAULT NULL,
  `size` varchar(50) DEFAULT NULL,
  `email` varchar(255) NOT NULL,
  `address` TEXT DEFAULT NULL,
  `seller_email` varchar(255) DEFAULT NULL,
  `product_id` int(11) DEFAULT NULL,
  FOREIGN KEY (`product_id`) REFERENCES `products`(`id`) ON DELETE CASCADE
);

/*Table structure for table `orders` */

CREATE TABLE `orders` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` varchar(255) NOT NULL,
  `quantity` varchar(50) NOT NULL,
  `date` timestamp NOT NULL DEFAULT current_timestamp(),
  `total_price` varchar(50) NOT NULL,
  `payment_method` varchar(50) NOT NULL,
  `status` varchar(50) DEFAULT 'Pending',
  `email` varchar(50) NOT NULL,
  `address` TEXT DEFAULT NULL,
  `seller_email` varchar(50) NOT NULL,
  `rider_email` varchar(255) DEFAULT NULL,
  `product_id` int(11) DEFAULT NULL,
  `image` varchar(255) DEFAULT NULL,
  `variations` VARCHAR(255) DEFAULT NULL,
  `size` VARCHAR(50) DEFAULT NULL,
  `delivered_at` TIMESTAMP NULL,
  `received_at` TIMESTAMP NULL,
  `auto_complete_at` TIMESTAMP NULL,
  `is_auto_completed` BOOLEAN DEFAULT NULL,
  FOREIGN KEY (`product_id`) REFERENCES `products`(`id`) ON DELETE CASCADE,
  INDEX `idx_rider_email` (`rider_email`),
  INDEX `idx_status_rider` (`status`, `rider_email`)
);


/*Table structure for table `pending_sellers` */

CREATE TABLE pending_sellers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL,
    business_name VARCHAR(200) NOT NULL,
    phone_number VARCHAR(20) NOT NULL,
    address TEXT NOT NULL,
    business_type ENUM('individual', 'business') NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    password VARCHAR(255) NOT NULL,
    otp VARCHAR(6),
    
    -- Document file paths
    valid_id_path VARCHAR(500),
    dti_path VARCHAR(500),
    bir_path VARCHAR(500),
    business_permit_path VARCHAR(500),
    
    -- Application status and timestamps
    status ENUM('pending', 'approved', 'rejected') DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    reviewed_at TIMESTAMP NULL,
    reviewed_by INT NULL,
    
    -- Additional notes from admin
    admin_notes TEXT NULL,
    rejection_reason TEXT NULL,
    
    -- Indexes for better performance
    INDEX idx_email (email),
    INDEX idx_status (status),
    INDEX idx_created_at (created_at),
    INDEX idx_business_type (business_type)
);


CREATE TABLE  `pending_users` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `email` varchar(100) NOT NULL,
  `password` varchar(255) NOT NULL,
  `first_name` varchar(50) NOT NULL,
  `last_name` varchar(50) NOT NULL,
  `phone_number` varchar(20) DEFAULT NULL,
  `address` text DEFAULT NULL,
  `user_type` varchar(20) NOT NULL,
  `valid_id_path` varchar(255) DEFAULT NULL,
  
  -- Rider-specific vehicle information
  `vehicle_type` ENUM('motorcycle', 'bicycle', 'car', 'tricycle') DEFAULT NULL,
  `vehicle_model` varchar(100) DEFAULT NULL,
  `vehicle_plate_number` varchar(20) DEFAULT NULL,
  `vehicle_year_model` varchar(4) DEFAULT NULL,
  
  -- Rider-specific documents
  `or_cr_path` varchar(500) DEFAULT NULL,
  `nbi_clearance_path` varchar(500) DEFAULT NULL,
  
  `status` varchar(20) DEFAULT 'pending',
  `rejection_reason` text DEFAULT NULL,
  `created_at` timestamp DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY `email` (`email`),
  INDEX `idx_vehicle_type` (`vehicle_type`),
  INDEX `idx_user_type` (`user_type`)
);


CREATE TABLE `products` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` varchar(255) NOT NULL,
  `category` varchar(50) NOT NULL,
  `description` text NOT NULL,
  `variations` text NOT NULL,
  `price` varchar(50) NOT NULL,
  `image` TEXT NOT NULL,
  `quantity` varchar(50) NOT NULL,
  `seller_email` varchar(50) NOT NULL,
  `sold` int(11) DEFAULT 0,
  `rating` decimal(3,2) DEFAULT NULL,
  `image_colors` text NOT NULL,
  `sizes` text NOT NULL
);


/*Table structure for table `users` */


CREATE TABLE `users` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `first_name` varchar(50) NOT NULL,
  `last_name` varchar(50) NOT NULL,
  `password` VARCHAR(255) NOT NULL,
  `email` varchar(50) NOT NULL,
  `phone_number` VARCHAR(20) DEFAULT NULL,
  `address` TEXT DEFAULT NULL,
  `user_type` varchar(50) NOT NULL,
  `valid_id_path` VARCHAR(500) DEFAULT NULL,
  `dti_path` VARCHAR(500) DEFAULT NULL,
  `bir_path` VARCHAR(500) DEFAULT NULL,
  `business_permit_path` VARCHAR(500) DEFAULT NULL,
  `business_name` VARCHAR(200) DEFAULT NULL,
  `business_type` ENUM('individual', 'business') DEFAULT NULL,
  `profile_picture` VARCHAR(500) DEFAULT NULL,
  
  -- Rider-specific vehicle information
  `vehicle_type` ENUM('motorcycle', 'bicycle', 'car', 'tricycle') DEFAULT NULL,
  `vehicle_model` varchar(100) DEFAULT NULL,
  `vehicle_plate_number` varchar(20) DEFAULT NULL,
  `vehicle_year_model` varchar(4) DEFAULT NULL,
  
  -- Rider-specific documents
  `or_cr_path` varchar(500) DEFAULT NULL,
  `nbi_clearance_path` varchar(500) DEFAULT NULL,
  
  `created_at` timestamp DEFAULT CURRENT_TIMESTAMP,

  INDEX `idx_valid_id_path` (`valid_id_path`),
  INDEX `idx_business_type` (`business_type`),
  INDEX `idx_vehicle_type` (`vehicle_type`),
  INDEX `idx_user_type` (`user_type`)
);

/*Table structure for table `reviews` */

CREATE TABLE `reviews` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `order_id` int(11) NOT NULL,
  `product_id` int(11) NOT NULL,
  `customer_email` varchar(255) NOT NULL,
  `seller_email` varchar(255) NOT NULL,
  `rating` int(1) NOT NULL CHECK (rating >= 1 AND rating <= 5),
  `review_text` text NOT NULL,
  `created_at` timestamp DEFAULT CURRENT_TIMESTAMP,
  INDEX `idx_order_customer` (`order_id`, `customer_email`),
  INDEX `idx_product_id` (`product_id`),
  INDEX `idx_seller_email` (`seller_email`),
  INDEX `idx_rating` (`rating`),
  FOREIGN KEY (`product_id`) REFERENCES `products`(`id`) ON DELETE CASCADE
);

/*Table structure for table `wishlist` */

CREATE TABLE `wishlist` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `user_id` int(11) NOT NULL,
  `product_id` int(11) NOT NULL,
  `created_at` timestamp DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY `unique_user_product` (`user_id`, `product_id`),
  INDEX `idx_user_id` (`user_id`),
  INDEX `idx_product_id` (`product_id`),
  FOREIGN KEY (`user_id`) REFERENCES `users`(`id`) ON DELETE CASCADE,
  FOREIGN KEY (`product_id`) REFERENCES `products`(`id`) ON DELETE CASCADE
);


CREATE TABLE notifications (
    id INT AUTO_INCREMENT PRIMARY KEY,
    seller_email VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    type VARCHAR(50) DEFAULT 'order',
    is_read BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    order_id INT,
    INDEX idx_seller_email (seller_email),
    INDEX idx_created_at (created_at),
    INDEX idx_is_read (is_read)
);

/*Table structure for table `promotions` */

CREATE TABLE `promotions` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `name` VARCHAR(255) NOT NULL,
  `code` VARCHAR(50) NOT NULL UNIQUE,
  `seller_email` VARCHAR(255) NOT NULL,
  `type` ENUM('percentage', 'fixed', 'buy_one_get_one', 'free_shipping') NOT NULL,
  `discount_value` DECIMAL(10,2) DEFAULT NULL,
  `max_discount` DECIMAL(10,2) DEFAULT NULL,
  `min_purchase` DECIMAL(10,2) DEFAULT 0.00,
  `min_quantity` INT DEFAULT 1,
  `usage_limit_per_customer` INT DEFAULT NULL,
  `total_usage_limit` INT DEFAULT NULL,
  `current_usage_count` INT DEFAULT 0,
  `start_date` DATE NOT NULL,
  `start_time` TIME DEFAULT '00:00:00',
  `end_date` DATE NOT NULL,
  `end_time` TIME DEFAULT '23:59:59',
  `product_scope` ENUM('all', 'specific', 'category') DEFAULT 'all',
  `is_active` BOOLEAN DEFAULT TRUE,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  
  INDEX `idx_seller_email` (`seller_email`),
  INDEX `idx_code` (`code`),
  INDEX `idx_active_dates` (`is_active`, `start_date`, `end_date`),
  INDEX `idx_type` (`type`),
  INDEX `idx_product_scope` (`product_scope`)
);

/*Table structure for table `promotion_products` */

CREATE TABLE `promotion_products` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `promotion_id` INT NOT NULL,
  `product_id` INT NOT NULL,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  
  FOREIGN KEY (`promotion_id`) REFERENCES `promotions`(`id`) ON DELETE CASCADE,
  FOREIGN KEY (`product_id`) REFERENCES `products`(`id`) ON DELETE CASCADE,
  UNIQUE KEY `unique_promotion_product` (`promotion_id`, `product_id`),
  INDEX `idx_promotion_id` (`promotion_id`),
  INDEX `idx_product_id` (`product_id`)
);

/*Table structure for table `promotion_categories` */

CREATE TABLE `promotion_categories` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `promotion_id` INT NOT NULL,
  `category` VARCHAR(100) NOT NULL,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  
  FOREIGN KEY (`promotion_id`) REFERENCES `promotions`(`id`) ON DELETE CASCADE,
  UNIQUE KEY `unique_promotion_category` (`promotion_id`, `category`),
  INDEX `idx_promotion_id` (`promotion_id`),
  INDEX `idx_category` (`category`)
);

/*Table structure for table `promotion_usage` */

CREATE TABLE `promotion_usage` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `promotion_id` INT NOT NULL,
  `order_id` INT NOT NULL,
  `customer_email` VARCHAR(255) NOT NULL,
  `discount_applied` DECIMAL(10,2) NOT NULL,
  `used_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  
  FOREIGN KEY (`promotion_id`) REFERENCES `promotions`(`id`) ON DELETE CASCADE,
  FOREIGN KEY (`order_id`) REFERENCES `orders`(`id`) ON DELETE CASCADE,
  INDEX `idx_promotion_id` (`promotion_id`),
  INDEX `idx_order_id` (`order_id`),
  INDEX `idx_customer_email` (`customer_email`),
  INDEX `idx_used_at` (`used_at`)
);


