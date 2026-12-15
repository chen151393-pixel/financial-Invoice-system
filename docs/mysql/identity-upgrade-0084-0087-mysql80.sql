-- MySQL 8 手动升级，适用于 0084_source_logistics_checks → 0087_identity_local_accounts。
-- 与 0085、0086、0087 的 Alembic 迁移对应。只运行增量，切勿执行空库基线。
-- 先准备好含 0087 的前后端代码，备份目标库，完成旧上传并停止旧服务。
-- 按顺序在同一连接执行，遇错立即停止。MySQL DDL 自动提交，禁止跳过报错手动改版本。
-- 不要与 npm.cmd run db:upgrade 同时执行。此脚本不创建账号，不授予存量成员业务权限。

-- 【一】仅执行本段，核对目标库（本机 test 为 financial_invoice_business）。
-- 版本仅一行且为 0084_source_logistics_checks，两张目标表都存在。
-- existing_columns、existing_index、pending_uploads 必须均为 0，否则停止。
SELECT DATABASE() AS target_database, VERSION() AS mysql_version;
SELECT version_num FROM schema_version;
SELECT TABLE_NAME FROM information_schema.TABLES
WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME IN ('identity_users', 'task_signed_upload_jobs');

SELECT COUNT(*) AS existing_columns FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA = DATABASE() AND (
    (TABLE_NAME = 'identity_users' AND COLUMN_NAME IN
      ('access_lines','access_revision','local_username','password_digest','credential_revision','temporary_until'))
    OR (TABLE_NAME = 'task_signed_upload_jobs' AND COLUMN_NAME = 'business_line')
);
SELECT COUNT(*) AS existing_index FROM information_schema.STATISTICS
WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'identity_users' AND INDEX_NAME = 'uq_identity_local_username';
SELECT COUNT(*) AS pending_uploads FROM task_signed_upload_jobs
WHERE status IN ('uploading','queued','running');

-- 【二】仅在上述检查全部符合时执行。每次 UPDATE 必须影响 1 行，否则停止。
SET NAMES utf8mb4;

-- 0085 业务访问范围，保留原来的负责业务。
ALTER TABLE identity_users
    ADD COLUMN access_lines JSON NOT NULL COMMENT '业务访问授权，与岗位分工独立' DEFAULT ('[]'),
    ADD COLUMN access_revision INTEGER NOT NULL COMMENT '业务访问授权版本' DEFAULT 0;
UPDATE schema_version SET version_num = '0085_identity_access_lines'
WHERE version_num = '0084_source_logistics_checks';

-- 0086 回签上传归属，历史记录保留 NULL。
ALTER TABLE task_signed_upload_jobs
    ADD COLUMN business_line VARCHAR(16) NULL COMMENT '上传所属业务端，历史未标记批次仅管理兼容入口可读';
UPDATE schema_version SET version_num = '0086_task_signed_upload_scope'
WHERE version_num = '0085_identity_access_lines';

-- 0087 本地账号。飞书成员登录名为空，唯一索引允许多个 NULL。
ALTER TABLE identity_users
    ADD COLUMN local_username VARCHAR(48) NULL COMMENT '本地登录名，飞书成员为空',
    ADD COLUMN password_digest VARCHAR(255) NULL COMMENT '本地账号密码慢哈希，含算法、参数与随机盐',
    ADD COLUMN credential_revision INTEGER NOT NULL COMMENT '本地会话凭证版本' DEFAULT 0,
    ADD COLUMN temporary_until DATETIME(6) NULL COMMENT '临时密码到期时间，UTC，设置个人密码后清空',
    ADD UNIQUE INDEX uq_identity_local_username (local_username);
UPDATE schema_version SET version_num = '0087_identity_local_accounts'
WHERE version_num = '0086_task_signed_upload_scope';

-- 【三】校验最终版本、7 个新增列、唯一索引（NON_UNIQUE = 0）。不读取任何密码值。
SELECT version_num FROM schema_version;
SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT
FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA = DATABASE() AND (
    (TABLE_NAME = 'identity_users' AND COLUMN_NAME IN
      ('access_lines','access_revision','local_username','password_digest','credential_revision','temporary_until'))
    OR (TABLE_NAME = 'task_signed_upload_jobs' AND COLUMN_NAME = 'business_line')
) ORDER BY TABLE_NAME, ORDINAL_POSITION;
SELECT INDEX_NAME, COLUMN_NAME, NON_UNIQUE FROM information_schema.STATISTICS
WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'identity_users' AND INDEX_NAME = 'uq_identity_local_username';
