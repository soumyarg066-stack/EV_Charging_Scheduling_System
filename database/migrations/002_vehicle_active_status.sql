SET @vehicle_active_column_exists = (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'vehicles'
      AND COLUMN_NAME = 'is_active'
);

SET @vehicle_active_migration = IF(
    @vehicle_active_column_exists = 0,
    'ALTER TABLE `vehicles` ADD COLUMN `is_active` TINYINT(1) NOT NULL DEFAULT 1',
    'SELECT 1'
);

PREPARE vehicle_active_statement FROM @vehicle_active_migration;
EXECUTE vehicle_active_statement;
DEALLOCATE PREPARE vehicle_active_statement;
