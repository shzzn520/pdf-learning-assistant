-- MySQL 8 建表脚本（TechDesign.md 第 5 节 + 已确认的 summary 字段）
-- 字符集 UTF-8（utf8mb4）；外键与查询字段建立索引；courses/documents 软删除。
-- 说明：应用启动时 db.create_all() 会自动建表；本脚本供生产/答辩手动初始化与核对使用。

CREATE DATABASE IF NOT EXISTS pdf_learning DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE pdf_learning;

CREATE TABLE IF NOT EXISTS users (
  id BIGINT NOT NULL AUTO_INCREMENT,
  openid VARCHAR(64) NULL UNIQUE COMMENT '微信 openid；测试账号为 NULL',
  nickname VARCHAR(100) NOT NULL DEFAULT '学生',
  avatar_url VARCHAR(500) NULL,
  created_at DATETIME NOT NULL,
  updated_at DATETIME NOT NULL,
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS courses (
  id BIGINT NOT NULL AUTO_INCREMENT,
  user_id BIGINT NOT NULL,
  name VARCHAR(150) NOT NULL,
  description TEXT NULL,
  deleted_at DATETIME NULL,
  PRIMARY KEY (id),
  KEY idx_courses_user (user_id),
  KEY idx_courses_deleted (deleted_at),
  CONSTRAINT fk_courses_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS documents (
  id BIGINT NOT NULL AUTO_INCREMENT,
  course_id BIGINT NOT NULL,
  filename VARCHAR(255) NOT NULL COMMENT '原始文件名（仅展示）',
  file_path VARCHAR(500) NOT NULL COMMENT 'UUID 存储路径',
  file_size BIGINT NOT NULL DEFAULT 0,
  status ENUM('uploaded','parsing','parsed','failed') NOT NULL DEFAULT 'uploaded',
  page_count INT NULL DEFAULT 0,
  summary TEXT NULL COMMENT '文档摘要（已确认新增）',
  error_message TEXT NULL,
  deleted_at DATETIME NULL,
  PRIMARY KEY (id),
  KEY idx_documents_course (course_id),
  KEY idx_documents_status (status),
  KEY idx_documents_deleted (deleted_at),
  CONSTRAINT fk_documents_course FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS knowledge_points (
  id BIGINT NOT NULL AUTO_INCREMENT,
  document_id BIGINT NOT NULL,
  title VARCHAR(255) NOT NULL,
  content TEXT NOT NULL,
  summary TEXT NULL COMMENT '知识点摘要（已确认新增）',
  page_start INT NULL,
  page_end INT NULL,
  section_title VARCHAR(255) NULL,
  PRIMARY KEY (id),
  KEY idx_kp_document (document_id),
  CONSTRAINT fk_kp_document FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS questions (
  id BIGINT NOT NULL AUTO_INCREMENT,
  knowledge_point_id BIGINT NOT NULL,
  question_type ENUM('single','multiple','boolean','fill') NOT NULL,
  difficulty ENUM('easy','medium','hard') NOT NULL DEFAULT 'medium',
  question_text TEXT NOT NULL,
  options_json JSON NULL,
  answer_text TEXT NOT NULL,
  explanation TEXT NULL,
  page_start INT NULL,
  page_end INT NULL,
  PRIMARY KEY (id),
  KEY idx_questions_kp (knowledge_point_id),
  KEY idx_questions_type (question_type),
  CONSTRAINT fk_questions_kp FOREIGN KEY (knowledge_point_id) REFERENCES knowledge_points(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS answer_records (
  id BIGINT NOT NULL AUTO_INCREMENT,
  user_id BIGINT NOT NULL,
  question_id BIGINT NOT NULL,
  user_answer TEXT NOT NULL,
  is_correct BOOLEAN NOT NULL DEFAULT FALSE,
  answered_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  KEY idx_answers_user (user_id),
  KEY idx_answers_question (question_id),
  KEY idx_answers_time (answered_at),
  CONSTRAINT fk_answers_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_answers_question FOREIGN KEY (question_id) REFERENCES questions(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS review_tasks (
  id BIGINT NOT NULL AUTO_INCREMENT,
  user_id BIGINT NOT NULL,
  knowledge_point_id BIGINT NOT NULL,
  due_at DATETIME NOT NULL,
  status ENUM('pending','completed','skipped') NOT NULL DEFAULT 'pending',
  ease_factor DECIMAL(4,2) NOT NULL DEFAULT 2.50,
  review_count INT NOT NULL DEFAULT 0,
  PRIMARY KEY (id),
  KEY idx_review_user (user_id),
  KEY idx_review_kp (knowledge_point_id),
  KEY idx_review_due (due_at),
  CONSTRAINT fk_review_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_review_kp FOREIGN KEY (knowledge_point_id) REFERENCES knowledge_points(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS favorites (
  id BIGINT NOT NULL AUTO_INCREMENT,
  user_id BIGINT NOT NULL,
  knowledge_point_id BIGINT NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  KEY idx_fav_user (user_id),
  KEY idx_fav_kp (knowledge_point_id),
  UNIQUE KEY uq_fav_user_kp (user_id, knowledge_point_id),
  CONSTRAINT fk_fav_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_fav_kp FOREIGN KEY (knowledge_point_id) REFERENCES knowledge_points(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 打卡表：支撑 spec 的 POST /api/v1/checkin 与「连续打卡天数」统计（实现补充表）
CREATE TABLE IF NOT EXISTS checkins (
  id BIGINT NOT NULL AUTO_INCREMENT,
  user_id BIGINT NOT NULL,
  checkin_date DATE NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  KEY idx_checkin_user (user_id),
  UNIQUE KEY uq_user_checkin_date (user_id, checkin_date),
  CONSTRAINT fk_checkin_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
