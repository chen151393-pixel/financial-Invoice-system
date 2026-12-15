"""本地密码账号与飞书成员共用授权。存量飞书成员不生成密码。"""

from alembic import context, op
from sqlalchemy import Column, DateTime, Integer, String, text
from sqlalchemy.dialects import mysql

revision = "0087_identity_local_accounts"
down_revision = "0086_task_signed_upload_scope"
branch_labels = None
depends_on = None


def upgrade():
    for column in (
        Column("local_username", String(48), comment="本地登录名，飞书成员为空"),
        Column("password_digest", String(255), comment="本地账号密码慢哈希，含算法、参数与随机盐"),
        Column(
            "credential_revision",
            Integer,
            nullable=False,
            server_default=text("0"),
            comment="本地会话凭证版本",
        ),
        Column(
            "temporary_until",
            DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql"),
            comment="临时密码到期时间，UTC，设置个人密码后清空",
        ),
    ):
        op.add_column("identity_users", column)
    op.create_index("uq_identity_local_username", "identity_users", ["local_username"], unique=True)


def downgrade():
    if (
        context.is_offline_mode()
        or op.get_bind()
        .execute(
            text(
                "SELECT 1 FROM identity_users WHERE local_username IS NOT NULL OR credential_revision <> 0 LIMIT 1"
            )
        )
        .first()
    ):
        raise RuntimeError("存在本地账号或无法在线核验，不能降级删除凭证")
    op.drop_index("uq_identity_local_username", table_name="identity_users")
    for name in ("temporary_until", "credential_revision", "password_digest", "local_username"):
        op.drop_column("identity_users", name)
