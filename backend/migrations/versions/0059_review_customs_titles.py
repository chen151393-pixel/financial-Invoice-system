"""海关回执及后台导入作业保存柠檬云账套抬头；不猜测历史数据归属。"""

import sqlalchemy as sa
from alembic import op

revision = "0059_review_customs_titles"
down_revision = "0058_settlement_consignees"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("review_customs_receipts", "review_customs_import_jobs"):
        op.add_column(table, sa.Column("title_id", sa.String(32), comment="导入抬头对应的柠檬云账套编号"))
        op.add_column(table, sa.Column("title_name", sa.String(255), comment="导入时核实的账套抬头名称快照"))
    op.create_index("ix_review_customs_receipt_title", "review_customs_receipts", ["title_id"])


def downgrade():
    connection = op.get_bind()
    for table in ("review_customs_receipts", "review_customs_import_jobs"):
        if connection.execute(sa.text(f"SELECT COUNT(*) FROM {table} WHERE title_id IS NOT NULL")).scalar():
            raise RuntimeError("导入抬头已有数据，不能自动删除抬头归属")
    op.drop_index("ix_review_customs_receipt_title", table_name="review_customs_receipts")
    for table in ("review_customs_import_jobs", "review_customs_receipts"):
        op.drop_column(table, "title_name")
        op.drop_column(table, "title_id")
