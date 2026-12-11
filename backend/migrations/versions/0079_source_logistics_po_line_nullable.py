"""物流来源行的 PO 行 ID 改为可选：上游只保证箱单行 ID + 采购订单号。"""

import sqlalchemy as sa
from alembic import op
from backend.core.schema import identifier

revision = "0079_source_logistics_po_line_nullable"
down_revision = "0078_sync_logistics_loading_dates"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("source_logistics_declaration_sources") as batch:
        batch.alter_column(
            "po_line_id",
            existing_type=identifier(190),
            existing_nullable=False,
            nullable=True,
            comment="采购 PO 行稳定 ID；上游可选，缺失为 NULL",
        )


def downgrade():
    if (
        not op.get_context().as_sql
        and op.get_bind()
        .execute(sa.text("SELECT 1 FROM source_logistics_declaration_sources WHERE po_line_id IS NULL LIMIT 1"))
        .first()
    ):
        raise RuntimeError("已存在无 PO 行 ID 的来源记录，禁止降级为必填")
    with op.batch_alter_table("source_logistics_declaration_sources") as batch:
        batch.alter_column(
            "po_line_id",
            existing_type=identifier(190),
            existing_nullable=True,
            nullable=False,
            comment="采购 PO 行稳定 ID",
        )
