"""供应商与采购抬头的独立通知及开票群配置。"""

from sqlalchemy import Boolean, Column, Integer, String, Table, UniqueConstraint, text

from backend.core.schema import ID, schema_metadata, table_options, timestamps

supplier_company_configs = Table(
    "task_supplier_company_configs",
    schema_metadata,
    Column("id", ID, primary_key=True, autoincrement=True, comment="采购抬头配置主键"),
    Column("supplier_id", ID, nullable=False, comment="source 供应商主键；业务线随供应商隔离"),
    Column("company_id", ID, nullable=False, comment="source 采购抬头主键，跨模块不建外键"),
    Column(
        "notify_enabled",
        Boolean,
        nullable=False,
        server_default=text("1"),
        comment="当前供应商与抬头是否通知开票",
    ),
    Column("chat_id", String(190), comment="当前抬头的企微开票群 ID，空表示未绑定"),
    Column("group_name", String(200), comment="当前抬头的企微开票群名称快照"),
    Column("owner_name", String(100), comment="企微群主姓名快照"),
    Column("owner_userid", String(190), comment="企微群主账号快照"),
    Column(
        "version",
        Integer,
        nullable=False,
        server_default=text("1"),
        comment="抬头配置独立版本，防止覆盖其他变更",
    ),
    Column("updated_by", String(200), nullable=False, comment="最后维护的认证操作者"),
    *timestamps(),
    UniqueConstraint("supplier_id", "company_id", name="uq_task_supplier_company_config"),
    comment="供应商采购抬头独立通知与开票群；未独立维护时显式沿用原供应商默认值",
    **table_options,
)
