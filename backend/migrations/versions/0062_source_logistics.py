"""物流接入持久表；有业务证据时拒绝降级，升级不删除任何数据。"""

import sqlalchemy as sa
from alembic import op
from backend.core.schema import ID, identifier, table_options, timestamps
from sqlalchemy import JSON, Boolean, Column, ForeignKey, Index, Integer, String, UniqueConstraint

revision = "0062_source_logistics"
down_revision = "0061_sync_logistics"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "source_logistics_declarations",
        Column("id", ID, primary_key=True, autoincrement=True, comment="物流来源主键"),
        Column("scope_key", identifier(64), nullable=False, comment="物流环境摘要"),
        Column("external_id", identifier(190), nullable=False, comment="稳定 declarationId"),
        Column("version_id", identifier(190), nullable=False, comment="当前 returnVersionId"),
        Column("content_sha256", identifier(64), nullable=False, comment="当前完整快照摘要"),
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
        comment="物流最终回传来源当前状态；不参与 NS 采购开票放行",
        **table_options,
    )

    op.create_table(
        "source_logistics_versions",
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
        Column("is_active", Boolean, nullable=False, comment="该观察版本的有效性"),
        Column("snapshot", JSON, nullable=False, comment="完整原文快照；消失时保留上一版本"),
        Column("job_id", ID, nullable=False, comment="发现变化的同步作业 ID"),
        *timestamps(),
        UniqueConstraint("declaration_id", "revision", name="uq_source_logistics_revision"),
        comment="本地观察到的物流更正、消失和恢复历史，不保证捕获上游中间版本",
        **table_options,
    )


def downgrade():
    for name in ["source_logistics_declarations", "source_logistics_versions"]:
        if op.get_bind().execute(sa.text(f"SELECT COUNT(*) FROM {name}")).scalar():
            raise RuntimeError("物流同步已有业务证据，不允许自动删除")
    op.drop_table("source_logistics_versions")
    op.drop_table("source_logistics_declarations")
