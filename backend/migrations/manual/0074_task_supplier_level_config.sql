-- 供应商配置收敛为业务线内一供应商一群一负责人，不再按采购抬头拆分。前置版本必须为 0073_task_supplier_company_config。
-- 与自动迁移二选一，不重复执行；人员分工历史与供应商默认群/通知数据保留，抬头配置表在无数据时移除。
SELECT DATABASE();
SELECT version_num FROM schema_version;

-- Running upgrade 0073_task_supplier_company_config -> 0074_task_supplier_level_config

-- 若存在按抬头维护的配置，先人工归并到供应商级，确认无数据后再执行删除。
SELECT COUNT(*) AS company_config_rows FROM task_supplier_company_configs;

ALTER TABLE task_notification_deliveries DROP CHECK ck_task_delivery_binding_scope;

ALTER TABLE task_notification_deliveries DROP FOREIGN KEY fk_task_delivery_company_config;

ALTER TABLE task_notification_deliveries DROP COLUMN company_config_id;

-- 供应商级绑定必须存在；若下面查询有结果，须先人工核实这些投递记录，不能直接改为非空。
SELECT COUNT(*) AS deliveries_without_binding FROM task_notification_deliveries WHERE group_binding_id IS NULL;

ALTER TABLE task_notification_deliveries MODIFY group_binding_id BIGINT UNSIGNED NOT NULL COMMENT '供应商级群绑定（0074 起不再按抬头二选一）';

DROP TABLE task_supplier_company_configs;

ALTER TABLE task_supplier_owners MODIFY company_id BIGINT UNSIGNED NULL COMMENT '历史按抬头记录保留原值；供应商级新记录为 NULL';

UPDATE schema_version SET version_num='0074_task_supplier_level_config' WHERE schema_version.version_num = '0073_task_supplier_company_config';


SELECT version_num FROM schema_version;
