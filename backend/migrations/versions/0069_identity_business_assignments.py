"""财务与采购分别维护负责的外贸、电商业务，不改变登录角色与页面权限。"""

import sqlalchemy as sa
from alembic import op

revision = "0069_identity_business_assignments"
down_revision = "0068_source_logistics_protocol"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("identity_users") as batch:
        batch.add_column(
            sa.Column(
                "purchase_business_lines",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("('[]')"),
                comment="采购负责业务，trade 外贸、ecommerce 电商；未配置不进入业务候选",
            )
        )
        batch.add_column(
            sa.Column(
                "finance_business_lines",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("('[]')"),
                comment="财务负责业务，trade 外贸、ecommerce 电商；与采购分工独立",
            )
        )
        batch.add_column(
            sa.Column(
                "business_revision",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("0"),
                comment="人员业务分工版本，独立于登录权限与通讯录同步",
            )
        )


def downgrade():
    if (
        not op.get_context().as_sql
        and op.get_bind()
        .execute(sa.text("SELECT 1 FROM identity_users WHERE business_revision > 0 LIMIT 1"))
        .first()
    ):
        raise RuntimeError("人员业务分工已有维护记录，禁止自动降级删除")
    with op.batch_alter_table("identity_users") as batch:
        batch.drop_column("business_revision")
        batch.drop_column("finance_business_lines")
        batch.drop_column("purchase_business_lines")
