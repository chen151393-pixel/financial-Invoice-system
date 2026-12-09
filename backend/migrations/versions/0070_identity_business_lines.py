"""负责业务统一为一列；岗位由飞书部门识别，不建立本地岗位档案。"""

import sqlalchemy as sa
from alembic import op

revision = "0070_identity_business_lines"
down_revision = "0069_identity_business_assignments"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "identity_users",
        sa.Column(
            "business_lines",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("('[]')"),
            comment="负责业务，trade 外贸、ecommerce 电商；岗位由飞书部门识别",
        ),
    )
    users = sa.table(
        "identity_users",
        sa.column("business_lines", sa.JSON()),
        sa.column("purchase_business_lines", sa.JSON()),
        sa.column("finance_business_lines", sa.JSON()),
    )
    length = sa.func.json_array_length if op.get_context().dialect.name == "sqlite" else sa.func.json_length
    # 只有一类旧分工才迁移；双重岗位旧配置不自动选边，原两列保留供核实。
    for column, other in (
        (users.c.purchase_business_lines, users.c.finance_business_lines),
        (users.c.finance_business_lines, users.c.purchase_business_lines),
    ):
        op.execute(
            sa.update(users).where(length(column) > 0, length(other) == 0).values(business_lines=column)
        )


def downgrade():
    if not op.get_context().as_sql:
        length = (
            sa.func.json_array_length if op.get_context().dialect.name == "sqlite" else sa.func.json_length
        )
        users = sa.table(
            "identity_users",
            sa.column("business_lines", sa.JSON()),
            sa.column("business_revision", sa.Integer()),
        )
        exists = (
            op.get_bind()
            .execute(
                sa.select(sa.literal(1))
                .select_from(users)
                .where(sa.or_(length(users.c.business_lines) > 0, users.c.business_revision > 0))
                .limit(1)
            )
            .first()
        )
        if exists:
            raise RuntimeError("人员负责业务已有资料，禁止自动降级删除")
    op.drop_column("identity_users", "business_lines")
