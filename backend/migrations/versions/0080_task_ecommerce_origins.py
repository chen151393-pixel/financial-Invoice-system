"""电商任务使用独立的审核、来源与环境引用，保留共用任务台账。"""

import sqlalchemy as sa
from alembic import op
from backend.core.schema import ID

revision = "0080_task_ecommerce_origins"
down_revision = "0079_source_logistics_po_line_nullable"
branch_labels = None
depends_on = None


def _review_line_nullable(nullable):
    # SQLite 重建表时不能向生成列复制值，需显式重建生成列及其唯一约束。
    sqlite = op.get_bind().dialect.name == "sqlite"
    with op.batch_alter_table("task_lines") as batch:
        if sqlite:
            batch.drop_constraint("uq_task_line_active", type_="unique")
            batch.drop_column("active_purchase_line_id")
        batch.alter_column(
            "review_line_id", existing_type=ID, existing_nullable=not nullable, nullable=nullable
        )
        if sqlite:
            batch.add_column(
                sa.Column(
                    "active_purchase_line_id",
                    ID,
                    sa.Computed("CASE WHEN status <> 'superseded' THEN purchase_line_id END", persisted=True),
                )
            )
            batch.create_unique_constraint("uq_task_line_active", ["active_purchase_line_id"])


def upgrade():
    with op.batch_alter_table("task_tasks") as batch:
        batch.add_column(sa.Column("customs_approval_id", ID, comment="电商海关审核记录 ID"))
        batch.add_column(sa.Column("logistics_declaration_id", ID, comment="电商物流来源 ID"))
        batch.add_column(sa.Column("source_scope", sa.String(100), comment="电商物流环境摘要"))
        for name, kind in (("review_id", ID), ("customs_declaration_id", ID), ("ns_account", sa.String(100))):
            batch.alter_column(name, existing_type=kind, existing_nullable=False, nullable=True)
        batch.create_unique_constraint("uq_task_customs_group", ["customs_approval_id", "group_key"])
        batch.create_index("ix_task_logistics", ["source_scope", "logistics_declaration_id"])
    _review_line_nullable(True)
    op.execute(
        sa.text(
            "UPDATE task_tasks SET customs_approval_id=review_id, "
            "logistics_declaration_id=customs_declaration_id, source_scope=ns_account, "
            "review_id=NULL, customs_declaration_id=NULL, ns_account=NULL WHERE business_line='ecommerce'"
        )
    )
    op.execute(
        sa.text(
            "UPDATE task_lines SET review_line_id=NULL WHERE task_id IN "
            "(SELECT id FROM task_tasks WHERE business_line='ecommerce')"
        )
    )


def downgrade():
    if (
        not op.get_context().as_sql
        and op.get_bind()
        .execute(sa.text("SELECT 1 FROM task_tasks WHERE business_line='ecommerce' LIMIT 1"))
        .first()
    ):
        raise RuntimeError("已存在电商任务，禁止降级丢失明确的来源身份")
    _review_line_nullable(False)
    with op.batch_alter_table("task_tasks") as batch:
        batch.drop_index("ix_task_logistics")
        batch.drop_constraint("uq_task_customs_group", type_="unique")
        for name in ("customs_approval_id", "logistics_declaration_id", "source_scope"):
            batch.drop_column(name)
        for name, kind in (("review_id", ID), ("customs_declaration_id", ID), ("ns_account", sa.String(100))):
            batch.alter_column(name, existing_type=kind, existing_nullable=True, nullable=False)
