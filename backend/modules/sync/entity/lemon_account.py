"""人工确认的本地柠檬云账套目录，不代表上游实时授权。"""

from sqlalchemy import CheckConstraint, Column, String, Table, UniqueConstraint

from backend.core.schema import ID, identifier, schema_metadata, table_options, timestamps

lemon_accounts = Table(
    "sync_lemon_accounts",
    schema_metadata,
    Column("id", ID, primary_key=True, autoincrement=True, comment="本地账套主键"),
    Column("scope_key", identifier(64), nullable=False, comment="系统共享绑定作用域摘要"),
    Column("asid", identifier(32), nullable=False, comment="柠檬云账套编号"),
    Column("name", String(255), nullable=False, comment="人工确认的公司抬头全称"),
    Column("edition", identifier(20), nullable=False, comment="professional 专业版或 free 免费版"),
    Column("imported_by", identifier(190), nullable=False, comment="人工导入操作来源或身份"),
    *timestamps(),
    UniqueConstraint("scope_key", "asid", name="uq_sync_lemon_account_scope_asid"),
    CheckConstraint("edition IN ('professional','free')", name="ck_sync_lemon_account_edition"),
    comment="人工确认的本地账套抬头目录；不授予上游访问权限",
    **table_options,
)
