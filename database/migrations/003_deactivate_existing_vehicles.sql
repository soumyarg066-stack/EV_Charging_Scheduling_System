-- Apply once to start with a fresh active fleet; retain all vehicle and booking rows.
UPDATE vehicles
SET is_active = 0
WHERE is_active = 1;
