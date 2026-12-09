-- MySQL 8.0.13+：人员负责业务统一一列；岗位类型由飞书部门识别，不另存本地岗位。
-- 前置版本必须为 0069_identity_business_assignments。与自动迁移二选一，不重复执行。
SELECT DATABASE();
SELECT version_num FROM schema_version;

ALTER TABLE identity_users
    ADD COLUMN business_lines JSON NOT NULL DEFAULT ('[]')
        COMMENT '负责业务，trade 外贸、ecommerce 电商；岗位由飞书部门识别';

-- 只迁移明确的单岗位旧配置；两种岗位都有值时不自动选边，原字段保留供核实。
UPDATE identity_users
SET business_lines = purchase_business_lines
WHERE JSON_LENGTH(purchase_business_lines) > 0
  AND JSON_LENGTH(finance_business_lines) = 0;

UPDATE identity_users
SET business_lines = finance_business_lines
WHERE JSON_LENGTH(finance_business_lines) > 0
  AND JSON_LENGTH(purchase_business_lines) = 0;

-- 上述结构和数据升级均成功后再执行版本更新。
UPDATE schema_version
SET version_num = '0070_identity_business_lines'
WHERE version_num = '0069_identity_business_assignments';
COMMIT;

SELECT version_num FROM schema_version;
SELECT id, name, purchase_business_lines, finance_business_lines
FROM identity_users
WHERE JSON_LENGTH(purchase_business_lines) > 0
  AND JSON_LENGTH(finance_business_lines) > 0;
