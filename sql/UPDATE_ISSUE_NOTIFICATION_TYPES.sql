-- Update existing buyer notifications to set correct type for issue reports
-- This fixes any notifications that were created before the type field was properly set

-- Update notifications that contain "issue report" in the message to have type 'issue_update'
UPDATE buyer_notifications 
SET type = 'issue_update' 
WHERE LOWER(message) LIKE '%issue report%' 
AND (type IS NULL OR type != 'issue_update');

-- Verify the update
SELECT 
    id,
    buyer_email,
    type,
    LEFT(message, 100) as message_preview,
    created_at
FROM buyer_notifications 
WHERE type = 'issue_update'
ORDER BY created_at DESC
LIMIT 10;

-- Show count of issue notifications
SELECT 
    type,
    COUNT(*) as count
FROM buyer_notifications
GROUP BY type;
