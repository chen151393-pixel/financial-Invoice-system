"""电商派生子采购单记录所属物流来源，供合同生成与归档标识使用。"""

import sqlalchemy as sa
from alembic import op
from backend.core.schema import ID

revision = "0077_source_purchase_logistics_link"
down_revision = "0076_source_logistics_declaration_sources"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "source_purchase_orders",
        sa.Column(
            "logistics_declaration_id",
            ID,
            comment="电商派生子采购单的物流来源主键，逻辑指向 source_logistics_declarations.id；外贸为空",
        ),
    )
    op.create_index(
        "ix_source_purchase_logistics",
        "source_purchase_orders",
        ["logistics_declaration_id"],
    )


def downgrade():
    # 已有电商子采购单时不能丢弃来源关联，避免合同与报关来源失联。
    if (
        not op.get_context().as_sql
        and op.get_bind()
        .execute(
            sa.text("SELECT 1 FROM source_purchase_orders WHERE logistics_declaration_id IS NOT NULL LIMIT 1")
        )
        .first()
    ):
        raise RuntimeError("已有电商子采购单记录物流来源，禁止降级删除字段")
    op.drop_index("ix_source_purchase_logistics", table_name="source_purchase_orders")
    op.drop_column("source_purchase_orders", "logistics_declaration_id")
