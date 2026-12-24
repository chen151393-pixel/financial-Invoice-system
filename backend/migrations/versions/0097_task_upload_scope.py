"""回签队列保存详情上传范围，历史批次继续使用原有业务端范围。"""

import sqlalchemy as sa
from alembic import op

revision = "0097_task_upload_scope"
down_revision = "0096_task_signed_revoke"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "task_signed_upload_jobs",
        sa.Column("task_scope", sa.JSON(), comment="详情上传时核实的任务范围，列表批量上传为空"),
    )


def downgrade():
    if (
        op.get_context().as_sql
        or op.get_bind()
        .execute(sa.text("SELECT 1 FROM task_signed_upload_jobs WHERE task_scope IS NOT NULL LIMIT 1"))
        .first()
    ):
        raise RuntimeError("有任务范围的回签批次不能降级为全量匹配，请核实后再操作")
    op.drop_column("task_signed_upload_jobs", "task_scope")
