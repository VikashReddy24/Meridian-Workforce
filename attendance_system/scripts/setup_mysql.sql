-- MySQL 8.x Initialization Script for Enterprise Employee Attendance Management System
-- Run as MySQL root/admin: mysql -u root -p < scripts/setup_mysql.sql

CREATE DATABASE IF NOT EXISTS enterprise_attendance
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'attendance_user'@'localhost' IDENTIFIED BY 'CHANGE_ME_STRONG_PASSWORD';
CREATE USER IF NOT EXISTS 'attendance_user'@'127.0.0.1' IDENTIFIED BY 'CHANGE_ME_STRONG_PASSWORD';

GRANT ALL PRIVILEGES ON enterprise_attendance.* TO 'attendance_user'@'localhost';
GRANT ALL PRIVILEGES ON enterprise_attendance.* TO 'attendance_user'@'127.0.0.1';

FLUSH PRIVILEGES;
