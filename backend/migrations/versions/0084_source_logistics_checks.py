"""分开保存物流状态变化与正式版本，不改写既有历史。"""

import sqlalchemy as sa
from alembic import op
from backend.core.schema import ID, identifier, table_options, timestamps

revision = "0084_source_logistics_checks"
down_revision = "0083_supplier_display_name"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "source_logistics_checks",
        sa.Column("id", ID, primary_key=True, autoincrement=True, comment="复核记录主键"),
        sa.Column(
            "declaration_id",
            ID,
            sa.ForeignKey("source_logistics_declarations.id"),
            nullable=False,
            comment="物流来源主键",
        ),
        sa.Column("job_id", ID, nullable=False, comment="发现变化的同步作业 ID"),
        sa.Column("version_id", identifier(190), nullable=False, comment="本次观察到的正式版本 ID"),
        sa.Column(
            "kind",
            identifier(20),
            nullable=False,
            comment="missing 消失、restored 恢复、refreshed 同版内容变化",
        ),
        sa.Column(
            "content_sha256", identifier(64), nullable=False, comment="本次观察的快照摘要，消失时沿用上次"
        ),
        sa.Column("previous_no", identifier(190), nullable=False, comment="变化前报关单号，用于刷新原归属"),
        *timestamps(),
        sa.UniqueConstraint("job_id", "declaration_id", name="uq_source_logistics_check_job"),
        sa.Index("ix_source_logistics_check_head", "declaration_id", "id"),
        comment="物流同版变化与撤销复核记录，不重复保存明细",
        **table_options,
    )


def downgrade():
    if (
        op.get_context().as_sql
        or op.get_bind().execute(sa.text("SELECT 1 FROM source_logistics_checks LIMIT 1")).first()
    ):
        raise RuntimeError("已有物流来源复核证据，不能降级删除")
    op.drop_table("source_logistics_checks")
