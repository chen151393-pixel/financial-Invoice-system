"""回签队列绑定业务端，不猜测历史批次。"""

import sqlalchemy as sa
from alembic import context, op

revision = "0086_task_signed_upload_scope"
down_revision = "0085_identity_access_lines"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "task_signed_upload_jobs",
        sa.Column("business_line", sa.String(16), comment="上传所属业务端，历史未标记批次仅管理兼容入口可读"),
    )


def downgrade():
    if context.is_offline_mode():
        raise RuntimeError("回退前必须在线核验回签批次")
    existing = (
        op.get_bind()
        .execute(sa.text("SELECT 1 FROM task_signed_upload_jobs WHERE business_line IS NOT NULL LIMIT 1"))
        .first()
    )
    if existing:
        raise RuntimeError("已有回签归属记录，不能降级删除")
    op.drop_column("task_signed_upload_jobs", "business_line")
