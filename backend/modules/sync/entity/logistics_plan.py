"""物流每日全量当前状态检查计划，不存在日期回扫配置。"""

from sqlalchemy import JSON, Boolean, Column, Integer, String, Table, UniqueConstraint

from backend.core.schema import ID, TIMESTAMP, identifier, schema_metadata, table_options, timestamps

logistics_plans = Table(
    "sync_logistics_plans",
    schema_metadata,
    Column("id", ID, primary_key=True, autoincrement=True, comment="计划主键"),
    Column("scope_key", identifier(64), nullable=False, comment="物流基础域名摘要"),
    Column(
        "protocol",
        identifier(32),
        nullable=False,
        server_default="returns-v1",
        comment="计划接口代际，旧计划不能自动启用新版",
    ),
    Column("pause_reason", String(500), comment="协议切换或权限变化的停用原因"),
    Column(
        "mapping_confirmation",
        JSON,
        comment="旧来源人工核对的摘要、审核依据、确认人及时间；不自动迁移票据关联",
    ),
    Column("owner", identifier(190), nullable=False, comment="最近保存管理员"),
    Column("revision", Integer, nullable=False, comment="编辑版本"),
    Column("enabled", Boolean, nullable=False, comment="是否启用"),
    Column("times", JSON, nullable=False, comment="北京时间 HH:mm 时点列表"),
    Column("lookback_days", Integer, comment="最近 N 个北京时间自然日；空为旧计划全量行为"),
    Column("next_run_at", TIMESTAMP, comment="下次执行时间，UTC"),
    *timestamps(),
    UniqueConstraint("scope_key", name="uq_sync_logistics_plan"),
    comment="物流每日检查当前全部 BR 回传资料计划",
    **table_options,
)
