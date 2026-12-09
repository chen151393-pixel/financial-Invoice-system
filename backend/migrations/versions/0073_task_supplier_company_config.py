"""按供应商与采购抬头独立维护开票群及通知；原供应商默认资料保留。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import BIGINT, DATETIME

revision = "0073_task_supplier_company_config"
down_revision = "0072_writeback_business_line"
branch_labels = None
depends_on = None


def upgrade():
    id_type = (
        sa.BigInteger().with_variant(BIGINT(unsigned=True), "mysql").with_variant(sa.Integer(), "sqlite")
    )
    timestamp = sa.DateTime().with_variant(DATETIME(fsp=6), "mysql")
    default_now = sa.text(
        "CURRENT_TIMESTAMP(6)" if op.get_context().dialect.name == "mysql" else "CURRENT_TIMESTAMP"
    )
    op.create_table(
        "task_supplier_company_configs",
        sa.Column("id", id_type, primary_key=True, autoincrement=True, comment="采购抬头配置主键"),
        sa.Column("supplier_id", id_type, nullable=False, comment="source 供应商主键；业务线随供应商隔离"),
        sa.Column("company_id", id_type, nullable=False, comment="source 采购抬头主键，跨模块不建外键"),
        sa.Column(
            "notify_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("1"),
            comment="当前供应商与抬头是否通知开票",
        ),
        sa.Column("chat_id", sa.String(190), comment="当前抬头的企微开票群 ID，空表示未绑定"),
        sa.Column("group_name", sa.String(200), comment="当前抬头的企微开票群名称快照"),
        sa.Column("owner_name", sa.String(100), comment="企微群主姓名快照"),
        sa.Column("owner_userid", sa.String(190), comment="企微群主账号快照"),
        sa.Column(
            "version",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
            comment="抬头配置独立版本，防止覆盖其他变更",
        ),
        sa.Column("updated_by", sa.String(200), nullable=False, comment="最后维护的认证操作者"),
        sa.Column(
            "created_at",
            timestamp,
            nullable=False,
            server_default=default_now,
            comment="本地记录创建时间，UTC",
        ),
        sa.Column(
            "updated_at",
            timestamp,
            nullable=False,
            server_default=default_now,
            comment="本地记录最后更新时间，UTC；由 DAO 更新",
        ),
        sa.UniqueConstraint("supplier_id", "company_id", name="uq_task_supplier_company_config"),
        comment="供应商采购抬头独立通知与开票群；未独立维护时显式沿用原供应商默认值",
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_bin",
    )
    with op.batch_alter_table("task_notification_deliveries") as batch:
        batch.alter_column(
            "group_binding_id", existing_type=id_type, existing_comment="供应商绑定", nullable=True
        )
        batch.add_column(
            sa.Column(
                "company_config_id", id_type, comment="按采购抬头冻结的开票群配置，与供应商默认绑定二选一"
            )
        )
        batch.create_foreign_key(
            "fk_task_delivery_company_config", "task_supplier_company_configs", ["company_config_id"], ["id"]
        )
        batch.create_check_constraint(
            "ck_task_delivery_binding_scope",
            "(group_binding_id IS NOT NULL AND company_config_id IS NULL) OR (group_binding_id IS NULL AND company_config_id IS NOT NULL)",
        )


def downgrade():
    if (
        not op.get_context().as_sql
        and op.get_bind().execute(sa.text("SELECT 1 FROM task_supplier_company_configs LIMIT 1")).first()
    ):
        raise RuntimeError("已存在抬头开票群配置，禁止自动降级删除")
    id_type = (
        sa.BigInteger().with_variant(BIGINT(unsigned=True), "mysql").with_variant(sa.Integer(), "sqlite")
    )
    with op.batch_alter_table("task_notification_deliveries") as batch:
        batch.drop_constraint("ck_task_delivery_binding_scope", type_="check")
        batch.drop_constraint("fk_task_delivery_company_config", type_="foreignkey")
        batch.drop_column("company_config_id")
        batch.alter_column(
            "group_binding_id", existing_type=id_type, existing_comment="供应商绑定", nullable=False
        )
    op.drop_table("task_supplier_company_configs")
