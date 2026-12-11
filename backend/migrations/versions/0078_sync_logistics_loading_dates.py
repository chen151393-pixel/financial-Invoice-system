"""物流同步作业冻结实际装柜日期范围，计划保存回扫天数。"""

import sqlalchemy as sa
from alembic import op

revision = "0078_sync_logistics_loading_dates"
down_revision = "0077_source_purchase_logistics_link"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "sync_logistics_jobs",
        sa.Column("start_date", sa.String(10), comment="实际装柜日期起，含当天；空为不按日期筛选"),
    )
    op.add_column(
        "sync_logistics_jobs",
        sa.Column("end_date", sa.String(10), comment="实际装柜日期止，含当天；空为不按日期筛选"),
    )
    op.add_column(
        "sync_logistics_plans",
        sa.Column("lookback_days", sa.Integer(), comment="最近 N 个北京时间自然日；空为旧计划全量行为"),
    )


def downgrade():
    connection = op.get_bind()
    if (
        connection.execute(
            sa.text(
                "SELECT 1 FROM sync_logistics_jobs WHERE start_date IS NOT NULL OR end_date IS NOT NULL LIMIT 1"
            )
        ).first()
        or connection.execute(
            sa.text("SELECT 1 FROM sync_logistics_plans WHERE lookback_days IS NOT NULL LIMIT 1")
        ).first()
    ):
        raise RuntimeError("已有实际装柜日期范围或回扫计划，禁止降级丢弃同步依据")
    op.drop_column("sync_logistics_plans", "lookback_days")
    op.drop_column("sync_logistics_jobs", "end_date")
    op.drop_column("sync_logistics_jobs", "start_date")
