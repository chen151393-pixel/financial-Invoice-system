"""冻结回写业务归属；原审核快照、指纹、执行状态、锁和审计均不改写。"""

import sqlalchemy as sa
from alembic import op

revision = "0072_writeback_business_line"
down_revision = "0071_task_business_line"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "writeback_tasks",
        sa.Column(
            "business_line",
            sa.String(20),
            nullable=False,
            server_default="trade",
            comment="审核入队时冻结的业务归属：trade 外贸、ecommerce 电商；首期仅外贸",
        ),
    )
    op.create_index("ix_writeback_line_state_id", "writeback_tasks", ["business_line", "state", "id"])


def downgrade():
    if (
        not op.get_context().as_sql
        and op.get_bind()
        .execute(sa.text("SELECT 1 FROM writeback_tasks WHERE business_line <> 'trade' LIMIT 1"))
        .first()
    ):
        raise RuntimeError("存在非外贸回写任务，禁止降级丢失业务归属")
    op.drop_index("ix_writeback_line_state_id", table_name="writeback_tasks")
    op.drop_column("writeback_tasks", "business_line")
