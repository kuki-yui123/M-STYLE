-- Add is_active column to products table
-- This allows admins to deactivate/activate products

ALTER TABLE products 
ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE;

-- Set all existing products to active by default
UPDATE products SET is_active = TRUE WHERE is_active IS NULL;
