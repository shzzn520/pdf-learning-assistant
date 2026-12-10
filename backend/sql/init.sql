-- PDF 智能学习助手 — MySQL 8 建表脚本
-- 字符集统一 utf8mb4（spec 6 非功能规格）；不存储 PDF 二进制（AGENTS 禁止事项）

CREATE DATABASE IF NOT EXISTS `pdf_learning`
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE `pdf_learning`;

-- 用户
CREATE TABLE IF NOT EXISTS `users` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `openid` VARCHAR(64) DEFAULT NULL COMMENT '微信 openid，测试登录为空',
  `nickname` VARCHAR(100) NOT NULL DEFAULT '同学' COMMENT '昵称，同时作为账号登录标识',
  `password_hash` VARCHAR(255) DEFAULT NULL COMMENT '登录密码哈希（scrypt），绝不明文；历史测试账号回填统一初始密码',
  `avatar_url` VARCHAR(500) DEFAULT NULL,
  `points` INT NOT NULL DEFAULT 0 COMMENT '统一积分账本余额（与 point_ledgers 同事务更新）',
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
  `page_count` INT NOT NULL DEFAULT 0 COMMENT 'PDF 为页数；docx/md 为章节数',
  `file_format` VARCHAR(10) NOT NULL DEFAULT 'pdf' COMMENT '来源格式 pdf/docx/md/text/image',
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

-- 文档解析任务（数据库队列）
CREATE TABLE IF NOT EXISTS `parse_jobs` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `document_id` BIGINT UNSIGNED NOT NULL,
  `status` VARCHAR(20) NOT NULL DEFAULT 'queued' COMMENT 'queued/running/completed/failed/cancelled',
  `attempts` INT NOT NULL DEFAULT 0,
  `max_attempts` INT NOT NULL DEFAULT 3,
  `next_attempt_at` DATETIME NOT NULL,
  `lease_until` DATETIME DEFAULT NULL,
  `last_error` VARCHAR(500) DEFAULT NULL,
  `completed_at` DATETIME DEFAULT NULL,
  `created_at` DATETIME NOT NULL,
  `updated_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_parse_job_document` (`document_id`),
  KEY `idx_parse_job_status_due` (`status`, `next_attempt_at`),
  KEY `idx_parse_job_lease` (`lease_until`),
  CONSTRAINT `fk_parse_job_document` FOREIGN KEY (`document_id`) REFERENCES `documents` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='文档解析任务';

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

-- 知识点语义向量（可选，未配置 Embeddings 时使用关键词检索）
CREATE TABLE IF NOT EXISTS `knowledge_embeddings` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `knowledge_point_id` BIGINT UNSIGNED NOT NULL,
  `model` VARCHAR(120) NOT NULL,
  `vector` JSON NOT NULL,
  `created_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_embedding_knowledge_point` (`knowledge_point_id`),
  KEY `idx_embedding_knowledge_point` (`knowledge_point_id`),
  CONSTRAINT `fk_embedding_knowledge_point` FOREIGN KEY (`knowledge_point_id`) REFERENCES `knowledge_points` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='知识点语义向量';

-- 用户对知识点的掌握证据
CREATE TABLE IF NOT EXISTS `knowledge_mastery` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `knowledge_point_id` BIGINT UNSIGNED NOT NULL,
  `attempts` INT NOT NULL DEFAULT 0,
  `correct_count` INT NOT NULL DEFAULT 0,
  `mastery_score` FLOAT NOT NULL DEFAULT 0.5,
  `last_rating` VARCHAR(10) DEFAULT NULL,
  `last_result` VARCHAR(10) DEFAULT NULL,
  `last_studied_at` DATETIME DEFAULT NULL,
  `created_at` DATETIME NOT NULL,
  `updated_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_mastery_user_knowledge` (`user_id`, `knowledge_point_id`),
  KEY `idx_mastery_knowledge_point` (`knowledge_point_id`),
  KEY `idx_mastery_last_studied` (`last_studied_at`),
  CONSTRAINT `fk_mastery_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_mastery_knowledge_point` FOREIGN KEY (`knowledge_point_id`) REFERENCES `knowledge_points` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户知识点掌握度';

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

-- 知识点记忆卡片
CREATE TABLE IF NOT EXISTS `flashcards` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `knowledge_point_id` BIGINT UNSIGNED NOT NULL,
  `front` TEXT NOT NULL,
  `back` TEXT NOT NULL,
  `due_at` DATETIME NOT NULL,
  `repetitions` INT NOT NULL DEFAULT 0,
  `interval_days` INT NOT NULL DEFAULT 0,
  `last_rating` VARCHAR(10) DEFAULT NULL,
  `created_at` DATETIME NOT NULL,
  `updated_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_flashcard_user_kp` (`user_id`, `knowledge_point_id`),
  KEY `idx_flashcards_due` (`user_id`, `due_at`),
  CONSTRAINT `fk_flashcards_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_flashcards_kp` FOREIGN KEY (`knowledge_point_id`) REFERENCES `knowledge_points` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='知识点记忆卡片';

-- 限时模拟考
CREATE TABLE IF NOT EXISTS `mock_exams` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `course_id` BIGINT UNSIGNED NOT NULL,
  `duration_minutes` INT NOT NULL,
  `status` VARCHAR(20) NOT NULL DEFAULT 'in_progress',
  `total_count` INT NOT NULL DEFAULT 0,
  `correct_count` INT NOT NULL DEFAULT 0,
  `score` INT NOT NULL DEFAULT 0,
  `started_at` DATETIME NOT NULL,
  `finished_at` DATETIME DEFAULT NULL,
  `created_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_mock_exams_user_status` (`user_id`, `status`),
  KEY `idx_mock_exams_course` (`course_id`),
  CONSTRAINT `fk_mock_exams_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_mock_exams_course` FOREIGN KEY (`course_id`) REFERENCES `courses` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='限时模拟考';

CREATE TABLE IF NOT EXISTS `mock_exam_items` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `exam_id` BIGINT UNSIGNED NOT NULL,
  `question_id` BIGINT UNSIGNED NOT NULL,
  `order_index` INT NOT NULL,
  `user_answer` TEXT DEFAULT NULL,
  `is_correct` TINYINT(1) DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_exam_question` (`exam_id`, `question_id`),
  KEY `idx_exam_items_question` (`question_id`),
  CONSTRAINT `fk_exam_items_exam` FOREIGN KEY (`exam_id`) REFERENCES `mock_exams` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_exam_items_question` FOREIGN KEY (`question_id`) REFERENCES `questions` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='模拟考题目';

-- 苏格拉底式辅导
CREATE TABLE IF NOT EXISTS `tutor_sessions` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `knowledge_point_id` BIGINT UNSIGNED NOT NULL,
  `created_at` DATETIME NOT NULL,
  `updated_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_tutor_sessions_user` (`user_id`),
  KEY `idx_tutor_sessions_kp` (`knowledge_point_id`),
  CONSTRAINT `fk_tutor_sessions_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_tutor_sessions_kp` FOREIGN KEY (`knowledge_point_id`) REFERENCES `knowledge_points` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='苏格拉底辅导会话';

CREATE TABLE IF NOT EXISTS `tutor_messages` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `session_id` BIGINT UNSIGNED NOT NULL,
  `role` VARCHAR(10) NOT NULL,
  `content` TEXT NOT NULL,
  `created_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_tutor_messages_session` (`session_id`),
  CONSTRAINT `fk_tutor_messages_session` FOREIGN KEY (`session_id`) REFERENCES `tutor_sessions` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='辅导会话消息';

-- 文档摘录与个人笔记
CREATE TABLE IF NOT EXISTS `document_notes` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `document_id` BIGINT UNSIGNED NOT NULL,
  `page_start` INT NOT NULL DEFAULT 1,
  `page_end` INT NOT NULL DEFAULT 1,
  `quote` TEXT DEFAULT NULL,
  `content` TEXT NOT NULL,
  `created_at` DATETIME NOT NULL,
  `updated_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_document_notes_user_doc` (`user_id`, `document_id`),
  CONSTRAINT `fk_document_notes_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_document_notes_doc` FOREIGN KEY (`document_id`) REFERENCES `documents` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='文档摘录笔记';

-- 专注计时与个人积分
CREATE TABLE IF NOT EXISTS `focus_sessions` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `planned_minutes` INT NOT NULL,
  `duration_seconds` INT NOT NULL DEFAULT 0,
  `points` INT NOT NULL DEFAULT 0,
  `status` VARCHAR(20) NOT NULL DEFAULT 'active',
  `started_at` DATETIME NOT NULL,
  `finished_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_focus_sessions_user_status` (`user_id`, `status`),
  CONSTRAINT `fk_focus_sessions_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='专注计时记录';

-- 微信订阅消息额度（一次性授权每次 +1，成功下发一条 -1）
CREATE TABLE IF NOT EXISTS `notify_subscriptions` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `tmpl_id` VARCHAR(64) NOT NULL,
  `quota` INT NOT NULL DEFAULT 0,
  `last_subscribed_at` DATETIME DEFAULT NULL,
  `last_sent_at` DATETIME DEFAULT NULL,
  `created_at` DATETIME NOT NULL,
  `updated_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_notify_user_tmpl` (`user_id`, `tmpl_id`),
  KEY `idx_notify_user` (`user_id`),
  CONSTRAINT `fk_notify_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='微信订阅消息额度';

-- 统一积分流水（同事件不重复加分）
CREATE TABLE IF NOT EXISTS `point_ledgers` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `amount` INT NOT NULL,
  `reason` VARCHAR(32) NOT NULL,
  `ref_key` VARCHAR(64) NOT NULL,
  `balance_after` INT NOT NULL DEFAULT 0,
  `created_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_point_user_reason_ref` (`user_id`, `reason`, `ref_key`),
  KEY `idx_point_user` (`user_id`),
  KEY `idx_point_reason` (`reason`),
  KEY `idx_point_created` (`created_at`),
  CONSTRAINT `fk_point_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='积分流水';

-- 好友关系（pending 待对方确认，accepted 生效）
CREATE TABLE IF NOT EXISTS `friendships` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `friend_id` BIGINT UNSIGNED NOT NULL,
  `status` VARCHAR(20) NOT NULL DEFAULT 'accepted' COMMENT 'pending/accepted',
  `created_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_friend_user_friend` (`user_id`, `friend_id`),
  KEY `idx_friend_user` (`user_id`),
  KEY `idx_friend_friend` (`friend_id`),
  KEY `idx_friend_status` (`status`),
  CONSTRAINT `fk_friend_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_friend_friend` FOREIGN KEY (`friend_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='好友关系';

-- 好友聊天会话（每个好友对一条，user_id 为发起方）
CREATE TABLE IF NOT EXISTS `chat_conversations` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL,
  `peer_id` BIGINT UNSIGNED NOT NULL,
  `last_message` VARCHAR(200) NOT NULL DEFAULT '',
  `last_message_at` DATETIME NOT NULL,
  `created_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_chat_user_peer` (`user_id`, `peer_id`),
  KEY `idx_chat_user` (`user_id`),
  KEY `idx_chat_peer` (`peer_id`),
  KEY `idx_chat_last_at` (`last_message_at`),
  CONSTRAINT `fk_chat_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_chat_peer` FOREIGN KEY (`peer_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='好友聊天会话';

-- 聊天消息（reader_id 非空表示对方尚未读，读取后置空）
CREATE TABLE IF NOT EXISTS `chat_messages` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `conversation_id` BIGINT UNSIGNED NOT NULL,
  `sender_id` BIGINT UNSIGNED NOT NULL,
  `reader_id` BIGINT UNSIGNED DEFAULT NULL,
  `content` TEXT NOT NULL,
  `created_at` DATETIME NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_chatmsg_conv` (`conversation_id`),
  KEY `idx_chatmsg_sender` (`sender_id`),
  KEY `idx_chatmsg_reader` (`reader_id`),
  KEY `idx_chatmsg_created` (`created_at`),
  CONSTRAINT `fk_chatmsg_conv` FOREIGN KEY (`conversation_id`) REFERENCES `chat_conversations` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_chatmsg_sender` FOREIGN KEY (`sender_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_chatmsg_reader` FOREIGN KEY (`reader_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='好友聊天消息';
