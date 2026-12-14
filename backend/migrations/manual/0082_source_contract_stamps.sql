-- MySQL 8。执行前确认连接的是目标业务库，schema_version 恰好一行为 0081_ecommerce_purchase_basis。
-- 确认 source_contract_stamps 尚未创建。若建表失败，停止执行，不要单独推进版本。
SELECT DATABASE() AS current_database;
SELECT version_num FROM schema_version;
SHOW TABLES LIKE 'source_contract_stamps';

CREATE TABLE source_contract_stamps (
    title VARCHAR(500) COLLATE utf8mb4_bin NOT NULL COMMENT '合同需方全称',
    content MEDIUMBLOB NOT NULL COMMENT 'PNG 印章',
    revision INTEGER NOT NULL COMMENT '配置版本',
    updated_by VARCHAR(255) NOT NULL COMMENT '最近维护人',
    created_at DATETIME(6) NOT NULL COMMENT '本地记录创建时间，UTC' DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL COMMENT '本地记录最后更新时间，UTC；由 DAO 更新' DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (title)
) ENGINE=InnoDB COMMENT='采购合同印章配置' CHARSET=utf8mb4 COLLATE utf8mb4_bin;

UPDATE schema_version
SET version_num = '0082_source_contract_stamps'
WHERE version_num = '0081_ecommerce_purchase_basis';

SELECT ROW_COUNT() AS updated_version_rows;
SELECT version_num FROM schema_version;
SHOW CREATE TABLE source_contract_stamps;
