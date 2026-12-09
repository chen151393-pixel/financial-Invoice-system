"""本地账套抬头目录；有数据时拒绝自动降级删除。"""

import sqlalchemy as sa
from alembic import op
from backend.core.schema import ID, identifier, table_options, timestamps

revision = "0060_sync_lemon_accounts"
down_revision = "0059_review_customs_titles"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "sync_lemon_accounts",
        sa.Column("id", ID, primary_key=True, autoincrement=True, comment="本地账套主键"),
        sa.Column("scope_key", identifier(64), nullable=False, comment="系统共享绑定作用域摘要"),
        sa.Column("asid", identifier(32), nullable=False, comment="柠檬云账套编号"),
        sa.Column("name", sa.String(255), nullable=False, comment="人工确认的公司抬头全称"),
        sa.Column("edition", identifier(20), nullable=False, comment="professional 专业版或 free 免费版"),
        sa.Column("imported_by", identifier(190), nullable=False, comment="人工导入操作来源或身份"),
        *timestamps(),
        sa.UniqueConstraint("scope_key", "asid", name="uq_sync_lemon_account_scope_asid"),
        sa.CheckConstraint("edition IN ('professional','free')", name="ck_sync_lemon_account_edition"),
        comment="人工确认的本地账套抬头目录；不授予上游访问权限",
        **table_options,
    )


def downgrade():
    if op.get_bind().execute(sa.text("SELECT COUNT(*) FROM sync_lemon_accounts")).scalar():
        raise RuntimeError("本地账套目录已有数据，不能自动删除抬头")
    op.drop_table("sync_lemon_accounts")
