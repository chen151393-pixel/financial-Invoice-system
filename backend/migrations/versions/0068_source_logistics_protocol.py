"""保留旧物流来源身份和历史；旧资料待人工映射，不按新版缺失当作撤销。"""

import sqlalchemy as sa
from alembic import op
from backend.core.schema import identifier

revision = "0068_source_logistics_protocol"
down_revision = "0067_sync_logistics_protocol"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("source_logistics_declarations") as batch:
        batch.add_column(
            sa.Column(
                "protocol",
                identifier(32),
                nullable=False,
                server_default="returns-v1",
                comment="来源接口代际，旧回传与两表最终版分别保存身份",
            )
        )
    with op.batch_alter_table("source_logistics_versions") as batch:
        batch.add_column(
            sa.Column(
                "protocol",
                identifier(32),
                nullable=False,
                server_default="returns-v1",
                comment="观察版本所属接口代际，保留旧响应历史",
            )
        )
    op.execute(
        sa.text(
            "UPDATE source_logistics_declarations SET review_required=true, review_reason='旧回传接口历史资料，待人工核对新版身份关联；缺失不表示业务撤销，不得重复开票', updated_at=CURRENT_TIMESTAMP"
        )
    )


def downgrade():
    for table in ("source_logistics_declarations", "source_logistics_versions"):
        if op.get_bind().execute(sa.text(f"SELECT COUNT(*) FROM {table}")).scalar():
            raise RuntimeError("已有物流来源证据，不能降级删除新旧身份隔离")
    with op.batch_alter_table("source_logistics_versions") as batch:
        batch.drop_column("protocol")
    with op.batch_alter_table("source_logistics_declarations") as batch:
        batch.drop_column("protocol")
