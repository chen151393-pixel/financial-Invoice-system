"""为子采购单冻结业务归属；既有 NS 同步子采购单保持 trade，电商派生的开票单元标记 ecommerce。"""

import sqlalchemy as sa
from alembic import op

revision = "0075_source_purchase_business_line"
down_revision = "0074_task_supplier_level_config"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "source_purchase_orders",
        sa.Column(
            "business_line",
            sa.String(20),
            nullable=False,
            server_default="trade",
            comment="业务归属：trade 外贸（NS 同步）、ecommerce 电商（物流派生的开票单元）",
        ),
    )


def downgrade():
    if (
        not op.get_context().as_sql
        and op.get_bind()
        .execute(sa.text("SELECT 1 FROM source_purchase_orders WHERE business_line <> 'trade' LIMIT 1"))
        .first()
    ):
        raise RuntimeError("存在非外贸子采购单，禁止降级丢失业务归属")
    op.drop_column("source_purchase_orders", "business_line")
