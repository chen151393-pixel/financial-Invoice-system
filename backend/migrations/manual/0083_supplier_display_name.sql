-- MySQL 8。仅适用于 schema_version 恰好一行且为 0082_source_contract_stamps 的目标业务库。
-- 执行前备份。先检查下列查询结果，再执行 ALTER 和版本更新。
-- 若 ALTER 失败，请停止核对。已有供应商的 NS 原名和来源身份保留。
SELECT DATABASE() AS current_database;
SELECT version_num FROM schema_version;
SHOW CREATE TABLE source_suppliers;

ALTER TABLE source_suppliers
    ADD COLUMN display_name VARCHAR(255) NULL COMMENT 'NS 供应商的本地档案显示名称',
    ADD COLUMN display_name_normalized VARCHAR(255) NULL COMMENT '本地显示名称规范值，用于同业务线重名校验';

UPDATE schema_version
SET version_num = '0083_supplier_display_name'
WHERE version_num = '0082_source_contract_stamps';

SELECT ROW_COUNT() AS updated_version_rows;
SELECT version_num FROM schema_version;
SHOW CREATE TABLE source_suppliers;
