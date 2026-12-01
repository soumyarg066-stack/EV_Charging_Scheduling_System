-- =====================================================================
-- EV CHARGING SCHEDULING SYSTEM
-- Database Schema Definition & Sample Seed Data
-- Target Database: ev_charging_db
-- Compatibility: MySQL 5.7+ / MySQL 8.0+ / MariaDB 10.4+ (XAMPP)
-- =====================================================================

-- 1. Create the Database safely if it doesn't already exist
CREATE DATABASE IF NOT EXISTS `ev_charging_db`
DEFAULT CHARACTER SET utf8mb4
COLLATE utf8mb4_unicode_ci;

USE `ev_charging_db`;

-- =====================================================================
-- TABLE 1: users
-- Stores system users including EV drivers and charging station admins.
-- =====================================================================
CREATE TABLE IF NOT EXISTS `users` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `full_name` VARCHAR(100) NOT NULL,
    `email` VARCHAR(120) NOT NULL UNIQUE,
    `password_hash` VARCHAR(255) NOT NULL,
    `phone` VARCHAR(20) DEFAULT NULL,
    `role` ENUM('DRIVER', 'ADMIN') NOT NULL DEFAULT 'DRIVER',
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX `idx_users_role` (`role`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- =====================================================================
-- TABLE 2: vehicles
-- Stores registered electric vehicles belonging to users.
-- Supports charging connector types, battery state, and emergency flags.
-- =====================================================================
CREATE TABLE IF NOT EXISTS `vehicles` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `user_id` INT NOT NULL,
    `vehicle_number` VARCHAR(30) NOT NULL UNIQUE,
    `model_name` VARCHAR(100) NOT NULL,
    `battery_capacity_kwh` DECIMAL(6, 2) NOT NULL DEFAULT 40.00,
    `current_battery_percentage` DECIMAL(5, 2) NOT NULL DEFAULT 50.00,
    `charging_type` ENUM('Type2_AC', 'CCS2_DC', 'CHAdeMO_DC', 'GB_T') NOT NULL DEFAULT 'CCS2_DC',
    `is_emergency` BOOLEAN NOT NULL DEFAULT FALSE,
    `is_active` TINYINT(1) NOT NULL DEFAULT 1,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT `fk_vehicles_user` 
        FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) 
        ON DELETE CASCADE ON UPDATE CASCADE,
    INDEX `idx_vehicles_user` (`user_id`),
    INDEX `idx_vehicles_charging_type` (`charging_type`),
    INDEX `idx_vehicles_emergency` (`is_emergency`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- =====================================================================
-- TABLE 3: stations
-- Physical charging station hubs with grid capacity constraints.
-- Supports grid overload prevention algorithms.
-- =====================================================================
CREATE TABLE IF NOT EXISTS `stations` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `station_name` VARCHAR(150) NOT NULL,
    `location` VARCHAR(255) NOT NULL,
    `latitude` DECIMAL(10, 7) DEFAULT NULL,
    `longitude` DECIMAL(10, 7) DEFAULT NULL,
    `max_grid_capacity_kw` DECIMAL(8, 2) NOT NULL DEFAULT 150.00,
    `current_load_kw` DECIMAL(8, 2) NOT NULL DEFAULT 0.00,
    `status` ENUM('ACTIVE', 'OVERLOADED', 'OFFLINE', 'MAINTENANCE') NOT NULL DEFAULT 'ACTIVE',
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX `idx_stations_status` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- =====================================================================
-- TABLE 4: chargers
-- Specific charging units/points installed at each station.
-- Tracks hardware connector type, power rating, and live operational status.
-- =====================================================================
CREATE TABLE IF NOT EXISTS `chargers` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `station_id` INT NOT NULL,
    `charger_identifier` VARCHAR(50) NOT NULL,
    `charger_type` ENUM('Type2_AC', 'CCS2_DC', 'CHAdeMO_DC', 'GB_T') NOT NULL,
    `power_rating_kw` DECIMAL(6, 2) NOT NULL DEFAULT 50.00,
    `status` ENUM('AVAILABLE', 'OCCUPIED', 'FAULTY', 'MAINTENANCE') NOT NULL DEFAULT 'AVAILABLE',
    `last_heartbeat` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT `fk_chargers_station` 
        FOREIGN KEY (`station_id`) REFERENCES `stations` (`id`) 
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT `uq_station_charger` 
        UNIQUE (`station_id`, `charger_identifier`),
    INDEX `idx_chargers_type` (`charger_type`),
    INDEX `idx_chargers_status` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- =====================================================================
-- TABLE 5: bookings
-- Charging appointments requested and scheduled.
-- Crucial for Double Booking Prevention, Greedy Allocation, & Recovery.
-- =====================================================================
CREATE TABLE IF NOT EXISTS `bookings` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `booking_reference` VARCHAR(36) NOT NULL UNIQUE,
    `user_id` INT NOT NULL,
    `vehicle_id` INT NOT NULL,
    `station_id` INT NOT NULL,
    `charger_id` INT DEFAULT NULL,
    `booking_date` DATE NOT NULL,
    `start_time` TIME NOT NULL,
    `end_time` TIME NOT NULL,
    `priority` ENUM('REGULAR', 'EMERGENCY') NOT NULL DEFAULT 'REGULAR',
    `status` ENUM('PENDING', 'CONFIRMED', 'CHARGING', 'COMPLETED', 'CANCELLED', 'RESCHEDULED', 'FAILED') NOT NULL DEFAULT 'PENDING',
    `energy_demanded_kwh` DECIMAL(6, 2) DEFAULT NULL,
    `allocated_at` TIMESTAMP NULL DEFAULT NULL,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT `fk_bookings_user` 
        FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) 
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT `fk_bookings_vehicle` 
        FOREIGN KEY (`vehicle_id`) REFERENCES `vehicles` (`id`) 
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT `fk_bookings_station` 
        FOREIGN KEY (`station_id`) REFERENCES `stations` (`id`) 
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT `fk_bookings_charger` 
        FOREIGN KEY (`charger_id`) REFERENCES `chargers` (`id`) 
        ON DELETE SET NULL ON UPDATE CASCADE,
    -- Fast composite index to check time overlaps and prevent double booking
    INDEX `idx_charger_schedule` (`charger_id`, `booking_date`, `start_time`, `end_time`),
    INDEX `idx_bookings_status` (`status`),
    INDEX `idx_bookings_priority` (`priority`),
    INDEX `idx_bookings_date` (`booking_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- =====================================================================
-- TABLE 6: waiting_queue
-- Queue management supporting FIFO and Emergency Priority preemption.
-- When all chargers are occupied, bookings wait here by arrival order.
-- =====================================================================
CREATE TABLE IF NOT EXISTS `waiting_queue` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `booking_id` INT NOT NULL UNIQUE,
    `station_id` INT NOT NULL,
    `priority_level` INT NOT NULL DEFAULT 1, -- 1: Regular, 2: High, 3: Emergency
    `queue_position` INT NOT NULL DEFAULT 1,
    `status` ENUM('WAITING', 'ALLOCATED', 'EXPIRED', 'CANCELLED') NOT NULL DEFAULT 'WAITING',
    `joined_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT `fk_queue_booking` 
        FOREIGN KEY (`booking_id`) REFERENCES `bookings` (`id`) 
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT `fk_queue_station` 
        FOREIGN KEY (`station_id`) REFERENCES `stations` (`id`) 
        ON DELETE CASCADE ON UPDATE CASCADE,
    -- Fast sorting index: Priority DESC, then joined_at ASC (FIFO)
    INDEX `idx_queue_order` (`station_id`, `status`, `priority_level`, `joined_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- =====================================================================
-- TABLE 7: audit_logs
-- Immutable tracking log for system events, fault detection,
-- grid overloads, conflict events, and auto-recovery decisions.
-- =====================================================================
CREATE TABLE IF NOT EXISTS `audit_logs` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `event_type` ENUM(
        'BOOKING_CREATED',
        'CHARGER_ALLOCATED',
        'DOUBLE_BOOKING_PREVENTED',
        'CHARGER_FAILURE',
        'GRID_OVERLOAD',
        'AUTO_RECOVERY',
        'STATUS_CHANGE',
        'SYSTEM_ALERT'
    ) NOT NULL,
    `severity` ENUM('INFO', 'WARNING', 'CRITICAL') NOT NULL DEFAULT 'INFO',
    `user_id` INT DEFAULT NULL,
    `station_id` INT DEFAULT NULL,
    `charger_id` INT DEFAULT NULL,
    `booking_id` INT DEFAULT NULL,
    `description` TEXT NOT NULL,
    `metadata_json` JSON DEFAULT NULL,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT `fk_audit_user` 
        FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) 
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT `fk_audit_station` 
        FOREIGN KEY (`station_id`) REFERENCES `stations` (`id`) 
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT `fk_audit_charger` 
        FOREIGN KEY (`charger_id`) REFERENCES `chargers` (`id`) 
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT `fk_audit_booking` 
        FOREIGN KEY (`booking_id`) REFERENCES `bookings` (`id`) 
        ON DELETE SET NULL ON UPDATE CASCADE,
    INDEX `idx_audit_event_time` (`event_type`, `created_at`),
    INDEX `idx_audit_station_time` (`station_id`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- =====================================================================
-- TABLE 8: notification_outbox
-- One idempotent email and SMS notification record per booking.
-- =====================================================================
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


-- =====================================================================
-- SAMPLE SEED DATA FOR TESTING AND VERIFICATION
-- =====================================================================

-- 1. Insert sample drivers; create administrators through backend.bootstrap_admin.
INSERT INTO `users` (`id`, `full_name`, `email`, `password_hash`, `phone`, `role`) VALUES
(2, 'Rahul Sharma', 'rahul@example.com', 'scrypt:32768:8:1$3u8UGUrGfeEsnGPj$f41f08399a22060ca5daeb4724229c10d76b6c473fdcca2f89e57504448dd67cc3ea9e44112034e5f930be09b44da6c29fba69e57e68bc7cad83b1a7ad6e6942', '9876543211', 'DRIVER'),
(3, 'City Hospital Emergency Fleet', 'emergency@hospital.org', 'scrypt:32768:8:1$SZRYJbHgvQ5XCQnO$6556d878a12af564338c593003420b1d3917534b442011c428b11174664e24f1d99022287dcdb70ef20218dc283dfaa2fd6ab4e7ba600a32126958453fc4c3cf', '9876543212', 'DRIVER')
ON DUPLICATE KEY UPDATE `email` = VALUES(`email`), `password_hash` = VALUES(`password_hash`);

-- 2. Insert Vehicles (Regular EV, Emergency EV Ambulance, Slow-charge AC EV)
INSERT INTO `vehicles` (`id`, `user_id`, `vehicle_number`, `model_name`, `battery_capacity_kwh`, `current_battery_percentage`, `charging_type`, `is_emergency`) VALUES
(1, 2, 'KA-01-EV-1001', 'Tata Nexon EV Max', 40.50, 32.00, 'CCS2_DC', FALSE),
(2, 3, 'KA-01-AMB-9999', 'Force Traveller EV Ambulance', 60.00, 14.50, 'CCS2_DC', TRUE),
(3, 2, 'KA-03-EV-2045', 'MG Comet EV', 17.30, 45.00, 'Type2_AC', FALSE)
ON DUPLICATE KEY UPDATE `vehicle_number` = VALUES(`vehicle_number`);

-- 3. Insert 8 Stations with Grid Limits and Coordinates
INSERT INTO `stations` (`id`, `station_name`, `location`, `latitude`, `longitude`, `max_grid_capacity_kw`, `current_load_kw`, `status`) VALUES
(1, 'Central GreenVolt Hub', 'MG Road Metro Station, Central Bangalore', 12.9754000, 77.6066000, 250.00, 45.00, 'ACTIVE'),
(2, 'EcoCharge Terminal South', 'Silk Board Junction, Outer Ring Road, Bangalore', 12.9176000, 77.6238000, 220.00, 30.00, 'ACTIVE'),
(3, 'TechZone Volt Park East', 'ITPL Main Road, Whitefield, Bangalore', 12.9863000, 77.7340000, 300.00, 60.00, 'ACTIVE'),
(4, 'Koramangala Smart Charging Hub', '80 Feet Road, 4th Block Koramangala, Bangalore', 12.9344000, 77.6289000, 200.00, 22.00, 'ACTIVE'),
(5, 'Indiranagar FastCharge Plaza', '100 Feet Road, HAL 2nd Stage Indiranagar, Bangalore', 12.9719000, 77.6412000, 250.00, 50.00, 'ACTIVE'),
(6, 'Electronic City Highway Supercharger', 'Phase 1, Electronic City Elevated Tollway, Bangalore', 12.8399000, 77.6770000, 350.00, 80.00, 'ACTIVE'),
(7, 'Hebbal North Gateway Terminal', 'Bellary Road near Hebbal Flyover, Bangalore', 13.0358000, 77.5970000, 260.00, 35.00, 'ACTIVE'),
(8, 'Malleshwaram Metro EV Hub', 'Sampige Road Metro Station, Malleshwaram, Bangalore', 12.9982000, 77.5714000, 220.00, 25.00, 'ACTIVE')
ON DUPLICATE KEY UPDATE `station_name` = VALUES(`station_name`);

-- 4. Insert 15 Chargers per Station (Total 120 Chargers)
INSERT INTO `chargers` (`id`, `station_id`, `charger_identifier`, `charger_type`, `power_rating_kw`, `status`) VALUES
(9, 1, 'CGH-CCS-03', 'CCS2_DC', 60.00, 'AVAILABLE'),
(10, 1, 'CGH-CCS-04', 'CCS2_DC', 60.00, 'FAULTY'),
(11, 1, 'CGH-CCS-05', 'CCS2_DC', 60.00, 'OCCUPIED'),
(12, 1, 'CGH-CCS-06', 'CCS2_DC', 50.00, 'AVAILABLE'),
(13, 1, 'CGH-AC-07', 'Type2_AC', 22.00, 'AVAILABLE'),
(14, 1, 'CGH-AC-08', 'Type2_AC', 22.00, 'AVAILABLE'),
(15, 1, 'CGH-AC-09', 'Type2_AC', 22.00, 'AVAILABLE'),
(16, 1, 'CGH-AC-10', 'Type2_AC', 11.00, 'AVAILABLE'),
(17, 1, 'CGH-AC-11', 'Type2_AC', 22.00, 'OCCUPIED'),
(18, 1, 'CGH-CHAD-12', 'CHAdeMO_DC', 50.00, 'AVAILABLE'),
(19, 1, 'CGH-CHAD-13', 'CHAdeMO_DC', 50.00, 'AVAILABLE'),
(20, 1, 'CGH-GBT-14', 'GB_T', 60.00, 'AVAILABLE'),
(21, 1, 'CGH-GBT-15', 'GB_T', 50.00, 'AVAILABLE'),
(127, 1, 'CGH-CCS-01', 'CCS2_DC', 150.00, 'AVAILABLE'),
(128, 1, 'CGH-CCS-02', 'CCS2_DC', 120.00, 'AVAILABLE'),
(23, 2, 'ECT-CCS-02', 'CCS2_DC', 120.00, 'AVAILABLE'),
(24, 2, 'ECT-CCS-03', 'CCS2_DC', 60.00, 'AVAILABLE'),
(25, 2, 'ECT-CCS-04', 'CCS2_DC', 60.00, 'AVAILABLE'),
(26, 2, 'ECT-CCS-05', 'CCS2_DC', 60.00, 'OCCUPIED'),
(27, 2, 'ECT-CCS-06', 'CCS2_DC', 50.00, 'AVAILABLE'),
(28, 2, 'ECT-AC-07', 'Type2_AC', 22.00, 'AVAILABLE'),
(29, 2, 'ECT-AC-08', 'Type2_AC', 22.00, 'AVAILABLE'),
(30, 2, 'ECT-AC-09', 'Type2_AC', 22.00, 'AVAILABLE'),
(31, 2, 'ECT-AC-10', 'Type2_AC', 11.00, 'AVAILABLE'),
(32, 2, 'ECT-AC-11', 'Type2_AC', 22.00, 'OCCUPIED'),
(33, 2, 'ECT-CHAD-12', 'CHAdeMO_DC', 50.00, 'AVAILABLE'),
(34, 2, 'ECT-CHAD-13', 'CHAdeMO_DC', 50.00, 'AVAILABLE'),
(35, 2, 'ECT-GBT-14', 'GB_T', 60.00, 'AVAILABLE'),
(36, 2, 'ECT-GBT-15', 'GB_T', 50.00, 'AVAILABLE'),
(142, 2, 'ECT-CCS-01', 'CCS2_DC', 150.00, 'AVAILABLE'),
(37, 3, 'TZV-CCS-01', 'CCS2_DC', 150.00, 'AVAILABLE'),
(38, 3, 'TZV-CCS-02', 'CCS2_DC', 120.00, 'AVAILABLE'),
(39, 3, 'TZV-CCS-03', 'CCS2_DC', 60.00, 'AVAILABLE'),
(40, 3, 'TZV-CCS-04', 'CCS2_DC', 60.00, 'AVAILABLE'),
(41, 3, 'TZV-CCS-05', 'CCS2_DC', 60.00, 'OCCUPIED'),
(42, 3, 'TZV-CCS-06', 'CCS2_DC', 50.00, 'AVAILABLE'),
(43, 3, 'TZV-AC-07', 'Type2_AC', 22.00, 'AVAILABLE'),
(44, 3, 'TZV-AC-08', 'Type2_AC', 22.00, 'AVAILABLE'),
(45, 3, 'TZV-AC-09', 'Type2_AC', 22.00, 'AVAILABLE'),
(46, 3, 'TZV-AC-10', 'Type2_AC', 11.00, 'AVAILABLE'),
(47, 3, 'TZV-AC-11', 'Type2_AC', 22.00, 'MAINTENANCE'),
(48, 3, 'TZV-CHAD-12', 'CHAdeMO_DC', 50.00, 'AVAILABLE'),
(49, 3, 'TZV-CHAD-13', 'CHAdeMO_DC', 50.00, 'AVAILABLE'),
(50, 3, 'TZV-GBT-14', 'GB_T', 60.00, 'AVAILABLE'),
(51, 3, 'TZV-GBT-15', 'GB_T', 50.00, 'AVAILABLE'),
(52, 4, 'KSC-CCS-01', 'CCS2_DC', 150.00, 'AVAILABLE'),
(53, 4, 'KSC-CCS-02', 'CCS2_DC', 120.00, 'AVAILABLE'),
(54, 4, 'KSC-CCS-03', 'CCS2_DC', 60.00, 'AVAILABLE'),
(55, 4, 'KSC-CCS-04', 'CCS2_DC', 60.00, 'AVAILABLE'),
(56, 4, 'KSC-CCS-05', 'CCS2_DC', 60.00, 'OCCUPIED'),
(57, 4, 'KSC-CCS-06', 'CCS2_DC', 50.00, 'AVAILABLE'),
(58, 4, 'KSC-AC-07', 'Type2_AC', 22.00, 'AVAILABLE'),
(59, 4, 'KSC-AC-08', 'Type2_AC', 22.00, 'AVAILABLE'),
(60, 4, 'KSC-AC-09', 'Type2_AC', 22.00, 'AVAILABLE'),
(61, 4, 'KSC-AC-10', 'Type2_AC', 11.00, 'AVAILABLE'),
(62, 4, 'KSC-AC-11', 'Type2_AC', 22.00, 'OCCUPIED'),
(63, 4, 'KSC-CHAD-12', 'CHAdeMO_DC', 50.00, 'AVAILABLE'),
(64, 4, 'KSC-CHAD-13', 'CHAdeMO_DC', 50.00, 'AVAILABLE'),
(65, 4, 'KSC-GBT-14', 'GB_T', 60.00, 'AVAILABLE'),
(66, 4, 'KSC-GBT-15', 'GB_T', 50.00, 'AVAILABLE'),
(67, 5, 'IFC-CCS-01', 'CCS2_DC', 150.00, 'AVAILABLE'),
(68, 5, 'IFC-CCS-02', 'CCS2_DC', 120.00, 'AVAILABLE'),
(69, 5, 'IFC-CCS-03', 'CCS2_DC', 60.00, 'AVAILABLE'),
70, 5, 'IFC-CCS-04', 'CCS2_DC', 60.00, 'AVAILABLE'),
71, 5, 'IFC-CCS-05', 'CCS2_DC', 60.00, 'OCCUPIED'),
72, 5, 'IFC-CCS-06', 'CCS2_DC', 50.00, 'AVAILABLE'),
73, 5, 'IFC-AC-07', 'Type2_AC', 22.00, 'AVAILABLE'),
74, 5, 'IFC-AC-08', 'Type2_AC', 22.00, 'AVAILABLE'),
75, 5, 'IFC-AC-09', 'Type2_AC', 22.00, 'AVAILABLE'),
76, 5, 'IFC-AC-10', 'Type2_AC', 11.00, 'AVAILABLE'),
77, 5, 'IFC-AC-11', 'Type2_AC', 22.00, 'OCCUPIED'),
78, 5, 'IFC-CHAD-12', 'CHAdeMO_DC', 50.00, 'AVAILABLE'),
79, 5, 'IFC-CHAD-13', 'CHAdeMO_DC', 50.00, 'AVAILABLE'),
80, 5, 'IFC-GBT-14', 'GB_T', 60.00, 'AVAILABLE'),
81, 5, 'IFC-GBT-15', 'GB_T', 50.00, 'AVAILABLE'),
82, 6, 'ECH-CCS-01', 'CCS2_DC', 150.00, 'AVAILABLE'),
83, 6, 'ECH-CCS-02', 'CCS2_DC', 120.00, 'AVAILABLE'),
84, 6, 'ECH-CCS-03', 'CCS2_DC', 60.00, 'AVAILABLE'),
85, 6, 'ECH-CCS-04', 'CCS2_DC', 60.00, 'AVAILABLE'),
86, 6, 'ECH-CCS-05', 'CCS2_DC', 60.00, 'OCCUPIED'),
87, 6, 'ECH-CCS-06', 'CCS2_DC', 50.00, 'AVAILABLE'),
88, 6, 'ECH-AC-07', 'Type2_AC', 22.00, 'AVAILABLE'),
89, 6, 'ECH-AC-08', 'Type2_AC', 22.00, 'AVAILABLE'),
90, 6, 'ECH-AC-09', 'Type2_AC', 22.00, 'AVAILABLE'),
91, 6, 'ECH-AC-10', 'Type2_AC', 11.00, 'AVAILABLE'),
92, 6, 'ECH-AC-11', 'Type2_AC', 22.00, 'OCCUPIED'),
93, 6, 'ECH-CHAD-12', 'CHAdeMO_DC', 50.00, 'AVAILABLE'),
94, 6, 'ECH-CHAD-13', 'CHAdeMO_DC', 50.00, 'OCCUPIED'),
95, 6, 'ECH-GBT-14', 'GB_T', 60.00, 'AVAILABLE'),
96, 6, 'ECH-GBT-15', 'GB_T', 50.00, 'AVAILABLE'),
97, 7, 'HNG-CCS-01', 'CCS2_DC', 150.00, 'AVAILABLE'),
98, 7, 'HNG-CCS-02', 'CCS2_DC', 120.00, 'AVAILABLE'),
99, 7, 'HNG-CCS-03', 'CCS2_DC', 60.00, 'AVAILABLE'),
100, 7, 'HNG-CCS-04', 'CCS2_DC', 60.00, 'AVAILABLE'),
101, 7, 'HNG-CCS-05', 'CCS2_DC', 60.00, 'OCCUPIED'),
102, 7, 'HNG-CCS-06', 'CCS2_DC', 50.00, 'AVAILABLE'),
103, 7, 'HNG-AC-07', 'Type2_AC', 22.00, 'AVAILABLE'),
104, 7, 'HNG-AC-08', 'Type2_AC', 22.00, 'AVAILABLE'),
105, 7, 'HNG-AC-09', 'Type2_AC', 22.00, 'AVAILABLE'),
106, 7, 'HNG-AC-10', 'Type2_AC', 11.00, 'AVAILABLE'),
107, 7, 'HNG-AC-11', 'Type2_AC', 22.00, 'OCCUPIED'),
108, 7, 'HNG-CHAD-12', 'CHAdeMO_DC', 50.00, 'AVAILABLE'),
109, 7, 'HNG-CHAD-13', 'CHAdeMO_DC', 50.00, 'AVAILABLE'),
110, 7, 'HNG-GBT-14', 'GB_T', 60.00, 'AVAILABLE'),
111, 7, 'HNG-GBT-15', 'GB_T', 50.00, 'AVAILABLE'),
112, 8, 'MME-CCS-01', 'CCS2_DC', 150.00, 'AVAILABLE'),
113, 8, 'MME-CCS-02', 'CCS2_DC', 120.00, 'AVAILABLE'),
114, 8, 'MME-CCS-03', 'CCS2_DC', 60.00, 'AVAILABLE'),
115, 8, 'MME-CCS-04', 'CCS2_DC', 60.00, 'AVAILABLE'),
116, 8, 'MME-CCS-05', 'CCS2_DC', 60.00, 'OCCUPIED'),
117, 8, 'MME-CCS-06', 'CCS2_DC', 50.00, 'AVAILABLE'),
118, 8, 'MME-AC-07', 'Type2_AC', 22.00, 'AVAILABLE'),
119, 8, 'MME-AC-08', 'Type2_AC', 22.00, 'AVAILABLE'),
120, 8, 'MME-AC-09', 'Type2_AC', 22.00, 'AVAILABLE'),
121, 8, 'MME-AC-10', 'Type2_AC', 11.00, 'AVAILABLE'),
122, 8, 'MME-AC-11', 'Type2_AC', 22.00, 'OCCUPIED'),
123, 8, 'MME-CHAD-12', 'CHAdeMO_DC', 50.00, 'AVAILABLE'),
124, 8, 'MME-CHAD-13', 'CHAdeMO_DC', 50.00, 'AVAILABLE'),
125, 8, 'MME-GBT-14', 'GB_T', 60.00, 'AVAILABLE'),
126, 8, 'MME-GBT-15', 'GB_T', 50.00, 'AVAILABLE')
ON DUPLICATE KEY UPDATE `charger_identifier` = VALUES(`charger_identifier`);

-- 5. Insert Sample Bookings
INSERT INTO `bookings` (`id`, `booking_reference`, `user_id`, `vehicle_id`, `station_id`, `charger_id`, `booking_date`, `start_time`, `end_time`, `priority`, `status`, `energy_demanded_kwh`, `allocated_at`) VALUES
(1, 'BK-20261030-001', 2, 1, 1, 2, CURDATE(), '10:00:00', '11:00:00', 'REGULAR', 'CHARGING', 27.50, NOW()),
(2, 'BK-20261030-002', 3, 2, 1, NULL, CURDATE(), '11:15:00', '12:00:00', 'EMERGENCY', 'PENDING', 51.30, NULL)
ON DUPLICATE KEY UPDATE `booking_reference` = VALUES(`booking_reference`);

-- 6. Insert Sample Waiting Queue Entry (Emergency EV placed in queue awaiting allocation)
INSERT INTO `waiting_queue` (`id`, `booking_id`, `station_id`, `priority_level`, `queue_position`, `status`) VALUES
(1, 2, 1, 3, 1, 'WAITING')
ON DUPLICATE KEY UPDATE `booking_id` = VALUES(`booking_id`);

-- 7. Insert Audit Logs (Tracking system initialization and status events)
INSERT INTO `audit_logs` (`id`, `event_type`, `severity`, `user_id`, `station_id`, `charger_id`, `booking_id`, `description`, `metadata_json`) VALUES
(1, 'SYSTEM_ALERT', 'INFO', 1, 1, NULL, NULL, 'EV Charging Scheduling System database schema initialized successfully.', '{"version": "1.0", "phase": "Phase 2"}'),
(2, 'CHARGER_FAILURE', 'WARNING', NULL, 1, 4, NULL, 'Charger CGH-CHAD-04 reported hardware fault. Marked as FAULTY.', '{"charger_id": 4, "fault_code": "ERR_CONN_TIMEOUT"}')
ON DUPLICATE KEY UPDATE `id` = VALUES(`id`);
