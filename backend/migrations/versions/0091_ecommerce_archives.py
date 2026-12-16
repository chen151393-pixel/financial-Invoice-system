"""回签与进项发票区分外贸报关单和电商物流来源，保留已有归档路径。"""

import sqlalchemy as sa
from alembic import op
from backend.core.schema import ID

revision = "0091_ecommerce_archives"
down_revision = "0090_task_owner_title_changes"
branch_labels = None
depends_on = None

TABLES = (
    ("task_signed_contracts", "ck_task_signed_origin"),
    ("matching_invoice_files", "ck_matching_file_origin"),
)


def upgrade():
    for table, constraint in TABLES:
        with op.batch_alter_table(table) as batch:
            batch.alter_column(
                "customs_declaration_id",
                existing_type=ID,
                existing_nullable=False,
                nullable=True,
                comment="外贸 NS 报关单本地主键",
            )
            batch.add_column(sa.Column("logistics_declaration_id", ID, comment="电商物流报关单本地主键"))
            batch.create_check_constraint(
                constraint, "(customs_declaration_id IS NULL) <> (logistics_declaration_id IS NULL)"
            )
            if table == "matching_invoice_files":
                batch.create_unique_constraint(
                    "uq_matching_file_logistics", ["invoice_id", "logistics_declaration_id"]
                )


def downgrade():
    if op.get_context().as_sql:
        raise RuntimeError("降级前须在线核实没有电商归档")
    for table, _ in TABLES:
        if (
            op.get_bind()
            .execute(sa.text(f"SELECT 1 FROM {table} WHERE logistics_declaration_id IS NOT NULL LIMIT 1"))
            .first()
        ):
            raise RuntimeError("存在电商归档记录，禁止降级")
    for table, constraint in TABLES:
        with op.batch_alter_table(table) as batch:
            if table == "matching_invoice_files":
                batch.drop_constraint("uq_matching_file_logistics", type_="unique")
            batch.drop_constraint(constraint, type_="check")
            batch.drop_column("logistics_declaration_id")
            batch.alter_column("customs_declaration_id", existing_type=ID, nullable=False)
