-- MySQL 8。仅适用于 schema_version 恰好一行且为 0080_task_ecommerce_origins 的目标业务库。
-- 执行前备份。先检查下列查询结果，再执行 ALTER 和版本更新。
-- 若 ALTER 失败，请停止核对。此脚本只更新结构，不补建历史开票任务。
SELECT DATABASE() AS current_database;
SELECT version_num FROM schema_version;
SHOW CREATE TABLE review_purchase_bases;

ALTER TABLE review_purchase_bases
    MODIFY COLUMN ns_account VARCHAR(100) NULL,
    MODIFY COLUMN origin_review_id BIGINT UNSIGNED NULL,
    ADD COLUMN customs_approval_id BIGINT UNSIGNED NULL COMMENT '电商海关审核 ID',
    ADD COLUMN unit_price NUMERIC(24, 8) NULL COMMENT '电商冻结含税单价',
    ADD INDEX ix_review_basis_customs (customs_approval_id),
    ADD CONSTRAINT ck_review_basis_origin CHECK (
        (origin_review_id IS NOT NULL AND ns_account IS NOT NULL AND customs_approval_id IS NULL)
        OR
        (origin_review_id IS NULL AND ns_account IS NULL AND customs_approval_id IS NOT NULL
         AND unit_price IS NOT NULL AND unit_price > 0)
    );

UPDATE schema_version
SET version_num = '0081_ecommerce_purchase_basis'
WHERE version_num = '0080_task_ecommerce_origins';

SELECT ROW_COUNT() AS updated_version_rows;
SELECT version_num FROM schema_version;
SHOW CREATE TABLE review_purchase_bases;
