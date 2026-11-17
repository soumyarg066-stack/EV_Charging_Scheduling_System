CREATE TABLE IF NOT EXISTS `notification_outbox` (
    `id` BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    `booking_id` INT NOT NULL,
    `channel` ENUM('EMAIL', 'SMS') NOT NULL,
    `status` ENUM('PENDING', 'PROCESSING', 'SENT', 'FAILED', 'SKIPPED') NOT NULL DEFAULT 'PENDING',
    `attempt_count` TINYINT UNSIGNED NOT NULL DEFAULT 0,
    `provider_message_id` VARCHAR(128) DEFAULT NULL,
    `error_message` TEXT DEFAULT NULL,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `sent_at` TIMESTAMP NULL DEFAULT NULL,
    CONSTRAINT `fk_notification_booking`
        FOREIGN KEY (`booking_id`) REFERENCES `bookings` (`id`)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT `uq_notification_booking_channel`
        UNIQUE (`booking_id`, `channel`),
    INDEX `idx_notification_status_created` (`status`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
