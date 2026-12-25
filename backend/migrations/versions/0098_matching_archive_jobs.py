"""matching：比对通过后的进项发票自动归档队列。不回填历史比对，有任务记录时拒绝降级。"""

from alembic import op
from backend.core.schema import ID, TIMESTAMP, table_options, timestamps
from sqlalchemy import Column, Integer, String, UniqueConstraint, text

revision = "0098_matching_archive_jobs"
down_revision = "0097_task_upload_scope"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "matching_invoice_archive_jobs",
        Column("id", ID, primary_key=True, autoincrement=True, comment="自动归档任务主键"),
        Column("invoice_id", ID, nullable=False, comment="本地进项发票 ID"),
        Column("version_id", ID, nullable=False, comment="入队时的发票版本 ID"),
        Column("revision", Integer, nullable=False, comment="比对变化时递增，阻止旧处理结果覆盖新任务"),
        Column("status", String(16), nullable=False, comment="等待、已归档、已跳过或失败"),
        Column("attempts", Integer, nullable=False, comment="本轮已完成的下载归档尝试次数"),
        Column("next_attempt_at", TIMESTAMP, comment="下次处理时间，UTC，结束后为空"),
        Column("reason", String(255), nullable=False, comment="最近处理结果，不保留下载链接或上游正文"),
        *timestamps(),
        UniqueConstraint("invoice_id", name="uq_matching_archive_invoice"),
        comment="进项发票自动下载归档任务",
        **table_options,
    )
    op.create_index(
        "ix_matching_archive_due", "matching_invoice_archive_jobs", ["status", "next_attempt_at", "id"]
    )


def downgrade():
    if op.get_bind().execute(text("SELECT 1 FROM matching_invoice_archive_jobs LIMIT 1")).scalar():
        raise RuntimeError("保留发票自动归档任务和处理结果，不能降级删除")
    op.drop_table("matching_invoice_archive_jobs")
