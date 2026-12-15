"""仅新增业务访问范围，存量账号等待管理员确认。"""

from alembic import context, op
from sqlalchemy import JSON, Column, Integer, text

revision = "0085_identity_access_lines"
down_revision = "0084_source_logistics_checks"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "identity_users",
        Column(
            "access_lines",
            JSON,
            nullable=False,
            server_default=text("('[]')"),
            comment="业务访问授权，与岗位分工独立",
        ),
    )
    op.add_column(
        "identity_users",
        Column(
            "access_revision", Integer, nullable=False, server_default=text("0"), comment="业务访问授权版本"
        ),
    )


def downgrade():
    if context.is_offline_mode():
        raise RuntimeError("回退前必须在线核验业务授权")
    size = "json_array_length" if op.get_context().dialect.name == "sqlite" else "json_length"
    existing = (
        op.get_bind()
        .execute(
            text(
                f"SELECT 1 FROM identity_users WHERE access_revision > 0 OR {size}(access_lines) > 0 LIMIT 1"
            )
        )
        .first()
    )
    if existing:
        raise RuntimeError("已有业务授权记录，不能降级删除")
    op.drop_column("identity_users", "access_revision")
    op.drop_column("identity_users", "access_lines")
