"""供应商配置收敛为业务线内一供应商一群一负责人，不再按采购抬头拆分。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import BIGINT, DATETIME

revision = "0074_task_supplier_level_config"
down_revision = "0073_task_supplier_company_config"
branch_labels = None
depends_on = None


def _id_type():
    return (
        sa.BigInteger().with_variant(BIGINT(unsigned=True), "mysql").with_variant(sa.Integer(), "sqlite")
    )


def upgrade():
    if (
        not op.get_context().as_sql
        and op.get_bind().execute(sa.text("SELECT 1 FROM task_supplier_company_configs LIMIT 1")).first()
    ):
        raise RuntimeError("已存在按抬头维护的开票群配置，请先人工归并为供应商级再升级")
    if (
        not op.get_context().as_sql
        and op.get_bind()
        .execute(sa.text("SELECT 1 FROM task_notification_deliveries WHERE group_binding_id IS NULL LIMIT 1"))
        .first()
    ):
        raise RuntimeError("存在未绑定供应商群的投递记录，请先人工核实再升级为供应商级")
    with op.batch_alter_table("task_notification_deliveries") as batch:
        batch.drop_constraint("ck_task_delivery_binding_scope", type_="check")
        batch.drop_constraint("fk_task_delivery_company_config", type_="foreignkey")
        batch.drop_column("company_config_id")
        # 不再有二选一：冻结的供应商群绑定必须存在。
        batch.alter_column("group_binding_id", existing_type=_id_type(), nullable=False)
    op.drop_table("task_supplier_company_configs")
    with op.batch_alter_table("task_supplier_owners") as batch:
        batch.alter_column(
            "company_id",
            existing_type=_id_type(),
            existing_nullable=False,
            nullable=True,
            comment="历史按抬头记录保留原值；供应商级新记录为 NULL",
        )


def downgrade():
    if (
        not op.get_context().as_sql
        and op.get_bind()
        .execute(sa.text("SELECT 1 FROM task_supplier_owners WHERE company_id IS NULL LIMIT 1"))
        .first()
    ):
        raise RuntimeError("已存在供应商级人员分工记录，禁止自动降级删除")
    with op.batch_alter_table("task_supplier_owners") as batch:
        batch.alter_column(
            "company_id",
            existing_type=_id_type(),
            existing_nullable=True,
            nullable=False,
            comment="source 采购公司本地主键，跨模块不建外键",
        )
    # 抬头配置表按 0073 结构重建（空表）；历史数据不自动恢复。
    timestamp = sa.DateTime().with_variant(DATETIME(fsp=6), "mysql")
    default_now = sa.text(
        "CURRENT_TIMESTAMP(6)" if op.get_context().dialect.name == "mysql" else "CURRENT_TIMESTAMP"
    )
    op.create_table(
        "task_supplier_company_configs",
        sa.Column("id", _id_type(), primary_key=True, autoincrement=True, comment="采购抬头配置主键"),
        sa.Column("supplier_id", _id_type(), nullable=False, comment="source 供应商主键；业务线随供应商隔离"),
        sa.Column("company_id", _id_type(), nullable=False, comment="source 采购抬头主键，跨模块不建外键"),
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
        batch.add_column(
            sa.Column(
                "company_config_id", _id_type(), comment="按采购抬头冻结的开票群配置，与供应商默认绑定二选一"
            )
        )
        batch.create_foreign_key(
            "fk_task_delivery_company_config", "task_supplier_company_configs", ["company_config_id"], ["id"]
        )
        batch.create_check_constraint(
            "ck_task_delivery_binding_scope",
            "(group_binding_id IS NOT NULL AND company_config_id IS NULL) OR (group_binding_id IS NULL AND company_config_id IS NOT NULL)",
        )
        # 回到 0073 的二选一结构：抬头配置记录必须允许 group_binding_id 为空。
        batch.alter_column("group_binding_id", existing_type=_id_type(), nullable=True)
