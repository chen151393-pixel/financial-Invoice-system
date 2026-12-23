"""物流来源独立身份：一张真实报关单可包含多个分组和抬头，不冒充 NS 单据。"""

from sqlalchemy import JSON, Boolean, Column, ForeignKey, Index, Integer, String, Table, UniqueConstraint

from backend.core.schema import ID, identifier, schema_metadata, table_options, timestamps

logistics_declarations = Table(
    "source_logistics_declarations",
    schema_metadata,
    Column("id", ID, primary_key=True, autoincrement=True, comment="物流来源主键"),
    Column("scope_key", identifier(64), nullable=False, comment="物流环境摘要"),
    Column(
        "protocol",
        identifier(32),
        nullable=False,
        server_default="returns-v1",
        comment="来源接口代际，旧回传与两表最终版分别保存身份",
    ),
    Column("external_id", identifier(190), nullable=False, comment="稳定 declarationId"),
    Column("version_id", identifier(190), nullable=False, comment="当前 returnVersionId"),
    Column("content_sha256", identifier(64), nullable=False, comment="当前完整快照摘要"),
    Column(
        "basis_version_id",
        identifier(190),
        nullable=False,
        comment="开票口径版本：最近一次开票字段变化时的 returnVersionId，供审核与开票依据核对",
    ),
    Column(
        "basis_sha256",
        identifier(64),
        nullable=False,
        comment="开票口径摘要：最近一次开票字段变化时的快照摘要，其他字段变化时保持不变",
    ),
    Column("container_no", identifier(190), nullable=False, comment="柜号"),
    Column("declaration_no", identifier(190), nullable=False, comment="真实报关号，非唯一"),
    Column("customs_title", String(500), nullable=False, comment="上游报关抬头原文，不自动映射本地主体"),
    Column("is_active", Boolean, nullable=False, comment="最近成功完整轮次中是否出现"),
    Column("review_required", Boolean, nullable=False, comment="版本变化、消失或恢复后需人工复核"),
    Column("review_reason", String(300), comment="待复核原因；本期不自动处理已开票来源"),
    Column("last_job_id", ID, nullable=False, comment="最近出现的 sync 作业 ID，无跨模块外键"),
    Column("revision", Integer, nullable=False, comment="本地观察版本"),
    Column("snapshot", JSON, nullable=False, comment="当前原始快照；金额数量字符串，不计算开票金额"),
    *timestamps(),
    UniqueConstraint("scope_key", "external_id", name="uq_source_logistics_external"),
    Index("ix_source_logistics_container", "scope_key", "container_no"),
    Index("ix_source_logistics_number", "declaration_no", "is_active"),
    comment="物流最终回传来源当前状态；不参与 NS 采购开票放行",
    **table_options,
)

logistics_versions = Table(
    "source_logistics_versions",
    schema_metadata,
    Column("id", ID, primary_key=True, autoincrement=True, comment="观察版本主键"),
    Column(
        "declaration_id",
        ID,
        ForeignKey("source_logistics_declarations.id"),
        nullable=False,
        comment="物流来源主键",
    ),
    Column("revision", Integer, nullable=False, comment="本地观察版本"),
    Column("version_id", identifier(190), nullable=False, comment="上游回传版本"),
    Column(
        "protocol",
        identifier(32),
        nullable=False,
        server_default="returns-v1",
        comment="观察版本所属接口代际，保留旧响应历史",
    ),
    Column("is_active", Boolean, nullable=False, comment="该观察版本的有效性"),
    Column("snapshot", JSON, nullable=False, comment="完整原文快照；消失时保留上一版本"),
    Column("job_id", ID, nullable=False, comment="发现变化的同步作业 ID"),
    *timestamps(),
    UniqueConstraint("declaration_id", "revision", name="uq_source_logistics_revision"),
    comment="本地观察到的物流更正、消失和恢复历史，不保证捕获上游中间版本",
    **table_options,
)
