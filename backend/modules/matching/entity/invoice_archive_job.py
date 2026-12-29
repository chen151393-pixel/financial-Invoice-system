"""有效比对触发的柠檬云原件归档队列，每张发票一条当前任务。"""

from sqlalchemy import Column, Index, Integer, String, Table, UniqueConstraint

from backend.core.schema import ID, TIMESTAMP, schema_metadata, table_options, timestamps

archive_jobs = Table(
    "matching_invoice_archive_jobs",
    schema_metadata,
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
    Index("ix_matching_archive_due", "status", "next_attempt_at", "id"),
    comment="进项发票自动下载归档任务",
    **table_options,
)
