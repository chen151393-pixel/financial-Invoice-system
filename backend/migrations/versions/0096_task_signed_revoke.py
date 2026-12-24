"""回签合同按子采购单只保留一个有效版本，已撤销的版本仍可追溯。"""

import sqlalchemy as sa
from alembic import op

revision = "0096_task_signed_revoke"
down_revision = "0095_source_logistics_basis"
branch_labels = None
depends_on = None

TABLE = "task_signed_contracts"


def upgrade():
    with op.batch_alter_table(TABLE) as batch:
        batch.add_column(
            sa.Column("active", sa.SmallInteger(), server_default="1", comment="有效为 1，撤销后置空")
        )
        batch.create_check_constraint("ck_signed_active", "active IS NULL OR active = 1")
        batch.create_unique_constraint("uq_signed_active_order", ["purchase_order_id", "active"])
        batch.drop_constraint("uq_task_signed_contract_order", type_="unique")


def downgrade():
    if (
        op.get_context().as_sql
        or op.get_bind()
        .execute(sa.text("SELECT 1 FROM task_signed_contracts WHERE active IS NULL LIMIT 1"))
        .first()
    ):
        raise RuntimeError("降级前须在线确认没有已撤销的回签合同，避免恢复失效版本")
    with op.batch_alter_table(TABLE) as batch:
        batch.create_unique_constraint("uq_task_signed_contract_order", ["purchase_order_id"])
        batch.drop_constraint("uq_signed_active_order", type_="unique")
        batch.drop_constraint("ck_signed_active", type_="check")
        batch.drop_column("active")
