-- Update existing notification types based on message content
-- This fixes notifications that were created before the type field was properly set

-- Update product flagged notifications
UPDATE notifications 
SET type = 'product_flagged' 
WHERE message LIKE '%flagged for policy violation%' 
  AND (type IS NULL OR type = 'order' OR type = 'review');

-- Update product deactivated notifications
UPDATE notifications 
SET type = 'product_deactivated' 
WHERE message LIKE '%deactivated by admin%' 
  AND (type IS NULL OR type = 'order' OR type = 'review');

-- Update product activated notifications
UPDATE notifications 
SET type = 'product_activated' 
WHERE message LIKE '%activated by admin%' 
  AND (type IS NULL OR type = 'order' OR type = 'review');

-- Update rider assigned notifications
UPDATE notifications 
SET type = 'rider_assigned' 
WHERE message LIKE '%Rider%accepted delivery%' 
  AND (type IS NULL OR type = 'order');

-- Update cancellation notifications
UPDATE notifications 
SET type = 'cancellation' 
WHERE message LIKE '%cancelled%' 
  AND (type IS NULL OR type = 'order');

-- Verify the updates
SELECT type, COUNT(*) as count, 
       SUBSTRING(message, 1, 50) as sample_message
FROM notifications 
GROUP BY type, SUBSTRING(message, 1, 50)
ORDER BY type, count DESC;
