"""物流同一正式版本的复核记录，不复制商品快照。"""

from sqlalchemy import Column, ForeignKey, Index, Table, UniqueConstraint

from backend.core.schema import ID, identifier, schema_metadata, table_options, timestamps

logistics_checks = Table(
    "source_logistics_checks",
    schema_metadata,
    Column("id", ID, primary_key=True, autoincrement=True, comment="复核记录主键"),
    Column(
        "declaration_id",
        ID,
        ForeignKey("source_logistics_declarations.id"),
        nullable=False,
        comment="物流来源主键",
    ),
    Column("job_id", ID, nullable=False, comment="发现变化的同步作业 ID"),
    Column("version_id", identifier(190), nullable=False, comment="本次观察到的正式版本 ID"),
    Column(
        "kind", identifier(20), nullable=False, comment="missing 消失、restored 恢复、refreshed 同版内容变化"
    ),
    Column("content_sha256", identifier(64), nullable=False, comment="本次观察的快照摘要，消失时沿用上次"),
    Column("previous_no", identifier(190), nullable=False, comment="变化前报关单号，用于刷新原归属"),
    *timestamps(),
    UniqueConstraint("job_id", "declaration_id", name="uq_source_logistics_check_job"),
    Index("ix_source_logistics_check_head", "declaration_id", "id"),
    comment="物流同版变化与撤销复核记录，不重复保存明细",
    **table_options,
)
