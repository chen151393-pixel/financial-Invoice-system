"""电商独立财务审核。历史海关单审任务保留原始证据，不补录财务通过。"""

from alembic import op
from backend.core.schema import ID, TIMESTAMP, table_options, timestamps
from sqlalchemy import CHAR, Column, ForeignKey, String, text

revision = "0088_review_ecommerce_finance"
down_revision = "0087_identity_local_accounts"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "review_ecommerce_finance_approvals",
        Column(
            "customs_approval_id",
            ID,
            ForeignKey("review_customs_approvals.id"),
            primary_key=True,
            autoincrement=False,
            comment="当前海关审核版本，每次限一次财务通过",
        ),
        Column("purchase_sha256", CHAR(64), nullable=False, comment="整单采购及物流版本摘要"),
        Column("approved_by", String(190), nullable=False, comment="财务审核人认证身份"),
        Column("approved_at", TIMESTAMP, nullable=False, comment="财务审核时间，UTC"),
        Column("note", String(300), comment="财务审核说明"),
        *timestamps(),
        comment="电商财务审核不可变记录",
        **table_options,
    )


def downgrade():
    if (
        op.get_context().as_sql
        or op.get_bind().execute(text("SELECT 1 FROM review_ecommerce_finance_approvals LIMIT 1")).first()
    ):
        raise RuntimeError("电商财务审核记录不可丢弃，禁止降级")
    op.drop_table("review_ecommerce_finance_approvals")
