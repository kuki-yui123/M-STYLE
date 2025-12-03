-- Add seller_response column to reviews table
ALTER TABLE reviews 
ADD COLUMN seller_response TEXT NULL AFTER review_text,
ADD COLUMN response_date TIMESTAMP NULL AFTER seller_response;

-- Add index for faster queries
CREATE INDEX idx_seller_response ON reviews(seller_response(100));
