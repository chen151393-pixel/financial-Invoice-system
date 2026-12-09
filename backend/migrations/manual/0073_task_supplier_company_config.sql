-- 采购抬头独立通知及开票群。前置版本必须为 0072_writeback_business_line。
-- 与自动迁移二选一，不重复执行；原供应商默认群和通知数据均保留，不自动复制到抬头。
SELECT DATABASE();
SELECT version_num FROM schema_version;

-- Running upgrade 0072_writeback_business_line -> 0073_task_supplier_company_config

CREATE TABLE task_supplier_company_configs (
    id BIGINT UNSIGNED NOT NULL COMMENT '采购抬头配置主键' AUTO_INCREMENT, 
    supplier_id BIGINT UNSIGNED NOT NULL COMMENT 'source 供应商主键；业务线随供应商隔离', 
    company_id BIGINT UNSIGNED NOT NULL COMMENT 'source 采购抬头主键，跨模块不建外键', 
    notify_enabled BOOL NOT NULL COMMENT '当前供应商与抬头是否通知开票' DEFAULT 1, 
    chat_id VARCHAR(190) COMMENT '当前抬头的企微开票群 ID，空表示未绑定', 
    group_name VARCHAR(200) COMMENT '当前抬头的企微开票群名称快照', 
    owner_name VARCHAR(100) COMMENT '企微群主姓名快照', 
    owner_userid VARCHAR(190) COMMENT '企微群主账号快照', 
    version INTEGER NOT NULL COMMENT '抬头配置独立版本，防止覆盖其他变更' DEFAULT 1, 
    updated_by VARCHAR(200) NOT NULL COMMENT '最后维护的认证操作者', 
    created_at DATETIME(6) NOT NULL COMMENT '本地记录创建时间，UTC' DEFAULT CURRENT_TIMESTAMP(6), 
    updated_at DATETIME(6) NOT NULL COMMENT '本地记录最后更新时间，UTC；由 DAO 更新' DEFAULT CURRENT_TIMESTAMP(6), 
    PRIMARY KEY (id), 
    CONSTRAINT uq_task_supplier_company_config UNIQUE (supplier_id, company_id)
)ENGINE=InnoDB CHARSET=utf8mb4 COMMENT='供应商采购抬头独立通知与开票群；未独立维护时显式沿用原供应商默认值' COLLATE utf8mb4_bin;

ALTER TABLE task_notification_deliveries MODIFY group_binding_id BIGINT UNSIGNED NULL COMMENT '供应商绑定';

ALTER TABLE task_notification_deliveries ADD COLUMN company_config_id BIGINT UNSIGNED COMMENT '按采购抬头冻结的开票群配置，与供应商默认绑定二选一';

ALTER TABLE task_notification_deliveries ADD CONSTRAINT fk_task_delivery_company_config FOREIGN KEY(company_config_id) REFERENCES task_supplier_company_configs (id);

ALTER TABLE task_notification_deliveries ADD CONSTRAINT ck_task_delivery_binding_scope CHECK ((group_binding_id IS NOT NULL AND company_config_id IS NULL) OR (group_binding_id IS NULL AND company_config_id IS NOT NULL));

UPDATE schema_version SET version_num='0073_task_supplier_company_config' WHERE schema_version.version_num = '0072_writeback_business_line';


SELECT version_num FROM schema_version;
