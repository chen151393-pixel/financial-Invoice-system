"""冻结物流接口代际，停用旧计划和旧轮次；保留全部分页证据。"""

import sqlalchemy as sa
from alembic import op
from backend.core.schema import identifier

revision = "0067_sync_logistics_protocol"
down_revision = "0066_source_supplier_lines"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("sync_logistics_jobs") as batch:
        batch.alter_column(
            "page_limit",
            existing_type=sa.Integer(),
            existing_nullable=False,
            comment="每页资料份数上限；旧回传历史按分组扫描",
        )
        batch.add_column(
            sa.Column(
                "protocol",
                identifier(32),
                nullable=False,
                server_default="returns-v1",
                comment="接口代际：returns-v1 旧回传；customs-final-v2 两表最终版",
            )
        )
    with op.batch_alter_table("sync_logistics_plans") as batch:
        batch.add_column(
            sa.Column(
                "protocol",
                identifier(32),
                nullable=False,
                server_default="returns-v1",
                comment="计划接口代际，旧计划不能自动启用新版",
            )
        )
        batch.add_column(sa.Column("pause_reason", sa.String(500), comment="协议切换或权限变化的停用原因"))
        batch.add_column(
            sa.Column(
                "mapping_confirmation",
                sa.JSON,
                comment="旧来源人工核对的摘要、审核依据、确认人及时间；不自动迁移票据关联",
            )
        )
    op.execute(
        sa.text(
            "UPDATE sync_logistics_plans SET enabled=false, next_run_at=NULL, revision=revision+1, pause_reason='接口升级为两表最终版，旧计划已停用；请先按柜验证并核对旧来源关联', updated_at=CURRENT_TIMESTAMP"
        )
    )
    op.execute(
        sa.text(
            "UPDATE sync_logistics_jobs SET phase='failed', error='接口协议已切换，旧轮次已终止；分页暂存和来源历史保留，重新拉取须从首页开始', finished_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP WHERE phase IN ('queued','running')"
        )
    )


def downgrade():
    # 删除代际标记会让旧游标或新 ID 被旧代码误用，业务数据不可通过降级清除。
    for table in ("sync_logistics_jobs", "sync_logistics_plans"):
        if op.get_bind().execute(sa.text(f"SELECT COUNT(*) FROM {table}")).scalar():
            raise RuntimeError("物流作业或计划已有记录，不能降级删除协议隔离与审核依据")
    with op.batch_alter_table("sync_logistics_plans") as batch:
        for name in ("mapping_confirmation", "pause_reason", "protocol"):
            batch.drop_column(name)
    with op.batch_alter_table("sync_logistics_jobs") as batch:
        batch.drop_column("protocol")
