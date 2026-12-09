"""冻结采购任务业务归属；既有任务均由 NS 采购双审链路生成，保留全部台账。"""

import sqlalchemy as sa
from alembic import op

revision = "0071_task_business_line"
down_revision = "0070_identity_business_lines"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "task_tasks",
        sa.Column(
            "business_line",
            sa.String(20),
            nullable=False,
            server_default="trade",
            comment="生成任务时冻结的业务归属：trade 外贸、ecommerce 电商；首期仅外贸",
        ),
    )
    op.create_index(
        "ix_task_line_status_created", "task_tasks", ["business_line", "status", "created_at", "id"]
    )


def downgrade():
    if (
        not op.get_context().as_sql
        and op.get_bind()
        .execute(sa.text("SELECT 1 FROM task_tasks WHERE business_line <> 'trade' LIMIT 1"))
        .first()
    ):
        raise RuntimeError("存在非外贸任务，禁止降级丢失业务归属")
    op.drop_index("ix_task_line_status_created", table_name="task_tasks")
    op.drop_column("task_tasks", "business_line")
