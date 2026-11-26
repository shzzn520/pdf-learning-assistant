-- PDF 智能学习助手 — MySQL 8 建表脚本
-- 字符集统一 utf8mb4（spec 6 非功能规格）；不存储 PDF 二进制（AGENTS 禁止事项）

CREATE DATABASE IF NOT EXISTS `pdf_learning`
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE `pdf_learning`;

-- 用户
CREATE TABLE IF NOT EXISTS `users` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `openid` VARCHAR(64) DEFAULT NULL COMMENT '微信 openid，测试登录为空',
  `nickname` VARCHAR(100) NOT NULL DEFAULT '同学',
  `avatar_url` VARCHAR(500) DEFAULT NULL,
  `created_at` DATETIME NOT NULL,
  `updated_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_users_openid` (`openid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户';

-- 课程（软删除）
CREATE TABLE IF NOT EXISTS `courses` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `name` VARCHAR(150) NOT NULL,
  `description` TEXT,
  `deleted_at` DATETIME DEFAULT NULL,
  `created_at` DATETIME NOT NULL,
  `updated_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_courses_user` (`user_id`),
  KEY `idx_courses_deleted` (`deleted_at`),
  CONSTRAINT `fk_courses_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='课程';

-- 文档（只存路径，不存二进制）
CREATE TABLE IF NOT EXISTS `documents` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `course_id` BIGINT UNSIGNED NOT NULL,
  `filename` VARCHAR(255) NOT NULL COMMENT '原始文件名，仅展示',
  `file_path` VARCHAR(500) NOT NULL COMMENT 'UUID 文件名',
  `file_size` BIGINT NOT NULL DEFAULT 0,
  `status` VARCHAR(20) NOT NULL DEFAULT 'uploaded' COMMENT 'uploaded/parsing/parsed/failed',
  `page_count` INT NOT NULL DEFAULT 0,
  `error_message` TEXT,
  `summary` TEXT COMMENT 'AI 生成摘要',
  `deleted_at` DATETIME DEFAULT NULL,
  `created_at` DATETIME NOT NULL,
  `updated_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_documents_course` (`course_id`),
  KEY `idx_documents_status` (`status`),
  KEY `idx_documents_deleted` (`deleted_at`),
  CONSTRAINT `fk_documents_course` FOREIGN KEY (`course_id`) REFERENCES `courses` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='文档';

-- 知识点（必带页码范围）
CREATE TABLE IF NOT EXISTS `knowledge_points` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `document_id` BIGINT UNSIGNED NOT NULL,
  `title` VARCHAR(255) NOT NULL,
  `content` TEXT NOT NULL,
  `summary` TEXT COMMENT 'AI 生成摘要',
  `page_start` INT NOT NULL DEFAULT 1,
  `page_end` INT NOT NULL DEFAULT 1,
  `section_title` VARCHAR(255) DEFAULT NULL,
  `created_at` DATETIME NOT NULL,
  `updated_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_kp_document` (`document_id`),
  CONSTRAINT `fk_kp_document` FOREIGN KEY (`document_id`) REFERENCES `documents` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='知识点';

-- 题目（选项为 JSON）
CREATE TABLE IF NOT EXISTS `questions` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `knowledge_point_id` BIGINT UNSIGNED NOT NULL,
  `question_type` VARCHAR(20) NOT NULL COMMENT 'single/multiple/boolean/fill',
  `difficulty` VARCHAR(10) NOT NULL DEFAULT 'medium' COMMENT 'easy/medium/hard',
  `question_text` TEXT NOT NULL,
  `options_json` JSON DEFAULT NULL,
  `answer_text` TEXT NOT NULL,
  `explanation` TEXT,
  `created_at` DATETIME NOT NULL,
  `updated_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_questions_kp` (`knowledge_point_id`),
  KEY `idx_questions_type` (`question_type`),
  CONSTRAINT `fk_questions_kp` FOREIGN KEY (`knowledge_point_id`) REFERENCES `knowledge_points` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='题目';

-- 答题记录（错题本来源）
CREATE TABLE IF NOT EXISTS `answer_records` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `question_id` BIGINT UNSIGNED NOT NULL,
  `user_answer` TEXT NOT NULL,
  `is_correct` TINYINT(1) NOT NULL DEFAULT 0,
  `answered_at` DATETIME NOT NULL,
  `removed_at` DATETIME DEFAULT NULL COMMENT '错题移除时间',
  PRIMARY KEY (`id`),
  KEY `idx_answers_user_correct` (`user_id`, `is_correct`),
  KEY `idx_answers_question` (`question_id`),
  KEY `idx_answers_time` (`answered_at`),
  CONSTRAINT `fk_answers_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_answers_question` FOREIGN KEY (`question_id`) REFERENCES `questions` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='答题记录';

-- 复习任务
CREATE TABLE IF NOT EXISTS `review_tasks` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `knowledge_point_id` BIGINT UNSIGNED NOT NULL,
  `due_at` DATETIME NOT NULL,
  `status` VARCHAR(20) NOT NULL DEFAULT 'pending' COMMENT 'pending/completed/skipped',
  `ease_factor` DECIMAL(4,2) NOT NULL DEFAULT 2.50,
  `review_count` INT NOT NULL DEFAULT 0,
  `created_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_review_user_status` (`user_id`, `status`),
  KEY `idx_review_due` (`due_at`),
  CONSTRAINT `fk_review_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_review_kp` FOREIGN KEY (`knowledge_point_id`) REFERENCES `knowledge_points` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='复习任务';

-- 收藏
CREATE TABLE IF NOT EXISTS `favorites` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `knowledge_point_id` BIGINT UNSIGNED NOT NULL,
  `created_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_fav_user_kp` (`user_id`, `knowledge_point_id`),
  CONSTRAINT `fk_fav_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_fav_kp` FOREIGN KEY (`knowledge_point_id`) REFERENCES `knowledge_points` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='知识点收藏';

-- 每日打卡
CREATE TABLE IF NOT EXISTS `checkins` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `checkin_date` DATE NOT NULL,
  `created_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_checkin_user_date` (`user_id`, `checkin_date`),
  CONSTRAINT `fk_checkin_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='每日打卡';
