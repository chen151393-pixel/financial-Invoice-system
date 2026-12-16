"""供应商采购抬头分工可追加取消版本，保留既有记录。"""

from alembic import op
from sqlalchemy import Boolean, Column, text

revision = "0090_task_owner_title_changes"
down_revision = "0089_task_ecommerce_owners"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "task_supplier_owners",
        Column(
            "enabled", Boolean, nullable=False, server_default=text("1"), comment="0 表示取消该抬头分工的版本"
        ),
    )


def downgrade():
    if (
        op.get_context().as_sql
        or op.get_bind().execute(text("SELECT 1 FROM task_supplier_owners WHERE enabled = 0 LIMIT 1")).first()
    ):
        raise RuntimeError("已有抬头分工取消记录，禁止降级")
    op.drop_column("task_supplier_owners", "enabled")
