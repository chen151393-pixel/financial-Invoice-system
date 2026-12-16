"""电商供应商按采购抬头保存分工版本。"""

from alembic import op
from sqlalchemy import Column, String, text

revision = "0089_task_ecommerce_owners"
down_revision = "0088_review_ecommerce_finance"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "task_supplier_owners",
        Column("purchase_title", String(120), comment="电商采购抬头全称；NULL 为供应商默认分工"),
    )
    op.create_index(
        "ix_task_owner_title_effective",
        "task_supplier_owners",
        ["supplier_id", "purchase_title", "effective_date", "id"],
    )


def downgrade():
    if (
        op.get_context().as_sql
        or op.get_bind()
        .execute(text("SELECT 1 FROM task_supplier_owners WHERE purchase_title IS NOT NULL LIMIT 1"))
        .first()
    ):
        raise RuntimeError("电商抬头分工历史不可丢弃，禁止降级")
    op.drop_index("ix_task_owner_title_effective", table_name="task_supplier_owners")
    op.drop_column("task_supplier_owners", "purchase_title")
