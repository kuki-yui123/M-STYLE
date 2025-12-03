-- Add flag-related columns to products table if they don't exist
-- Run this SQL script to add the necessary columns for the flag feature

USE `mstyle`;

-- Add flag_reason column
ALTER TABLE products 
ADD COLUMN IF NOT EXISTS flag_reason TEXT;

-- Add flagged_at column
ALTER TABLE products 
ADD COLUMN IF NOT EXISTS flagged_at TIMESTAMP NULL;

-- Add flagged_by column
ALTER TABLE products 
ADD COLUMN IF NOT EXISTS flagged_by VARCHAR(255);

-- Add is_flagged boolean column
ALTER TABLE products 
ADD COLUMN IF NOT EXISTS is_flagged BOOLEAN DEFAULT FALSE;

-- Update existing flagged products to set is_flagged = TRUE
UPDATE products 
SET is_flagged = TRUE 
WHERE flag_reason IS NOT NULL;

-- Note: The application will automatically attempt to add these columns
-- when the flag_product route is first called, but you can run this
-- script manually to add them ahead of time.
