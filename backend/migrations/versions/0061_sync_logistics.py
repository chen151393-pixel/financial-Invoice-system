"""物流接入持久表；有业务证据时拒绝降级，升级不删除任何数据。"""

import sqlalchemy as sa
from alembic import op
from backend.core.schema import ID, TIMESTAMP, identifier, table_options, timestamps
from sqlalchemy import JSON, Boolean, Column, ForeignKey, Index, Integer, String, UniqueConstraint

revision = "0061_sync_logistics"
down_revision = "0060_sync_lemon_accounts"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "sync_logistics_jobs",
        Column("id", ID, primary_key=True, autoincrement=True, comment="作业主键"),
        Column("scope_key", identifier(64), nullable=False, comment="物流基础域名摘要，隔离环境"),
        Column("request_id", identifier(36), nullable=False, comment="幂等请求编号"),
        Column("owner", identifier(190), nullable=False, comment="发起管理员身份"),
        Column("container_no", identifier(190), nullable=False, comment="柜号，空为当前全部资料"),
        Column("page_limit", Integer, nullable=False, comment="每页扫描分组数，非资料数量上限"),
        Column("trigger_type", identifier(20), nullable=False, comment="manual 手动或 schedule 定时"),
        Column("phase", identifier(20), nullable=False, comment="作业状态：queued/running/completed/failed"),
        Column("cursor", String(4096), comment="本轮下一页游标，不是增量水位"),
        Column("page_count", Integer, nullable=False, comment="已暂存页数"),
        Column("read_count", Integer, nullable=False, comment="已读取资料份数"),
        Column("result", JSON, comment="来源对账统计，不含商品明细"),
        Column("error", String(500), comment="安全中文失败原因"),
        Column("finished_at", TIMESTAMP, comment="结束时间，UTC"),
        *timestamps(),
        UniqueConstraint("scope_key", "request_id", name="uq_sync_logistics_request"),
        Index("ix_sync_logistics_phase", "scope_key", "phase", "id"),
        comment="物流当前资料完整拉取作业",
        **table_options,
    )

    op.create_table(
        "sync_logistics_pages",
        Column("id", ID, primary_key=True, autoincrement=True, comment="暂存分页主键"),
        Column("job_id", ID, ForeignKey("sync_logistics_jobs.id"), nullable=False, comment="所属作业"),
        Column("page_no", Integer, nullable=False, comment="从零开始的页号"),
        Column("cursor_sha256", identifier(64), nullable=False, comment="请求游标摘要，用于检测循环"),
        Column("payload", JSON, nullable=False, comment="校验后的完整上游响应，保留字符串金额"),
        *timestamps(),
        UniqueConstraint("job_id", "page_no", name="uq_sync_logistics_page"),
        UniqueConstraint("job_id", "cursor_sha256", name="uq_sync_logistics_cursor"),
        comment="物流分页暂存与请求追踪证据，不代表有效来源",
        **table_options,
    )

    op.create_table(
        "sync_logistics_plans",
        Column("id", ID, primary_key=True, autoincrement=True, comment="计划主键"),
        Column("scope_key", identifier(64), nullable=False, comment="物流基础域名摘要"),
        Column("owner", identifier(190), nullable=False, comment="最近保存管理员"),
        Column("revision", Integer, nullable=False, comment="编辑版本"),
        Column("enabled", Boolean, nullable=False, comment="是否启用"),
        Column("times", JSON, nullable=False, comment="北京时间 HH:mm 时点列表"),
        Column("next_run_at", TIMESTAMP, comment="下次执行时间，UTC"),
        *timestamps(),
        UniqueConstraint("scope_key", name="uq_sync_logistics_plan"),
        comment="物流每日检查当前全部 BR 回传资料计划",
        **table_options,
    )


def downgrade():
    for name in ["sync_logistics_jobs", "sync_logistics_pages", "sync_logistics_plans"]:
        if op.get_bind().execute(sa.text(f"SELECT COUNT(*) FROM {name}")).scalar():
            raise RuntimeError("物流同步已有业务证据，不允许自动删除")
    op.drop_table("sync_logistics_plans")
    op.drop_table("sync_logistics_pages")
    op.drop_table("sync_logistics_jobs")
