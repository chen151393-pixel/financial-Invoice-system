"""电商以海关审核冻结开票依据；原任务须通过原审核服务复核来源后补齐。"""

import sqlalchemy as sa
from alembic import op
from backend.core.schema import ID

revision = "0081_ecommerce_purchase_basis"
down_revision = "0080_task_ecommerce_origins"
branch_labels = None
depends_on = None


def _alter(upgrade):
    sqlite = op.get_bind().dialect.name == "sqlite"
    with op.batch_alter_table("review_purchase_bases") as batch:
        # SQLite 重建表时必须让数据库重新计算生成列，不能复制该列的旧值。
        if sqlite:
            batch.drop_constraint("uq_review_basis_current", type_="unique")
            batch.drop_column("current_purchase_line_id")
        if not upgrade:
            batch.drop_constraint("ck_review_basis_origin", type_="check")
            batch.drop_index("ix_review_basis_customs")
            batch.drop_column("unit_price")
            batch.drop_column("customs_approval_id")
        for name, kind in (("ns_account", sa.String(100)), ("origin_review_id", ID)):
            batch.alter_column(name, existing_type=kind, existing_nullable=not upgrade, nullable=upgrade)
        if upgrade:
            _add_origin(batch)
        if sqlite:
            batch.add_column(
                sa.Column(
                    "current_purchase_line_id",
                    ID,
                    sa.Computed("CASE WHEN status <> 'superseded' THEN purchase_line_id END", persisted=True),
                )
            )
            batch.create_unique_constraint("uq_review_basis_current", ["current_purchase_line_id"])


def _add_origin(batch):
    batch.add_column(sa.Column("customs_approval_id", ID, comment="电商海关审核 ID"))
    batch.add_column(sa.Column("unit_price", sa.Numeric(24, 8), comment="电商冻结含税单价"))
    batch.create_index("ix_review_basis_customs", ["customs_approval_id"])
    batch.create_check_constraint(
        "ck_review_basis_origin",
        "(origin_review_id IS NOT NULL AND ns_account IS NOT NULL AND customs_approval_id IS NULL) OR "
        "(origin_review_id IS NULL AND ns_account IS NULL AND customs_approval_id IS NOT NULL "
        "AND unit_price IS NOT NULL AND unit_price > 0)",
    )


def upgrade():
    _alter(True)


def downgrade():
    if (
        op.get_context().as_sql
        or op.get_bind()
        .execute(sa.text("SELECT 1 FROM review_purchase_bases WHERE customs_approval_id IS NOT NULL LIMIT 1"))
        .first()
    ):
        raise RuntimeError("电商海关审核与开票依据不可丢弃，请使用后续修复迁移")
    _alter(False)
