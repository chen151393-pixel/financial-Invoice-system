"""为按发票读取匹配分配和金额统计补齐索引。"""

from alembic import op

revision = "0092_matching_invoice_index"
down_revision = "0091_ecommerce_archives"
branch_labels = None
depends_on = None

INDEX = "ix_matching_invoice_status"
TABLE = "matching_allocations"


def upgrade():
    op.create_index(INDEX, TABLE, ["invoice_id", "status"])


def downgrade():
    op.drop_index(INDEX, table_name=TABLE)
